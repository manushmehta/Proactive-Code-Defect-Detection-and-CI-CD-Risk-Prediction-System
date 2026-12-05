"""Static Analysis Engine for Python repositories.

Provides static code analysis combining AST parsing, Ruff linting,
Mypy type-checking, Bandit security analysis, Radon code metrics,
and Git history/churn analysis into a unified reporting interface.
"""

from analyzer.ast_analyzer import (
    ASTFeatureExtractor,
    analyze_file as analyze_ast_file,
    analyze_directory as analyze_ast_directory,
)
from analyzer.bandit_analyzer import (
    is_bandit_available,
    run_bandit,
)
from analyzer.git_analyzer import (
    analyze_git,
    compare_revisions,
    get_repo_info,
    is_test_file,
)
from analyzer.metrics import (
    analyze_directory_metrics,
    analyze_file_metrics,
)
from analyzer.mypy_analyzer import (
    is_mypy_available,
    run_mypy,
)
from analyzer.report import (
    export_report_to_json,
    generate_report,
)
from analyzer.ruff_analyzer import (
    is_ruff_available,
    run_ruff,
)

__all__ = [
    "ASTFeatureExtractor",
    "analyze_ast_file",
    "analyze_ast_directory",
    "run_ruff",
    "is_ruff_available",
    "run_mypy",
    "is_mypy_available",
    "run_bandit",
    "is_bandit_available",
    "analyze_file_metrics",
    "analyze_directory_metrics",
    "get_repo_info",
    "compare_revisions",
    "is_test_file",
    "analyze_git",
    "generate_report",
    "export_report_to_json",
]

__version__ = "1.0.0"
