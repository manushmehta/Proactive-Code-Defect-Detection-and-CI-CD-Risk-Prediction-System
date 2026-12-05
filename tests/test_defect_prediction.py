"""Comprehensive unit tests for ML Defect Prediction components.

Tests cover:
- Common ML utility functions and metric calculations
- Dataset loading and validation for ApacheJIT and PyDefectData
- Preprocessing pipelines (imputation, scaling, schema export)
- Feature extraction from static analyzer outputs
- Inference engine and risk categorization
"""

import math
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from ml.common.utils import (
    compute_class_weights,
    compute_classification_metrics,
    load_csv,
    save_feature_schema,
    load_feature_schema,
    train_test_split_chronological,
    train_test_split_stratified,
)
from ml.defect_prediction.data_loader import (
    load_apachejit,
    load_pydefect,
    DatasetMetadata,
)
from ml.defect_prediction.preprocessing import (
    ApacheJITPreprocessor,
    PyDefectPreprocessor,
)
from ml.defect_prediction.feature_extraction import (
    compute_shannon_entropy,
    extract_features_for_apachejit,
    extract_features_for_pydefect,
)
from ml.defect_prediction.inference import (
    DefectPredictor,
    DefectPredictionResult,
)


def test_compute_classification_metrics():
    y_true = [0, 0, 0, 1, 1, 1]
    y_pred = [0, 0, 1, 1, 1, 0]
    y_prob = [0.1, 0.2, 0.6, 0.9, 0.8, 0.4]

    metrics = compute_classification_metrics(y_true, y_pred, y_prob)

    assert "accuracy" in metrics
    assert "precision" in metrics
    assert "recall" in metrics
    assert "f1" in metrics
    assert "roc_auc" in metrics
    assert "pr_auc" in metrics
    assert "fpr" in metrics
    assert "fnr" in metrics
    assert "confusion_matrix" in metrics

    cm = metrics["confusion_matrix"]
    assert cm["true_negative"] == 2
    assert cm["false_positive"] == 1
    assert cm["false_negative"] == 1
    assert cm["true_positive"] == 2


def test_compute_class_weights():
    y = [0, 0, 0, 0, 1]
    weights = compute_class_weights(y)
    assert 0 in weights and 1 in weights
    assert weights[1] > weights[0]


def test_stratified_split():
    df = pd.DataFrame({
        "f1": np.arange(100),
        "f2": np.arange(100) * 2,
        "buggy": [0] * 80 + [1] * 20,
    })
    X_train, X_test, y_train, y_test = train_test_split_stratified(
        df, target_col="buggy", test_size=0.2, random_state=42
    )
    assert len(X_train) == 80
    assert len(X_test) == 20
    assert int(y_test.sum()) == 4


def test_chronological_split():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2020-01-01", periods=10, freq="D"),
        "val": range(10),
        "target": [0] * 8 + [1] * 2,
    })
    X_train, X_test, y_train, y_test = train_test_split_chronological(
        df, time_col="timestamp", target_col="target", test_size=0.2
    )
    assert len(X_train) == 8
    assert len(X_test) == 2
    assert list(X_test["val"]) == [8, 9]


def test_load_apachejit_dataset():
    df, meta = load_apachejit()
    assert isinstance(df, pd.DataFrame)
    assert isinstance(meta, DatasetMetadata)
    assert "buggy" in df.columns
    assert meta.row_count > 0
    assert meta.feature_count == 14
    assert meta.target_column == "buggy"


def test_load_pydefect_dataset():
    df, meta = load_pydefect()
    assert isinstance(df, pd.DataFrame)
    assert isinstance(meta, DatasetMetadata)
    assert "buggy" in df.columns
    assert meta.row_count > 0
    assert meta.feature_count in (18, 24)
    assert meta.target_column == "buggy"


def test_apachejit_preprocessor():
    df, _ = load_apachejit()
    preprocessor = ApacheJITPreprocessor()
    preprocessor.fit(df)
    transformed = preprocessor.transform(df)

    assert isinstance(transformed, np.ndarray)
    assert transformed.shape[1] == len(preprocessor.FEATURE_NAMES)
    assert preprocessor.is_fitted_

    schema = preprocessor.get_feature_schema()
    assert schema["dataset"] == "ApacheJIT"
    assert "features" in schema


def test_pydefect_preprocessor():
    df, _ = load_pydefect()
    preprocessor = PyDefectPreprocessor()
    preprocessor.fit(df)
    transformed = preprocessor.transform(df)

    assert isinstance(transformed, np.ndarray)
    assert transformed.shape[1] == len(preprocessor.FEATURE_NAMES)
    assert preprocessor.is_fitted_

    schema = preprocessor.get_feature_schema()
    assert schema["dataset"] == "PyDefectData"
    assert "features" in schema


def test_shannon_entropy():
    # Single file change -> 0 entropy
    assert compute_shannon_entropy([100]) == 0.0
    # Equal distribution across 2 files -> 1.0
    assert math.isclose(compute_shannon_entropy([50, 50]), 1.0, rel_tol=1e-3)


def test_feature_extraction_pydefect():
    # Test with the structured report format that the real analyzer produces
    analyzer_out = {
        "metrics": {
            "summary": {
                "total_loc": 120,
                "total_lloc": 80,
                "total_sloc": 100,
                "total_comments": 10,
                "total_blank": 10,
                "average_complexity": 7.5,
                "max_complexity": 12.0,
                "average_maintainability_index": 55.0,
                "total_functions": 4,
                "total_classes": 1,
            },
            "files": {},
        },
        "linting": {
            "findings": [{"rule": "E501"}] * 4,  # 4 lint errors
        },
        "security": {
            "findings": [{"issue": "B101"}, {"issue": "B102"}],  # 2 security warnings
        },
        "type_checking": {
            "findings": [],
        },
        "summary": {
            "lint_issues": 4,
            "security_issues": {"total": 2},
        },
    }
    extracted = extract_features_for_pydefect(analyzer_out)
    assert extracted["loc"] == 120.0
    assert extracted["cyclomatic_complexity"] == 7.5
    assert extracted["maintainability_index"] == 55.0
    assert extracted["security_warnings"] == 2.0
    assert extracted["lint_errors"] == 4.0
    assert len(extracted) == 18


def test_feature_extraction_apachejit():
    git_out = {
        "lines_added": 80,
        "lines_deleted": 30,
        "files_changed": 4,
        "subsystems_changed": 2,
        "author_experience": 120,
        "is_fix_commit": 1,
    }
    features, warnings = extract_features_for_apachejit(git_out)
    assert features["la"] == 80.0
    assert features["ld"] == 30.0
    assert features["nf"] == 4.0
    assert features["ns"] == 2.0
    assert features["aexp"] == 120.0
    assert features["fix"] == 1.0
    assert len(warnings) > 0  # Cross-language warning present


def test_defect_predictor_pydefect():
    predictor = DefectPredictor(dataset_type="pydefect")
    sample = {
        "loc": 250,
        "cyclomatic_complexity": 9.2,
        "max_cyclomatic_complexity": 22,
        "maintainability_index": 42.0,
        "security_warnings": 3,
        "lint_errors": 8,
    }
    result = predictor.predict_single(sample)
    assert isinstance(result, DefectPredictionResult)
    assert result.dataset_type == "pydefect"
    assert result.risk_level in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    assert 0.0 <= result.defect_probability <= 1.0
    assert len(result.risk_factors) > 0


def test_defect_predictor_apachejit():
    predictor = DefectPredictor(dataset_type="apachejit")
    sample = {
        "la": 450,
        "ld": 180,
        "nf": 12,
        "entropy": 0.95,
        "aexp": 5,
    }
    result = predictor.predict_single(sample)
    assert isinstance(result, DefectPredictionResult)
    assert result.dataset_type == "apachejit"
    assert result.cross_language_warning is True
    assert 0.0 <= result.defect_probability <= 1.0
