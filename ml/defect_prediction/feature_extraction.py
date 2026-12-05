"""Feature extraction and mapping between Part 1 Analyzers and Defect Prediction models.

Maps metrics produced by static code analyzers (Radon, Bandit, Ruff, Mypy)
and Git repository analysis into the exact schemas expected by PyDefectData
and ApacheJIT machine learning models.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("ml.defect_prediction.feature_extraction")

# Comprehensive documentation of feature mappings
FEATURE_MAPPING_DOCUMENTATION = """
================================================================================
FEATURE MAPPING DOCUMENTATION: ANALYZER METRICS TO DEFECT PREDICTION SCHEMAS
================================================================================

1. PyDefectData Model (Target: Python Files / Modules)
--------------------------------------------------------------------------------
Model Feature            Source Tool & Metric Key                Fallback Default
--------------------------------------------------------------------------------
loc                      Radon raw metrics ('loc')               50
lloc                     Radon raw metrics ('lloc')              30
sloc                     Radon raw metrics ('sloc')              40
comments                 Radon raw metrics ('comments')          5
blank                    Radon raw metrics ('blank')             5
cyclomatic_complexity    Radon CC average ('avg_cc' / 'cc')      2.0
max_cyclomatic_complexity Radon CC max block complexity          3
maintainability_index    Radon MI score ('mi')                   80.0
halstead_volume          Radon Halstead ('volume' / 'h_volume')  500.0
halstead_difficulty      Radon Halstead ('difficulty')           5.0
halstead_effort          Radon Halstead ('effort')               2500.0
num_functions            AST inspection count ('num_functions')  2
num_classes              AST inspection count ('num_classes')    1
lint_errors              Ruff total violations count             0
security_warnings        Bandit security warnings count          0
type_errors              Mypy type check error count             0
lines_added              Git diff added lines ('lines_added')    10
lines_deleted            Git diff deleted lines ('lines_deleted') 2
--------------------------------------------------------------------------------

2. ApacheJIT Model (Target: Git Commits / Change-Level)
--------------------------------------------------------------------------------
Model Feature            Source Tool & Metric Key                Fallback Default
--------------------------------------------------------------------------------
la                       Git diff lines added ('lines_added')    20
ld                       Git diff lines deleted ('lines_deleted') 5
lt                       File LOC before change                  300
ns                       Number of modified subsystems           1
nd                       Number of modified directories          1
nf                       Number of modified files                1
entropy                  Normalized Shannon entropy across files 0.0
ndev                     Distinct author count for touched files 1
age                      Average days since files last modified  7.0
nuc                      Unique historical commits on files      5
aexp                     Author total previous commit count      50
arexp                    Author recent commits (exponentially decayed) 15.0
asexp                    Author commits in this subsystem        10
fix                      Regex / issue tracker bug-fix flag (0/1) 0
--------------------------------------------------------------------------------

CROSS-LANGUAGE LIMITATION WARNING:
ApacheJIT was originally mined from 14 Java projects in the Apache Software
Foundation. While change-diffusion metrics (lines added/deleted, file entropy,
author experience) capture universal software evolution dynamics, code volume
and style differ between Java and Python. Applying ApacheJIT models to Python
repositories is considered experimental cross-language transfer. PyDefectData
is the recommended model for native Python defect prediction.
================================================================================
"""


def compute_shannon_entropy(file_changes: List[int]) -> float:
    """Compute normalized Shannon entropy of modifications across files.

    Args:
        file_changes: List of change sizes (e.g. lines added + deleted per file).

    Returns:
        Entropy float normalized to [0.0, 1.0].
    """
    total_change = sum(file_changes)
    if total_change <= 0 or len(file_changes) <= 1:
        return 0.0

    entropy = 0.0
    for change in file_changes:
        if change > 0:
            p = change / total_change
            entropy -= p * math.log2(p)

    max_entropy = math.log2(len(file_changes))
    return float(entropy / max_entropy) if max_entropy > 0 else 0.0


# def extract_features_for_pydefect(analyzer_output: Dict[str, Any]) -> Dict[str, float]:
#     """Extract features matching PyDefectData schema from Part 1 analyzer output.

#     Accepts raw or structured dictionary output from static analysis tools:
#     Radon (CC, MI, raw, Halstead), Bandit (security), Ruff (linter), Mypy (types),
#     and Git diff metrics.

#     Args:
#         analyzer_output: Dictionary containing analyzer metrics.

#     Returns:
#         Dictionary of numeric feature values adhering to PyDefectPreprocessor schema.
#     """
#     radon_raw = analyzer_output.get("radon_raw", {})
#     radon_cc = analyzer_output.get("radon_cc", {})
#     radon_mi = analyzer_output.get("radon_mi", {})
#     radon_halstead = analyzer_output.get("radon_halstead", {})

#     # 1. Size metrics (Radon raw or direct keys)
#     loc = float(analyzer_output.get("loc", radon_raw.get("loc", 50)))
#     lloc = float(analyzer_output.get("lloc", radon_raw.get("lloc", max(1.0, loc * 0.6))))
#     sloc = float(analyzer_output.get("sloc", radon_raw.get("sloc", max(1.0, loc * 0.8))))
#     comments = float(analyzer_output.get("comments", radon_raw.get("comments", max(0.0, loc * 0.1))))
#     blank = float(analyzer_output.get("blank", radon_raw.get("blank", max(0.0, loc * 0.1))))

#     # 2. Complexity metrics (Radon CC)
#     avg_cc = float(analyzer_output.get("cyclomatic_complexity", radon_cc.get("avg_cc", radon_cc.get("cc", 2.0))))
#     max_cc = float(analyzer_output.get("max_cyclomatic_complexity", radon_cc.get("max_cc", max(avg_cc, 3.0))))

#     # 3. Maintainability Index
#     mi = float(analyzer_output.get("maintainability_index", radon_mi.get("mi", 80.0)))
#     mi = max(0.0, min(100.0, mi))

#     # 4. Halstead metrics
#     h_vol = float(analyzer_output.get("halstead_volume", radon_halstead.get("volume", 500.0)))
#     h_diff = float(analyzer_output.get("halstead_difficulty", radon_halstead.get("difficulty", 5.0)))
#     h_eff = float(analyzer_output.get("halstead_effort", radon_halstead.get("effort", h_vol * h_diff)))

#     # 5. AST structure
#     n_funcs = float(analyzer_output.get("num_functions", 2.0))
#     n_classes = float(analyzer_output.get("num_classes", 1.0))

#     # 6. Quality & Security Alerts
#     bandit_data = analyzer_output.get("bandit", {})
#     security_warnings = float(
#         analyzer_output.get(
#             "security_warnings",
#             bandit_data.get("total_issues", len(bandit_data.get("issues", []))),
#         )
#     )

#     ruff_data = analyzer_output.get("ruff", {})
#     lint_errors = float(
#         analyzer_output.get(
#             "lint_errors",
#             ruff_data.get("total_errors", len(ruff_data.get("violations", []))),
#         )
#     )

#     mypy_data = analyzer_output.get("mypy", {})
#     type_errors = float(
#         analyzer_output.get(
#             "type_errors",
#             mypy_data.get("total_errors", len(mypy_data.get("errors", []))),
#         )
#     )

#     # 7. Code Churn
#     git_churn = analyzer_output.get("git", {})
#     lines_added = float(analyzer_output.get("lines_added", git_churn.get("lines_added", 10.0)))
#     lines_deleted = float(analyzer_output.get("lines_deleted", git_churn.get("lines_deleted", 2.0)))

#     return {
#         "loc": loc,
#         "lloc": lloc,
#         "sloc": sloc,
#         "comments": comments,
#         "blank": blank,
#         "cyclomatic_complexity": avg_cc,
#         "max_cyclomatic_complexity": max_cc,
#         "maintainability_index": mi,
#         "halstead_volume": h_vol,
#         "halstead_difficulty": h_diff,
#         "halstead_effort": h_eff,
#         "num_functions": n_funcs,
#         "num_classes": n_classes,
#         "lint_errors": lint_errors,
#         "security_warnings": security_warnings,
#         "type_errors": type_errors,
#         "lines_added": lines_added,
#         "lines_deleted": lines_deleted,
#     }

def extract_features_for_pydefect(
    analyzer_output: Dict[str, Any],
) -> Dict[str, float]:
    """
    Extract the 18 features expected by PyDefectPreprocessor from the
    structured report generated by analyzer.report.generate_report().
    """

    # 1. Unwrap the analysis module if the backend passed:
    # {"status": "success", "result": { ...actual report... }}
    report = analyzer_output or {}

    while isinstance(report, dict) and isinstance(report.get("result"), dict):
        report = report["result"]

    # 2. Read the actual structure produced by analyzer/report.py.
    metrics = report.get("metrics") or {}
    report_summary = report.get("summary") or {}

    metrics_summary = (
        metrics.get("summary")
        or report_summary.get("metrics")
        or {}
    )

    files = metrics.get("files") or {}

    def as_float(value: Any, default: float) -> float:
        """Convert a value to float, using a default only when unavailable."""
        if value is None:
            return default

        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def summary_value(
        key: str,
        file_key: str,
        default: float,
    ) -> float:
        """Read an aggregate metric, falling back to file-level values."""
        value = metrics_summary.get(key)

        if value is not None:
            return as_float(value, default)

        return float(
            sum(
                as_float(file_metrics.get(file_key), 0.0)
                for file_metrics in files.values()
                if isinstance(file_metrics, dict)
            )
        ) if files else default

    # 3. Collect function-level complexity information.
    function_complexities = []

    for file_metrics in files.values():
        if not isinstance(file_metrics, dict):
            continue

        complexity = file_metrics.get("complexity") or {}

        for function in complexity.get("functions", []):
            if not isinstance(function, dict):
                continue

            value = function.get("complexity")

            if value is not None:
                function_complexities.append(as_float(value, 0.0))

    # 4. Size metrics.
    loc = summary_value("total_loc", "loc", 50.0)
    lloc = summary_value("total_lloc", "lloc", 30.0)
    sloc = summary_value("total_sloc", "sloc", 40.0)
    comments = summary_value("total_comments", "comments", 5.0)
    blank = summary_value("total_blank", "blank", 5.0)

    # 5. Complexity metrics.
    if function_complexities:
        avg_cc = sum(function_complexities) / len(function_complexities)
        max_cc = max(function_complexities)
    else:
        avg_cc = as_float(
            metrics_summary.get("average_complexity"), 2.0
        )
        max_cc = as_float(
            metrics_summary.get("max_complexity"), 3.0
        )

    # 6. Maintainability Index.
    mi_value = metrics_summary.get("average_maintainability_index")

    if mi_value is None:
        mi_values = [
            as_float(file_metrics["maintainability_index"], 0.0)
            for file_metrics in files.values()
            if isinstance(file_metrics, dict)
            and file_metrics.get("maintainability_index") is not None
        ]

        mi_value = (
            sum(mi_values) / len(mi_values)
            if mi_values
            else 80.0
        )

    mi = max(0.0, min(100.0, as_float(mi_value, 80.0)))

    # 7. Aggregate available per-file Halstead metrics.
    halstead_values = [
        file_metrics.get("halstead")
        for file_metrics in files.values()
        if isinstance(file_metrics, dict)
        and isinstance(file_metrics.get("halstead"), dict)
    ]

    volumes = [
        as_float(h.get("volume"), 0.0)
        for h in halstead_values
        if h.get("volume") is not None
    ]

    difficulties = [
        as_float(h.get("difficulty"), 0.0)
        for h in halstead_values
        if h.get("difficulty") is not None
    ]

    efforts = [
        as_float(h.get("effort"), 0.0)
        for h in halstead_values
        if h.get("effort") is not None
    ]

    halstead_volume = sum(volumes) if volumes else 500.0

    halstead_difficulty = (
        sum(difficulties) / len(difficulties)
        if difficulties
        else 5.0
    )

    halstead_effort = sum(efforts) if efforts else 2500.0

    # 8. Function and class counts.
    num_functions = summary_value(
        "total_functions", "function_count", 2.0
    )

    num_classes = summary_value(
        "total_classes", "class_count", 1.0
    )

    # 9. Static-analysis findings.
    linting = report.get("linting") or {}
    type_checking = report.get("type_checking") or {}
    security = report.get("security") or {}

    lint_findings = linting.get("findings")
    type_findings = type_checking.get("findings")
    security_findings = security.get("findings")

    syntax_errors = as_float(report_summary.get("syntax_errors"), 0.0)

    lint_errors = (
        float(len(lint_findings))
        if isinstance(lint_findings, list)
        else as_float(report_summary.get("lint_issues"), 0.0)
    )
    if syntax_errors > 0:
        lint_errors = max(lint_errors, syntax_errors)

    type_errors = (
        float(len(type_findings))
        if isinstance(type_findings, list)
        else as_float(report_summary.get("type_issues"), 0.0)
    )

    security_summary = report_summary.get("security_issues") or {}

    security_warnings = (
        float(len(security_findings))
        if isinstance(security_findings, list)
        else as_float(security_summary.get("total"), 0.0)
    )

    # 10. Git change metrics.
    # report.py stores the revision comparison under git_changes,
    # and git_analyzer.py stores line counts under comparison["churn"].
    git_changes = report.get("git_changes") or {}
    churn = git_changes.get("churn") or {}

    if churn:
        lines_added = as_float(churn.get("total_lines_added"), 0.0)
        lines_deleted = as_float(churn.get("total_lines_deleted"), 0.0)
    elif report.get("repository") and not (report.get("repository") or {}).get("is_git_repo", True):
        # ZIP upload or non-git snapshot: treat submitted source lines as added code
        lines_added = sloc
        lines_deleted = 0.0
    else:
        lines_added = as_float(churn.get("total_lines_added"), 0.0)
        lines_deleted = as_float(churn.get("total_lines_deleted"), 0.0)

    # 11. Return the exact feature names expected by the trained model.
    features = {
        "loc": loc,
        "lloc": lloc,
        "sloc": sloc,
        "comments": comments,
        "blank": blank,
        "cyclomatic_complexity": avg_cc,
        "max_cyclomatic_complexity": max_cc,
        "maintainability_index": mi,
        "halstead_volume": halstead_volume,
        "halstead_difficulty": halstead_difficulty,
        "halstead_effort": halstead_effort,
        "num_functions": num_functions,
        "num_classes": num_classes,
        "lint_errors": lint_errors,
        "security_warnings": security_warnings,
        "type_errors": type_errors,
        "lines_added": lines_added,
        "lines_deleted": lines_deleted,
    }

    logger.info(
        "Extracted PyDefect features: %s",
        features,
    )
    print("\n========== FEATURES USED FOR DEFECT PREDICTION ==========")

    for feature_name, value in features.items():
        print(f"{feature_name}: {value}")

    print(f"Total features: {len(features)}")
    print("=========================================================\n")

    return features

def extract_features_for_apachejit(git_analysis_output: Dict[str, Any]) -> Tuple[Dict[str, float], List[str]]:
    """Extract features matching ApacheJIT change-level schema from Git analysis output.

    Args:
        git_analysis_output: Dictionary containing commit and diff statistics.

    Returns:
        Tuple of (feature_dict, warnings_list).
    """
    warnings: List[str] = [
        "ApacheJIT model was trained on Java repositories. Cross-language prediction on Python code is experimental."
    ]

    la = float(git_analysis_output.get("la", git_analysis_output.get("lines_added", 20.0)))
    ld = float(git_analysis_output.get("ld", git_analysis_output.get("lines_deleted", 5.0)))
    lt = float(git_analysis_output.get("lt", git_analysis_output.get("loc_before", 300.0)))

    ns = float(git_analysis_output.get("ns", git_analysis_output.get("subsystems_changed", 1.0)))
    nd = float(git_analysis_output.get("nd", git_analysis_output.get("directories_changed", 1.0)))
    nf = float(git_analysis_output.get("nf", git_analysis_output.get("files_changed", 1.0)))

    entropy = float(git_analysis_output.get("entropy", 0.0))
    if entropy == 0.0 and "file_changes" in git_analysis_output:
        entropy = compute_shannon_entropy(git_analysis_output["file_changes"])

    ndev = float(git_analysis_output.get("ndev", git_analysis_output.get("developer_count", 1.0)))
    age = float(git_analysis_output.get("age", git_analysis_output.get("file_age_days", 7.0)))
    nuc = float(git_analysis_output.get("nuc", git_analysis_output.get("unique_commits_count", 5.0)))

    aexp = float(git_analysis_output.get("aexp", git_analysis_output.get("author_experience", 50.0)))
    arexp = float(git_analysis_output.get("arexp", git_analysis_output.get("author_recent_experience", 15.0)))
    asexp = float(git_analysis_output.get("asexp", git_analysis_output.get("author_subsystem_experience", 10.0)))

    fix = float(git_analysis_output.get("fix", git_analysis_output.get("is_fix_commit", 0.0)))

    features = {
        "la": la,
        "ld": ld,
        "lt": lt,
        "ns": ns,
        "nd": nd,
        "nf": nf,
        "entropy": entropy,
        "ndev": ndev,
        "age": age,
        "nuc": nuc,
        "aexp": aexp,
        "arexp": arexp,
        "asexp": asexp,
        "fix": fix,
    }

    return features, warnings
