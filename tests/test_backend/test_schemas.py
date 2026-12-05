"""Unit tests for Backend Schemas and Models (Part 5)."""

import pytest
from pydantic import ValidationError

from backend.schemas.api_schemas import (
    AnalysisStartRequest,
    AnalysisStatusResponse,
    LoginRequest,
    ProjectCreateRequest,
    SignUpRequest,
    UserResponse,
)


def test_signup_schema_validation():
    user = SignUpRequest(
        full_name="Alice Developer",
        email="developer@example.com",
        password="SecurePassword123!",
        confirm_password="SecurePassword123!",
    )
    assert user.email == "developer@example.com"
    assert user.full_name == "Alice Developer"


def test_signup_password_mismatch():
    with pytest.raises(ValidationError):
        SignUpRequest(
            full_name="Alice Developer",
            email="developer@example.com",
            password="SecurePassword123!",
            confirm_password="DifferentPassword123!",
        )


def test_project_create_git_url():
    proj = ProjectCreateRequest(
        project_name="test_py_project",
        source_type="git_url",
        git_url="https://github.com/example/repo.git",
        branch="main",
    )
    assert proj.project_name == "test_py_project"
    assert proj.source_type == "git_url"
    assert proj.branch == "main"


def test_analysis_start_request():
    # Full mode (default)
    req_full = AnalysisStartRequest(
        project_id="proj_123",
        analysis_mode="full",
    )
    assert req_full.analysis_mode == "full"
    assert req_full.base_commit is None

    # Compare mode
    req_compare = AnalysisStartRequest(
        project_id="proj_123",
        analysis_mode="compare",
        base_commit="HEAD~1",
        head_commit="HEAD",
    )
    assert req_compare.analysis_mode == "compare"
    assert req_compare.base_commit == "HEAD~1"
    assert req_compare.head_commit == "HEAD"
