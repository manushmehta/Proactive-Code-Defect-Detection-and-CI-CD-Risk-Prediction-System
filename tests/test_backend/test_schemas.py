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


def test_apply_patch_to_file_single_and_multiline():
    from backend.services.github_push import apply_patch_to_file

    original = (
        "def process(items):\n"
        "    if not items:\n"
        "        return 0\n"
        "    total = 0\n"
        "    for x in items:\n"
        "        total += x\n"
        "    return total\n"
    )

    # Single-line replacement preserves indentation and surrounding lines
    single = apply_patch_to_file(original, "return []", line_number=3)
    assert "        return []\n" in single
    assert "    total = 0\n" in single

    # Multi-line block replacement (lines 4..6) with relative block indentation
    multi = apply_patch_to_file(
        original,
        "try:\n    total = sum(items)\nexcept TypeError:\n    total = 0",
        start_line=4,
        end_line=6,
    )
    expected = (
        "def process(items):\n"
        "    if not items:\n"
        "        return 0\n"
        "    try:\n"
        "        total = sum(items)\n"
        "    except TypeError:\n"
        "        total = 0\n"
        "    return total\n"
    )
    assert multi == expected

    # Multi-line replacement where only first line was stripped (rest already indented >= target)
    stripped_first = apply_patch_to_file(
        original,
        "if items is None:\n        return -1",
        start_line=2,
        end_line=3,
    )
    assert "    if items is None:\n        return -1\n    total = 0\n" in stripped_first

    # Reversed range still works cleanly
    reversed_range = apply_patch_to_file(original, "total = sum(items)", start_line=6, end_line=4)
    assert "    total = sum(items)\n    return total\n" in reversed_range
    assert "for x in items" not in reversed_range


def test_github_push_request_line_range_fields():
    from backend.routes.analysis_routes import GitHubPushRequest

    req = GitHubPushRequest(
        github_token="ghp_test",
        repo="owner/repo",
        file_path="app.py",
        fixed_code="x = 1",
        line_number=10,
        start_line=10,
        end_line=14,
    )
    assert req.start_line == 10
    assert req.end_line == 14
