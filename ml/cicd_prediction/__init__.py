"""
CI/CD Failure Prediction Package.
ML-based system for predicting build/CI failures prior to build execution.
"""

from ml.cicd_prediction.data_loader import (
    TravisTorrentDataLoader,
    load_travistorrent,
    LEAKAGE_COLUMNS,
    CANDIDATE_FEATURE_COLUMNS,
)
from ml.cicd_prediction.preprocessing import (
    CICDDataPreprocessor,
    compute_historical_features,
    temporal_train_test_split,
)
from ml.cicd_prediction.train import run_pipeline, train_models
from ml.cicd_prediction.evaluate import (
    ModelMetrics,
    compute_metrics,
    evaluate_models_on_dataset,
    save_evaluation_report,
)
from ml.cicd_prediction.inference import (
    CICDFailurePredictor,
    CICDPredictionResult,
    predict_build_risk,
)
from ml.cicd_prediction.feature_extraction import (
    CICDFeatureExtractor,
    BuildHistoryTracker,
    HistoricalCIMetadata,
    fetch_github_actions_history,
    parse_github_owner_repo,
)

__all__ = [
    "TravisTorrentDataLoader",
    "load_travistorrent",
    "LEAKAGE_COLUMNS",
    "CANDIDATE_FEATURE_COLUMNS",
    "CICDDataPreprocessor",
    "compute_historical_features",
    "temporal_train_test_split",
    "run_pipeline",
    "train_models",
    "ModelMetrics",
    "compute_metrics",
    "evaluate_models_on_dataset",
    "save_evaluation_report",
    "CICDFailurePredictor",
    "CICDPredictionResult",
    "predict_build_risk",
    "CICDFeatureExtractor",
    "BuildHistoryTracker",
    "HistoricalCIMetadata",
    "fetch_github_actions_history",
    "parse_github_owner_repo",
]

__version__ = "1.0.0"
