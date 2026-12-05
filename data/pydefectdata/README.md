# PyDefectData Benchmark Dataset Documentation

## Overview
This directory contains a benchmark dataset representing **Python Software Defect Prediction**, modeled on research schemas for Python code quality, AST metrics, and defect induction (e.g., Kapse & Harsoor defect prediction frameworks for Python software and PyDriller metrics mining).

**Status: Synthetic Representative Dataset**
- Because direct external repository downloads are restricted in this environment, this dataset was synthetically synthesized adhering strictly to the published Python defect prediction schema, feature correlations with code complexity (Radon cyclomatic complexity, Halstead metrics, Maintainability Index), static analysis alerts (Ruff, Bandit, Mypy), and historical code churn.

## Dataset Structure
- **File**: `pydefect_dataset.csv`
- **Total Records**: 1,200 Python file/commit units
- **Projects Represented**: 7 prominent Python packages (`requests`, `flask`, `django`, `fastapi`, `celery`, `scikit-learn`, `pandas`)
- **Time Range**: 2018-01-01 to 2023-12-31
- **Class Balance**: ~21.0% defective (`buggy=1`), ~79.0% clean (`buggy=0`)

## Schema & Metric Definitions
| Column | Type | Category | Description |
| :--- | :--- | :--- | :--- |
| `commit_hash` | string (hash) | Metadata | 40-character Git commit hash |
| `project_name` | string | Metadata | Name of the Python repository |
| `file_path` | string | Metadata | Path of the Python source file |
| `timestamp` | string (ISO-8601) | Temporal | Commit timestamp |
| `loc` | integer | Size | Total lines of code |
| `lloc` | integer | Size | Logical lines of code (statements) |
| `sloc` | integer | Size | Source lines of code (non-comment/non-blank) |
| `comments` | integer | Size | Comment lines count |
| `blank` | integer | Size | Blank lines count |
| `cyclomatic_complexity` | float | Complexity | Average Cyclomatic Complexity (Radon cc) |
| `max_cyclomatic_complexity` | integer | Complexity | Maximum Cyclomatic Complexity in any function |
| `maintainability_index` | float | Maintainability| Maintainability Index score (0 - 100) |
| `halstead_volume` | float | Complexity | Halstead Program Volume |
| `halstead_difficulty` | float | Complexity | Halstead Difficulty Metric |
| `halstead_effort` | float | Complexity | Halstead Effort Metric |
| `num_functions` | integer | Structure | Number of functions/methods defined |
| `num_classes` | integer | Structure | Number of classes defined |
| `lint_errors` | integer | Static Quality | Ruff / Flake8 lint rule violations |
| `security_warnings` | integer | Static Quality | Bandit security analysis warnings |
| `type_errors` | integer | Static Quality | Mypy type-checking errors |
| `lines_added` | integer | Churn | Lines added to this file in this commit |
| `lines_deleted` | integer | Churn | Lines deleted from this file in this commit |
| `buggy` | integer (0/1) | Target Label | 1 if file was defective / bug-inducing, 0 clean |
