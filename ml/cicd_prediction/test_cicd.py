"""
End-to-End Test Suite for CI/CD Failure Prediction Package.
"""

from __future__ import annotations

import logging
from pathlib import Path
import numpy as np
import pandas as pd

from ml.cicd_prediction.data_loader import (
    CANDIDATE_FEATURE_COLUMNS,
    LEAKAGE_COLUMNS,
    TravisTorrentDataLoader,
    load_travistorrent,
)
from ml.cicd_prediction.feature_extraction import (
    BuildHistoryTracker,
    CICDFeatureExtractor,
)
from ml.cicd_prediction.preprocessing import (
    CICDDataPreprocessor,
    compute_historical_features,
    temporal_train_test_split,
)
from ml.cicd_prediction.train import run_pipeline
from ml.cicd_prediction.inference import CICDFailurePredictor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_cicd")


def test_data_loader() -> None:
    logger.info("Testing TravisTorrent DataLoader...")
    df, meta = load_travistorrent()
    assert len(df) > 0, "DataFrame should not be empty"
    assert "is_failed" in df.columns, "is_failed binary target must be created"
    assert set(df["is_failed"].unique()).issubset({0, 1}), "is_failed must be binary {0, 1}"
    assert meta.total_records == len(df), "Metadata count should match df length"
    assert meta.failure_rate > 0.0, "Failure rate should be positive"
    assert meta.python_count > 0, "Python projects should be present"
    assert len(meta.detected_leakage_columns) > 0, "Leakage columns should be detected"
    logger.info(" DataLoader test passed successfully.")


def test_leakage_prevention() -> None:
    logger.info("Testing Leakage Prevention in Preprocessing...")
    df, _ = load_travistorrent()
    train_df, test_df = temporal_train_test_split(df, test_size=0.2)
    preprocessor = CICDDataPreprocessor()
    X_train = preprocessor.fit_transform(train_df)

    # Check that none of the leakage column names are in preprocessor.feature_names_
    for col in LEAKAGE_COLUMNS:
        assert col not in preprocessor.feature_names_, f"Leakage column {col} found in feature names!"

    assert X_train.shape[1] == len(preprocessor.feature_names_), "Feature count mismatch"
    assert not np.isnan(X_train).any(), "NaN found in transformed feature matrix"
    logger.info(" Leakage Prevention test passed successfully.")


def test_historical_features_causality() -> None:
    logger.info("Testing Historical Features Temporal Causality...")
    sample_data = pd.DataFrame([
        {"gh_project_name": "repoA", "gh_build_started_at": "2023-01-01 10:00:00", "is_failed": 0},
        {"gh_project_name": "repoA", "gh_build_started_at": "2023-01-01 12:00:00", "is_failed": 1},
        {"gh_project_name": "repoA", "gh_build_started_at": "2023-01-01 14:00:00", "is_failed": 1},
        {"gh_project_name": "repoA", "gh_build_started_at": "2023-01-01 16:00:00", "is_failed": 0},
    ])
    result = compute_historical_features(sample_data)
    # First build has no history
    assert result.loc[0, "prev_build_failed"] == 0
    assert result.loc[0, "consecutive_failures"] == 0
    # Second build: previous was pass (0)
    assert result.loc[1, "prev_build_failed"] == 0
    assert result.loc[1, "consecutive_failures"] == 0
    # Third build: previous was fail (1)
    assert result.loc[2, "prev_build_failed"] == 1
    assert result.loc[2, "consecutive_failures"] == 1
    # Fourth build: previous was fail (1) and streak was 2
    assert result.loc[3, "prev_build_failed"] == 1
    assert result.loc[3, "consecutive_failures"] == 2
    logger.info(" Historical Features Causality test passed successfully.")


def test_feature_extractor() -> None:
    logger.info("Testing Feature Extractor...")
    extractor = CICDFeatureExtractor()
    git_analyzer_output = {
        "files_modified": 4,
        "files_added": 1,
        "files_deleted": 0,
        "lines_added": 80,
        "lines_deleted": 20,
        "test_lines_added": 30,
        "test_lines_deleted": 5,
        "commits_count": 2,
        "is_pull_request": True,
        "project_name": "test_org/test_repo",
    }
    features, meta = extractor.extract_from_git_analyzer_output(git_analyzer_output)
    assert features["gh_src_churn"] == 100
    assert features["gh_test_churn"] == 35
    assert features["gh_is_pr"] == 1
    assert meta["historical_ci_available"] is False  # Honest reporting for unknown repo
    assert meta["warning"] is not None
    logger.info(" Feature Extractor test passed successfully.")


def test_pipeline_and_inference() -> None:
    logger.info("Testing Training Pipeline & Inference...")
    pipeline_result = run_pipeline()
    assert "best_model_name" in pipeline_result

    predictor = CICDFailurePredictor()
    test_payload = {
        "git_diff_src_churn": 450,
        "git_diff_test_churn": 0,
        "gh_src_churn": 450,
        "gh_test_churn": 0,
        "gh_files_modified": 12,
        "gh_num_commits_in_push": 4,
        "gh_is_pr": 1,
        "prev_build_failed": 1,
        "consecutive_failures": 2,
        "recent_failure_count": 3,
    }
    result = predictor.predict(test_payload)
    assert 0.0 <= result.failure_probability <= 1.0
    assert result.risk_level in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    assert len(result.top_risk_factors) > 0
    assert result.recommendation != ""
    logger.info(" Prediction test passed. Risk: %s (Prob: %.2f)", result.risk_level, result.failure_probability)


if __name__ == "__main__":
    test_data_loader()
    test_leakage_prevention()
    test_historical_features_causality()
    test_feature_extractor()
    test_pipeline_and_inference()
    logger.info("All tests completed successfully!")
