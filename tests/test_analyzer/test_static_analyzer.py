"""Unit and integration tests for the static analysis engine using standard unittest."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from analyzer.ast_analyzer import analyze_file as analyze_ast_file, analyze_directory as analyze_ast_dir
from analyzer.bandit_analyzer import run_bandit
from analyzer.git_analyzer import is_test_file, analyze_git, compare_revisions
from analyzer.metrics import analyze_file_metrics, analyze_directory_metrics
from analyzer.mypy_analyzer import run_mypy, MYPY_LINE_PATTERN
from analyzer.report import generate_report, export_report_to_json
from analyzer.ruff_analyzer import run_ruff, _get_category_for_code, _get_severity_for_code


class TestStaticAnalyzer(unittest.TestCase):

    def test_ast_analyzer_valid_code(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code_file = Path(tmp_dir) / "valid.py"
            code_file.write_text(
                "def foo(a: int) -> int:\n"
                "    if a > 0:\n"
                "        return a\n"
                "    return -a\n\n"
                "class Bar:\n"
                "    def baz(self):\n"
                "        pass\n",
                encoding="utf-8",
            )
            res = analyze_ast_file(code_file)
            self.assertEqual(res["status"], "success")
            self.assertEqual(len(res["functions"]), 2)
            self.assertEqual(len(res["classes"]), 1)
            self.assertGreaterEqual(res["structural_features"]["branch_count"], 1)
            self.assertGreaterEqual(res["structural_features"]["max_nesting_depth"], 1)

    def test_ast_analyzer_syntax_error(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_file = Path(tmp_dir) / "broken.py"
            bad_file.write_text("def broken(\n", encoding="utf-8")
            res = analyze_ast_file(bad_file)
            self.assertEqual(res["status"], "error")
            self.assertIsNotNone(res["syntax_error"])
            self.assertIn("line", res["syntax_error"])

    def test_test_file_pattern_matching(self):
        self.assertTrue(is_test_file("tests/test_service.py"))
        self.assertTrue(is_test_file("src/tests/sub/util.py"))
        self.assertTrue(is_test_file("test_main.py"))
        self.assertTrue(is_test_file("calculator_test.py"))
        self.assertFalse(is_test_file("src/module/calculator.py"))

    def test_metrics_calculation(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code_file = Path(tmp_dir) / "sample.py"
            code_file.write_text(
                "# Comment\n"
                "def compute(n):\n"
                "    if n <= 1:\n"
                "        return 1\n"
                "    return n * compute(n - 1)\n",
                encoding="utf-8",
            )
            res = analyze_file_metrics(code_file)
            self.assertEqual(res["loc"], 5)
            self.assertEqual(res["comments"], 1)
            self.assertEqual(res["function_count"], 1)
            self.assertGreaterEqual(res["complexity"]["max"], 2)

    def test_mypy_regex_parsing(self):
        sample_line = "sample_project/main.py:85: error: Incompatible types in assignment [assignment]"
        match = MYPY_LINE_PATTERN.match(sample_line)
        self.assertIsNotNone(match)
        self.assertEqual(match.group("file"), "sample_project/main.py")
        self.assertEqual(match.group("line"), "85")
        self.assertEqual(match.group("severity"), "error")
        self.assertIn("Incompatible types", match.group("message"))
        self.assertEqual(match.group("code"), "assignment")

    def test_mypy_note_lines_folded_into_parent_finding(self):
        from analyzer.mypy_analyzer import parse_mypy_lines

        stdout_lines = [
            'users.py:3: error: No overload variant of "__getitem__" of "list" matches argument type "str"  [call-overload]',
            "users.py:3: note: Possible overload variants:",
            "users.py:3: note:     def __getitem__(self, SupportsIndex, /) -> int",
            "users.py:3: note:     def __getitem__(self, slice[SupportsIndex | None, SupportsIndex | None, SupportsIndex | None], /) -> list",
            'calculator.py:3: error: Incompatible return value type (got "float", expected "int")  [return-value]',
        ]
        findings, errors, by_severity, by_code = parse_mypy_lines(stdout_lines)
        self.assertEqual(errors, [])
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0]["file"], "users.py")
        self.assertEqual(len(findings[0]["notes"]), 3)
        self.assertEqual(findings[1]["file"], "calculator.py")
        self.assertEqual(by_severity, {"error": 2})
        self.assertEqual(by_code, {"call-overload": 1, "return-value": 1})

    def test_ruff_categorization(self):
        self.assertEqual(_get_category_for_code("E501"), "pycodestyle-Error")
        self.assertEqual(_get_category_for_code("W292"), "pycodestyle-Warning")
        self.assertEqual(_get_category_for_code("F401"), "Pyflakes")
        self.assertEqual(_get_category_for_code("B006"), "flake8-bugbear")
        self.assertEqual(_get_severity_for_code("E501"), "error")
        self.assertEqual(_get_severity_for_code("W503"), "warning")

    @patch("analyzer.ruff_analyzer.subprocess.run")
    @patch("analyzer.ruff_analyzer.is_ruff_available", return_value=True)
    def test_ruff_analyzer_mock_output(self, mock_avail, mock_run):
        with tempfile.TemporaryDirectory() as tmp_dir:
            dummy_file = Path(tmp_dir) / "foo.py"
            dummy_file.write_text("import sys\n", encoding="utf-8")

            mock_run.return_value = MagicMock(
                returncode=1,
                stdout=json.dumps([
                    {
                        "code": "F401",
                        "message": "`sys` imported but unused",
                        "filename": str(dummy_file),
                        "location": {"row": 1, "column": 1},
                        "end_location": {"row": 1, "column": 11},
                        "fix": None,
                    }
                ]),
                stderr="",
            )

            res = run_ruff(dummy_file)
            self.assertEqual(res["status"], "success")
            self.assertEqual(len(res["findings"]), 1)
            self.assertEqual(res["summary"]["total_findings"], 1)
            self.assertEqual(res["findings"][0]["rule_id"], "F401")
            self.assertEqual(res["findings"][0]["category"], "Pyflakes")

    @patch("analyzer.bandit_analyzer.subprocess.run")
    @patch("analyzer.bandit_analyzer.is_bandit_available", return_value=True)
    def test_bandit_analyzer_mock_output(self, mock_avail, mock_run):
        with tempfile.TemporaryDirectory() as tmp_dir:
            dummy_file = Path(tmp_dir) / "sec.py"
            dummy_file.write_text("import os\n", encoding="utf-8")

            mock_run.return_value = MagicMock(
                returncode=1,
                stdout=json.dumps({
                    "results": [
                        {
                            "test_id": "B605",
                            "test_name": "start_process_with_a_shell",
                            "issue_severity": "HIGH",
                            "issue_confidence": "HIGH",
                            "issue_text": "Starting a process with a shell: Seems like a bad idea.",
                            "filename": str(dummy_file),
                            "line_number": 2,
                            "code": "os.system('ls')",
                        }
                    ],
                    "errors": [],
                }),
                stderr="",
            )

            res = run_bandit(dummy_file)
            self.assertEqual(res["status"], "success")
            self.assertEqual(len(res["findings"]), 1)
            self.assertEqual(res["summary"]["by_severity"]["HIGH"], 1)

    def test_generate_report_directory(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir) / "proj"
            p.mkdir()
            (p / "main.py").write_text("x = 1\n", encoding="utf-8")

            report = generate_report(p)
            self.assertEqual(report["metadata"]["project_name"], "proj")
            self.assertIn("tool_status", report)
            self.assertIn("summary", report)
            self.assertIn("metrics", report)
            self.assertEqual(report["summary"]["python_files_count"], 1)


if __name__ == "__main__":
    unittest.main()
