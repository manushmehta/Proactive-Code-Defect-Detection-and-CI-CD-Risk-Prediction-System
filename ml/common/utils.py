"""Common Machine Learning Utility Functions.

Provides reusable utilities for data loading, splitting (stratified and chronological),
comprehensive classification metric evaluation, model serialization, feature schema management,
and class imbalance handling.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_class_weight

logger = logging.getLogger(__name__)


def load_csv(
    filepath: Union[str, Path],
    required_columns: Optional[List[str]] = None,
    parse_dates: Optional[List[str]] = None,
    **kwargs: Any,
) -> pd.DataFrame:
    """Load a CSV file with validation and logging.

    Args:
        filepath: Path to the CSV file.
        required_columns: Optional list of column names that must exist in the file.
        parse_dates: Optional list of column names to parse as dates.
        **kwargs: Additional keyword arguments passed to pd.read_csv.

    Returns:
        pd.DataFrame: Loaded and validated DataFrame.

    Raises:
        FileNotFoundError: If the specified file does not exist.
        ValueError: If required columns are missing or the file is empty.
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path.resolve()}")

    logger.info("Loading CSV from %s", path)
    df = pd.read_csv(path, parse_dates=parse_dates, **kwargs)

    if df.empty:
        raise ValueError(f"Loaded DataFrame from {path} is empty.")

    if required_columns:
        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            raise ValueError(
                f"Dataset at {path} is missing required columns: {missing}. "
                f"Present columns: {list(df.columns)}"
            )

    return df


def train_test_split_stratified(
    df: pd.DataFrame,
    target_col: str,
    test_size: float = 0.2,
    random_state: int = 42,
    features: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Perform a stratified train/test split preserving label distribution.

    Args:
        df: Input DataFrame.
        target_col: Column name containing binary target labels.
        test_size: Proportion of the dataset to allocate to the test set.
        random_state: Seed for reproducibility.
        features: Optional subset of feature columns to extract.

    Returns:
        Tuple of (X_train, X_test, y_train, y_test).
    """
    if target_col not in df.columns:
        raise KeyError(f"Target column '{target_col}' not found in DataFrame.")

    y = df[target_col]
    feature_cols = features if features is not None else [c for c in df.columns if c != target_col]
    X = df[feature_cols]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        stratify=y,
        random_state=random_state,
    )

    logger.info(
        "Stratified split completed. Train: %d samples (pos=%d), Test: %d samples (pos=%d)",
        len(X_train),
        int(y_train.sum()),
        len(X_test),
        int(y_test.sum()),
    )
    return X_train, X_test, y_train, y_test


def train_test_split_chronological(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    test_size: float = 0.2,
    features: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Perform a chronological (out-of-time) train/test split.

    Useful for JIT defect prediction and CI/CD pipelines to prevent future-data leakage.

    Args:
        df: Input DataFrame.
        time_col: Column containing timestamp or datetime.
        target_col: Target label column name.
        test_size: Fraction of most recent data to use for testing.
        features: Optional list of feature column names.

    Returns:
        Tuple of (X_train, X_test, y_train, y_test).
    """
    if time_col not in df.columns:
        raise KeyError(f"Time column '{time_col}' not found in DataFrame.")
    if target_col not in df.columns:
        raise KeyError(f"Target column '{target_col}' not found in DataFrame.")

    # Sort strictly by time
    sorted_df = df.sort_values(by=time_col).reset_index(drop=True)

    split_idx = int(len(sorted_df) * (1.0 - test_size))
    train_slice = sorted_df.iloc[:split_idx]
    test_slice = sorted_df.iloc[split_idx:]

    feature_cols = (
        features
        if features is not None
        else [c for c in sorted_df.columns if c not in (target_col, time_col)]
    )

    X_train = train_slice[feature_cols].copy()
    y_train = train_slice[target_col].copy()
    X_test = test_slice[feature_cols].copy()
    y_test = test_slice[target_col].copy()

    logger.info(
        "Chronological split completed at index %d. Train: %d, Test: %d",
        split_idx,
        len(X_train),
        len(X_test),
    )
    return X_train, X_test, y_train, y_test


def compute_classification_metrics(
    y_true: Union[np.ndarray, pd.Series, List[int]],
    y_pred: Union[np.ndarray, pd.Series, List[int]],
    y_prob: Optional[Union[np.ndarray, pd.Series, List[float]]] = None,
) -> Dict[str, Any]:
    """Compute an exhaustive suite of classification metrics.

    Includes precision, recall, F1, PR-AUC, ROC-AUC, MCC, Brier score,
    confusion matrix, False Positive Rate (FPR), and False Negative Rate (FNR).

    Args:
        y_true: Ground truth binary labels (0 or 1).
        y_pred: Predicted binary labels (0 or 1).
        y_prob: Predicted positive class probabilities (in [0.0, 1.0]).

    Returns:
        Dictionary of formatted evaluation metrics.
    """
    y_true_arr = np.asarray(y_true).astype(int)
    y_pred_arr = np.asarray(y_pred).astype(int)

    # Basic stats
    acc = float(accuracy_score(y_true_arr, y_pred_arr))
    prec = float(precision_score(y_true_arr, y_pred_arr, zero_division=0))
    rec = float(recall_score(y_true_arr, y_pred_arr, zero_division=0))
    f1 = float(f1_score(y_true_arr, y_pred_arr, zero_division=0))
    mcc = float(matthews_corrcoef(y_true_arr, y_pred_arr))

    # Confusion matrix: tn, fp, fn, tp
    cm = confusion_matrix(y_true_arr, y_pred_arr, labels=[0, 1])
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]

    total_neg = tn + fp
    total_pos = tp + fn

    fpr = float(fp / total_neg) if total_neg > 0 else 0.0
    fnr = float(fn / total_pos) if total_pos > 0 else 0.0
    specificity = float(tn / total_neg) if total_neg > 0 else 0.0

    metrics: Dict[str, Any] = {
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "mcc": round(mcc, 4),
        "specificity": round(specificity, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "confusion_matrix": {
            "true_negative": tn,
            "false_positive": fp,
            "false_negative": fn,
            "true_positive": tp,
        },
    }

    if y_prob is not None:
        y_prob_arr = np.asarray(y_prob).astype(float)
        # Check if single class present in test ground truth
        unique_classes = np.unique(y_true_arr)
        if len(unique_classes) > 1:
            try:
                roc_auc = float(roc_auc_score(y_true_arr, y_prob_arr))
            except Exception:
                roc_auc = 0.5
            try:
                pr_auc = float(average_precision_score(y_true_arr, y_prob_arr))
            except Exception:
                pr_auc = float(np.mean(y_true_arr))
        else:
            roc_auc = 0.5
            pr_auc = float(np.mean(y_true_arr))

        brier = float(brier_score_loss(y_true_arr, y_prob_arr))
        metrics["roc_auc"] = round(roc_auc, 4)
        metrics["pr_auc"] = round(pr_auc, 4)
        metrics["brier_score"] = round(brier, 4)
    else:
        metrics["roc_auc"] = None
        metrics["pr_auc"] = None
        metrics["brier_score"] = None

    return metrics


def save_model(
    model: Any,
    filepath: Union[str, Path],
    metadata: Optional[Dict[str, Any]] = None,
) -> Path:
    """Save a trained model or pipeline to disk using joblib.

    Args:
        model: Trained estimator or pipeline.
        filepath: Destination file path.
        metadata: Optional metadata dictionary to bundle with the artifact.

    Returns:
        Path: Absolute path of the saved artifact.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "model": model,
        "metadata": metadata or {},
    }
    joblib.dump(payload, path)
    logger.info("Saved model artifact to %s", path.resolve())
    return path


def load_model(filepath: Union[str, Path]) -> Tuple[Any, Dict[str, Any]]:
    """Load a model artifact and its metadata from disk using joblib.

    Args:
        filepath: Path to the .joblib file.

    Returns:
        Tuple of (model, metadata_dict).
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Model file not found: {path.resolve()}")

    payload = joblib.load(path)
    if isinstance(payload, dict) and "model" in payload:
        return payload["model"], payload.get("metadata", {})
    # Raw estimator without wrapper
    return payload, {}


def save_feature_schema(
    schema: Dict[str, Any],
    filepath: Union[str, Path],
) -> Path:
    """Save feature schema specification to a formatted JSON file.

    Args:
        schema: Dictionary defining feature names, dtypes, ranges, and defaults.
        filepath: Destination path for the JSON schema.

    Returns:
        Path: Absolute path to the saved file.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)

    logger.info("Saved feature schema to %s", path.resolve())
    return path


def load_feature_schema(filepath: Union[str, Path]) -> Dict[str, Any]:
    """Load feature schema specification from JSON.

    Args:
        filepath: Path to the JSON schema file.

    Returns:
        Dict: Feature schema dictionary.
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Feature schema file not found: {path.resolve()}")

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_class_weights(y: Union[np.ndarray, pd.Series, List[int]]) -> Dict[int, float]:
    """Compute balanced class weights for imbalanced classification.

    Args:
        y: Binary target array.

    Returns:
        Dictionary mapping class label (0 or 1) to weight multiplier.
    """
    y_arr = np.asarray(y).astype(int)
    classes = np.unique(y_arr)
    weights = compute_class_weight(class_weight="balanced", classes=classes, y=y_arr)
    return {int(cls): float(w) for cls, w in zip(classes, weights)}


def resample_data(
    X: pd.DataFrame,
    y: pd.Series,
    method: str = "smote",
    random_state: int = 42,
) -> Tuple[pd.DataFrame, pd.Series]:
    """Resample training data to address class imbalance.

    Attempts SMOTE if `imblearn` is installed; falls back gracefully to RandomOverSampler
    or custom class duplication without breaking execution.

    Args:
        X: Feature matrix.
        y: Binary target series.
        method: Resampling method ('smote' or 'oversample').
        random_state: Seed for reproducibility.

    Returns:
        Tuple of (X_resampled, y_resampled).
    """
    try:
        if method.lower() == "smote":
            from imblearn.over_sampling import SMOTE

            sampler = SMOTE(random_state=random_state)
            X_res, y_res = sampler.fit_resample(X, y)
            return pd.DataFrame(X_res, columns=X.columns), pd.Series(y_res, name=y.name)
        elif method.lower() == "oversample":
            from imblearn.over_sampling import RandomOverSampler

            sampler = RandomOverSampler(random_state=random_state)
            X_res, y_res = sampler.fit_resample(X, y)
            return pd.DataFrame(X_res, columns=X.columns), pd.Series(y_res, name=y.name)
    except ImportError:
        logger.warning(
            "imbalanced-learn is not installed. Performing native minority oversampling fallback."
        )

    # Native fallback: replicate minority class instances to match majority
    df = X.copy()
    target_name = y.name or "target"
    df[target_name] = y.values

    pos_df = df[df[target_name] == 1]
    neg_df = df[df[target_name] == 0]

    if len(pos_df) == 0 or len(neg_df) == 0:
        return X, y

    if len(pos_df) < len(neg_df):
        oversampled_pos = pos_df.sample(len(neg_df), replace=True, random_state=random_state)
        balanced_df = pd.concat([neg_df, oversampled_pos], ignore_index=True)
    else:
        oversampled_neg = neg_df.sample(len(pos_df), replace=True, random_state=random_state)
        balanced_df = pd.concat([pos_df, oversampled_neg], ignore_index=True)

    # Shuffle
    balanced_df = balanced_df.sample(frac=1.0, random_state=random_state).reset_index(drop=True)
    X_balanced = balanced_df.drop(columns=[target_name])
    y_balanced = balanced_df[target_name]

    return X_balanced, y_balanced
