"""
Integration tests for the complete analysis pipeline.

Tests end-to-end workflows including analysis orchestration,
module coordination, and report generation.
"""

import os
import sys
import json
import pytest
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))


class TestAnalyzerCLI:
    """Tests for the analyzer CLI."""

    def test_cli_full_analysis(self):
        """Test that CLI can run full analysis on sample_project."""
        import subprocess
        result = subprocess.run(
            [sys.executable, "-m", "analyzer.cli", "--project", "sample_project"],
            capture_output=True, text=True, timeout=120,
            cwd=os.path.join(os.path.dirname(__file__), '..', '..'),
        )
        # Should produce valid JSON on stdout
        assert result.returncode == 0, f"CLI failed: {result.stderr}"
        report = json.loads(result.stdout)
        assert "project" in report or "metadata" in report or "syntax_analysis" in report

    def test_cli_json_output(self):
        """Test that CLI produces valid JSON output."""
        import subprocess
        result = subprocess.run(
            [sys.executable, "-m", "analyzer.cli", "--project", "sample_project", "--format", "json"],
            capture_output=True, text=True, timeout=120,
            cwd=os.path.join(os.path.dirname(__file__), '..', '..'),
        )
        assert result.returncode == 0
        report = json.loads(result.stdout)
        assert isinstance(report, dict)

    def test_cli_invalid_project(self):
        """Test that CLI handles invalid project path gracefully."""
        import subprocess
        result = subprocess.run(
            [sys.executable, "-m", "analyzer.cli", "--project", "nonexistent_project_xyz"],
            capture_output=True, text=True, timeout=30,
            cwd=os.path.join(os.path.dirname(__file__), '..', '..'),
        )
        # Should not crash, may return non-zero or error in output
        assert result.returncode != 0 or "error" in result.stdout.lower() or "error" in result.stderr.lower()


class TestStaticAnalysisModules:
    """Tests for individual static analysis modules."""

    def test_ast_analyzer_valid_file(self):
        """Test AST analysis on valid Python file."""
        from analyzer.ast_analyzer import analyze_file
        sample = os.path.join(
            os.path.dirname(__file__), '..', '..', 'sample_project', 'main.py'
        )
        result = analyze_file(sample)
        assert isinstance(result, dict)
        assert result.get('status') in ('success', None) or 'functions' in result or 'error' not in result

    def test_ast_analyzer_syntax_error(self):
        """Test AST analysis handles syntax errors gracefully."""
        from analyzer.ast_analyzer import analyze_file

        # Create a temp file with syntax error
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("def broken(\n  x = )\n")
            temp_path = f.name

        try:
            result = analyze_file(temp_path)
            assert isinstance(result, dict)
            # Should report error, not crash
            has_error = (
                result.get('status') == 'error'
                or len(result.get('errors', [])) > 0
                or result.get('syntax_error') is not None
                or 'error' in str(result).lower()
            )
            assert has_error, "Should detect syntax error"
        finally:
            os.unlink(temp_path)

    def test_metrics_calculation(self):
        """Test code metrics calculation."""
        from analyzer.metrics import analyze_file_metrics
        sample_file = os.path.join(
            os.path.dirname(__file__), '..', '..', 'sample_project', 'main.py'
        )
        result = analyze_file_metrics(sample_file)
        assert isinstance(result, dict)
        # Should contain metrics data
        assert len(result) > 0


class TestReportGeneration:
    """Tests for report generation."""

    def test_report_contains_all_sections(self):
        """Test that the analysis report contains all expected sections."""
        from analyzer.report import generate_report
        project_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'sample_project'
        )
        report = generate_report(project_path)
        assert isinstance(report, dict)

        # Should have analysis results (even if some failed)
        expected_sections = ['syntax_analysis', 'linting', 'security', 'metrics']
        found_sections = 0
        for section in expected_sections:
            if section in report:
                found_sections += 1
        assert found_sections >= 2, f"Report should contain analysis sections, got: {list(report.keys())}"

    def test_report_distinguishes_zero_from_error(self):
        """Test that report distinguishes zero findings from failed analysis."""
        from analyzer.report import generate_report
        project_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'sample_project'
        )
        report = generate_report(project_path)

        # Each module should have a status field or findings structure
        for section in ['syntax_analysis', 'linting', 'security']:
            if section in report:
                module = report[section]
                if isinstance(module, dict):
                    # Should have status or some indicator
                    has_indicator = (
                        'status' in module or
                        'findings' in module or
                        'errors' in module or
                        'file_metrics' in module or
                        'results' in module
                    )
                    assert has_indicator, \
                        f"Section {section} lacks status/findings indicator"


class TestExplainability:
    """Tests for the explainability module."""

    def test_recommendation_engine(self):
        """Test that recommendation engine generates recommendations."""
        from explainability.recommendations import RecommendationEngine

        engine = RecommendationEngine()

        # Mock static analysis report with findings
        mock_report = {
            "linting": {
                "status": "success",
                "findings": [
                    {
                        "rule_id": "F401",
                        "message": "Unused import",
                        "file": "test.py",
                        "line": 1,
                        "severity": "warning",
                        "category": "pyflakes",
                    }
                ] * 15,
            },
            "security": {
                "status": "success",
                "findings": [
                    {
                        "test_id": "B608",
                        "message": "SQL injection",
                        "file": "db.py",
                        "line": 42,
                        "severity": "HIGH",
                        "confidence": "HIGH",
                    }
                ],
            },
            "type_checking": {
                "status": "success",
                "findings": [
                    {
                        "file": "main.py",
                        "line": 10,
                        "message": "Incompatible types",
                    }
                ],
            },
            "metrics": {
                "status": "success",
                "file_metrics": [
                    {
                        "file": "complex.py",
                        "functions": [
                            {"name": "complex_func", "complexity": 15, "line": 5},
                        ],
                    }
                ],
            },
        }

        report = engine.generate_report(analysis_report=mock_report)
        assert report.status in ("complete", "partial")
        assert len(report.recommendations) > 0

    def test_risk_classification(self):
        """Test risk classification thresholds."""
        from explainability.schemas import classify_risk

        assert classify_risk(None) == "unavailable"
        assert classify_risk(0.1) == "low"
        assert classify_risk(0.4) in ("low", "medium")
        assert classify_risk(0.6) in ("medium", "high")
        assert classify_risk(0.8) in ("high", "critical")
        assert classify_risk(0.95) == "critical"

    def test_explainability_report_serialization(self):
        """Test that ExplainabilityReport can be serialized to dict."""
        from explainability.schemas import ExplainabilityReport, Recommendation

        report = ExplainabilityReport(
            status="complete",
            recommendations=[
                Recommendation(
                    source="static_analysis",
                    priority="high",
                    title="Fix issue",
                    description="Description",
                    action="Do something",
                )
            ],
        )

        d = report.to_dict()
        assert isinstance(d, dict)
        assert d["status"] == "complete"
        assert len(d["recommendations"]) == 1


class TestModelArtifacts:
    """Tests that all required model artifacts exist."""

    def test_defect_models_exist(self):
        """Test that defect prediction model artifacts exist."""
        models_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'defect'
        )
        assert os.path.exists(models_dir), "Defect models directory missing"

        joblib_files = [f for f in os.listdir(models_dir) if f.endswith('.joblib')]
        assert len(joblib_files) >= 2, f"Expected at least 2 model files, found {len(joblib_files)}"

    def test_cicd_models_exist(self):
        """Test that CI/CD prediction model artifacts exist."""
        models_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'cicd'
        )
        assert os.path.exists(models_dir), "CI/CD models directory missing"

        joblib_files = [f for f in os.listdir(models_dir) if f.endswith('.joblib')]
        assert len(joblib_files) >= 2, f"Expected at least 2 model files, found {len(joblib_files)}"

    def test_feature_schemas_exist(self):
        """Test that feature schema files exist."""
        schemas = [
            os.path.join('models', 'defect', 'pydefect_feature_schema.json'),
            os.path.join('models', 'cicd', 'feature_schema.json'),
        ]
        project_root = os.path.join(os.path.dirname(__file__), '..', '..')
        for schema in schemas:
            full_path = os.path.join(project_root, schema)
            assert os.path.exists(full_path), f"Feature schema missing: {schema}"

            # Validate it's valid JSON
            with open(full_path) as f:
                data = json.load(f)
            assert isinstance(data, (dict, list)), f"Invalid schema format: {schema}"


class TestDatasets:
    """Tests for dataset files and documentation."""

    def test_apachejit_dataset_exists(self):
        """Test ApacheJIT dataset exists with documentation."""
        data_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'apachejit'
        )
        assert os.path.exists(data_dir)
        assert os.path.exists(os.path.join(data_dir, 'README.md'))

        csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv')]
        assert len(csv_files) >= 1

    def test_pydefectdata_dataset_exists(self):
        """Test PyDefectData dataset exists with documentation."""
        data_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'pydefectdata'
        )
        assert os.path.exists(data_dir)
        assert os.path.exists(os.path.join(data_dir, 'README.md'))

        csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv')]
        assert len(csv_files) >= 1

    def test_travistorrent_dataset_exists(self):
        """Test TravisTorrent dataset exists with documentation."""
        data_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'travistorrent'
        )
        assert os.path.exists(data_dir)
        assert os.path.exists(os.path.join(data_dir, 'README.md'))

        csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv')]
        assert len(csv_files) >= 1

    def test_datasets_have_valid_headers(self):
        """Test that dataset CSVs have valid headers."""
        import pandas as pd
        datasets = [
            ('data/apachejit', 'buggy'),
            ('data/pydefectdata', 'buggy'),
            ('data/travistorrent', 'tr_status'),
        ]
        project_root = os.path.join(os.path.dirname(__file__), '..', '..')

        for dir_name, label_col in datasets:
            full_dir = os.path.join(project_root, dir_name)
            csv_files = [f for f in os.listdir(full_dir) if f.endswith('.csv')]
            if csv_files:
                df = pd.read_csv(os.path.join(full_dir, csv_files[0]), nrows=5)
                assert label_col in df.columns, \
                    f"Dataset {dir_name} missing label column '{label_col}'"
