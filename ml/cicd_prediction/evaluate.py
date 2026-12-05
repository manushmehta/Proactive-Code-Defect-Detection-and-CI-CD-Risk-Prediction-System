"""
Model Evaluation for CI/CD Failure Prediction.

Computes comprehensive metrics: Precision, Recall, F1-score, PR-AUC, ROC-AUC,
Confusion Matrix, Specificity, and Brier Score. Supports cross-model comparison
and separate evaluation on Python project subsets.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

logger = logging.getLogger(__name__)


@dataclass
class ModelMetrics:
    """Evaluation metrics for a CI/CD failure prediction model."""
    model_name: str
    dataset_name: str
    total_samples: int
    positive_samples: int  # Actual failures
    negative_samples: int  # Actual passes
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc: float
    brier_score: float
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    specificity: float


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
    model_name: str = "Model",
    dataset_name: str = "Test Set",
) -> ModelMetrics:
    """
    Calculate thorough classification metrics for CI failure prediction.
    """
    y_true = np.asarray(y_true, dtype=int)
    y_pred = np.asarray(y_pred, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)

    total = len(y_true)
    positives = int(np.sum(y_true))
    negatives = total - positives

    acc = float(accuracy_score(y_true, y_pred))
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))

    try:
        roc_auc = float(roc_auc_score(y_true, y_prob))
    except Exception:
        roc_auc = 0.5

    try:
        pr_auc = float(average_precision_score(y_true, y_prob))
    except Exception:
        pr_auc = float(positives / max(1, total))

    brier = float(brier_score_loss(y_true, y_prob))

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
    specificity = float(tn / (tn + fp)) if (tn + fp) > 0 else 0.0

    return ModelMetrics(
        model_name=model_name,
        dataset_name=dataset_name,
        total_samples=total,
        positive_samples=positives,
        negative_samples=negatives,
        accuracy=round(acc, 4),
        precision=round(prec, 4),
        recall=round(rec, 4),
        f1=round(f1, 4),
        roc_auc=round(roc_auc, 4),
        pr_auc=round(pr_auc, 4),
        brier_score=round(brier, 4),
        true_positives=tp,
        false_positives=fp,
        true_negatives=tn,
        false_negatives=fn,
        specificity=round(specificity, 4),
    )


def evaluate_models_on_dataset(
    models: Dict[str, Any],
    X_test: np.ndarray,
    y_test: np.ndarray,
    dataset_name: str = "Test Set",
) -> Dict[str, ModelMetrics]:
    """
    Evaluate multiple fitted models against a test feature matrix and ground truth.
    """
    results: Dict[str, ModelMetrics] = {}
    for name, model in models.items():
        y_pred = model.predict(X_test)
        if hasattr(model, "predict_proba"):
            y_prob = model.predict_proba(X_test)[:, 1]
        elif hasattr(model, "decision_function"):
            raw_scores = model.decision_function(X_test)
            y_prob = 1.0 / (1.0 + np.exp(-raw_scores))
        else:
            y_prob = y_pred.astype(float)

        metrics = compute_metrics(
            y_true=y_test,
            y_pred=y_pred,
            y_prob=y_prob,
            model_name=name,
            dataset_name=dataset_name,
        )
        results[name] = metrics
    return results


def format_markdown_report(metrics_list: List[ModelMetrics]) -> str:
    """Format evaluation results into a Markdown report table."""
    lines = [
        "# CI/CD Build Failure Prediction - Model Evaluation Report",
        "",
        "| Model | Dataset | Total | Failures | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | Specificity |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for m in metrics_list:
        lines.append(
            f"| **{m.model_name}** | {m.dataset_name} | {m.total_samples} | {m.positive_samples} | "
            f"{m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | {m.roc_auc:.3f} | {m.pr_auc:.3f} | {m.specificity:.3f} |"
        )
    lines.append("")
    return "\n".join(lines)


def save_evaluation_report(
    metrics_list: List[ModelMetrics],
    output_dir: Union[str, Path],
) -> Tuple[Path, Path]:
    """Save metrics to both JSON and Markdown files."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    json_path = out_path / "evaluation_report.json"
    md_path = out_path / "evaluation_report.md"

    json_data = [asdict(m) for m in metrics_list]
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_data, f, indent=2)

    md_content = format_markdown_report(metrics_list)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    logger.info("Saved evaluation report to %s and %s", json_path, md_path)
    return json_path, md_path
