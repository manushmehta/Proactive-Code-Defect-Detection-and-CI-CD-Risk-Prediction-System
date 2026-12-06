"""Ruff static code analysis integration.

Invokes Ruff via subprocess, parses JSON formatted diagnostic output,
categorizes findings by rule/severity, and returns structured results.
"""

import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

# Mapping of common Ruff rule prefixes to human-readable categories
RULE_PREFIX_CATEGORIES = {
    "F": "Pyflakes",
    "E": "pycodestyle-Error",
    "W": "pycodestyle-Warning",
    "C90": "mccabe",
    "I": "isort",
    "N": "pep8-naming",
    "D": "pydocstyle",
    "UP": "pyupgrade",
    "YTT": "flake8-2020",
    "ANN": "flake8-annotations",
    "ASYNC": "flake8-async",
    "S": "flake8-bandit",
    "BLE": "flake8-blind-except",
    "FBT": "flake8-boolean-trap",
    "B": "flake8-bugbear",
    "A": "flake8-builtins",
    "COM": "flake8-commas",
    "CPY": "flake8-copyright",
    "C4": "flake8-comprehensions",
    "DTZ": "flake8-datetimez",
    "T10": "flake8-debugger",
    "DJ": "flake8-django",
    "EM": "flake8-errmsg",
    "EXE": "flake8-executable",
    "FA": "flake8-future-annotations",
    "ISC": "flake8-implicit-str-concat",
    "ICN": "flake8-import-conventions",
    "G": "flake8-logging-format",
    "INP": "flake8-no-pep420",
    "PIE": "flake8-pie",
    "T20": "flake8-print",
    "PYI": "flake8-pyi",
    "PT": "flake8-pytest-style",
    "Q": "flake8-quotes",
    "RSE": "flake8-raise",
    "RET": "flake8-return",
    "SLF": "flake8-self",
    "SLOT": "flake8-slots",
    "SIM": "flake8-simplify",
    "TID": "flake8-tidy-imports",
    "TCH": "flake8-type-checking",
    "INT": "flake8-gettext",
    "ARG": "flake8-unused-arguments",
    "PTH": "flake8-use-pathlib",
    "TD": "flake8-todos",
    "FIX": "flake8-fixme",
    "ERA": "eradicate",
    "PD": "pandas-vet",
    "PGH": "pygrep-hooks",
    "PL": "Pylint",
    "TRY": "tryceratops",
    "FLY": "flynt",
    "NPY": "NumPy-specific",
    "AIR": "Airflow",
    "PERF": "Perflint",
    "FURB": "refurb",
    "LOG": "flake8-logging",
    "RUF": "Ruff-specific",
}


def _get_category_for_code(code: str) -> str:
    """Determine category name based on rule code prefix."""
    if not code:
        return "Unknown"
    if code == "invalid-syntax" or "syntax" in code.lower():
        return "Syntax"
    for prefix, cat in sorted(
        RULE_PREFIX_CATEGORIES.items(), key=lambda x: len(x[0]), reverse=True
    ):
        if code.startswith(prefix):
            return cat
    return "Other"


def _get_severity_for_code(code: str) -> str:
    """Infer finding severity (error, warning, info) from rule code."""
    if code == "invalid-syntax" or "syntax" in code.lower() or code.startswith(("E", "F", "S")):
        return "error"
    elif code.startswith(("W", "B", "C")):
        return "warning"
    return "info"


def is_ruff_available() -> bool:
    """Check if ruff is installed and available in the environment."""
    if shutil.which("ruff"):
        return True
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def run_ruff(
    target_path: Union[str, Path],
    select_rules: Optional[List[str]] = None,
    ignore_rules: Optional[List[str]] = None,
    config_file: Optional[Union[str, Path]] = None,
    extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run Ruff linter on a target path and return parsed findings.

    Args:
        target_path: File or directory path to analyze.
        select_rules: Optional list of rule prefixes to select (e.g. ['E', 'F']).
        ignore_rules: Optional list of rule prefixes to ignore.
        config_file: Optional path to ruff.toml or pyproject.toml configuration file.
        extra_args: Additional command line flags to pass to ruff.

    Returns:
        Structured dictionary containing findings, counts, and status.
    """
    path = Path(target_path)
    if not path.exists():
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": [f"Target path does not exist: {target_path}"],
        }

    if not is_ruff_available():
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": ["Ruff is not installed or not available in the environment."],
        }

    # Locate executable or module invocation
    ruff_exec = shutil.which("ruff")
    if ruff_exec:
        cmd = [ruff_exec, "check", "--output-format", "json", str(path)]
    else:
        cmd = [sys.executable, "-m", "ruff", "check", "--output-format", "json", str(path)]

    if select_rules:
        cmd.extend(["--select", ",".join(select_rules)])
    if ignore_rules:
        cmd.extend(["--ignore", ",".join(ignore_rules)])
    if config_file:
        cmd.extend(["--config", str(config_file)])
    if extra_args:
        cmd.extend(extra_args)

    logger.debug("Executing ruff command: %s", cmd)

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=120,
        )
    except FileNotFoundError:
        logger.error("Ruff is not installed or not in PATH.")
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": ["Ruff executable not found in PATH or Python environment."],
        }
    except subprocess.TimeoutExpired:
        logger.error("Ruff timed out after 120s on %s", target_path)
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": ["Ruff execution timed out after 120s."],
        }
    except Exception as exc:
        logger.error("Unexpected error running ruff: %s", exc)
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": [f"Unexpected error running ruff: {exc}"],
        }

    raw_output = proc.stdout.strip()
    errors: List[str] = []
    if proc.stderr.strip():
        # Ruff might output warnings to stderr
        errors.append(proc.stderr.strip())

    if not raw_output:
        # Exit code 0 with no stdout means no issues found
        if proc.returncode == 0:
            return {
                "status": "success",
                "findings": [],
                "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
                "errors": errors,
            }
        else:
            return {
                "status": "error",
                "findings": [],
                "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
                "errors": errors or [f"Ruff failed with return code {proc.returncode}"],
            }

    try:
        parsed_json = json.loads(raw_output)
    except json.JSONDecodeError as jde:
        logger.error("Failed to decode Ruff JSON output: %s", jde)
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_category": {}, "by_severity": {}},
            "errors": [f"Failed to decode Ruff output JSON: {jde}", raw_output[:500]],
        }

    findings: List[Dict[str, Any]] = []
    by_category: Dict[str, int] = {}
    by_severity: Dict[str, int] = {}
    by_rule: Dict[str, int] = {}

    for item in parsed_json:
        code = item.get("code") or "UNKNOWN"
        category = _get_category_for_code(code)
        severity = _get_severity_for_code(code)

        location = item.get("location", {})
        end_location = item.get("end_location", {})

        finding_entry = {
            "rule_id": code,
            "message": item.get("message", ""),
            "file": item.get("filename", ""),
            "line": location.get("row", 0),
            "column": location.get("column", 0),
            "end_line": end_location.get("row", location.get("row", 0)),
            "end_column": end_location.get("column", location.get("column", 0)),
            "category": category,
            "severity": severity,
            "fix": item.get("fix"),
            "url": item.get("url"),
        }
        findings.append(finding_entry)

        by_category[category] = by_category.get(category, 0) + 1
        by_severity[severity] = by_severity.get(severity, 0) + 1
        by_rule[code] = by_rule.get(code, 0) + 1

    return {
        "status": "success",
        "findings": findings,
        "summary": {
            "total_findings": len(findings),
            "by_category": by_category,
            "by_severity": by_severity,
            "by_rule": by_rule,
        },
        "errors": errors,
    }
