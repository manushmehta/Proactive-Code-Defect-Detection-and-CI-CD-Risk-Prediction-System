"""Git repository analysis and diff comparison module.

Inspects Git repository history, commit metadata, and revision diffs
using GitPython, calculating churn (source vs test) and file changes
safely without shell execution.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

try:
    import git
    from git import Repo
    from git.exc import BadName, GitCommandError, InvalidGitRepositoryError, NoSuchPathError

    GIT_AVAILABLE = True
except ImportError:
    GIT_AVAILABLE = False
    logger.warning("GitPython is not installed. Git analysis will be disabled.")


def is_test_file(path_str: str) -> bool:
    """Determine whether a file path corresponds to a test file.

    Matches patterns like:
    - files starting with `test_`
    - files ending with `_test.py`
    - files in `tests/` or `test/` directories
    """
    p = Path(path_str.replace("\\", "/"))
    name = p.name.lower()

    if name.startswith("test_") or name.endswith("_test.py") or name == "test.py":
        return True

    for part in p.parts:
        if part.lower() in ("tests", "test", "testing"):
            return True

    return False


def get_repo_info(repo_path: Union[str, Path]) -> Dict[str, Any]:
    """Retrieve metadata and basic information for a Git repository.

    Args:
        repo_path: Path to the repository or subfolder.

    Returns:
        Structured repository metadata.
    """
    if not GIT_AVAILABLE:
        return {
            "is_git_repo": False,
            "error": "GitPython is not installed.",
        }

    try:
        repo = Repo(repo_path, search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        return {
            "is_git_repo": False,
            "error": f"Not a git repository: {exc}",
        }
    except Exception as exc:
        return {
            "is_git_repo": False,
            "error": f"Error accessing git repo: {exc}",
        }

    try:
        current_branch = repo.active_branch.name
    except TypeError:
        # Detached HEAD
        current_branch = "HEAD (detached)"
    except Exception:
        current_branch = "unknown"

    remote_url = None
    try:
        if repo.remotes:
            remote_url = repo.remotes.origin.url
    except Exception:
        pass

    head_commit = None
    try:
        head = repo.head.commit
        head_commit = {
            "hexsha": head.hexsha,
            "short_sha": head.hexsha[:8],
            "author": head.author.name,
            "email": head.author.email,
            "date": head.authored_datetime.isoformat(),
            "message": head.message.strip(),
        }
    except Exception:
        pass

    is_shallow = False
    try:
        is_shallow = bool(repo.git.rev_parse("--is-shallow-repository") == "true")
    except Exception:
        pass

    return {
        "is_git_repo": True,
        "repo_root": str(repo.working_tree_dir),
        "current_branch": current_branch,
        "remote_url": remote_url,
        "is_shallow": is_shallow,
        "head_commit": head_commit,
    }


def compare_revisions(
    repo_path: Union[str, Path],
    base_rev: str,
    head_rev: str = "HEAD",
) -> Dict[str, Any]:
    """Compare two git revisions and calculate churn, added/modified/deleted files.

    Args:
        repo_path: Path to repository.
        base_rev: Base revision specifier (e.g. 'HEAD~1', commit hash, branch).
        head_rev: Head revision specifier (defaults to 'HEAD').

    Returns:
        Structured diff comparison dictionary.
    """
    if not GIT_AVAILABLE:
        return {
            "status": "unavailable",
            "errors": ["GitPython is not installed."],
            "comparison": None,
        }

    try:
        repo = Repo(repo_path, search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        return {
            "status": "error",
            "errors": [f"Not a git repository: {exc}"],
            "comparison": None,
        }

    try:
        base_commit = repo.commit(base_rev)
        head_commit = repo.commit(head_rev)
    except (BadName, GitCommandError) as exc:
        return {
            "status": "error",
            "errors": [f"Invalid revision '{base_rev}' or '{head_rev}': {exc}"],
            "comparison": None,
        }

    # Fetch commits in range base..head
    commits_in_range: List[Dict[str, Any]] = []
    try:
        # rev-list base..head
        for c in repo.iter_commits(f"{base_commit.hexsha}..{head_commit.hexsha}"):
            commits_in_range.append(
                {
                    "hexsha": c.hexsha,
                    "short_sha": c.hexsha[:8],
                    "author": c.author.name,
                    "email": c.author.email,
                    "date": c.authored_datetime.isoformat(),
                    "message": c.message.strip(),
                }
            )
    except Exception as exc:
        logger.debug("Failed to iterate commits: %s", exc)

    # Use diff numstat for line counts per file
    numstat_map: Dict[str, Tuple[int, int]] = {}
    try:
        # git diff --numstat base head
        numstat_output = repo.git.diff(
            base_commit.hexsha, head_commit.hexsha, "--numstat"
        )
        for line in numstat_output.splitlines():
            parts = line.strip().split("\t")
            if len(parts) >= 3:
                added_str, deleted_str, path_part = parts[0], parts[1], parts[2]
                added = int(added_str) if added_str.isdigit() else 0
                deleted = int(deleted_str) if deleted_str.isdigit() else 0
                # Handle possible rename syntax in git numstat: {old => new}/file or old => new
                numstat_map[path_part] = (added, deleted)
    except Exception as exc:
        logger.debug("Failed to retrieve numstat: %s", exc)

    files_added: List[str] = []
    files_modified: List[str] = []
    files_deleted: List[str] = []
    files_renamed: List[Dict[str, str]] = []
    file_details: List[Dict[str, Any]] = []

    total_added = 0
    total_deleted = 0
    source_churn = 0
    test_churn = 0

    try:
        diffs = base_commit.diff(head_commit)
        for d in diffs:
            change_type = d.change_type
            file_path = d.b_path or d.a_path or ""
            is_test = is_test_file(file_path)

            lines_added = 0
            lines_deleted = 0
            if file_path in numstat_map:
                lines_added, lines_deleted = numstat_map[file_path]
            else:
                # Fuzzy match for renames
                for k, v in numstat_map.items():
                    if file_path.endswith(k) or k.endswith(file_path):
                        lines_added, lines_deleted = v
                        break

            file_churn = lines_added + lines_deleted
            total_added += lines_added
            total_deleted += lines_deleted
            if is_test:
                test_churn += file_churn
            else:
                source_churn += file_churn

            if change_type == "A":
                files_added.append(file_path)
                status_str = "added"
            elif change_type == "D":
                files_deleted.append(file_path)
                status_str = "deleted"
            elif change_type == "R":
                files_renamed.append(
                    {"old_path": d.a_path or "", "new_path": d.b_path or ""}
                )
                status_str = "renamed"
            else:
                files_modified.append(file_path)
                status_str = "modified"

            file_details.append(
                {
                    "path": file_path,
                    "status": status_str,
                    "lines_added": lines_added,
                    "lines_deleted": lines_deleted,
                    "churn": file_churn,
                    "is_test": is_test,
                }
            )
    except Exception as exc:
        logger.error("Error computing diff between %s and %s: %s", base_rev, head_rev, exc)
        return {
            "status": "error",
            "errors": [f"Diff calculation failed: {exc}"],
            "comparison": None,
        }

    total_churn = total_added + total_deleted

    return {
        "status": "success",
        "errors": [],
        "comparison": {
            "base_rev": base_rev,
            "head_rev": head_rev,
            "base_sha": base_commit.hexsha,
            "head_sha": head_commit.hexsha,
            "files": {
                "added": files_added,
                "modified": files_modified,
                "deleted": files_deleted,
                "renamed": files_renamed,
            },
            "churn": {
                "total_lines_added": total_added,
                "total_lines_deleted": total_deleted,
                "total_churn": total_churn,
                "source_churn": source_churn,
                "test_churn": test_churn,
                "files_changed_count": len(file_details),
            },
            "file_details": file_details,
            "commits": commits_in_range,
            "insertions": total_added,
            "deletions": total_deleted,
            "files_changed": file_details,
            "commits_count": len(commits_in_range),
        },
    }


def analyze_git(
    repo_path: Union[str, Path],
    base_rev: Optional[str] = None,
    head_rev: Optional[str] = None,
) -> Dict[str, Any]:
    """Run full git analysis on repository.

    Args:
        repo_path: Path to repository.
        base_rev: Optional base revision for diff.
        head_rev: Optional head revision for diff (defaults to 'HEAD' if base_rev given).

    Returns:
        Structured git analysis output dictionary.
    """
    info = get_repo_info(repo_path)
    if not info.get("is_git_repo"):
        return {
            "status": "unavailable" if not GIT_AVAILABLE else "success",
            "git": {
                "is_git_repo": False,
                "note": info.get("error", "Not a git repository"),
                "comparison": None,
            },
            "errors": [],
        }

    comparison = None
    errors: List[str] = []

    # If base_rev is not explicitly provided, auto-detect the latest commit diff
    if not base_rev:
        try:
            repo = Repo(repo_path, search_parent_directories=True)
            if repo.head.is_valid() and repo.head.commit.parents:
                base_rev = "HEAD~1"
                head_rev = head_rev or "HEAD"
        except Exception as exc:
            logger.debug("Could not auto-detect HEAD~1 for git diff: %s", exc)

    if base_rev:
        head = head_rev or "HEAD"
        comp_res = compare_revisions(repo_path, base_rev=base_rev, head_rev=head)
        if comp_res["status"] == "error":
            errors.extend(comp_res.get("errors", []))
        comparison = comp_res.get("comparison")

    return {
        "status": "success",
        "git": {
            **info,
            "comparison": comparison,
        },
        "errors": errors,
    }
