"""Bandit security analysis integration.

Invokes Bandit via subprocess, parses JSON formatted security findings,
summarizes issues by severity (LOW/MEDIUM/HIGH) and confidence,
and handles tool unavailability and errors.
"""

import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)


def is_bandit_available() -> bool:
    """Check if bandit is installed and available."""
    if shutil.which("bandit"):
        return True
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "bandit", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def run_bandit(
    target_path: Union[str, Path],
    config_file: Optional[Union[str, Path]] = None,
    severity_level: Optional[str] = None,
    confidence_level: Optional[str] = None,
    extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run Bandit security analyzer on a target path and return parsed findings.

    Args:
        target_path: File or directory path to analyze.
        config_file: Optional path to bandit configuration file.
        severity_level: Optional filter for severity ('low', 'medium', 'high').
        confidence_level: Optional filter for confidence ('low', 'medium', 'high').
        extra_args: Optional list of additional command line flags.

    Returns:
        Structured dictionary containing findings, counts, and status.
    """
    path = Path(target_path)
    if not path.exists():
        return {
            "status": "error",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": [f"Target path does not exist: {target_path}"],
        }

    if not is_bandit_available():
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": ["Bandit is not installed or not available in the environment."],
        }

    bandit_exec = shutil.which("bandit")
    default_excludes = "*/tests/data/*,*/tests/fixtures/*,*/site-packages/*,*/.venv/*"
    if bandit_exec:
        cmd = [bandit_exec, "-r", str(path), "-f", "json", "-q", "--exclude", default_excludes]
    else:
        cmd = [sys.executable, "-m", "bandit", "-r", str(path), "-f", "json", "-q", "--exclude", default_excludes]

    if config_file:
        cmd.extend(["-c", str(config_file)])
    if severity_level:
        lvl = severity_level.lower()
        if lvl == "low":
            cmd.append("-l")
        elif lvl == "medium":
            cmd.append("-ll")
        elif lvl == "high":
            cmd.append("-lll")
    if confidence_level:
        conf = confidence_level.lower()
        if conf == "low":
            cmd.append("-i")
        elif conf == "medium":
            cmd.append("-ii")
        elif conf == "high":
            cmd.append("-iii")
    if extra_args:
        cmd.extend(extra_args)

    logger.debug("Executing bandit command: %s", cmd)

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
        logger.error("Bandit is not installed or not in PATH.")
        return {
            "status": "unavailable",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": ["Bandit executable not found in PATH or Python environment."],
        }
    except subprocess.TimeoutExpired:
        logger.error("Bandit timed out after 180s on %s", target_path)
        return {
            "status": "error",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": ["Bandit execution timed out after 180s."],
        }
    except Exception as exc:
        logger.error("Unexpected error running bandit: %s", exc)
        return {
            "status": "error",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": [f"Unexpected error running bandit: {exc}"],
        }

    raw_output = proc.stdout.strip()
    errors: List[str] = []
    if proc.stderr.strip():
        errors.append(proc.stderr.strip())

    if not raw_output:
        # Exit code 0 with empty stdout means clean
        if proc.returncode == 0:
            return {
                "status": "success",
                "findings": [],
                "summary": {
                    "total_findings": 0,
                    "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                    "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                    "by_test_id": {},
                },
                "errors": errors,
            }
        else:
            return {
                "status": "error",
                "findings": [],
                "summary": {
                    "total_findings": 0,
                    "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                    "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                    "by_test_id": {},
                },
                "errors": errors or [f"Bandit failed with exit code {proc.returncode}"],
            }

    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError as jde:
        logger.error("Failed to parse Bandit JSON output: %s", jde)
        return {
            "status": "error",
            "findings": [],
            "summary": {
                "total_findings": 0,
                "by_severity": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_confidence": {"LOW": 0, "MEDIUM": 0, "HIGH": 0},
                "by_test_id": {},
            },
            "errors": [f"Failed to parse Bandit JSON output: {jde}", raw_output[:500]],
        }

    # Extract internal errors reported by bandit
    if "errors" in data and data["errors"]:
        for err in data["errors"]:
            errors.append(str(err))

    results = data.get("results", [])
    findings: List[Dict[str, Any]] = []
    by_severity: Dict[str, int] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    by_confidence: Dict[str, int] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    by_test_id: Dict[str, int] = {}

    for res in results:
        sev = str(res.get("issue_severity", "UNDEFINED")).upper()
        conf = str(res.get("issue_confidence", "UNDEFINED")).upper()
        test_id = str(res.get("test_id", "UNKNOWN"))

        entry = {
            "rule_id": test_id,
            "test_name": res.get("test_name", ""),
            "severity": sev,
            "confidence": conf,
            "message": res.get("issue_text", ""),
            "file": res.get("filename", ""),
            "line": res.get("line_number", 0),
            "line_range": res.get("line_range", []),
            "code": res.get("code", "").strip(),
            "more_info": res.get("more_info", ""),
            "cwe": res.get("issue_cwe", {}),
        }
        findings.append(entry)

        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_confidence[conf] = by_confidence.get(conf, 0) + 1
        by_test_id[test_id] = by_test_id.get(test_id, 0) + 1

    return {
        "status": "success",
        "findings": findings,
        "summary": {
            "total_findings": len(findings),
            "by_severity": by_severity,
            "by_confidence": by_confidence,
            "by_test_id": by_test_id,
        },
        "errors": errors,
    }
