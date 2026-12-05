"""Command-line interface for the Static Analysis Engine.

Supports invoking full project static analysis, Git revision comparison,
outputting structured JSON reports to stdout or saving them to disk.
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Optional

from analyzer.report import export_report_to_json, generate_report


def setup_logging(verbose: bool = False) -> None:
    """Configure logging to stderr to prevent corrupting stdout JSON output."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )


def create_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m analyzer.cli",
        description="Comprehensive Static Analysis Engine for Python repositories.",
    )
    parser.add_argument(
        "--project",
        "-p",
        required=True,
        type=str,
        help="Path to the Python project directory or file to analyze.",
    )
    parser.add_argument(
        "--base",
        type=str,
        default=None,
        help="Base Git revision for change and churn comparison (e.g. HEAD~1, main).",
    )
    parser.add_argument(
        "--head",
        type=str,
        default="HEAD",
        help="Head Git revision for comparison (default: HEAD).",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default=None,
        help="File path to save the generated JSON report.",
    )
    parser.add_argument(
        "--format",
        choices=["json", "summary"],
        default="json",
        help="Report output format to stdout (default: json).",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose debug logging.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI execution entrypoint.

    Args:
        argv: Command-line arguments. Defaults to sys.argv[1:].

    Returns:
        Exit code: 0 on success, non-zero on error.
    """
    parser = create_parser()
    args = parser.parse_args(argv)

    setup_logging(args.verbose)

    project_path = Path(args.project)
    if not project_path.exists():
        sys.stderr.write(f"Error: Specified project path does not exist: {args.project}\n")
        return 1

    try:
        report = generate_report(
            project_path=project_path,
            base_rev=args.base,
            head_rev=args.head,
        )
    except Exception as exc:
        sys.stderr.write(f"Fatal error during analysis: {exc}\n")
        logging.exception("Analysis failure")
        return 2

    # Check for overall failure in critical analyzers
    tool_status = report.get("tool_status", {})
    failed_tools = [tool for tool, s in tool_status.items() if s.get("status") == "error"]
    if failed_tools:
        logging.warning("One or more tools reported errors: %s", ", ".join(failed_tools))

    # Save to file if requested
    if args.output:
        try:
            export_report_to_json(report, args.output)
            sys.stderr.write(f"Report successfully saved to {args.output}\n")
        except Exception as exc:
            sys.stderr.write(f"Failed to export report to {args.output}: {exc}\n")
            return 3

    # Output to stdout
    if args.format == "json":
        json_output = json.dumps(report, indent=2, default=str)
        sys.stdout.write(json_output + "\n")
    elif args.format == "summary":
        summary = report.get("summary", {})
        sys.stdout.write("=== Static Analysis Summary ===\n")
        sys.stdout.write(f"Project: {report['metadata']['project_name']}\n")
        sys.stdout.write(f"Files Analyzed: {summary.get('python_files_count', 0)}\n")
        sys.stdout.write(f"Syntax Errors: {summary.get('syntax_errors', 0)}\n")
        sys.stdout.write(f"Lint Issues: {summary.get('lint_issues', 0)}\n")
        sys.stdout.write(f"Type Issues: {summary.get('type_issues', 0)}\n")
        sec = summary.get("security_issues", {})
        sys.stdout.write(
            f"Security Issues: {sec.get('total', 0)} (High: {sec.get('high', 0)}, Med: {sec.get('medium', 0)}, Low: {sec.get('low', 0)})\n"
        )
        metrics = summary.get("metrics", {})
        sys.stdout.write(
            f"Metrics: LOC={metrics.get('total_loc', 0)}, Max CC={metrics.get('max_complexity', 0)}, Avg CC={metrics.get('average_complexity', 0.0)}\n"
        )
        sys.stdout.write("===============================\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
