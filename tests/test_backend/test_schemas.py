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

    # Stripped-first multi-line snippet (e.g. col-0 first line, 8-space body, 4-space sibling)
    urlopen_orig = (
        "def _github(path: str):\n"
        "    request = Request(path)\n"
        "    with urlopen(request) as response: # noqa: S310\n"
        "        return json.load(response)\n"
    )
    stripped_urlopen = (
        'if not request.full_url.startswith("https://"):\n'
        '        raise ValueError("Only HTTPS URLs are permitted")\n'
        '    with urlopen(request) as response:'
    )
    patched_urlopen = apply_patch_to_file(urlopen_orig, stripped_urlopen, start_line=3, end_line=3)
    assert '    if not request.full_url.startswith("https://"):\n' in patched_urlopen
    assert '        raise ValueError("Only HTTPS URLs are permitted")\n' in patched_urlopen
    assert '    with urlopen(request) as response:\n' in patched_urlopen


def test_llm_parse_preserves_multiline_dedent():
    from explainability.llm_autofix import _parse_llm_response

    raw = (
        "**1. Problem Explanation**\n"
        "Unvalidated URL scheme.\n\n"
        "**2. Fixed Code**\n"
        "```python\n"
        '    if not request.full_url.startswith("https://"):\n'
        '        raise ValueError("Only HTTPS URLs are permitted")\n'
        "    with urlopen(request) as response:\n"
        "```\n\n"
        "**3. Risk Reduction Rationale**\n"
        "Reduces SSRF risk."
    )
    parsed = _parse_llm_response(raw)
    assert parsed["fixed_code"] == (
        'if not request.full_url.startswith("https://"):\n'
        '    raise ValueError("Only HTTPS URLs are permitted")\n'
        "with urlopen(request) as response:"
    )


def test_compact_static_analysis_for_report():
    from backend.routes.analysis_routes import _compact_static_analysis_for_report

    raw = {
        "ast_analysis": {
            "summary": {"syntax_errors": 1},
            "files": {
                "ok1.py": {"status": "ok"},
                "ok2.py": {"status": "ok"},
                "bad.py": {"status": "error", "syntax_error": {"line": 3, "message": "bad"}},
            },
        },
        "linting": {
            "findings": [
                {"file": f"f{i}.py", "line": i + 1, "code_snippet": "x = 1\ny = 2", "target_line": "x = 1"}
                for i in range(5)
            ]
        },
    }
    compacted = _compact_static_analysis_for_report(raw, max_snippets_per_tool=2)
    assert list(compacted["ast_analysis"]["files"].keys()) == ["bad.py"]
    assert len(compacted["linting"]["findings"]) == 5
    assert "code_snippet" in compacted["linting"]["findings"][0]
    assert "code_snippet" in compacted["linting"]["findings"][1]
    assert "code_snippet" not in compacted["linting"]["findings"][2]
    assert compacted["linting"]["findings"][2]["target_line"] == "x = 1"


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


def test_apply_multiple_patches_to_file_bottom_to_top():
    from backend.services.github_push import BatchPatchItem, apply_multiple_patches_to_file

    original = (
        "def run():\n"
        "    if cond:\n"
        "        x = 1\n"
        "    else\n"
        "        x = 2\n"
        "    print('a' x)\n"
        "    print('b' x)\n"
    )
    patches = [
        BatchPatchItem(file_path="a.py", fixed_code="else:", line_number=4, start_line=4, end_line=4),
        BatchPatchItem(file_path="a.py", fixed_code="print('a', x)", line_number=6, start_line=6, end_line=6),
        BatchPatchItem(file_path="a.py", fixed_code="print('b', x)", line_number=7, start_line=7, end_line=7),
        # Duplicate line 6 entry should be ignored safely
        BatchPatchItem(file_path="a.py", fixed_code="print('dup')", line_number=6, start_line=6, end_line=6),
    ]
    result = apply_multiple_patches_to_file(original, patches)
    assert "    else:\n" in result
    assert "    print('a', x)\n" in result
    assert "    print('b', x)\n" in result
    assert "dup" not in result


def test_apply_patch_prevents_nested_def_and_duplicate_lines_and_handles_shifts():
    from backend.services.github_push import apply_patch_to_file

    orig = (
        "def divide(a: int, b: int) -> float:\n"
        "    try:\n"
        "        return a / b\n"
        "    except ZeroDivisionError:\n"
        "        return 0.0\n"
        "\n"
        "def add_numbers(a: int, b: int) -> int:\n"
        "    result = a + b\n"
        "    return result\n"
    )

    # Case 1: LLM wrapped the fix in `def divide(...)` even though only line 3 was flagged
    full_fn_fix = (
        "def divide(a: int, b: int) -> float:\n"
        "    if b == 0:\n"
        "        raise ValueError('Cannot divide by zero')\n"
        "    return a / b"
    )
    patched_fn = apply_patch_to_file(orig, full_fn_fix, line_number=3, target_line="        return a / b")
    assert patched_fn.count("def divide") == 1
    assert "def add_numbers" in patched_fn
    assert "except ZeroDivisionError:" not in patched_fn

    # Case 2: LLM included preceding line `result = a + b` when only `return result` (line 9) was flagged
    overlap_fix = "result = a + b\nreturn int(result)"
    patched_overlap = apply_patch_to_file(orig, overlap_fix, line_number=9, target_line="    return result")
    assert patched_overlap.count("result = a + b") == 1
    assert "    return int(result)\n" in patched_overlap

    # Case 3: Prior commit inserted 3 lines at top, shifting `return result` from line 9 to line 12
    shifted_orig = "# c1\n# c2\n# c3\n" + orig
    patched_shifted = apply_patch_to_file(
        shifted_orig,
        "return int(result)",
        line_number=9,
        target_line="    return result",
    )
    assert patched_shifted.count("return int(result)") == 1
    assert "except ZeroDivisionError:\n        return 0.0\n" in patched_shifted


def test_prepare_fix_branch_reuses_open_pr_without_reset():
    from unittest.mock import MagicMock
    from backend.services import github_push

    fake_client = MagicMock()
    list_resp = MagicMock(status_code=200)
    list_resp.json.return_value = [{"html_url": "https://github.com/o/r/pull/12", "number": 12}]
    fake_client.get.return_value = list_resp

    existing = github_push._prepare_fix_branch(
        fake_client, "o/r", "ai-fix/remediation", "main", "deadbeef", "tok"
    )
    assert existing == ("https://github.com/o/r/pull/12", 12)
    fake_client.post.assert_not_called()
    fake_client.patch.assert_not_called()
