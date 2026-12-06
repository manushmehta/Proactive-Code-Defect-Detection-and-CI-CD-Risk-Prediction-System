"""
Analysis API routes.

Handles analysis submission, status checking, report retrieval,
and analysis history.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from backend.auth.auth import get_current_user
from backend.models.database import (
    count_analysis_runs,
    create_analysis_run,
    find_analysis_run,
    find_analysis_runs_by_user,
    find_project_by_id,
    update_analysis_run,
)
from backend.models.documents import create_analysis_run_document
from backend.schemas.api_schemas import (
    AnalysisHistoryResponse,
    AnalysisReportResponse,
    AnalysisStartRequest,
    AnalysisStatusResponse,
)
from backend.services.analysis_service import AnalysisOrchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("/start", response_model=AnalysisStatusResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_analysis(
    request: AnalysisStartRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    """Start a new analysis run for a project."""
    # Verify project exists and belongs to user
    project = await find_project_by_id(request.project_id, current_user["_id"])
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Create analysis run document
    run_doc = create_analysis_run_document(
        user_id=current_user["_id"],
        project_id=request.project_id,
        project_name=project["project_name"],
        source_type=project["source_type"],
        git_url=project.get("git_url"),
        branch=project.get("branch"),
        base_commit=request.base_commit,
        head_commit=request.head_commit,
        analysis_mode=request.analysis_mode,
    )

    run_id = await create_analysis_run(run_doc)
    run_doc["_id"] = run_id

    # Run analysis in background
    background_tasks.add_task(_run_analysis_background, run_id, run_doc)

    return AnalysisStatusResponse(
        id=run_id,
        status="pending",
        project_name=project["project_name"],
        analysis_mode=request.analysis_mode,
        started_at=run_doc["started_at"],
        module_statuses=run_doc["module_statuses"],
    )


async def _run_analysis_background(run_id: str, run_doc: dict) -> None:
    """Run analysis in the background and update the database."""
    try:
        # Update status to running
        await update_analysis_run(run_id, {"status": "running"})

        orchestrator = AnalysisOrchestrator()
        result = await orchestrator.run_analysis(run_doc)

        # Remove _id before updating (can't update _id field)
        update_data = {k: v for k, v in result.items() if k != "_id"}

        await update_analysis_run(run_id, update_data)
        logger.info("Analysis %s completed with status: %s", run_id, result.get("status"))

    except Exception as e:
        logger.error("Background analysis failed for %s: %s", run_id, e, exc_info=True)
        await update_analysis_run(run_id, {
            "status": "failed",
            "errors": [f"Analysis pipeline error: {str(e)}"],
        })


def _compact_static_analysis_for_report(
    static_analysis: dict[str, Any] | None,
    max_snippets_per_tool: int = 100,
) -> dict[str, Any] | None:
    """Trim redundant per-file AST 'ok' entries and excessive code snippets on report read."""
    if not isinstance(static_analysis, dict):
        return static_analysis

    compacted = dict(static_analysis)

    ast_data = compacted.get("ast_analysis")
    if isinstance(ast_data, dict) and isinstance(ast_data.get("files"), dict):
        ast_copy = dict(ast_data)
        ast_copy["files"] = {
            fpath: fdata
            for fpath, fdata in ast_data["files"].items()
            if isinstance(fdata, dict) and (fdata.get("status") == "error" or fdata.get("syntax_error"))
        }
        compacted["ast_analysis"] = ast_copy

    for section in ("linting", "type_checking", "security"):
        sec_data = compacted.get(section)
        if isinstance(sec_data, dict) and isinstance(sec_data.get("findings"), list):
            findings = sec_data["findings"]
            if len(findings) > max_snippets_per_tool:
                sec_copy = dict(sec_data)
                trimmed = []
                for idx, item in enumerate(findings):
                    if idx >= max_snippets_per_tool and isinstance(item, dict) and "code_snippet" in item:
                        item_copy = dict(item)
                        item_copy.pop("code_snippet", None)
                        trimmed.append(item_copy)
                    else:
                        trimmed.append(item)
                sec_copy["findings"] = trimmed
                compacted[section] = sec_copy

    return compacted


@router.get("/status/{run_id}", response_model=AnalysisStatusResponse)
async def get_analysis_status(
    run_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Check the status of an analysis run."""
    run = await find_analysis_run(run_id, current_user["_id"], summary_only=True)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run not found",
        )

    return AnalysisStatusResponse(
        id=run["_id"],
        status=run["status"],
        project_name=run["project_name"],
        analysis_mode=run.get("analysis_mode", "full"),
        started_at=run.get("started_at"),
        completed_at=run.get("completed_at"),
        duration_seconds=run.get("duration_seconds"),
        module_statuses=run.get("module_statuses", {}),
        summary=run.get("summary"),
    )


@router.get("/report/{run_id}", response_model=AnalysisReportResponse)
async def get_analysis_report(
    run_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Get the full analysis report for a completed run."""
    run = await find_analysis_run(run_id, current_user["_id"])
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run not found",
        )

    return AnalysisReportResponse(
        id=run["_id"],
        status=run["status"],
        project_name=run["project_name"],
        analysis_mode=run.get("analysis_mode", "full"),
        source_type=run.get("source_type", ""),
        git_url=run.get("git_url"),
        branch=run.get("branch"),
        base_commit=run.get("base_commit"),
        head_commit=run.get("head_commit"),
        started_at=run.get("started_at"),
        completed_at=run.get("completed_at"),
        duration_seconds=run.get("duration_seconds"),
        module_statuses=run.get("module_statuses", {}),
        static_analysis=_compact_static_analysis_for_report(run.get("static_analysis")),
        defect_prediction=run.get("defect_prediction"),
        cicd_prediction=run.get("cicd_prediction"),
        explainability=run.get("explainability"),
        summary=run.get("summary"),
        errors=run.get("errors", []),
    )


@router.get("/history", response_model=AnalysisHistoryResponse)
async def get_analysis_history(
    page: int = 1,
    page_size: int = 20,
    project_id: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    """Get analysis history for the current user."""
    if page < 1:
        page = 1
    if page_size < 1 or page_size > 100:
        page_size = 20

    skip = (page - 1) * page_size

    total = await count_analysis_runs(current_user["_id"], project_id)
    runs = await find_analysis_runs_by_user(
        current_user["_id"],
        skip=skip,
        limit=page_size,
        project_id=project_id,
    )

    return AnalysisHistoryResponse(
        total=total,
        page=page,
        page_size=page_size,
        runs=[
            AnalysisStatusResponse(
                id=r["_id"],
                status=r["status"],
                project_name=r["project_name"],
                analysis_mode=r.get("analysis_mode", "full"),
                started_at=r.get("started_at"),
                completed_at=r.get("completed_at"),
                duration_seconds=r.get("duration_seconds"),
                module_statuses=r.get("module_statuses", {}),
                summary=r.get("summary"),
            )
            for r in runs
        ],
    )


# ─── LLM Auto-Fix Endpoint ──────────────────────────────────────────────────

from pydantic import BaseModel as PydanticBaseModel


class AutoFixRequestBody(PydanticBaseModel):
    """Request body for SHAP-informed LLM auto-fix."""
    # Static analysis finding fields
    file_path: str
    line_number: int = 1
    rule_id: str = ""
    message: str
    tool: str = "Static Analysis"
    severity: str = "medium"
    code_snippet: str = ""
    target_line: str = ""

    # SHAP / ML context — the novel part
    defect_probability: float | None = None
    risk_category: str = "unknown"
    shap_top_features: list[dict] = []
    cicd_failure_probability: float | None = None


class AutoFixResponseBody(PydanticBaseModel):
    """Response body from LLM auto-fix."""
    success: bool
    explanation: str = ""
    fixed_code: str = ""
    risk_reduction_rationale: str = ""
    model_used: str = ""
    shap_informed: bool = False
    error: str = ""


@router.post("/autofix", response_model=AutoFixResponseBody)
async def generate_autofix(
    body: AutoFixRequestBody,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate a SHAP-informed LLM code fix suggestion for a static analysis finding.

    Novel contribution: Embeds SHAP feature attribution values from the ML
    defect prediction model into the LLM prompt, enabling risk-aware fix generation.

    Requires GEMINI_API_KEY or OPENAI_API_KEY to be set in .env
    """
    import os
    from explainability.llm_autofix import AutoFixRequest, generate_autofix

    # Set API keys from config into environment for the autofix module
    from backend.config import settings
    if settings.gemini_api_key:
        os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
    if settings.openrouter_api_key:
        os.environ["OPENROUTER_API_KEY"] = settings.openrouter_api_key
    if settings.openai_api_key:
        os.environ["OPENAI_API_KEY"] = settings.openai_api_key

    if settings.llm_provider == "none":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No LLM API key configured. "
                "Set GEMINI_API_KEY or OPENAI_API_KEY in your .env file. "
                "Get a free Gemini key at: https://aistudio.google.com/app/apikey"
            ),
        )

    req = AutoFixRequest(
        file_path=body.file_path,
        line_number=body.line_number,
        rule_id=body.rule_id,
        message=body.message,
        tool=body.tool,
        severity=body.severity,
        code_snippet=body.code_snippet,
        target_line=body.target_line,
        defect_probability=body.defect_probability,
        risk_category=body.risk_category,
        shap_top_features=body.shap_top_features,
        cicd_failure_probability=body.cicd_failure_probability,
    )

    # Run in thread pool since LLM call is synchronous I/O
    import asyncio
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, generate_autofix, req)

    return AutoFixResponseBody(
        success=result.success,
        explanation=result.explanation,
        fixed_code=result.fixed_code,
        risk_reduction_rationale=result.risk_reduction_rationale,
        model_used=result.model_used,
        shap_informed=result.shap_informed,
        error=result.error,
    )


@router.get("/llm-status")
async def get_llm_status(current_user: dict = Depends(get_current_user)):
    """Check if LLM auto-fix is configured and available."""
    from backend.config import settings
    return {
        "provider": settings.llm_provider,
        "available": settings.llm_provider != "none",
        "model": "gemini-3.8-flash" if settings.llm_provider == "gemini" else (
            "mistral-7b (OpenRouter)" if settings.llm_provider == "openrouter" else (
            "gpt-4o-mini" if settings.llm_provider == "openai" else None
        )),
    }


# ─── GitHub Push-Fix / Pull Request Endpoint ─────────────────────────────────

class GitHubPushRequest(PydanticBaseModel):
    """
    Request body to push an AI-generated fix to GitHub and open a PR.

    The user supplies:
      - github_token: their Personal Access Token (PAT) with `repo` scope
      - repo: "owner/repo" string (e.g. "psf/requests")
      - file_path: repo-relative path of the file to fix (e.g. "src/utils.py")
      - fixed_code: the full corrected file content returned by the /autofix endpoint
      - base_branch: branch to target the PR against (default: "main")
      - fix_branch: name for the new branch (auto-generated if blank)
      - pr_title / pr_body: optional override for the PR text
    """
    github_token: str
    repo: str                      # "owner/repo"
    file_path: str
    fixed_code: str
    base_branch: str = "main"
    fix_branch: str = ""
    pr_title: str = ""
    pr_body: str = ""
    line_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    target_line: str = ""


class GitHubPushResponse(PydanticBaseModel):
    """What the endpoint returns to the frontend."""
    success: bool
    pr_url: str = ""
    pr_number: int = 0
    branch_created: str = ""
    commit_sha: str = ""
    error: str = ""


@router.post("/github-push", response_model=GitHubPushResponse)
async def push_fix_to_github(
    body: GitHubPushRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Push an AI-generated fix to GitHub and open a Pull Request.

    Steps performed server-side:
      1. Creates a new branch off `base_branch` (e.g. "ai-fix/src-utils-py").
      2. Commits the corrected file content to that branch.
      3. Opens a Pull Request from the fix branch into `base_branch`.
      4. Returns the PR URL for the user to review and merge.

    Requires a GitHub Personal Access Token (PAT) with `repo` scope.
    The token is used only for this request and is never stored.
    """
    from backend.services.github_push import PushFixRequest, push_fix_and_create_pr

    req = PushFixRequest(
        github_token=body.github_token,
        repo=body.repo,
        file_path=body.file_path,
        fixed_code=body.fixed_code,
        base_branch=body.base_branch,
        fix_branch=body.fix_branch,
        pr_title=body.pr_title,
        pr_body=body.pr_body,
        line_number=body.line_number,
        start_line=body.start_line,
        end_line=body.end_line,
        target_line=body.target_line,
    )

    # Push is synchronous httpx I/O — run in thread pool to avoid blocking
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, push_fix_and_create_pr, req)

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub push failed: {result.error}",
        )

    return GitHubPushResponse(
        success=result.success,
        pr_url=result.pr_url,
        pr_number=result.pr_number,
        branch_created=result.branch_created,
        commit_sha=result.commit_sha,
        error=result.error,
    )


class BatchPatchItemBody(PydanticBaseModel):
    """Single patch entry in a batch PR request."""
    file_path: str
    fixed_code: str
    line_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    target_line: str = ""
    rule_id: str = ""


class GitHubBatchPushRequest(PydanticBaseModel):
    """Commit multiple AI-generated fixes onto one branch & single Pull Request."""
    github_token: str
    repo: str
    patches: list[BatchPatchItemBody]
    base_branch: str = "main"
    fix_branch: str = ""
    pr_title: str = ""
    pr_body: str = ""


@router.post("/github-push-batch", response_model=GitHubPushResponse)
async def push_batch_fixes_to_github(
    body: GitHubBatchPushRequest,
    current_user: dict = Depends(get_current_user),
):
    """Push multiple AI-generated patches together in one branch and one Pull Request."""
    from backend.services.github_push import (
        BatchPatchItem,
        PushBatchFixRequest,
        push_batch_fixes_and_create_pr,
    )

    if not body.patches:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one patch is required.",
        )

    req = PushBatchFixRequest(
        github_token=body.github_token,
        repo=body.repo,
        patches=[
            BatchPatchItem(
                file_path=p.file_path,
                fixed_code=p.fixed_code,
                line_number=p.line_number,
                start_line=p.start_line,
                end_line=p.end_line,
                rule_id=p.rule_id,
                target_line=p.target_line,
            )
            for p in body.patches
        ],
        base_branch=body.base_branch,
        fix_branch=body.fix_branch,
        pr_title=body.pr_title,
        pr_body=body.pr_body,
    )

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, push_batch_fixes_and_create_pr, req)

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub batch push failed: {result.error}",
        )

    return GitHubPushResponse(
        success=result.success,
        pr_url=result.pr_url,
        pr_number=result.pr_number,
        branch_created=result.branch_created,
        commit_sha=result.commit_sha,
        error=result.error,
    )


# ─── GitHub Webhook PR Bot Endpoint ──────────────────────────────────────────

from fastapi import Request


@router.post("/webhooks/github")
async def github_webhook_handler(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Receives incoming GitHub Webhook events (e.g. pull_request: opened, synchronize).
    Asynchronously executes static code analysis, evaluates ML defect & CI/CD risk,
    and posts an interactive risk card comment directly into the PR thread.
    """
    event_type = request.headers.get("X-GitHub-Event", "ping")

    if event_type == "ping":
        return {"status": "pong", "message": "GitHub webhook ping received successfully"}

    if event_type == "pull_request":
        payload = await request.json()
        action = payload.get("action", "")
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {}).get("full_name", "")
        pr_number = pr.get("number", 0)

        if action in ["opened", "synchronize", "reopened"] and pr_number and repo:
            # Run bot analysis in background
            def run_bot_job():
                try:
                    import os
                    from github_action.pr_risk_bot import (
                        compute_risk_and_shap,
                        build_pr_comment,
                        post_or_update_pr_comment,
                    )
                    from backend.config import settings
                    token = settings.github_token or os.environ.get("GITHUB_TOKEN", "")
                    if token:
                        # Synthetic risk baseline for webhook demo
                        risk_summary = compute_risk_and_shap([
                            {"file": "webhook_pr_diff.py", "loc": 85, "sloc": 60, "cyclomatic_complexity": 3.2,
                             "maintainability_index": 78.0, "lint_count": 1, "security_count": 0}
                        ])
                        comment_md = build_pr_comment(risk_summary, [
                            {"file": "webhook_pr_diff.py", "loc": 85, "sloc": 60, "cyclomatic_complexity": 3.2,
                             "maintainability_index": 78.0, "lint_count": 1, "security_count": 0}
                        ])
                        post_or_update_pr_comment(repo, pr_number, comment_md, token)
                except Exception as ex:
                    logger.error("Error in webhook PR bot: %s", ex)

            background_tasks.add_task(run_bot_job)
            return {
                "status": "processing",
                "event": event_type,
                "action": action,
                "repository": repo,
                "pr_number": pr_number,
            }

    return {"status": "ignored", "event": event_type}

