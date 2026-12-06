"""
GitHub Push Service — Commit AI-generated fixes and open Pull Requests.

Flow:
  1. User clicks "Push Fix to GitHub" in the dashboard after reviewing the AI patch.
  2. Backend receives: github_token, repo (owner/repo), file_path, fixed_code, branch_name, pr_title.
  3. This module:
       a) Calls GET /repos/{owner}/{repo}/contents/{file_path} to fetch the current file SHA.
       b) Creates or checks-out the fix branch via GET + PUT /repos/{owner}/{repo}/git/refs.
       c) Commits the fixed file content via PUT /repos/{owner}/{repo}/contents/{file_path}.
       d) Opens a Pull Request via POST /repos/{owner}/{repo}/pulls.
  4. Returns the Pull Request URL back to the frontend.

Authentication: Requires a GitHub Personal Access Token (PAT) with `repo` scope.
No third-party library needed — uses plain `httpx` (already a FastAPI dependency).
"""

from __future__ import annotations

import base64
import logging
import re
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
TIMEOUT = 20  # seconds per request


# ─── Data Models ──────────────────────────────────────────────────────────────

@dataclass
class PushFixRequest:
    """Everything the caller needs to supply."""
    github_token: str          # GitHub PAT with `repo` scope
    repo: str                  # Format: "owner/repo"  e.g. "psf/requests"
    file_path: str             # Repo-relative path: "src/utils.py"
    fixed_code: str            # Full corrected file content or replacement snippet
    base_branch: str = "main"  # The branch to branch off from (usually "main"/"master")
    fix_branch: str = ""       # Auto-generated if empty: "ai-fix/<file_stem>"
    commit_message: str = ""   # Auto-generated if empty
    pr_title: str = ""         # Auto-generated if empty
    pr_body: str = ""          # Auto-generated if empty
    line_number: int | None = None  # Affected line number to patch, if snippet
    start_line: int | None = None   # Start of 1-based line range (inclusive)
    end_line: int | None = None     # End of 1-based line range (inclusive)
    target_line: str = ""           # Expected original line content for shift-safe anchoring


@dataclass
class BatchPatchItem:
    """Single file/line patch included in a batch Pull Request."""
    file_path: str
    fixed_code: str
    line_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    rule_id: str = ""
    target_line: str = ""


@dataclass
class PushBatchFixRequest:
    """Commit multiple AI-generated patches together into one branch & PR."""
    github_token: str
    repo: str
    patches: list[BatchPatchItem]
    base_branch: str = "main"
    fix_branch: str = ""
    pr_title: str = ""
    pr_body: str = ""


@dataclass
class PushFixResult:
    """What the endpoint returns to the frontend."""
    success: bool
    pr_url: str = ""           # e.g. https://github.com/owner/repo/pull/42
    pr_number: int = 0
    branch_created: str = ""
    commit_sha: str = ""
    error: str = ""


# ─── Helpers ──────────────────────────────────────────────────────────────────

def clean_repo_file_path(raw_path: str) -> str:
    """
    Strips temporary directories, local clone roots, and OS drive letters
    to return a clean, Git-relative path (e.g. 'temp.py' or 'src/utils.py').
    """
    if not raw_path:
        return "code.py"
    
    # Normalize backslashes to forward slashes
    p = str(raw_path).replace("\\", "/").strip()
    
    # 1. Match temp_repos/.../project/<relative_path>
    m = re.search(r"temp_repos/[^/]+/project/(.+)$", p, re.IGNORECASE)
    if m:
        return m.group(1).lstrip("/")
        
    # 2. Match temp_repos/.../<relative_path>
    m = re.search(r"temp_repos/[^/]+/(.+)$", p, re.IGNORECASE)
    if m:
        return m.group(1).lstrip("/")

    # 3. If it has /project/ or /repo/ or /clone/
    m = re.search(r"/(?:project|repo|clone)/(.+)$", p, re.IGNORECASE)
    if m:
        return m.group(1).lstrip("/")
        
    # 4. Strip Windows drive letter e.g. E:/ or C:/
    p = re.sub(r"^[a-zA-Z]:/", "", p)
    
    # 5. Clean leading dots and slashes
    p = p.lstrip("./").lstrip("/")
    return p or "code.py"


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _auto_branch_name(file_path: str) -> str:
    clean = clean_repo_file_path(file_path)
    stem = clean.replace("/", "-").replace("\\", "-").replace(".", "-")
    stem = re.sub(r"-+", "-", stem).strip("-")
    return f"ai-fix/{stem}"


def _auto_commit_message(file_path: str) -> str:
    clean = clean_repo_file_path(file_path)
    return f"fix: AI-generated patch for {clean} via Proactive Code Defect System"


def _auto_pr_title(file_path: str) -> str:
    clean = clean_repo_file_path(file_path)
    return f"[AI Fix] Automated patch for `{clean}`"


def _auto_pr_body(
    file_path: str,
    branch: str,
    start_line: int | None = None,
    end_line: int | None = None,
) -> str:
    clean = clean_repo_file_path(file_path)
    if start_line is not None and end_line is not None and end_line > start_line:
        line_info = f"**Patched lines:** `{start_line}–{end_line}`\n"
    elif start_line is not None:
        line_info = f"**Patched line:** `{start_line}`\n"
    else:
        line_info = ""
    return (
        f"## 🤖 AI-Generated Fix\n\n"
        f"This Pull Request was automatically created by the **Proactive Code Defect "
        f"Detection & CI/CD Risk Prediction System**.\n\n"
        f"**Modified file:** `{clean}`\n"
        f"{line_info}"
        f"**Source branch:** `{branch}`\n\n"
        f"### What was fixed?\n"
        f"The AI engine (Google Gemini) identified a static analysis violation or "
        f"high-risk code pattern in `{clean}` and generated a corrected version "
        f"using SHAP-informed context.\n\n"
        f"### Review Checklist\n"
        f"- [ ] Verify the fix resolves the flagged issue\n"
        f"- [ ] Run the test suite locally\n"
        f"- [ ] Confirm no regressions introduced\n\n"
        f"> *This PR was created automatically. Always review AI-generated code before merging.*"
    )


def apply_patch_to_file(
    original_content: str | None,
    snippet: str,
    line_number: int | None = None,
    start_line: int | None = None,
    end_line: int | None = None,
    target_line: str = "",
) -> str:
    """
    Intelligently patches original file content with an AI fix snippet.

    Supports single-line replacement (`line_number`), multi-line block
    replacement (`start_line`..`end_line`), `target_line` shift-relocation across
    sequential commits, and overlap expansion when an LLM returns an entire
    enclosing `def`/`class` or surrounding context lines (preventing duplicates).
    """
    if not original_content:
        return snippet

    orig_lines = original_content.splitlines(keepends=True)
    if not orig_lines:
        return snippet

    snippet_lines = snippet.splitlines()
    has_explicit_range = start_line is not None or end_line is not None

    # If snippet already looks like the complete file and no explicit sub-range was chosen
    if (
        not has_explicit_range
        and len(orig_lines) > 5
        and len(snippet_lines) >= len(orig_lines) * 0.8
    ):
        return snippet

    def _valid_idx(val: Any) -> int | None:
        if val is None:
            return None
        try:
            num = int(val)
            if 1 <= num <= len(orig_lines):
                return num - 1
        except (ValueError, TypeError):
            pass
        return None

    start_idx = _valid_idx(start_line)
    end_idx = _valid_idx(end_line)
    single_idx = _valid_idx(line_number)

    if start_idx is not None:
        if end_idx is None:
            end_idx = start_idx
        elif end_idx < start_idx:
            start_idx, end_idx = end_idx, start_idx
    elif single_idx is not None:
        start_idx = single_idx
        end_idx = single_idx if (end_idx is None or end_idx < single_idx) else end_idx
    elif end_idx is not None:
        start_idx = end_idx

    # Anchor/relocate by expected target_line when prior commits shifted line numbers
    expected_anchor = (target_line or "").strip()
    if expected_anchor:
        if start_idx is not None and orig_lines[start_idx].strip() != expected_anchor:
            matches = [i for i, l in enumerate(orig_lines) if l.strip() == expected_anchor]
            if matches:
                closest = min(matches, key=lambda i: abs(i - start_idx))
                delta = closest - start_idx
                start_idx = closest
                end_idx = max(start_idx, min(len(orig_lines) - 1, (end_idx or closest) + delta))
        elif start_idx is None:
            for i, l in enumerate(orig_lines):
                if l.strip() == expected_anchor:
                    start_idx = end_idx = i
                    break

    # If line bounds are still missing, search for matching snippet context
    if start_idx is None:
        meaningful_lines = [l.strip() for l in snippet_lines if l.strip() and not l.strip().startswith("#")]
        if meaningful_lines:
            target_text = meaningful_lines[-1]
            for idx, line in enumerate(orig_lines):
                if target_text in line or line.strip() in target_text:
                    start_idx = end_idx = idx
                    break

    # If still not found, safely append without overwriting the original file
    if start_idx is None or end_idx is None:
        logger.warning("Could not determine line to patch in %d-line file; appending patch safely", len(orig_lines))
        return original_content.rstrip() + "\n\n# AI Fix:\n" + snippet + "\n"

    # Guard 1: If LLM returned an enclosing `def`/`async def`/`class` block for an inner line,
    # expand [start_idx..end_idx] to replace the full original block instead of nesting duplicates.
    non_empty_snippet = [l for l in snippet_lines if l.strip()]
    if non_empty_snippet:
        def_match = re.match(
            r"^\s*(?:async\s+)?(?:def|class)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b",
            non_empty_snippet[0],
        )
        if def_match and len(non_empty_snippet) >= 2:
            block_name = def_match.group(1)
            hdr_pat = re.compile(rf"^\s*(?:async\s+)?(?:def|class)\s+{re.escape(block_name)}\b")
            for b_start in range(start_idx, -1, -1):
                if hdr_pat.match(orig_lines[b_start]):
                    b_indent = len(orig_lines[b_start]) - len(orig_lines[b_start].lstrip(" \t"))
                    inside_block = all(
                        not orig_lines[k].strip()
                        or (len(orig_lines[k]) - len(orig_lines[k].lstrip(" \t"))) > b_indent
                        for k in range(b_start + 1, start_idx + 1)
                    )
                    if inside_block:
                        b_end = b_start
                        for k in range(b_start + 1, len(orig_lines)):
                            stripped = orig_lines[k].strip()
                            if not stripped:
                                continue
                            k_indent = len(orig_lines[k]) - len(orig_lines[k].lstrip(" \t"))
                            if k_indent <= b_indent:
                                break
                            b_end = k
                        start_idx = b_start
                        end_idx = max(end_idx, b_end)
                    break

    # Guard 2: If snippet repeats immediate surrounding lines (e.g. `try:` above or `return` below),
    # expand [start_idx..end_idx] to cover those overlapping lines so they aren't duplicated.
    if non_empty_snippet and len(non_empty_snippet) >= 2:
        first_s = non_empty_snippet[0].strip()
        if orig_lines[start_idx].strip() != first_s:
            for k in range(1, min(5, start_idx + 1)):
                if orig_lines[start_idx - k].strip() == first_s and len(non_empty_snippet) >= k + 1:
                    start_idx -= k
                    break

        last_s = non_empty_snippet[-1].strip()
        if orig_lines[end_idx].strip() != last_s:
            for m in range(1, min(5, len(orig_lines) - end_idx)):
                if orig_lines[end_idx + m].strip() == last_s and len(non_empty_snippet) >= m + 1:
                    end_idx += m
                    break

    orig_target_line = orig_lines[start_idx]
    line_ending = "\r\n" if orig_target_line.endswith("\r\n") else "\n"

    # Preserve base indentation of the starting target line
    indent_len = len(orig_target_line) - len(orig_target_line.lstrip(" \t"))
    indent = orig_target_line[:indent_len]

    non_empty_lines = [l for l in snippet_lines if l.strip()]
    first_non_empty = non_empty_lines[0] if non_empty_lines else ""
    first_indent = len(first_non_empty) - len(first_non_empty.lstrip(" \t"))
    rest_indents = [len(l) - len(l.lstrip(" \t")) for l in non_empty_lines[1:]]

    # Detect whether snippet had only line 0 stripped (e.g. `.strip()`) vs relative-indented from col 0
    only_first_stripped = (
        indent_len > 0
        and first_indent == 0
        and bool(rest_indents)
        and (
            min(rest_indents) > indent_len
            or (min(rest_indents) == indent_len and not first_non_empty.rstrip().endswith(":"))
            or (
                len(rest_indents) >= 2
                and min(rest_indents) == indent_len
                and max(rest_indents) > indent_len
                and rest_indents[-1] == indent_len
            )
        )
    )

    formatted_snippet: list[str] = []
    for line in snippet_lines:
        if not line.strip():
            formatted_snippet.append("")
            continue
        line_indent_len = len(line) - len(line.lstrip(" \t"))
        if indent_len > 0 and first_indent == 0:
            if only_first_stripped:
                formatted_snippet.append((indent + line) if line_indent_len == 0 else line)
            else:
                formatted_snippet.append(indent + line)
        else:
            formatted_snippet.append(line)

    replacement = line_ending.join(formatted_snippet) + line_ending
    prefix = orig_lines[:start_idx]
    suffix = orig_lines[end_idx + 1:]

    return "".join(prefix) + replacement + "".join(suffix)


# ─── Core GitHub REST Calls ───────────────────────────────────────────────────

def _get_file_info(client: httpx.Client, repo: str, file_path: str,
                   branch: str, token: str) -> tuple[str | None, str | None]:
    """Returns (sha, decoded_utf8_content) of the file on branch. Returns (None, None) if 404."""
    url = f"{GITHUB_API}/repos/{repo}/contents/{file_path}"
    resp = client.get(url, headers=_headers(token), params={"ref": branch}, timeout=TIMEOUT)
    if resp.status_code == 200:
        data = resp.json()
        sha = data.get("sha")
        content_b64 = data.get("content", "")
        decoded = None
        if content_b64:
            try:
                decoded = base64.b64decode(content_b64).decode("utf-8")
            except Exception:
                decoded = None
        return sha, decoded
    if resp.status_code == 404:
        return None, None
    resp.raise_for_status()
    return None, None


def _get_branch_sha(client: httpx.Client, repo: str, branch: str, token: str) -> str:
    """Returns the latest commit SHA of a branch (the tip)."""
    url = f"{GITHUB_API}/repos/{repo}/git/ref/heads/{branch}"
    resp = client.get(url, headers=_headers(token), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["object"]["sha"]


def _create_branch(client: httpx.Client, repo: str, new_branch: str,
                   from_sha: str, token: str) -> bool:
    """Creates a new branch from a given commit SHA. Returns True if created, False if already exists."""
    url = f"{GITHUB_API}/repos/{repo}/git/refs"
    payload = {
        "ref": f"refs/heads/{new_branch}",
        "sha": from_sha,
    }
    resp = client.post(url, headers=_headers(token), json=payload, timeout=TIMEOUT)
    if resp.status_code == 422:
        # Branch already exists — force reset it to from_sha (base branch tip) so it starts fresh!
        logger.info("Branch '%s' already exists in %s, resetting to base SHA %s", new_branch, repo, from_sha[:8])
        try:
            update_url = f"{GITHUB_API}/repos/{repo}/git/refs/heads/{new_branch}"
            client.patch(update_url, headers=_headers(token), json={"sha": from_sha, "force": True}, timeout=TIMEOUT)
        except Exception as e:
            logger.warning("Failed to reset existing branch %s: %s", new_branch, e)
        return False
    resp.raise_for_status()
    return True


def _commit_file(client: httpx.Client, repo: str, file_path: str,
                 content: str, branch: str, commit_message: str,
                 file_sha: str | None, token: str) -> str:
    """
    Commits updated file content to the repo.
    Returns the new commit SHA.
    """
    url = f"{GITHUB_API}/repos/{repo}/contents/{file_path}"
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    payload: dict = {
        "message": commit_message,
        "content": encoded,
        "branch": branch,
    }
    if file_sha:
        payload["sha"] = file_sha   # Required to update an existing file

    resp = client.put(url, headers=_headers(token), json=payload, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["commit"]["sha"]


def _find_open_pr(
    client: httpx.Client,
    repo: str,
    head_branch: str,
    base_branch: str,
    token: str,
) -> tuple[str, int] | None:
    """Return (html_url, number) if an open PR already exists from head_branch into base_branch."""
    owner = repo.split("/")[0]
    list_url = f"{GITHUB_API}/repos/{repo}/pulls"
    resp = client.get(
        list_url,
        headers=_headers(token),
        params={"state": "open", "head": f"{owner}:{head_branch}", "base": base_branch},
        timeout=TIMEOUT,
    )
    if resp.status_code == 200:
        prs = resp.json()
        if prs:
            return prs[0]["html_url"], prs[0]["number"]
    return None


def _prepare_fix_branch(
    client: httpx.Client,
    repo: str,
    fix_branch: str,
    base_branch: str,
    base_sha: str,
    token: str,
) -> tuple[str, int] | None:
    """
    Reuse an existing open-PR branch without resetting prior commits;
    otherwise create or reset fix_branch from base_sha.
    """
    existing_pr = _find_open_pr(client, repo, fix_branch, base_branch, token)
    if existing_pr is not None:
        logger.info("Reusing open PR #%s on branch '%s' without resetting prior commits", existing_pr[1], fix_branch)
        return existing_pr

    _create_branch(client, repo, fix_branch, base_sha, token)
    return None


def _open_pull_request(client: httpx.Client, repo: str, title: str,
                       body: str, head_branch: str, base_branch: str,
                       token: str) -> tuple[str, int]:
    """
    Opens a Pull Request. Returns (pr_html_url, pr_number).
    If a PR for this branch already exists, returns its URL.
    """
    existing = _find_open_pr(client, repo, head_branch, base_branch, token)
    if existing is not None:
        return existing

    url = f"{GITHUB_API}/repos/{repo}/pulls"
    payload = {
        "title": title,
        "body": body,
        "head": head_branch,
        "base": base_branch,
    }
    resp = client.post(url, headers=_headers(token), json=payload, timeout=TIMEOUT)

    # 422 often means "PR already exists for this branch"
    if resp.status_code == 422:
        existing = _find_open_pr(client, repo, head_branch, base_branch, token)
        if existing is not None:
            return existing
        resp.raise_for_status()

    resp.raise_for_status()
    data = resp.json()
    return data["html_url"], data["number"]


# ─── Public Entry Point ───────────────────────────────────────────────────────

def push_fix_and_create_pr(req: PushFixRequest) -> PushFixResult:
    """
    Main function: takes the AI-fixed code, pushes it to a new branch,
    and opens a Pull Request on GitHub.

    Call this from FastAPI via asyncio.run_in_executor (it's synchronous I/O).
    """
    # Clean and resolve the repository-relative file path
    clean_path = clean_repo_file_path(req.file_path)

    # Resolve auto-generated fields
    effective_start = req.start_line if req.start_line is not None else req.line_number
    effective_end = req.end_line if req.end_line is not None else effective_start
    fix_branch = req.fix_branch or _auto_branch_name(clean_path)
    commit_message = req.commit_message or _auto_commit_message(clean_path)
    pr_title = req.pr_title or _auto_pr_title(clean_path)
    pr_body = req.pr_body or _auto_pr_body(clean_path, fix_branch, effective_start, effective_end)

    logger.info("Starting GitHub push: repo=%s raw_file=%s clean_file=%s branch=%s",
                req.repo, req.file_path, clean_path, fix_branch)

    try:
        with httpx.Client() as client:
            # 1. Get the tip SHA of the base branch (e.g. main)
            base_sha = _get_branch_sha(client, req.repo, req.base_branch, req.github_token)
            logger.info("Base branch '%s' tip SHA: %s", req.base_branch, base_sha[:8])

            # 2. Reuse open PR branch if active (preserving earlier commits), else start from base_sha
            existing_pr = _prepare_fix_branch(
                client, req.repo, fix_branch, req.base_branch, base_sha, req.github_token
            )

            # 3. Get the current file SHA and content on fix_branch and base_branch
            file_sha, fix_content = _get_file_info(
                client, req.repo, clean_path, fix_branch, req.github_token
            )
            _, base_content = _get_file_info(
                client, req.repo, clean_path, req.base_branch, req.github_token
            )

            # When updating an active PR branch, patch fix_content so earlier commits aren't lost
            reference_content = (
                fix_content
                if (existing_pr is not None and fix_content is not None)
                else (base_content if base_content is not None else fix_content)
            )

            # 4. Patch the file with shift-safe target_line anchoring and overlap guards
            content_to_commit = apply_patch_to_file(
                reference_content,
                req.fixed_code,
                line_number=req.line_number,
                start_line=req.start_line,
                end_line=req.end_line,
                target_line=req.target_line,
            )

            # 6. Commit the patched code to the fix branch
            commit_sha = _commit_file(
                client=client,
                repo=req.repo,
                file_path=clean_path,
                content=content_to_commit,
                branch=fix_branch,
                commit_message=commit_message,
                file_sha=file_sha,
                token=req.github_token,
            )
            logger.info("Committed fix as SHA: %s", commit_sha[:8])

            # 5. Open the Pull Request
            pr_url, pr_number = _open_pull_request(
                client=client,
                repo=req.repo,
                title=pr_title,
                body=pr_body,
                head_branch=fix_branch,
                base_branch=req.base_branch,
                token=req.github_token,
            )
            logger.info("Pull Request opened: %s", pr_url)

        return PushFixResult(
            success=True,
            pr_url=pr_url,
            pr_number=pr_number,
            branch_created=fix_branch,
            commit_sha=commit_sha,
        )

    except httpx.HTTPStatusError as exc:
        msg = f"GitHub API error {exc.response.status_code}: {exc.response.text[:300]}"
        logger.error(msg)
        return PushFixResult(success=False, error=msg)
    except Exception as exc:
        msg = f"Unexpected error during GitHub push: {exc}"
        logger.exception(msg)
        return PushFixResult(success=False, error=msg)


def apply_multiple_patches_to_file(
    original_content: str | None,
    patches: list[BatchPatchItem],
) -> str:
    """
    Apply multiple non-overlapping patches to one file in bottom-to-top line order
    so earlier line numbers do not shift as blocks expand or shrink.
    """
    if not patches:
        return original_content or ""

    def _range_key(p: BatchPatchItem) -> tuple[int, int]:
        s = int(p.start_line or p.line_number or 0)
        e = int(p.end_line or s)
        return (max(s, e), min(s, e))

    ordered = sorted(patches, key=_range_key, reverse=True)
    seen_ranges: set[tuple[int, int]] = set()
    content = original_content

    for p in ordered:
        rk = _range_key(p)
        if rk != (0, 0):
            if rk in seen_ranges:
                continue
            seen_ranges.add(rk)
        content = apply_patch_to_file(
            content,
            p.fixed_code,
            line_number=p.line_number,
            start_line=p.start_line,
            end_line=p.end_line,
            target_line=p.target_line,
        )

    return content or ""


def push_batch_fixes_and_create_pr(req: PushBatchFixRequest) -> PushFixResult:
    """
    Commit multiple patches (across one or multiple files) onto one fix branch
    and open a single Pull Request.
    """
    if not req.patches:
        return PushFixResult(success=False, error="No patches provided for batch commit.")

    grouped: dict[str, list[BatchPatchItem]] = {}
    for p in req.patches:
        clean_path = clean_repo_file_path(p.file_path)
        grouped.setdefault(clean_path, []).append(p)

    file_list = list(grouped.keys())
    fix_branch = req.fix_branch or (
        _auto_branch_name(file_list[0]) if len(file_list) == 1 else "ai-fix/batch-remediation"
    )
    pr_title = req.pr_title or f"[AI Fix] Automated batch patch ({len(req.patches)} fixes across {len(file_list)} file(s))"

    summary_bullets = []
    for fpath, fpatches in grouped.items():
        lines_desc = ", ".join(
            f"L{p.start_line or p.line_number or '?'}"
            + (f"-{p.end_line}" if p.end_line and p.end_line != (p.start_line or p.line_number) else "")
            for p in fpatches
        )
        summary_bullets.append(f"- `{fpath}` ({lines_desc})")

    pr_body = req.pr_body or (
        "## 🤖 Batch AI-Generated Fixes\n\n"
        f"Committed **{len(req.patches)}** patch(es) across **{len(file_list)}** file(s) "
        f"from branch `{fix_branch}`.\n\n"
        "### Modified Files\n"
        + "\n".join(summary_bullets)
        + "\n\n> *Always review AI-generated patches before merging.*"
    )

    try:
        last_commit_sha = ""
        with httpx.Client() as client:
            base_sha = _get_branch_sha(client, req.repo, req.base_branch, req.github_token)
            existing_pr = _prepare_fix_branch(
                client, req.repo, fix_branch, req.base_branch, base_sha, req.github_token
            )

            for clean_path, file_patches in grouped.items():
                _, base_content = _get_file_info(
                    client, req.repo, clean_path, req.base_branch, req.github_token
                )
                file_sha, fix_content = _get_file_info(
                    client, req.repo, clean_path, fix_branch, req.github_token
                )
                reference_content = (
                    fix_content
                    if (existing_pr is not None and fix_content is not None)
                    else (base_content if base_content is not None else fix_content)
                )
                content_to_commit = apply_multiple_patches_to_file(reference_content, file_patches)

                last_commit_sha = _commit_file(
                    client=client,
                    repo=req.repo,
                    file_path=clean_path,
                    content=content_to_commit,
                    branch=fix_branch,
                    commit_message=f"fix: apply {len(file_patches)} AI patch(es) to {clean_path}",
                    file_sha=file_sha,
                    token=req.github_token,
                )

            pr_url, pr_number = _open_pull_request(
                client=client,
                repo=req.repo,
                title=pr_title,
                body=pr_body,
                head_branch=fix_branch,
                base_branch=req.base_branch,
                token=req.github_token,
            )

        return PushFixResult(
            success=True,
            pr_url=pr_url,
            pr_number=pr_number,
            branch_created=fix_branch,
            commit_sha=last_commit_sha,
        )
    except httpx.HTTPStatusError as exc:
        msg = f"GitHub API error {exc.response.status_code}: {exc.response.text[:300]}"
        logger.error(msg)
        return PushFixResult(success=False, error=msg)
    except Exception as exc:
        msg = f"Unexpected error during batch GitHub push: {exc}"
        logger.exception(msg)
        return PushFixResult(success=False, error=msg)
