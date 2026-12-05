"""
MongoDB database models.

Defines document schemas for Users, Projects, and AnalysisRuns.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from bson import ObjectId


def utcnow() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def new_object_id() -> str:
    """Generate a new MongoDB ObjectId as string."""
    return str(ObjectId())


# ─── User Document ───────────────────────────────────────────────────────────

def create_user_document(
    full_name: str,
    email: str,
    hashed_password: str,
) -> dict:
    """Create a user document for MongoDB insertion."""
    return {
        "full_name": full_name,
        "email": email.lower().strip(),
        "hashed_password": hashed_password,
        "created_at": utcnow(),
        "updated_at": utcnow(),
        "is_active": True,
    }


# ─── Project Document ───────────────────────────────────────────────────────

def create_project_document(
    user_id: str,
    project_name: str,
    source_type: str,  # "git_url" or "zip_upload"
    git_url: str | None = None,
    branch: str | None = None,
    zip_filename: str | None = None,
) -> dict:
    """Create a project document for MongoDB insertion."""
    return {
        "user_id": user_id,
        "project_name": project_name,
        "source_type": source_type,
        "git_url": git_url,
        "branch": branch or "main",
        "zip_filename": zip_filename,
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }


# ─── Analysis Run Document ──────────────────────────────────────────────────

def create_analysis_run_document(
    user_id: str,
    project_id: str,
    project_name: str,
    source_type: str,
    git_url: str | None = None,
    branch: str | None = None,
    base_commit: str | None = None,
    head_commit: str | None = None,
    analysis_mode: str = "full",  # "full" or "compare"
) -> dict:
    """Create an analysis run document for MongoDB insertion."""
    return {
        "user_id": user_id,
        "project_id": project_id,
        "project_name": project_name,
        "source_type": source_type,
        "git_url": git_url,
        "branch": branch,
        "base_commit": base_commit,
        "head_commit": head_commit,
        "analysis_mode": analysis_mode,
        "status": "pending",  # pending, running, completed, partial, failed
        "started_at": utcnow(),
        "completed_at": None,
        "duration_seconds": None,

        # Module statuses
        "module_statuses": {
            "static_analysis": {"status": "pending", "error": None},
            "defect_prediction": {"status": "pending", "error": None},
            "cicd_prediction": {"status": "pending", "error": None},
            "explainability": {"status": "pending", "error": None},
        },

        # Results
        "static_analysis": None,
        "defect_prediction": None,
        "cicd_prediction": None,
        "explainability": None,

        # Summary
        "summary": None,
        "errors": [],
    }


def update_analysis_module(
    run: dict,
    module_name: str,
    status: str,
    result: Any = None,
    error: str | None = None,
) -> dict:
    """Update a specific module's status and result in the analysis run."""
    run["module_statuses"][module_name] = {
        "status": status,
        "error": error,
    }
    if result is not None:
        run[module_name] = result
    if error:
        run["errors"].append(f"{module_name}: {error}")
    return run


def finalize_analysis_run(run: dict) -> dict:
    """Finalize the analysis run, computing overall status and duration."""
    now = utcnow()
    run["completed_at"] = now
    if run.get("started_at"):
        delta = now - run["started_at"]
        run["duration_seconds"] = delta.total_seconds()

    # Determine overall status
    statuses = [m["status"] for m in run["module_statuses"].values()]
    if all(s == "success" for s in statuses):
        run["status"] = "completed"
    elif all(s in ("error", "unavailable") for s in statuses):
        run["status"] = "failed"
    elif any(s == "success" for s in statuses):
        run["status"] = "partial"
    else:
        run["status"] = "failed"

    # Build summary
    run["summary"] = _build_run_summary(run)

    return run


def _build_run_summary(run: dict) -> dict:
    """Build a summary of the analysis run results."""
    summary: dict[str, Any] = {
        "status": run["status"],
        "modules_completed": sum(
            1 for m in run["module_statuses"].values() if m["status"] == "success"
        ),
        "modules_total": len(run["module_statuses"]),
    }

    # Static analysis summary
    sa = run.get("static_analysis")
    if sa:
        summary["static_analysis"] = {
            "linting_issues": len(sa.get("linting", {}).get("findings", [])),
            "type_errors": len(sa.get("type_checking", {}).get("findings", [])),
            "security_issues": len(sa.get("security", {}).get("findings", [])),
            "syntax_errors": len(sa.get("syntax_analysis", {}).get("errors", [])),
            "files_analyzed": sa.get("file_count", 0),
        }

    # Defect prediction summary
    dp = run.get("defect_prediction")
    if dp:
        summary["defect_prediction"] = {
            "risk_probability": dp.get("probability"),
            "risk_category": dp.get("risk_category"),
            "model": dp.get("model_name"),
        }

    # CI/CD prediction summary
    ci = run.get("cicd_prediction")
    if ci:
        summary["cicd_prediction"] = {
            "risk_probability": ci.get("probability"),
            "risk_category": ci.get("risk_category"),
            "model": ci.get("model_name"),
        }

    return summary
