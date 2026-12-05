"""Evaluation and benchmarking module for Software Defect Prediction models.

Loads trained models and preprocessors from `models/defect/`, computes
test set metrics across models side-by-side, outputs comparison tables,
and saves formatted evaluation reports.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from ml.common.utils import compute_classification_metrics, load_model
from ml.defect_prediction.data_loader import load_apachejit, load_pydefect
from ml.defect_prediction.preprocessing import (
    ApacheJITPreprocessor,
    PyDefectPreprocessor,
)

logger = logging.getLogger("ml.defect_prediction.evaluate")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODELS_DIR = PROJECT_ROOT / "models" / "defect"


def format_comparison_table(results: Dict[str, Any], title: str) -> str:
    """Format evaluation metrics into an ASCII and Markdown comparison table."""
    headers = [
        "Model",
        "Accuracy",
        "Precision",
        "Recall",
        "F1-Score",
        "ROC-AUC",
        "PR-AUC",
        "FPR",
        "FNR",
    ]
    rows: List[List[str]] = []

    models_data = results.get("models", {})
    for model_name, metrics in models_data.items():
        disp_name = metrics.get("model_display_name", model_name.replace("_", " ").title())
        roc_str = f"{metrics['roc_auc']:.3f}" if metrics.get("roc_auc") is not None else "N/A"
        pr_str = f"{metrics['pr_auc']:.3f}" if metrics.get("pr_auc") is not None else "N/A"

        rows.append(
            [
                disp_name,
                f"{metrics['accuracy']:.3f}",
                f"{metrics['precision']:.3f}",
                f"{metrics['recall']:.3f}",
                f"{metrics['f1']:.3f}",
                roc_str,
                pr_str,
                f"{metrics['fpr']:.3f}",
                f"{metrics['fnr']:.3f}",
            ]
        )

    # Compute column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for idx, val in enumerate(row):
            col_widths[idx] = max(col_widths[idx], len(val))

    # Build ASCII table
    sep = "+" + "+".join(["-" * (w + 2) for w in col_widths]) + "+"
    header_line = "|" + "|".join([f" {headers[i].ljust(col_widths[i])} " for i in range(len(headers))]) + "|"

    table_lines = [
        f"\n=== {title} ===",
        f"Test Samples: {results.get('test_samples', 'N/A')} | Split Strategy: {results.get('split_type', 'N/A')}",
        sep,
        header_line,
        sep,
    ]

    for row in rows:
        line = "|" + "|".join([f" {row[i].ljust(col_widths[i])} " for i in range(len(row))]) + "|"
        table_lines.append(line)

    table_lines.append(sep)
    if "best_model" in results:
        table_lines.append(f"Selected Best Model: {results['best_model']}\n")

    return "\n".join(table_lines)


def evaluate_apachejit(
    models_dir: Optional[Path] = None,
    test_size: float = 0.2,
) -> Dict[str, Any]:
    """Evaluate all ApacheJIT saved models on the holdout test set."""
    dir_path = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
    df, _ = load_apachejit()

    if "author_date" in df.columns:
        df = df.sort_values(by="author_date").reset_index(drop=True)

    split_idx = int(len(df) * (1.0 - test_size))
    test_df = df.iloc[split_idx:].copy()

    preprocessor = ApacheJITPreprocessor.load(dir_path / "apachejit_preprocessor.joblib")
    X_test = preprocessor.transform(test_df[preprocessor.FEATURE_NAMES])
    y_test = test_df["buggy"].values.astype(int)

    model_keys = ["logistic_regression", "random_forest", "gradient_boosting"]
    eval_results: Dict[str, Any] = {
        "dataset": "ApacheJIT",
        "test_samples": len(test_df),
        "split_type": "chronological",
        "models": {},
    }

    best_f1 = -1.0
    best_key = ""

    for key in model_keys:
        model_file = dir_path / f"apachejit_{key}.joblib"
        if not model_file.exists():
            logger.warning("Model file not found: %s", model_file)
            continue

        model, meta = load_model(model_file)
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None

        metrics = compute_classification_metrics(y_test, y_pred, y_prob)
        metrics["model_display_name"] = key.replace("_", " ").title()
        eval_results["models"][key] = metrics

        if metrics["f1"] > best_f1:
            best_f1 = metrics["f1"]
            best_key = key

    eval_results["best_model"] = best_key
    return eval_results


def evaluate_pydefect(
    models_dir: Optional[Path] = None,
    test_size: float = 0.2,
) -> Dict[str, Any]:
    """Evaluate all PyDefectData saved models on the holdout test set."""
    dir_path = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
    df, _ = load_pydefect()

    if "timestamp" in df.columns:
        df = df.sort_values(by="timestamp").reset_index(drop=True)

    split_idx = int(len(df) * (1.0 - test_size))
    test_df = df.iloc[split_idx:].copy()

    preprocessor = PyDefectPreprocessor.load(dir_path / "pydefect_preprocessor.joblib")
    X_test = preprocessor.transform(test_df[preprocessor.FEATURE_NAMES])
    y_test = test_df["buggy"].values.astype(int)

    model_keys = ["logistic_regression", "random_forest", "gradient_boosting"]
    eval_results: Dict[str, Any] = {
        "dataset": "PyDefectData",
        "test_samples": len(test_df),
        "split_type": "chronological",
        "models": {},
    }

    best_f1 = -1.0
    best_key = ""

    for key in model_keys:
        model_file = dir_path / f"pydefect_{key}.joblib"
        if not model_file.exists():
            logger.warning("Model file not found: %s", model_file)
            continue

        model, meta = load_model(model_file)
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None

        metrics = compute_classification_metrics(y_test, y_pred, y_prob)
        metrics["model_display_name"] = key.replace("_", " ").title()
        eval_results["models"][key] = metrics

        if metrics["f1"] > best_f1:
            best_f1 = metrics["f1"]
            best_key = key

    eval_results["best_model"] = best_key
    return eval_results


def evaluate_all(models_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Run full evaluation suite and print side-by-side comparison tables."""
    dir_path = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR

    report: Dict[str, Any] = {}

    try:
        apache_res = evaluate_apachejit(dir_path)
        report["apachejit"] = apache_res
        print(format_comparison_table(apache_res, "ApacheJIT Defect Prediction Evaluation"))
    except Exception as e:
        logger.error("Failed to evaluate ApacheJIT: %s", e)

    try:
        py_res = evaluate_pydefect(dir_path)
        report["pydefect"] = py_res
        print(format_comparison_table(py_res, "PyDefectData Python Defect Prediction Evaluation"))
    except Exception as e:
        logger.error("Failed to evaluate PyDefect: %s", e)

    out_file = dir_path / "evaluation_report.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Saved evaluation report to %s", out_file.resolve())

    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Evaluate Software Defect Prediction Models")
    parser.add_argument(
        "--models-dir",
        type=str,
        default=str(DEFAULT_MODELS_DIR),
        help="Path to directory containing saved model artifacts",
    )
    args = parser.parse_args()
    evaluate_all(Path(args.models_dir))
