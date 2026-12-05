"""Mypy type-checking analysis integration.

Invokes mypy via subprocess, parses diagnostic output into structured
findings (file, line, column, severity, message, error code), and handles
configuration or execution issues.
"""

import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

# Regex pattern for standard mypy output lines:
# path/to/file.py:12: error: Incompatible types [assignment]
# path/to/file.py:12:5: error: Incompatible types [assignment]
MYPY_LINE_PATTERN = re.compile(
    r"^(?P<file>[^:\n\r]+):(?P<line>\d+):(?:(?P<col>\d+):)?\s*(?P<severity>error|warning|note):\s*(?P<message>.+?)(?:\s*\[(?P<code>[a-zA-Z0-9_\-]+)\])?$"
)


def is_mypy_available() -> bool:
    """Check if mypy is installed and available."""
    if shutil.which("mypy"):
        return True
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "mypy", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def run_mypy(
    target_path: Union[str, Path],
    config_file: Optional[Union[str, Path]] = None,
    extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run mypy type checker on a target path and return parsed findings.

    Args:
        target_path: File or directory path to type-check.
        config_file: Optional path to mypy.ini or pyproject.toml configuration file.
        extra_args: Optional list of additional command line flags.

    Returns:
        Structured dictionary containing findings, counts, and status.
    """
    path = Path(target_path)
    if not path.exists():
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_severity": {}, "by_code": {}},
            "errors": [f"Target path does not exist: {target_path}"],
        }

    if not is_mypy_available():
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {"total_findings": 0, "by_severity": {}, "by_code": {}},
            "errors": ["Mypy is not installed or not available in the environment."],
        }

    mypy_exec = shutil.which("mypy")
    if mypy_exec:
        cmd = [
            mypy_exec,
            "--show-error-codes",
            "--no-error-summary",
            "--hide-error-context",
            str(path),
        ]
    else:
        cmd = [
            sys.executable,
            "-m",
            "mypy",
            "--show-error-codes",
            "--no-error-summary",
            "--hide-error-context",
            str(path),
        ]

    if config_file:
        cmd.extend(["--config-file", str(config_file)])
    if extra_args:
        cmd.extend(extra_args)

    logger.debug("Executing mypy command: %s", cmd)

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=180,
        )
    except FileNotFoundError:
        logger.error("Mypy is not installed or not in PATH.")
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {"total_findings": 0, "by_severity": {}, "by_code": {}},
            "errors": ["Mypy executable not found in PATH or Python environment."],
        }
    except subprocess.TimeoutExpired:
        logger.error("Mypy timed out after 180s on %s", target_path)
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_severity": {}, "by_code": {}},
            "errors": ["Mypy execution timed out after 180s."],
        }
    except Exception as exc:
        logger.error("Unexpected error running mypy: %s", exc)
        return {
            "status": "error",
            "findings": [],
            "summary": {"total_findings": 0, "by_severity": {}, "by_code": {}},
            "errors": [f"Unexpected error running mypy: {exc}"],
        }

    findings: List[Dict[str, Any]] = []
    errors: List[str] = []
    by_severity: Dict[str, int] = {}
    by_code: Dict[str, int] = {}

    if proc.stderr.strip():
        errors.append(proc.stderr.strip())

    lines = proc.stdout.splitlines()
    for line in lines:
        line_clean = line.strip()
        if not line_clean:
            continue

        match = MYPY_LINE_PATTERN.match(line_clean)
        if match:
            item_file = match.group("file").strip()
            item_line = int(match.group("line"))
            item_col = int(match.group("col")) if match.group("col") else 0
            severity = match.group("severity").lower()
            message = match.group("message").strip()
            code = match.group("code") or "general"

            findings.append(
                {
                    "file": item_file,
                    "line": item_line,
                    "column": item_col,
                    "severity": severity,
                    "message": message,
                    "error_code": code,
                }
            )

            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_code[code] = by_code.get(code, 0) + 1
        else:
            # Check for non-standard fatal error messages from mypy
            if "error:" in line_clean.lower() and not line_clean.startswith("Success:"):
                errors.append(line_clean)

    # Determine status:
    # returncode 0 = clean or notes only
    # returncode 1 = type checking errors found (normal lint failure)
    # returncode 2 = fatal error / syntax / usage error
    if proc.returncode in (0, 1):
        status = "success"
    else:
        # If we still parsed findings, mark success with warnings, else error
        status = "success" if findings else "error"

    return {
        "status": status,
        "findings": findings,
        "summary": {
            "total_findings": len(findings),
            "by_severity": by_severity,
            "by_code": by_code,
        },
        "errors": errors,
    }
