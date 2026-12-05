"""Training pipeline for Software Defect Prediction models.

Trains separate defect prediction suites for ApacheJIT (change-level)
and PyDefectData (module/static quality):
- Models: Logistic Regression (baseline), Random Forest, and Gradient Boosting/XGBoost
- Chronological or stratified out-of-time evaluation
- Class imbalance resolution via balanced class weighting and oversampling
- Artifact persistence in `models/defect/`
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression

from ml.common.utils import (
    compute_class_weights,
    compute_classification_metrics,
    resample_data,
    save_feature_schema,
    save_model,
)
from ml.defect_prediction.data_loader import load_apachejit, load_pydefect
from ml.defect_prediction.preprocessing import (
    ApacheJITPreprocessor,
    PyDefectPreprocessor,
)

logger = logging.getLogger("ml.defect_prediction.train")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODELS_DIR = PROJECT_ROOT / "models" / "defect"


def _build_gradient_boosting_model(pos_weight: float, random_state: int = 42) -> Tuple[Any, str]:
    """Instantiate XGBoost if available, otherwise GradientBoostingClassifier."""
    try:
        from xgboost import XGBClassifier

        model = XGBClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.08,
            scale_pos_weight=max(pos_weight, 1.0),
            eval_metric="logloss",
            random_state=random_state,
        )
        return model, "XGBoost"
    except ImportError:
        logger.info("xgboost not found; using sklearn GradientBoostingClassifier.")
        model = GradientBoostingClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.08,
            random_state=random_state,
        )
        return model, "GradientBoosting"


def train_apachejit(
    output_dir: Optional[Path] = None,
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train models for ApacheJIT change-level defect prediction.

    Args:
        output_dir: Directory where trained artifacts will be saved.
        test_size: Proportion of recent data to reserve for testing.
        random_state: Seed for reproducibility.

    Returns:
        Dictionary of evaluation results across all models.
    """
    save_dir = Path(output_dir) if output_dir else DEFAULT_MODELS_DIR
    save_dir.mkdir(parents=True, exist_ok=True)

    logger.info("=== Starting ApacheJIT Training Pipeline ===")
    df, meta = load_apachejit()

    # Chronological sort on author_date to prevent future leakage
    if "author_date" in df.columns:
        df = df.sort_values(by="author_date").reset_index(drop=True)

    split_idx = int(len(df) * (1.0 - test_size))
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    preprocessor = ApacheJITPreprocessor()
    X_train_raw = train_df[preprocessor.FEATURE_NAMES]
    y_train = train_df["buggy"].values.astype(int)

    X_test_raw = test_df[preprocessor.FEATURE_NAMES]
    y_test = test_df["buggy"].values.astype(int)

    # Fit preprocessor strictly on training data
    preprocessor.fit(X_train_raw)
    X_train = preprocessor.transform(X_train_raw)
    X_test = preprocessor.transform(X_test_raw)

    # Preprocessor artifact
    preprocessor.save(save_dir / "apachejit_preprocessor.joblib")
    save_feature_schema(preprocessor.get_feature_schema(), save_dir / "apachejit_feature_schema.json")

    # Compute imbalance weight
    pos_count = int(y_train.sum())
    neg_count = len(y_train) - pos_count
    pos_weight = float(neg_count / max(pos_count, 1))

    # Model definitions
    gb_model, gb_name = _build_gradient_boosting_model(pos_weight, random_state)

    candidate_models = {
        "logistic_regression": LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            C=1.0,
            random_state=random_state,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            class_weight="balanced",
            min_samples_split=4,
            random_state=random_state,
        ),
        "gradient_boosting": gb_model,
    }

    eval_results: Dict[str, Any] = {
        "dataset": "ApacheJIT",
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "split_type": "chronological",
        "models": {},
    }

    best_model_name = ""
    best_f1 = -1.0
    best_model_obj = None

    for model_key, model in candidate_models.items():
        logger.info("Training %s for ApacheJIT...", model_key)
        model.fit(X_train, y_train)

        # Predictions
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None

        metrics = compute_classification_metrics(y_test, y_pred, y_prob)
        metrics["model_display_name"] = gb_name if model_key == "gradient_boosting" else model_key.replace("_", " ").title()

        eval_results["models"][model_key] = metrics
        logger.info(
            "ApacheJIT %s -> Precision: %.3f, Recall: %.3f, F1: %.3f, ROC-AUC: %s",
            model_key,
            metrics["precision"],
            metrics["recall"],
            metrics["f1"],
            metrics.get("roc_auc"),
        )

        # Save individual model artifact
        save_model(
            model,
            save_dir / f"apachejit_{model_key}.joblib",
            metadata={"dataset": "ApacheJIT", "model_key": model_key, "metrics": metrics},
        )

        if metrics["f1"] > best_f1:
            best_f1 = metrics["f1"]
            best_model_name = model_key
            best_model_obj = model

    # Save best model
    eval_results["best_model"] = best_model_name
    if best_model_obj is not None:
        save_model(
            best_model_obj,
            save_dir / "apachejit_best_model.joblib",
            metadata={"dataset": "ApacheJIT", "best_model": best_model_name, "best_f1": best_f1},
        )

    # Save evaluation report JSON
    with open(save_dir / "apachejit_evaluation_results.json", "w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2)

    logger.info("Saved ApacheJIT evaluation report and models to %s", save_dir.resolve())
    return eval_results


def train_pydefect(
    output_dir: Optional[Path] = None,
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train models for PyDefectData Python software defect prediction.

    Args:
        output_dir: Directory where trained artifacts will be saved.
        test_size: Proportion of recent data to reserve for testing.
        random_state: Seed for reproducibility.

    Returns:
        Dictionary of evaluation results across all models.
    """
    save_dir = Path(output_dir) if output_dir else DEFAULT_MODELS_DIR
    save_dir.mkdir(parents=True, exist_ok=True)

    logger.info("=== Starting PyDefectData Training Pipeline ===")
    df, meta = load_pydefect()

    if "timestamp" in df.columns:
        df = df.sort_values(by="timestamp").reset_index(drop=True)

    split_idx = int(len(df) * (1.0 - test_size))
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    preprocessor = PyDefectPreprocessor()
    X_train_raw = train_df[preprocessor.FEATURE_NAMES]
    y_train = train_df["buggy"].values.astype(int)

    X_test_raw = test_df[preprocessor.FEATURE_NAMES]
    y_test = test_df["buggy"].values.astype(int)

    preprocessor.fit(X_train_raw)
    X_train = preprocessor.transform(X_train_raw)
    X_test = preprocessor.transform(X_test_raw)

    preprocessor.save(save_dir / "pydefect_preprocessor.joblib")
    save_feature_schema(preprocessor.get_feature_schema(), save_dir / "pydefect_feature_schema.json")

    pos_count = int(y_train.sum())
    neg_count = len(y_train) - pos_count
    pos_weight = float(neg_count / max(pos_count, 1))

    gb_model, gb_name = _build_gradient_boosting_model(pos_weight, random_state)

    candidate_models = {
        "logistic_regression": LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            C=1.0,
            random_state=random_state,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            class_weight="balanced",
            min_samples_split=4,
            random_state=random_state,
        ),
        "gradient_boosting": gb_model,
    }

    eval_results: Dict[str, Any] = {
        "dataset": "PyDefectData",
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "split_type": "chronological",
        "models": {},
    }

    best_model_name = ""
    best_f1 = -1.0
    best_model_obj = None

    for model_key, model in candidate_models.items():
        logger.info("Training %s for PyDefectData...", model_key)
        model.fit(X_train, y_train)

        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None

        metrics = compute_classification_metrics(y_test, y_pred, y_prob)
        metrics["model_display_name"] = gb_name if model_key == "gradient_boosting" else model_key.replace("_", " ").title()

        eval_results["models"][model_key] = metrics
        logger.info(
            "PyDefect %s -> Precision: %.3f, Recall: %.3f, F1: %.3f, ROC-AUC: %s",
            model_key,
            metrics["precision"],
            metrics["recall"],
            metrics["f1"],
            metrics.get("roc_auc"),
        )

        save_model(
            model,
            save_dir / f"pydefect_{model_key}.joblib",
            metadata={"dataset": "PyDefectData", "model_key": model_key, "metrics": metrics},
        )

        if metrics["f1"] > best_f1:
            best_f1 = metrics["f1"]
            best_model_name = model_key
            best_model_obj = model

    eval_results["best_model"] = best_model_name
    if best_model_obj is not None:
        save_model(
            best_model_obj,
            save_dir / "pydefect_best_model.joblib",
            metadata={"dataset": "PyDefectData", "best_model": best_model_name, "best_f1": best_f1},
        )

    with open(save_dir / "pydefect_evaluation_results.json", "w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2)

    logger.info("Saved PyDefectData evaluation report and models to %s", save_dir.resolve())
    return eval_results


def train_all(output_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Execute training for both ApacheJIT and PyDefect pipelines.

    Produces all artifacts in models/defect/ and a unified comparison report.
    """
    save_dir = Path(output_dir) if output_dir else DEFAULT_MODELS_DIR
    save_dir.mkdir(parents=True, exist_ok=True)

    apache_res = train_apachejit(save_dir)
    py_res = train_pydefect(save_dir)

    comparison_report = {
        "apachejit": apache_res,
        "pydefect": py_res,
    }

    with open(save_dir / "model_comparison_report.json", "w", encoding="utf-8") as f:
        json.dump(comparison_report, f, indent=2)

    logger.info("Complete training finished successfully. Artifacts in %s", save_dir.resolve())
    return comparison_report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Train Software Defect Prediction ML Models")
    parser.add_argument(
        "--dataset",
        choices=["all", "apachejit", "pydefect"],
        default="all",
        help="Dataset pipeline to train",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(DEFAULT_MODELS_DIR),
        help="Destination directory for model artifacts",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    if args.dataset == "apachejit":
        train_apachejit(out_dir)
    elif args.dataset == "pydefect":
        train_pydefect(out_dir)
    else:
        train_all(out_dir)
