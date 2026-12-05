"""Code metrics calculation module.

Calculates lines of code (LOC, LLOC, SLOC, comments, blank lines),
cyclomatic complexity per function and file, maintainability index,
and Halstead complexity metrics using Radon and AST.
"""

import ast
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

# Check Radon availability
try:
    import radon.complexity as radon_cc
    import radon.metrics as radon_metrics
    import radon.raw as radon_raw

    RADON_AVAILABLE = True
except ImportError:
    RADON_AVAILABLE = False
    logger.info("Radon is not installed; AST-based fallback metrics will be used.")


def _calculate_ast_complexity(node: Union[ast.FunctionDef, ast.AsyncFunctionDef]) -> int:
    """Calculate cyclomatic complexity of an AST function node as fallback.

    Complexity starts at 1, incremented for every decision point:
    If, While, For, AsyncFor, ExceptHandler, With, AsyncWith, Assert,
    comprehensions, and boolean operator branching.
    """
    complexity = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.While,
                ast.For,
                ast.AsyncFor,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.Assert,
                ast.ListComp,
                ast.SetComp,
                ast.DictComp,
                ast.GeneratorExp,
            ),
        ):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += len(child.values) - 1
        elif isinstance(child, ast.IfExp):
            complexity += 1
    return complexity


def _calculate_fallback_metrics(content: str, path: Path) -> Dict[str, Any]:
    """Calculate fallback metrics using lines and AST when Radon is unavailable."""
    lines = content.splitlines()
    loc = len(lines)
    blank = sum(1 for line in lines if not line.strip())
    comments = sum(1 for line in lines if line.strip().startswith("#"))
    sloc = loc - blank - comments

    function_metrics: List[Dict[str, Any]] = []
    class_count = 0
    function_count = 0

    try:
        tree = ast.parse(content, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                class_count += 1
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function_count += 1
                cc = _calculate_ast_complexity(node)
                rank = "A" if cc <= 5 else "B" if cc <= 10 else "C" if cc <= 20 else "F"
                function_metrics.append(
                    {
                        "name": node.name,
                        "type": "function",
                        "line": node.lineno,
                        "end_line": getattr(node, "end_lineno", node.lineno),
                        "complexity": cc,
                        "rank": rank,
                    }
                )
    except Exception as exc:
        logger.debug("Fallback AST parsing error for %s: %s", path, exc)

    complexities = [f["complexity"] for f in function_metrics]
    avg_cc = round(sum(complexities) / len(complexities), 2) if complexities else 0.0
    max_cc = max(complexities) if complexities else 0

    return {
        "file": str(path),
        "loc": loc,
        "lloc": sloc,
        "sloc": sloc,
        "comments": comments,
        "multi": 0,
        "blank": blank,
        "function_count": function_count,
        "class_count": class_count,
        "complexity": {
            "average": avg_cc,
            "max": max_cc,
            "total": sum(complexities),
            "functions": function_metrics,
        },
        "maintainability_index": None,
        "halstead": None,
    }


def analyze_file_metrics(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Calculate comprehensive code metrics for a single Python file.

    Args:
        file_path: Path to Python source file.

    Returns:
        Structured dictionary containing raw lines, complexity, MI, and Halstead.
    """
    path = Path(file_path)
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        logger.error("Failed to read file %s: %s", path, exc)
        return {
            "file": str(path),
            "error": str(exc),
            "loc": 0,
            "lloc": 0,
            "sloc": 0,
            "comments": 0,
            "multi": 0,
            "blank": 0,
            "function_count": 0,
            "class_count": 0,
            "complexity": {"average": 0.0, "max": 0, "total": 0, "functions": []},
            "maintainability_index": None,
            "halstead": None,
        }

    # If Radon is not available, use AST fallback
    if not RADON_AVAILABLE:
        return _calculate_fallback_metrics(content, path)

    # Use Radon
    try:
        raw = radon_raw.analyze(content)
        loc = raw.loc
        lloc = raw.lloc
        sloc = raw.sloc
        comments = raw.comments
        multi = raw.multi
        blank = raw.blank
    except Exception as exc:
        logger.debug("Radon raw analysis failed for %s: %s", path, exc)
        return _calculate_fallback_metrics(content, path)

    # Cyclomatic complexity
    function_metrics: List[Dict[str, Any]] = []
    function_count = 0
    class_count = 0

    try:
        cc_blocks = radon_cc.cc_visit(content)
        for block in cc_blocks:
            is_func = hasattr(block, "is_method") or block.__class__.__name__ == "Function"
            if is_func:
                function_count += 1
                function_metrics.append(
                    {
                        "name": block.name,
                        "type": "method" if getattr(block, "is_method", False) else "function",
                        "line": block.lineno,
                        "end_line": getattr(block, "endline", block.lineno),
                        "complexity": block.complexity,
                        "rank": radon_cc.cc_rank(block.complexity),
                    }
                )
            elif block.__class__.__name__ == "Class":
                class_count += 1
                # Methods within class blocks are also visited separately by cc_visit
    except Exception as exc:
        logger.debug("Radon CC visit failed for %s: %s", path, exc)

    complexities = [f["complexity"] for f in function_metrics]
    avg_cc = round(sum(complexities) / len(complexities), 2) if complexities else 0.0
    max_cc = max(complexities) if complexities else 0

    # Maintainability index
    mi_score = None
    try:
        mi_score = round(radon_metrics.mi_visit(content, multi=True), 2)
    except Exception as exc:
        logger.debug("Radon MI calculation failed for %s: %s", path, exc)

    # Halstead metrics
    halstead_data = None
    try:
        h_report = radon_metrics.h_visit(content)
        if h_report:
            # h_report is a namedtuple: total=(h1, h2, N1, N2, vocabulary, length, calculated_length, volume, difficulty, effort, time, bugs)
            tot = getattr(h_report, "total", None)
            if tot:
                halstead_data = {
                    "h1": getattr(tot, "h1", 0),
                    "h2": getattr(tot, "h2", 0),
                    "N1": getattr(tot, "N1", 0),
                    "N2": getattr(tot, "N2", 0),
                    "vocabulary": getattr(tot, "vocabulary", 0),
                    "length": getattr(tot, "length", 0),
                    "volume": round(getattr(tot, "volume", 0.0), 2),
                    "difficulty": round(getattr(tot, "difficulty", 0.0), 2),
                    "effort": round(getattr(tot, "effort", 0.0), 2),
                    "time": round(getattr(tot, "time", 0.0), 2),
                    "bugs": round(getattr(tot, "bugs", 0.0), 4),
                }
    except Exception as exc:
        logger.debug("Radon Halstead calculation failed for %s: %s", path, exc)

    return {
        "file": str(path),
        "loc": loc,
        "lloc": lloc,
        "sloc": sloc,
        "comments": comments,
        "multi": multi,
        "blank": blank,
        "function_count": function_count,
        "class_count": class_count,
        "complexity": {
            "average": avg_cc,
            "max": max_cc,
            "total": sum(complexities),
            "functions": function_metrics,
        },
        "maintainability_index": mi_score,
        "halstead": halstead_data,
    }


def analyze_directory_metrics(directory_path: Union[str, Path]) -> Dict[str, Any]:
    """Calculate code metrics for all Python files in a directory.

    Args:
        directory_path: Directory path to scan.

    Returns:
        Structured dictionary matching analyzer contract with file-level and aggregate metrics.
    """
    root = Path(directory_path)
    if not root.exists():
        return {
            "status": "error",
            "metrics": {"files": {}, "summary": {}},
            "errors": [f"Directory does not exist: {directory_path}"],
        }

    py_files = sorted(list(root.rglob("*.py")))
    files_result: Dict[str, Any] = {}
    errors: List[str] = []

    total_loc = 0
    total_lloc = 0
    total_sloc = 0
    total_comments = 0
    total_blank = 0
    total_functions = 0
    total_classes = 0
    all_complexities: List[int] = []
    all_mi_scores: List[float] = []

    for py_file in py_files:
        rel_key = str(py_file.resolve())
        res = analyze_file_metrics(py_file)
        files_result[rel_key] = res

        if "error" in res and res["error"]:
            errors.append(f"{py_file}: {res['error']}")

        total_loc += res.get("loc", 0)
        total_lloc += res.get("lloc", 0)
        total_sloc += res.get("sloc", 0)
        total_comments += res.get("comments", 0)
        total_blank += res.get("blank", 0)
        total_functions += res.get("function_count", 0)
        total_classes += res.get("class_count", 0)

        for fn in res.get("complexity", {}).get("functions", []):
            all_complexities.append(fn.get("complexity", 0))

        if res.get("maintainability_index") is not None:
            all_mi_scores.append(res["maintainability_index"])

    avg_complexity = (
        round(sum(all_complexities) / len(all_complexities), 2)
        if all_complexities
        else 0.0
    )
    max_complexity = max(all_complexities) if all_complexities else 0
    avg_mi = round(sum(all_mi_scores) / len(all_mi_scores), 2) if all_mi_scores else None

    return {
        "status": "success",
        "metrics": {
            "files": files_result,
            "summary": {
                "total_files": len(py_files),
                "total_loc": total_loc,
                "total_lloc": total_lloc,
                "total_sloc": total_sloc,
                "total_comments": total_comments,
                "total_blank": total_blank,
                "total_functions": total_functions,
                "total_classes": total_classes,
                "average_complexity": avg_complexity,
                "max_complexity": max_complexity,
                "average_maintainability_index": avg_mi,
            },
        },
        "errors": errors,
    }
