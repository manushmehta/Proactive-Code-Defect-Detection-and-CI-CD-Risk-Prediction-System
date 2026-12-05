"""Analysis report aggregator module.

Executes all static analyzers (AST, Ruff, Mypy, Bandit, Metrics, Git)
and consolidates findings into a standardized, rich JSON report with
per-tool execution statuses, summary counts, and project metadata.
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from analyzer.ast_analyzer import analyze_directory as analyze_ast
from analyzer.bandit_analyzer import run_bandit
from analyzer.git_analyzer import analyze_git
from analyzer.metrics import analyze_directory_metrics
from analyzer.mypy_analyzer import run_mypy
from analyzer.ruff_analyzer import run_ruff

logger = logging.getLogger(__name__)


def generate_report(
    project_path: Union[str, Path],
    base_rev: Optional[str] = None,
    head_rev: Optional[str] = None,
    ruff_select: Optional[List[str]] = None,
    ruff_ignore: Optional[List[str]] = None,
    bandit_severity: Optional[str] = None,
    bandit_confidence: Optional[str] = None,
    mypy_config: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Execute all static analyzers and combine their outputs into a comprehensive report.

    Args:
        project_path: Path to the target project directory or file.
        base_rev: Optional Git base revision for comparison.
        head_rev: Optional Git head revision for comparison (defaults to 'HEAD').
        ruff_select: Optional Ruff rules selection list.
        ruff_ignore: Optional Ruff rules ignore list.
        bandit_severity: Minimum Bandit severity level ('low', 'medium', 'high').
        bandit_confidence: Minimum Bandit confidence level ('low', 'medium', 'high').
        mypy_config: Path to optional Mypy configuration file.

    Returns:
        Consolidated dictionary containing full static analysis results.
    """
    path = Path(project_path).resolve()
    timestamp = datetime.now(timezone.utc).isoformat()
    project_name = path.name

    logger.info("Starting static analysis for project '%s' at '%s'", project_name, path)

    # 1. Discover Python files
    if path.is_file():
        py_files = [str(path)] if path.suffix == ".py" else []
    elif path.is_dir():
        py_files = [str(p.resolve()) for p in sorted(path.rglob("*.py"))]
    else:
        py_files = []

    # 2. Run AST Analyzer
    logger.info("Executing AST analysis...")
    ast_res = analyze_ast(path) if path.is_dir() else {"status": "success", "findings": {"files": {}, "summary": {}}, "errors": []}
    if path.is_file() and path.suffix == ".py":
        from analyzer.ast_analyzer import analyze_file
        single_ast = analyze_file(path)
        ast_res = {
            "status": single_ast["status"],
            "findings": {
                "files": {str(path): single_ast},
                "summary": {
                    "total_files": 1,
                    "syntax_errors": 1 if single_ast["status"] == "error" else 0,
                    "total_functions": len(single_ast.get("functions", [])),
                    "total_classes": len(single_ast.get("classes", [])),
                },
            },
            "errors": [single_ast["syntax_error"]["message"]] if single_ast.get("syntax_error") else [],
        }

    # 3. Run Ruff Analyzer
    logger.info("Executing Ruff linter...")
    ruff_res = run_ruff(path, select_rules=ruff_select, ignore_rules=ruff_ignore)

    # 4. Run Mypy Analyzer
    logger.info("Executing Mypy type-checker...")
    mypy_res = run_mypy(path, config_file=mypy_config)

    # 5. Run Bandit Security Analyzer
    logger.info("Executing Bandit security scanner...")
    bandit_res = run_bandit(
        path,
        severity_level=bandit_severity,
        confidence_level=bandit_confidence,
    )

    # 6. Run Metrics Analyzer
    logger.info("Executing Code Metrics calculation...")
    if path.is_dir():
        metrics_res = analyze_directory_metrics(path)
    else:
        from analyzer.metrics import analyze_file_metrics
        single_m = analyze_file_metrics(path)
        metrics_res = {
            "status": "success",
            "metrics": {
                "files": {str(path): single_m},
                "summary": {
                    "total_files": 1,
                    "total_loc": single_m.get("loc", 0),
                    "total_lloc": single_m.get("lloc", 0),
                    "total_sloc": single_m.get("sloc", 0),
                    "total_comments": single_m.get("comments", 0),
                    "total_blank": single_m.get("blank", 0),
                    "total_functions": single_m.get("function_count", 0),
                    "total_classes": single_m.get("class_count", 0),
                    "average_complexity": single_m.get("complexity", {}).get("average", 0.0),
                    "max_complexity": single_m.get("complexity", {}).get("max", 0),
                    "average_maintainability_index": single_m.get("maintainability_index"),
                },
            },
            "errors": [],
        }

    # 7. Run Git Analyzer
    logger.info("Executing Git analysis...")
    git_res = analyze_git(path, base_rev=base_rev, head_rev=head_rev)

    # Tool statuses: explicitly distinguish zero findings vs tool failure/unavailable
    tool_status = {
        "ast": {
            "status": ast_res.get("status", "error"),
            "errors": ast_res.get("errors", []),
        },
        "ruff": {
            "status": ruff_res.get("status", "error"),
            "errors": ruff_res.get("errors", []),
        },
        "mypy": {
            "status": mypy_res.get("status", "error"),
            "errors": mypy_res.get("errors", []),
        },
        "bandit": {
            "status": bandit_res.get("status", "error"),
            "errors": bandit_res.get("errors", []),
        },
        "metrics": {
            "status": metrics_res.get("status", "error"),
            "errors": metrics_res.get("errors", []),
        },
        "git": {
            "status": git_res.get("status", "error"),
            "errors": git_res.get("errors", []),
        },
    }

    # High-level summary counts
    syntax_error_count = ast_res.get("findings", {}).get("summary", {}).get("syntax_errors", 0)
    lint_count = len(ruff_res.get("findings", []))
    type_error_count = len(mypy_res.get("findings", []))
    security_count = len(bandit_res.get("findings", []))
    bandit_high = bandit_res.get("summary", {}).get("by_severity", {}).get("HIGH", 0)
    bandit_medium = bandit_res.get("summary", {}).get("by_severity", {}).get("MEDIUM", 0)
    bandit_low = bandit_res.get("summary", {}).get("by_severity", {}).get("LOW", 0)

    summary_counts = {
        "python_files_count": len(py_files),
        "syntax_errors": syntax_error_count,
        "lint_issues": lint_count,
        "type_issues": type_error_count,
        "security_issues": {
            "total": security_count,
            "high": bandit_high,
            "medium": bandit_medium,
            "low": bandit_low,
        },
        "metrics": metrics_res.get("metrics", {}).get("summary", {}),
    }

    # Aggregate overall status: success if critical analyzers ran without system crash
    overall_status = "success"
    if any(s["status"] == "error" for s in tool_status.values()):
        overall_status = "partial_success"

    report = {
        "metadata": {
            "project_name": project_name,
            "project_path": str(path),
            "analyzed_at": timestamp,
            "overall_status": overall_status,
        },
        "repository": git_res.get("git", {}),
        "files_analyzed": py_files,
        "tool_status": tool_status,
        "summary": summary_counts,
        "ast_analysis": ast_res.get("findings", {}),
        "linting": {
            "findings": ruff_res.get("findings", []),
            "summary": ruff_res.get("summary", {}),
        },
        "type_checking": {
            "findings": mypy_res.get("findings", []),
            "summary": mypy_res.get("summary", {}),
        },
        "security": {
            "findings": bandit_res.get("findings", []),
            "summary": bandit_res.get("summary", {}),
        },
        "metrics": metrics_res.get("metrics", {}),
        "git_changes": git_res.get("git", {}).get("comparison"),
    }

    logger.info("Static analysis finished for '%s'. Total issues found: Lint=%d, Types=%d, Security=%d",
                project_name, lint_count, type_error_count, security_count)
    return report


def export_report_to_json(report: Dict[str, Any], output_path: Union[str, Path], indent: int = 2) -> None:
    """Save analysis report dict to a formatted JSON file.

    Args:
        report: Analysis report dictionary.
        output_path: File destination.
        indent: JSON indentation spaces.
    """
    dest = Path(output_path).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=indent, default=str)
    logger.info("Report exported to %s", dest)
