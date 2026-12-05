"""
Model Training Pipeline for CI/CD Failure Prediction.

Trains Logistic Regression, Random Forest, and XGBoost (or GradientBoosting fallback).
Enforces:
1. Chronological temporal split (80/20 train/test).
2. Leakage isolation (all tr_log_* and target variables excluded).
3. Class imbalance compensation.
4. Separate evaluation on full dataset and Python subset.
5. Serialization of models, preprocessor, feature schema, and evaluation reports.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

from ml.cicd_prediction.data_loader import TravisTorrentDataLoader
from ml.cicd_prediction.evaluate import (
    ModelMetrics,
    compute_metrics,
    evaluate_models_on_dataset,
    save_evaluation_report,
)
from ml.cicd_prediction.preprocessing import (
    CICDDataPreprocessor,
    compute_historical_features,
    temporal_train_test_split,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("cicd_train")


def train_models(
    X_train: np.ndarray,
    y_train: np.ndarray,
    random_state: int = 42,
) -> Dict[str, Any]:
    """
    Train candidate models handling class imbalance.
    """
    models: Dict[str, Any] = {}

    pos_count = int(np.sum(y_train))
    neg_count = len(y_train) - pos_count
    imbalance_ratio = float(neg_count / max(1, pos_count))

    logger.info("Training with positive count=%d, negative count=%d, ratio=%.2f", pos_count, neg_count, imbalance_ratio)

    # 1. Logistic Regression
    logger.info("Fitting Logistic Regression (class_weight='balanced')...")
    lr = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=random_state,
        solver="lbfgs",
    )
    lr.fit(X_train, y_train)
    models["LogisticRegression"] = lr

    # 2. Random Forest
    logger.info("Fitting Random Forest (n_estimators=100, max_depth=10)...")
    rf = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        class_weight="balanced_subsample",
        random_state=random_state,
        n_jobs=-1,
    )
    rf.fit(X_train, y_train)
    models["RandomForest"] = rf

    # 3. XGBoost or Gradient Boosting fallback
    if HAS_XGBOOST:
        logger.info("Fitting XGBoost Classifier (scale_pos_weight=%.2f)...", imbalance_ratio)
        xgb_model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.1,
            scale_pos_weight=imbalance_ratio,
            eval_metric="logloss",
            random_state=random_state,
            use_label_encoder=False,
        )
        xgb_model.fit(X_train, y_train)
        models["XGBoost"] = xgb_model
    else:
        logger.info("XGBoost not installed. Using Scikit-Learn GradientBoostingClassifier fallback...")
        gb_model = GradientBoostingClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.1,
            random_state=random_state,
        )
        gb_model.fit(X_train, y_train)
        models["XGBoost"] = gb_model

    return models


def run_pipeline(
    data_path: Optional[str] = None,
    output_dir: Optional[str] = None,
    random_state: int = 42,
) -> Dict[str, Any]:
    """
    Execute end-to-end CI/CD failure prediction training pipeline.
    """
    project_root = Path(__file__).resolve().parents[2]
    
    if output_dir is None:
        models_dir = project_root / "models" / "cicd"
    else:
        models_dir = Path(output_dir)
    models_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load Data
    logger.info("Step 1: Loading TravisTorrent dataset...")
    loader = TravisTorrentDataLoader(data_path=data_path)
    df, meta = loader.load_data(filter_python=False)

    logger.info(
        "Dataset loaded: %d rows (Failures: %d, Python subset: %d rows)",
        meta.total_records, meta.failed_count, meta.python_count
    )

    # 2. Compute historical features chronologically
    logger.info("Step 2: Computing safe chronological historical build features...")
    df = compute_historical_features(df)

    # 3. Temporal Split
    logger.info("Step 3: Performing temporal split (80%% train / 20%% test)...")
    train_df, test_df = temporal_train_test_split(df, test_size=0.20)

    y_train = train_df["is_failed"].values
    y_test = test_df["is_failed"].values

    # 4. Fit Preprocessor strictly on training data
    logger.info("Step 4: Fitting preprocessor on training data...")
    preprocessor = CICDDataPreprocessor()
    X_train = preprocessor.fit_transform(train_df, y_train)
    X_test = preprocessor.transform(test_df)

    # 5. Train Models on full dataset
    logger.info("Step 5: Training models on full dataset...")
    trained_models = train_models(X_train, y_train, random_state=random_state)

    # 6. Evaluate Models on full test set
    logger.info("Step 6: Evaluating models on test set...")
    metrics_full = evaluate_models_on_dataset(
        trained_models, X_test, y_test, dataset_name="Overall Test Set"
    )

    all_metrics: List[ModelMetrics] = list(metrics_full.values())

    # 7. Separate evaluation for Python project subset if available
    py_mask_test = test_df["gh_lang"].astype(str).str.lower() == "python" if "gh_lang" in test_df.columns else pd.Series(False, index=test_df.index)
    if py_mask_test.sum() > 0:
        logger.info("Step 7: Evaluating on Python project subset (%d samples)...", py_mask_test.sum())
        X_test_py = preprocessor.transform(test_df[py_mask_test])
        y_test_py = test_df.loc[py_mask_test, "is_failed"].values
        metrics_py = evaluate_models_on_dataset(
            trained_models, X_test_py, y_test_py, dataset_name="Python Subset"
        )
        all_metrics.extend(list(metrics_py.values()))

    # 8. Identify Best Model based on F1-Score
    best_model_name = max(
        metrics_full.keys(),
        key=lambda k: metrics_full[k].f1
    )
    best_model = trained_models[best_model_name]
    best_metrics = metrics_full[best_model_name]
    logger.info("Best model selected: %s (F1: %.4f, ROC-AUC: %.4f)",
                best_model_name, best_metrics.f1, best_metrics.roc_auc)

    # 9. Save Artifacts
    logger.info("Step 8: Saving artifacts to %s...", models_dir)
    
    # Save Preprocessor
    preprocessor.save(models_dir / "preprocessor.joblib")

    # Save Models
    for name, model in trained_models.items():
        slug = name.lower()
        joblib.dump(model, models_dir / f"{slug}.joblib")

    # Save Feature Schema
    schema_info = {
        "features": preprocessor.feature_names_,
        "feature_count": len(preprocessor.feature_names_),
        "medians": preprocessor.feature_medians_,
        "leakage_columns_excluded": list(meta.detected_leakage_columns),
    }
    with open(models_dir / "feature_schema.json", "w", encoding="utf-8") as f:
        json.dump(schema_info, f, indent=2)

    # Save Best Model Metadata
    metadata_info = {
        "best_model_name": best_model_name,
        "best_model_path": f"{best_model_name.lower()}.joblib",
        "evaluation": asdict(best_metrics),
        "total_records_trained": len(train_df),
        "total_records_tested": len(test_df),
        "has_xgboost": HAS_XGBOOST,
    }
    with open(models_dir / "best_model_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata_info, f, indent=2)

    # Save Evaluation Reports
    json_rep, md_rep = save_evaluation_report(all_metrics, models_dir)

    logger.info("Pipeline execution successfully completed!")
    return {
        "best_model_name": best_model_name,
        "metrics": {m.model_name: asdict(m) for m in all_metrics},
        "artifacts_dir": str(models_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CI/CD Failure Prediction Models")
    parser.add_argument("--data-path", type=str, default=None, help="Path to TravisTorrent CSV")
    parser.add_argument("--output-dir", type=str, default=None, help="Directory to save models")
    parser.add_argument("--seed", type=int, default=42, help="Random state seed")
    args = parser.parse_args()

    run_pipeline(
        data_path=args.data_path,
        output_dir=args.output_dir,
        random_state=args.seed,
    )


if __name__ == "__main__":
    main()
