"""
Feature Extraction for CI/CD Failure Prediction.

Bridges Git repository inspection and CI/CD provider build history to generate
the exact feature payloads required by the inference engine.
Honest limitation handling: if historical CI data is unavailable from the CI provider,
it is explicitly flagged and documented rather than fabricated.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import httpx

logger = logging.getLogger(__name__)

_GITHUB_FAILURE_CONCLUSIONS = {"failure", "timed_out", "startup_failure", "action_required"}
_GITHUB_SUCCESS_CONCLUSIONS = {"success"}


def parse_github_owner_repo(git_url: Optional[str]) -> Optional[Tuple[str, str]]:
    """Extract (owner, repo) from an HTTPS or SSH GitHub repository URL."""
    if not git_url:
        return None
    url = str(git_url).strip()
    match = re.match(
        r"^(?:https?://github\.com/|ssh://git@github\.com/|git@github\.com:)([^/\s]+)/([^/\s#?]+?)(?:\.git)?(?:/(?:tree|blob|actions|releases|issues|pulls).*)?/?$",
        url,
        re.IGNORECASE,
    )
    if not match:
        return None
    owner, repo = match.group(1).strip(), match.group(2).strip()
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo:
        return None
    return owner, repo


def build_history_metadata_from_runs(
    repo_name: str,
    runs: List[Dict[str, Any]],
    window_size: int = 5,
) -> Optional[HistoricalCIMetadata]:
    """Compute HistoricalCIMetadata from newest-first GitHub Actions workflow runs."""
    outcomes: List[int] = []
    failed_runs: List[Dict[str, Any]] = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        status = str(run.get("status") or "").lower()
        if status and status != "completed":
            continue
        conclusion = str(run.get("conclusion") or "").lower()
        if conclusion in _GITHUB_SUCCESS_CONCLUSIONS:
            outcomes.append(0)
        elif conclusion in _GITHUB_FAILURE_CONCLUSIONS:
            outcomes.append(1)
            if len(failed_runs) < 5:
                failed_runs.append({
                    "name": str(run.get("name") or "CI"),
                    "conclusion": conclusion,
                    "branch": str(run.get("head_branch") or ""),
                    "title": str(run.get("display_title") or run.get("name") or ""),
                    "html_url": str(run.get("html_url") or ""),
                    "created_at": str(run.get("created_at") or ""),
                })

    if not outcomes:
        return None

    prev_failed = outcomes[0]
    recent_fails = sum(outcomes[:window_size])
    streak = 0
    for val in outcomes:
        if val == 1:
            streak += 1
        else:
            break

    return HistoricalCIMetadata(
        repo_name=repo_name,
        history_available=True,
        prev_build_failed=prev_failed,
        recent_failure_count=recent_fails,
        consecutive_failures=streak,
        total_recorded_builds=len(outcomes),
        warning_message=None,
        failed_runs=failed_runs,
    )


def fetch_github_actions_history(
    git_url: Optional[str],
    branch: Optional[str] = None,
    github_token: Optional[str] = None,
    per_page: int = 10,
    timeout: float = 10.0,
) -> Optional[HistoricalCIMetadata]:
    """
    Fetch recent completed GitHub Actions workflow outcomes for a public/accessible repo.

    Returns None gracefully on non-GitHub URLs, missing workflows, or timeouts;
    returns an explicit history_available=False metadata on GitHub API rate limits (403/429)
    so the UI can explain why neutral 0 defaults were used.
    """
    parsed = parse_github_owner_repo(git_url)
    if not parsed:
        return None

    owner, repo = parsed
    repo_slug = f"{owner}/{repo}"
    api_url = f"https://api.github.com/repos/{owner}/{repo}/actions/runs"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "DefectGuardAI",
    }
    if github_token and github_token.strip():
        headers["Authorization"] = f"Bearer {github_token.strip()}"

    clean_branch = (branch or "").strip()
    param_attempts: List[Dict[str, Any]] = []
    # Skip filtering by default branch names ('main'/'master') to avoid wasting API quota
    # on repos whose default branch differs or whose CI runs primarily on PR branches.
    if clean_branch and clean_branch.lower() not in {"main", "master"}:
        param_attempts.append({"status": "completed", "per_page": per_page, "branch": clean_branch})
    param_attempts.append({"status": "completed", "per_page": per_page})

    for params in param_attempts:
        try:
            response = httpx.get(api_url, params=params, headers=headers, timeout=timeout)
            if response.status_code in (403, 429):
                logger.warning(
                    "GitHub Actions API rate limit hit for %s (HTTP %s). Configure GITHUB_TOKEN for live CI runs.",
                    repo_slug,
                    response.status_code,
                )
                return HistoricalCIMetadata(
                    repo_name=repo_slug,
                    history_available=False,
                    prev_build_failed=0,
                    recent_failure_count=0,
                    consecutive_failures=0,
                    total_recorded_builds=0,
                    warning_message=(
                        f"GitHub Actions API rate limit reached for '{repo_slug}' (HTTP {response.status_code}). "
                        "Set GITHUB_TOKEN in backend environment variables to fetch live CI history; using 0 defaults."
                    ),
                )
            if response.status_code != 200:
                logger.warning(
                    "GitHub Actions history unavailable for %s (HTTP %s)",
                    repo_slug,
                    response.status_code,
                )
                return None

            payload = response.json() if response.content else {}
            runs = payload.get("workflow_runs") or []
            meta = build_history_metadata_from_runs(repo_slug, runs)
            if meta is not None:
                return meta
        except Exception as exc:
            logger.warning("Failed fetching GitHub Actions history for %s: %s", repo_slug, exc)
            return None

    return None


@dataclass
class HistoricalCIMetadata:
    """Historical CI metrics tracked from prior builds."""
    repo_name: str
    history_available: bool
    prev_build_failed: int
    recent_failure_count: int
    consecutive_failures: int
    total_recorded_builds: int
    warning_message: Optional[str] = None
    failed_runs: List[Dict[str, Any]] = field(default_factory=list)


class BuildHistoryTracker:
    """
    Tracks prior build outcomes per repository locally or via CI provider logs.
    Preserves strict temporal causality (only past builds affect future scores).
    """

    def __init__(self, history_file: Optional[Union[str, Path]] = None) -> None:
        if history_file is None:
            project_root = Path(__file__).resolve().parents[2]
            self.history_file = project_root / "data" / "cicd_build_history.json"
        else:
            self.history_file = Path(history_file)

        self._history: Dict[str, List[int]] = self._load()

    def _load(self) -> Dict[str, List[int]]:
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning("Could not read build history from %s: %e", self.history_file, e)
        return {}

    def _save(self) -> None:
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(self._history, f, indent=2)
        except Exception as e:
            logger.warning("Could not persist build history to %s: %e", self.history_file, e)

    def record_build_outcome(self, repo_name: str, passed: bool) -> None:
        """Record the outcome of a completed build (1=failed, 0=passed)."""
        outcome = 0 if passed else 1
        if repo_name not in self._history:
            self._history[repo_name] = []
        self._history[repo_name].append(outcome)
        self._save()

    def get_historical_metrics(self, repo_name: str, window_size: int = 5) -> HistoricalCIMetadata:
        """
        Query historical CI features prior to starting a new build.
        If no history exists for this repo, transparently reports history_available=False.
        """
        outcomes = self._history.get(repo_name, [])
        if not outcomes:
            return HistoricalCIMetadata(
                repo_name=repo_name,
                history_available=False,
                prev_build_failed=0,
                recent_failure_count=0,
                consecutive_failures=0,
                total_recorded_builds=0,
                warning_message=(
                    f"No historical CI builds recorded for '{repo_name}'. "
                    "Using neutral defaults (prev_failed=0, recent_failures=0). "
                    "Prediction confidence may be adjusted accordingly."
                ),
            )

        prev_failed = outcomes[-1]
        recent_fails = sum(outcomes[-window_size:])

        streak = 0
        for val in reversed(outcomes):
            if val == 1:
                streak += 1
            else:
                break

        return HistoricalCIMetadata(
            repo_name=repo_name,
            history_available=True,
            prev_build_failed=prev_failed,
            recent_failure_count=recent_fails,
            consecutive_failures=streak,
            total_recorded_builds=len(outcomes),
            warning_message=None,
        )


class CICDFeatureExtractor:
    """
    Extracts features for CI/CD failure prediction from Git commits/diffs
    and historical CI provider status.
    """

    def __init__(self, history_tracker: Optional[BuildHistoryTracker] = None) -> None:
        self.history_tracker = history_tracker or BuildHistoryTracker()

    # def extract_from_git_analyzer_output(
    #     self,
    #     git_analyzer_output: Dict[str, Any],
    #     repo_name: Optional[str] = None,
    # ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    #     """
    #     Map outputs from Part 1's Git Analyzer into TravisTorrent feature schema.
        
    #     Args:
    #         git_analyzer_output: Dictionary containing git metrics
    #         repo_name: Repository identifier (owner/repo)
            
    #     Returns:
    #         Tuple of (feature_dict_for_inference, metadata_dict)
    #     """
    #     files_modified = int(git_analyzer_output.get("files_modified", 0))
    #     files_added = int(git_analyzer_output.get("files_added", 0))
    #     files_deleted = int(git_analyzer_output.get("files_deleted", 0))

    #     lines_added = int(git_analyzer_output.get("lines_added", 0))
    #     lines_deleted = int(git_analyzer_output.get("lines_deleted", 0))
    #     src_churn = lines_added + lines_deleted

    #     test_lines_added = int(git_analyzer_output.get("test_lines_added", 0))
    #     test_lines_deleted = int(git_analyzer_output.get("test_lines_deleted", 0))
    #     test_churn = test_lines_added + test_lines_deleted

    #     commits_in_push = int(git_analyzer_output.get("commits_count", 1))
    #     commits_touched = int(git_analyzer_output.get("commits_on_touched_files", commits_in_push * 2))
    #     built_commits = int(git_analyzer_output.get("built_commits", commits_in_push))

    #     sloc = int(git_analyzer_output.get("sloc", 20000))
    #     test_lines_per_kloc = float(git_analyzer_output.get("test_lines_per_kloc", 250.0))
    #     is_pr = 1 if bool(git_analyzer_output.get("is_pull_request", False)) else 0

    #     # Query historical CI features
    #     rname = repo_name or git_analyzer_output.get("project_name", "unknown_project")
    #     hist_meta = self.history_tracker.get_historical_metrics(rname)

    #     features = {
    #         "git_num_all_built_commits": built_commits,
    #         "git_diff_src_churn": src_churn,
    #         "git_diff_test_churn": test_churn,
    #         "gh_num_commits_on_files_touched": commits_touched,
    #         "gh_sloc": sloc,
    #         "gh_test_lines_per_kloc": test_lines_per_kloc,
    #         "gh_files_added": files_added,
    #         "gh_files_deleted": files_deleted,
    #         "gh_files_modified": files_modified,
    #         "gh_tests_added": int(git_analyzer_output.get("tests_added", 0)),
    #         "gh_tests_deleted": int(git_analyzer_output.get("tests_deleted", 0)),
    #         "gh_test_churn": test_churn,
    #         "gh_src_churn": src_churn,
    #         "gh_num_commits_in_push": commits_in_push,
    #         "gh_is_pr": is_pr,
    #         "prev_build_failed": hist_meta.prev_build_failed,
    #         "recent_failure_count": hist_meta.recent_failure_count,
    #         "consecutive_failures": hist_meta.consecutive_failures,
    #     }

    #     metadata = {
    #         "repo_name": rname,
    #         "historical_ci_available": hist_meta.history_available,
    #         "historical_recorded_builds": hist_meta.total_recorded_builds,
    #         "warning": hist_meta.warning_message,
    #     }

    #     return features, metadata
    def extract_from_git_analyzer_output(
        self,
        git_analyzer_output: Dict[str, Any],
        repo_name: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None,
        historical_ci: Optional[HistoricalCIMetadata] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Extract CI/CD prediction features from Git Analyzer output.

        Supports both:
        1. Nested Git comparison output from analyzer/git_analyzer.py.
        2. Flat feature dictionaries used by existing callers.

        Historical CI features are obtained from BuildHistoryTracker.
        """

        warnings = []

        # ---------------------------------------------------------
        # 1. Validate and normalize the Git Analyzer output
        # ---------------------------------------------------------
        git_data = git_analyzer_output or {}

        # Support either the comparison object itself or a complete
        # report containing a nested "comparison" object.
        if isinstance(git_data.get("comparison"), dict):
            git_data = git_data["comparison"]

        files_data = git_data.get("files") or {}
        churn_data = git_data.get("churn") or {}

        # ---------------------------------------------------------
        # 2. Extract file counts
        # ---------------------------------------------------------
        if isinstance(files_data, dict) and files_data:
            added_files = files_data.get("added") or []
            modified_files = files_data.get("modified") or []
            deleted_files = files_data.get("deleted") or []

            files_added = len(added_files)
            files_modified = len(modified_files)
            files_deleted = len(deleted_files)

        else:
            # Backward compatibility with the old flat format.
            files_added = int(git_data.get("files_added", 0))
            files_modified = int(git_data.get("files_modified", 0))
            files_deleted = int(git_data.get("files_deleted", 0))

            added_files = []
            modified_files = []
            deleted_files = []

            warnings.append(
                "Nested Git file information was unavailable; "
                "file counts were read from flat fields."
            )

        # ---------------------------------------------------------
        # 3. Extract source and test code churn
        # ---------------------------------------------------------
        if churn_data:
            src_churn = int(churn_data.get("source_churn", 0))
            test_churn = int(churn_data.get("test_churn", 0))

            total_lines_added = int(
                churn_data.get("total_lines_added", 0)
            )
            total_lines_deleted = int(
                churn_data.get("total_lines_deleted", 0)
            )

        else:
            # Backward compatibility with flat feature dictionaries.
            lines_added = int(git_data.get("lines_added", 0))
            lines_deleted = int(git_data.get("lines_deleted", 0))

            test_lines_added = int(
                git_data.get("test_lines_added", 0)
            )
            test_lines_deleted = int(
                git_data.get("test_lines_deleted", 0)
            )

            src_churn = lines_added + lines_deleted
            test_churn = test_lines_added + test_lines_deleted

            total_lines_added = lines_added + test_lines_added
            total_lines_deleted = lines_deleted + test_lines_deleted

            warnings.append(
                "Nested Git churn metrics were unavailable; "
                "churn was calculated from flat fields."
            )

        # ---------------------------------------------------------
        # 4. Count commits
        # ---------------------------------------------------------
        commits = git_data.get("commits") or []

        commits_in_push = int(
            git_data.get("commits_count", len(commits))
        )

        # The local Git comparison does not necessarily contain the
        # TravisTorrent definition of commits touching changed files.
        if "commits_on_touched_files" in git_data:
            commits_touched = int(
                git_data["commits_on_touched_files"]
            )
        else:
            commits_touched = commits_in_push
            warnings.append(
                "Exact commits-on-touched-files history was unavailable; "
                "commit count was used as a proxy."
            )

        # This is a proxy, not a confirmed count of CI-built commits.
        if "built_commits" in git_data:
            built_commits = int(git_data["built_commits"])
        else:
            built_commits = commits_in_push
            warnings.append(
                "The number of CI-built commits was unavailable; "
                "the Git comparison commit count was used as a proxy."
            )

        # ---------------------------------------------------------
        # 5. Extract repository SLOC from static-analysis metrics
        # ---------------------------------------------------------
        metrics = metrics or {}
        summary = metrics.get("summary") or {}
        metric_files = metrics.get("files") or {}

        # Snapshot fallback when no Git diff exists (e.g., ZIP upload or single-commit repo)
        if not git_data and summary:
            snapshot_files = int(summary.get("total_files", 0) or 0)
            snapshot_sloc = int(summary.get("total_sloc", 0) or 0)
            if files_added == 0 and files_modified == 0 and snapshot_files > 0:
                files_added = snapshot_files
            if src_churn == 0 and snapshot_sloc > 0:
                src_churn = snapshot_sloc
                total_lines_added = snapshot_sloc
            if commits_in_push == 0 and snapshot_files > 0:
                commits_in_push = 1
                commits_touched = max(1, commits_touched)
                built_commits = max(1, built_commits)

        sloc_value = summary.get("total_sloc")

        # Retain compatibility with callers that already supply SLOC
        # directly in the Git data.
        if sloc_value is None:
            sloc_value = git_data.get("sloc")

        if sloc_value is None:
            sloc = 20000  # Existing fallback; not measured repository SLOC.
            warnings.append(
                "Repository SLOC was unavailable. The fallback value "
                "20000 is being used and should not be treated as measured data."
            )
        else:
            sloc = int(sloc_value)

        # ---------------------------------------------------------
        # 6. Extract test-code density when available
        # ---------------------------------------------------------
        test_lines_per_kloc_value = git_data.get(
            "test_lines_per_kloc"
        )

        if test_lines_per_kloc_value is None:
            test_lines_per_kloc_value = summary.get(
                "test_lines_per_kloc"
            )

        if test_lines_per_kloc_value is None and isinstance(metric_files, dict) and metric_files:
            test_sloc = 0
            prod_sloc = 0
            for fpath, fdata in metric_files.items():
                if not isinstance(fdata, dict):
                    continue
                fsloc = int(fdata.get("sloc", 0) or 0)
                if "test" in str(fpath).lower():
                    test_sloc += fsloc
                else:
                    prod_sloc += fsloc
            test_lines_per_kloc_value = (test_sloc / max(prod_sloc, 1)) * 1000.0

        if test_lines_per_kloc_value is None:
            # Do not infer whole-repository test density from changed
            # files alone. The fallback is retained for compatibility.
            test_lines_per_kloc = 250.0
            warnings.append(
                "Repository test-code density was unavailable. "
                "The fallback value 250.0 is being used."
            )
        else:
            test_lines_per_kloc = float(
                test_lines_per_kloc_value
            )

        # ---------------------------------------------------------
        # 7. Pull-request flag
        # ---------------------------------------------------------
        is_pr = 1 if bool(
            git_data.get("is_pull_request", False)
        ) else 0

        # ---------------------------------------------------------
        # 8. Estimate test-file additions/deletions
        # ---------------------------------------------------------
        # The Git comparison provides changed files, not necessarily
        # the number of test cases added or deleted.
        def is_test_file(file_path: Any) -> bool:
            path = str(file_path).replace("\\", "/").lower()
            filename = path.rsplit("/", 1)[-1]

            return (
                "/tests/" in f"/{path}/"
                or filename.startswith("test_")
                or filename.endswith("_test.py")
                or filename.endswith("tests.py")
            )

        if "tests_added" in git_data:
            tests_added = int(git_data["tests_added"])
        else:
            tests_added = sum(
                1 for path in added_files if is_test_file(path)
            )

            if added_files:
                warnings.append(
                    "gh_tests_added uses added test-file count as a proxy; "
                    "it is not a count of test cases."
                )

        if "tests_deleted" in git_data:
            tests_deleted = int(git_data["tests_deleted"])
        else:
            tests_deleted = sum(
                1 for path in deleted_files if is_test_file(path)
            )

            if deleted_files:
                warnings.append(
                    "gh_tests_deleted uses deleted test-file count as a proxy; "
                    "it is not a count of test cases."
                )

        # ---------------------------------------------------------
        # 9. Retrieve historical CI metrics
        # ---------------------------------------------------------
        rname = (
            repo_name
            or (historical_ci.repo_name if historical_ci is not None else None)
            or git_data.get("project_name")
            or "unknown_project"
        )

        if historical_ci is not None and historical_ci.history_available:
            hist_meta = historical_ci
            hist_source = "github_actions"
        else:
            local_meta = self.history_tracker.get_historical_metrics(rname)
            if local_meta.history_available:
                hist_meta = local_meta
                hist_source = "local_tracker"
            elif historical_ci is not None and historical_ci.warning_message:
                hist_meta = historical_ci
                hist_source = "default_zero"
            else:
                hist_meta = local_meta
                hist_source = "default_zero"

        # ---------------------------------------------------------
        # 10. Build the exact feature dictionary expected by the model
        # ---------------------------------------------------------
        features = {
            "git_num_all_built_commits": built_commits,
            "git_diff_src_churn": src_churn,
            "git_diff_test_churn": test_churn,
            "gh_num_commits_on_files_touched": commits_touched,
            "gh_sloc": sloc,
            "gh_test_lines_per_kloc": test_lines_per_kloc,
            "gh_files_added": files_added,
            "gh_files_deleted": files_deleted,
            "gh_files_modified": files_modified,
            "gh_tests_added": tests_added,
            "gh_tests_deleted": tests_deleted,
            "gh_test_churn": test_churn,
            "gh_src_churn": src_churn,
            "gh_num_commits_in_push": commits_in_push,
            "gh_is_pr": is_pr,
            "prev_build_failed": hist_meta.prev_build_failed,
            "recent_failure_count": hist_meta.recent_failure_count,
            "consecutive_failures": hist_meta.consecutive_failures,
        }

        # ---------------------------------------------------------
        # 11. Return metadata and warnings
        # ---------------------------------------------------------
        metadata = {
            "repo_name": rname,
            "historical_ci_available": hist_meta.history_available,
            "historical_ci_source": hist_source,
            "historical_recorded_builds": hist_meta.total_recorded_builds,
            "recent_failed_runs": list(getattr(hist_meta, "failed_runs", []) or []),
            "warning": hist_meta.warning_message,
            "feature_extraction_warnings": warnings,
            "git_metrics_available": bool(
                churn_data or files_data
            ),
            "source_churn": src_churn,
            "test_churn": test_churn,
            "files_added": files_added,
            "files_modified": files_modified,
            "files_deleted": files_deleted,
            "commits_in_comparison": commits_in_push,
            "total_lines_added": total_lines_added,
            "total_lines_deleted": total_lines_deleted,
        }
        # ==========================================
        # DEBUG: CI/CD features extracted for prediction
        # ==========================================
        print("\n" + "=" * 80)
        print("CI/CD FEATURE EXTRACTION DEBUG")
        print("=" * 80)

        print(f"Repository: {rname}")

        print("\nExtracted Features:")
        for feature_name, feature_value in features.items():
            print(f"{feature_name}: {feature_value}")

        print(f"\nTotal Features: {len(features)}")

        print("\nFeature Extraction Metadata:")
        print(metadata)

        print("=" * 80 + "\n")

        return features, metadata

    def extract_from_raw_diff_summary(
        self,
        files_changed_list: List[Dict[str, Any]],
        is_pr: bool = False,
        repo_name: Optional[str] = None,
        sloc_estimate: int = 25000,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Extract features from raw file change summaries (e.g., from git status / diff).
        
        Args:
            files_changed_list: List of dicts with keys: {'path', 'status', 'additions', 'deletions'}
            is_pr: Whether the build is for a pull request
            repo_name: Repository name
            sloc_estimate: Estimated codebase SLOC
        """
        files_added = 0
        files_deleted = 0
        files_modified = 0
        src_churn = 0
        test_churn = 0
        tests_added = 0
        tests_deleted = 0

        for f in files_changed_list:
            path = str(f.get("path", "")).lower()
            status = str(f.get("status", "M")).upper()
            adds = int(f.get("additions", 0))
            dels = int(f.get("deletions", 0))

            is_test = "test" in path or path.endswith("_test.py") or path.startswith("test_")

            if status in ("A", "ADDED"):
                files_added += 1
                if is_test:
                    tests_added += 1
            elif status in ("D", "DELETED"):
                files_deleted += 1
                if is_test:
                    tests_deleted += 1
            else:
                files_modified += 1

            if is_test:
                test_churn += (adds + dels)
            else:
                src_churn += (adds + dels)

        git_data = {
            "files_modified": files_modified,
            "files_added": files_added,
            "files_deleted": files_deleted,
            "lines_added": src_churn,
            "lines_deleted": 0,
            "test_lines_added": test_churn,
            "test_lines_deleted": 0,
            "commits_count": 1,
            "commits_on_touched_files": max(2, files_modified * 2),
            "built_commits": 1,
            "sloc": sloc_estimate,
            "test_lines_per_kloc": 280.0,
            "is_pull_request": is_pr,
            "tests_added": tests_added,
            "tests_deleted": tests_deleted,
            "project_name": repo_name or "local_repo",
        }

        return self.extract_from_git_analyzer_output(git_data, repo_name=repo_name)
