"""
Integration tests for the CI/CD prediction module.

Tests data loading, preprocessing, leakage prevention,
and inference pipeline.
"""

import os
import sys
import pytest
import numpy as np

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))


class TestCICDDataLoader:
    """Tests for the CI/CD prediction data loader."""

    def test_load_dataset_exists(self):
        """Test that the TravisTorrent dataset file exists."""
        data_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'travistorrent',
            'travistorrent_sample_synthetic.csv'
        )
        assert os.path.exists(data_path), "TravisTorrent dataset file not found"

    def test_load_dataset_has_required_columns(self):
        """Test that the dataset has required columns."""
        import pandas as pd
        data_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'travistorrent',
            'travistorrent_sample_synthetic.csv'
        )
        df = pd.read_csv(data_path)
        required_cols = ['tr_status', 'gh_lang']
        for col in required_cols:
            assert col in df.columns, f"Missing required column: {col}"

    def test_dataset_has_python_projects(self):
        """Test that dataset contains Python project records."""
        import pandas as pd
        data_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'travistorrent',
            'travistorrent_sample_synthetic.csv'
        )
        df = pd.read_csv(data_path)
        if 'gh_lang' in df.columns:
            python_count = len(df[df['gh_lang'].str.lower() == 'python'])
            assert python_count > 0, "No Python project records found"

    def test_target_label_values(self):
        """Test that tr_status has expected values."""
        import pandas as pd
        data_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'data', 'travistorrent',
            'travistorrent_sample_synthetic.csv'
        )
        df = pd.read_csv(data_path)
        valid_statuses = {'passed', 'failed', 'errored'}
        actual_statuses = set(df['tr_status'].str.lower().unique())
        assert actual_statuses.issubset(valid_statuses), \
            f"Unexpected tr_status values: {actual_statuses - valid_statuses}"


class TestCICDLeakagePrevention:
    """Tests to verify no data leakage in CI/CD prediction."""

    def test_post_execution_columns_not_in_features(self):
        """Verify that post-execution columns are not used as features."""
        try:
            from ml.cicd_prediction.preprocessing import CICDDataPreprocessor
            preprocessor = CICDDataPreprocessor()

            # Post-execution columns that must NEVER be features
            leakage_cols = {
                'tr_log_num_tests_ok', 'tr_log_num_tests_failed',
                'tr_log_num_tests_run', 'tr_log_num_tests_skipped',
                'tr_log_testduration', 'tr_log_buildduration',
                'tr_status',  # target label
            }

            if hasattr(preprocessor, 'feature_columns'):
                feature_cols = set(preprocessor.feature_columns)
                intersection = feature_cols & leakage_cols
                assert len(intersection) == 0, \
                    f"Leakage detected! Post-execution columns in features: {intersection}"
        except ImportError:
            pytest.skip("CI/CD prediction module not available")


class TestCICDInference:
    """Tests for CI/CD prediction inference."""

    def test_model_artifacts_exist(self):
        """Test that trained model artifacts exist."""
        models_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'cicd'
        )
        assert os.path.exists(models_dir), "CI/CD models directory not found"

        # Check for at least one model file
        model_files = [f for f in os.listdir(models_dir) if f.endswith('.joblib')]
        assert len(model_files) > 0, "No model artifacts found"

    def test_feature_schema_exists(self):
        """Test that feature schema file exists."""
        schema_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'cicd',
            'feature_schema.json'
        )
        assert os.path.exists(schema_path), "Feature schema not found"

    def test_evaluation_report_exists(self):
        """Test that evaluation report exists."""
        report_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'cicd',
            'evaluation_report.json'
        )
        assert os.path.exists(report_path), "Evaluation report not found"

    def test_inference_returns_valid_prediction(self):
        """Test that inference returns valid prediction format."""
        try:
            from ml.cicd_prediction.inference import CICDFailurePredictor
            predictor = CICDFailurePredictor()

            if predictor.model is None:
                pytest.skip("CI/CD predictor model not loaded")

            # Create sample features
            sample_features = {
                'git_diff_src_churn': 50,
                'git_diff_test_churn': 10,
                'gh_num_commits_in_push': 3,
                'gh_files_added': 2,
                'gh_files_modified': 5,
                'gh_files_deleted': 1,
            }

            result = predictor.predict(sample_features)
            # Result should be a dataclass or dict-like with prediction info
            assert result is not None
            has_prediction = (
                hasattr(result, 'predicted_failure') or
                hasattr(result, 'failure_probability') or
                (isinstance(result, dict) and ('probability' in result or 'prediction' in result))
            )
            assert has_prediction, f"Result lacks prediction fields: {result}"
        except ImportError:
            pytest.skip("CI/CD prediction module not available")


class TestCICDEvaluation:
    """Tests for CI/CD model evaluation results."""

    def test_evaluation_metrics_are_valid(self):
        """Test that evaluation metrics are within valid ranges."""
        import json
        report_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'models', 'cicd',
            'evaluation_report.json'
        )
        if not os.path.exists(report_path):
            pytest.skip("Evaluation report not found")

        with open(report_path) as f:
            report = json.load(f)

        # Handle both list and dict formats
        if isinstance(report, list):
            items = report
        elif isinstance(report, dict):
            items = list(report.values())
        else:
            pytest.fail(f"Unexpected report format: {type(report)}")

        # Check that at least some metrics exist
        assert len(items) > 0, "Evaluation report is empty"

        # Check metric values are in valid range
        metric_names = ['precision', 'recall', 'f1_score', 'f1', 'roc_auc', 'pr_auc']
        for item in items:
            if isinstance(item, dict):
                for metric in metric_names:
                    if metric in item:
                        val = item[metric]
                        if isinstance(val, (int, float)):
                            assert 0 <= val <= 1, \
                                f"{metric} = {val} is outside [0, 1]"
