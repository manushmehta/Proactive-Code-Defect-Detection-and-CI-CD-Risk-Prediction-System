"""
Project management API routes.

Handles project creation, retrieval, and ZIP upload.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status

from backend.auth.auth import get_current_user
from backend.config import settings
from backend.models.database import (
    create_project,
    find_project_by_id,
    find_projects_by_user,
)
from backend.models.documents import create_project_document
from backend.schemas.api_schemas import ProjectCreateRequest, ProjectResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_new_project(
    request: ProjectCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    """Create a new project for analysis."""
    project_doc = create_project_document(
        user_id=current_user["_id"],
        project_name=request.project_name,
        source_type=request.source_type,
        git_url=request.git_url,
        branch=request.branch,
    )

    project_id = await create_project(project_doc)

    return ProjectResponse(
        id=project_id,
        project_name=request.project_name,
        source_type=request.source_type,
        git_url=request.git_url,
        branch=request.branch,
        created_at=project_doc["created_at"],
    )


@router.get("/", response_model=list[ProjectResponse])
async def get_user_projects(
    current_user: dict = Depends(get_current_user),
):
    """Get all projects for the current user."""
    projects = await find_projects_by_user(current_user["_id"])
    return [
        ProjectResponse(
            id=p["_id"],
            project_name=p["project_name"],
            source_type=p["source_type"],
            git_url=p.get("git_url"),
            branch=p.get("branch"),
            created_at=p.get("created_at"),
        )
        for p in projects
    ]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Get a specific project by ID."""
    project = await find_project_by_id(project_id, current_user["_id"])
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return ProjectResponse(
        id=project["_id"],
        project_name=project["project_name"],
        source_type=project["source_type"],
        git_url=project.get("git_url"),
        branch=project.get("branch"),
        created_at=project.get("created_at"),
    )


@router.post("/upload-zip", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def upload_zip_project(
    project_name: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    """Upload a ZIP archive containing a Python project."""
    # Validate file
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only ZIP files are accepted",
        )

    # Check file size (read in chunks)
    max_size = settings.max_repo_size_mb * 1024 * 1024
    content = await file.read()
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.max_repo_size_mb}MB",
        )

    # Save the ZIP file
    uploads_dir = Path(settings.project_root) / settings.temp_uploads_dir
    uploads_dir.mkdir(parents=True, exist_ok=True)

    # Sanitize filename
    safe_name = re.sub(r"[^\w\-.]", "_", file.filename)
    zip_path = uploads_dir / f"{current_user['_id']}_{safe_name}"

    with open(zip_path, "wb") as f:
        f.write(content)

    # Validate ZIP contents - check for path traversal and Python files
    try:
        _validate_zip(zip_path)
    except ValueError as e:
        os.unlink(zip_path)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    # Create project record
    project_doc = create_project_document(
        user_id=current_user["_id"],
        project_name=project_name,
        source_type="zip_upload",
        zip_filename=str(zip_path),
    )

    project_id = await create_project(project_doc)

    return ProjectResponse(
        id=project_id,
        project_name=project_name,
        source_type="zip_upload",
        created_at=project_doc["created_at"],
    )


def _validate_zip(zip_path: Path) -> None:
    """Validate ZIP archive for safety and Python content."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # Check for path traversal
            for name in zf.namelist():
                # Normalize and check for directory traversal
                normalized = os.path.normpath(name)
                if normalized.startswith("..") or normalized.startswith(os.sep):
                    raise ValueError(
                        f"ZIP contains potentially unsafe path: {name}"
                    )

            # Check for at least one Python file
            python_files = [
                n for n in zf.namelist()
                if n.lower().endswith(".py") and not n.startswith("__MACOSX")
            ]
            if not python_files:
                raise ValueError(
                    "ZIP archive does not contain any Python files"
                )

    except zipfile.BadZipFile:
        raise ValueError("Invalid ZIP file")
