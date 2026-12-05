"""
Preprocessing and Feature Engineering for CI/CD Failure Prediction.

Features strict temporal data splits and absolute leakage prevention.
All post-execution metrics (tr_log_*) and target variables are blacklisted.
Historical CI failure metrics are calculated strictly chronologically per project.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from ml.cicd_prediction.data_loader import CANDIDATE_FEATURE_COLUMNS, LEAKAGE_COLUMNS

logger = logging.getLogger(__name__)

NUMERIC_FEATURES: List[str] = [
    "git_num_all_built_commits",
    "git_diff_src_churn",
    "git_diff_test_churn",
    "gh_num_commits_on_files_touched",
    "gh_sloc",
    "gh_test_lines_per_kloc",
    "gh_files_added",
    "gh_files_deleted",
    "gh_files_modified",
    "gh_tests_added",
    "gh_tests_deleted",
    "gh_test_churn",
    "gh_src_churn",
    "gh_num_commits_in_push",
    "gh_is_pr",
    "prev_build_failed",
    "recent_failure_count",
    "consecutive_failures",
    # Engineered ratio features
    "test_to_src_churn_ratio",
    "churn_per_commit",
    "files_touched_total",
]


def compute_historical_features(
    df: pd.DataFrame,
    project_col: str = "gh_project_name",
    time_col: str = "gh_build_started_at",
    target_col: str = "is_failed",
    window_size: int = 5,
) -> pd.DataFrame:
    """
    Compute historical CI features STRICTLY using previous builds for each project.
    Prevents lookahead leakage by using shift(1).
    
    Features calculated:
    - prev_build_failed: Previous build outcome (1=failed, 0=passed)
    - recent_failure_count: Sum of failures in preceding `window_size` builds
    - consecutive_failures: Consecutive failure streak preceding this build
    """
    df_sorted = df.copy()
    if time_col in df_sorted.columns:
        df_sorted = df_sorted.sort_values(by=time_col).reset_index(drop=True)

    if project_col not in df_sorted.columns or target_col not in df_sorted.columns:
        # If columns missing, return as is (features may already be precomputed)
        return df_sorted

    prev_failed_list: List[int] = []
    recent_fails_list: List[int] = []
    consec_fails_list: List[int] = []

    # Track chronological history per project
    project_history: Dict[str, List[int]] = {}

    for _, row in df_sorted.iterrows():
        proj = str(row.get(project_col, "default_repo"))
        curr_failed = int(row[target_col])

        history = project_history.get(proj, [])

        if not history:
            prev_failed_list.append(0)
            recent_fails_list.append(0)
            consec_fails_list.append(0)
        else:
            # strictly prior builds
            prev_failed_list.append(history[-1])
            recent_fails = sum(history[-window_size:])
            recent_fails_list.append(recent_fails)

            # consecutive fails
            streak = 0
            for outcome in reversed(history):
                if outcome == 1:
                    streak += 1
                else:
                    break
            consec_fails_list.append(streak)

        # Update history with current build outcome for FUTURE builds
        if proj not in project_history:
            project_history[proj] = []
        project_history[proj].append(curr_failed)

    df_sorted["prev_build_failed"] = prev_failed_list
    df_sorted["recent_failure_count"] = recent_fails_list
    df_sorted["consecutive_failures"] = consec_fails_list

    return df_sorted


class CICDDataPreprocessor(BaseEstimator, TransformerMixin):
    """
    Data preprocessor for CI/CD Failure Prediction.
    
    Guarantees:
    1. Zero data leakage (removes all post-execution and target columns).
    2. Missing value imputation via median.
    3. Standardized feature scaling.
    4. Engineered interaction and ratio features.
    5. Serialization and schema export.
    """

    def __init__(self) -> None:
        self.feature_names_: List[str] = []
        self.scaler_: Optional[StandardScaler] = None
        self.imputer_: Optional[SimpleImputer] = None
        self.feature_medians_: Dict[str, float] = {}

    def _engineer_features(self, X: pd.DataFrame) -> pd.DataFrame:
        """Derive safe pre-execution ratio and interaction features."""
        df_out = X.copy()

        # Ratio of test churn to source churn (indicates change test coverage)
        src = df_out.get("gh_src_churn", 0).astype(float)
        test = df_out.get("gh_test_churn", 0).astype(float)
        df_out["test_to_src_churn_ratio"] = np.where(src > 0, test / (src + 1e-5), 0.0)

        # Churn per commit in this push
        commits = df_out.get("gh_num_commits_in_push", 1).astype(float).clip(lower=1.0)
        df_out["churn_per_commit"] = src / commits

        # Total files touched
        added = df_out.get("gh_files_added", 0).astype(float)
        deleted = df_out.get("gh_files_deleted", 0).astype(float)
        modified = df_out.get("gh_files_modified", 0).astype(float)
        df_out["files_touched_total"] = added + deleted + modified

        return df_out

    def _filter_leakage(self, df: pd.DataFrame) -> pd.DataFrame:
        """Strictly remove any forbidden target or post-execution columns."""
        clean_df = df.copy()
        for col in LEAKAGE_COLUMNS:
            if col in clean_df.columns:
                clean_df = clean_df.drop(columns=[col])
        return clean_df

    def fit(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> "CICDDataPreprocessor":
        """
        Fit imputer and scaler on training features only.
        """
        # Ensure leakage columns are completely stripped
        clean_X = self._filter_leakage(X)
        engineered_X = self._engineer_features(clean_X)

        # Select available features matching NUMERIC_FEATURES
        self.feature_names_ = [f for f in NUMERIC_FEATURES if f in engineered_X.columns]

        if not self.feature_names_:
            raise ValueError(f"None of the expected features {NUMERIC_FEATURES} were found in data.")

        matrix = engineered_X[self.feature_names_].values

        self.imputer_ = SimpleImputer(strategy="median")
        imputed_matrix = self.imputer_.fit_transform(matrix)

        self.scaler_ = StandardScaler()
        self.scaler_.fit(imputed_matrix)

        # Record medians for quick single-sample inference imputation
        medians = np.nanmedian(matrix, axis=0)
        self.feature_medians_ = {name: float(m) for name, m in zip(self.feature_names_, medians)}

        return self

    def transform(self, X: Union[pd.DataFrame, Dict[str, Any]]) -> np.ndarray:
        """
        Transform features using fitted pipeline.
        """
        if self.scaler_ is None or self.imputer_ is None:
            raise RuntimeError("Preprocessor has not been fitted yet. Call fit() first.")

        if isinstance(X, dict):
            df = pd.DataFrame([X])
        elif isinstance(X, pd.DataFrame):
            df = X.copy()
        else:
            raise TypeError("Input must be a pandas DataFrame or dictionary.")

        clean_df = self._filter_leakage(df)
        engineered_df = self._engineer_features(clean_df)

        # Handle missing columns by imputing known medians
        for f in self.feature_names_:
            if f not in engineered_df.columns:
                engineered_df[f] = self.feature_medians_.get(f, 0.0)

        matrix = engineered_df[self.feature_names_].values
        if hasattr(self, "imputer_") and self.imputer_ is not None:
            if not hasattr(self.imputer_, "_fill_dtype"):
                self.imputer_._fill_dtype = getattr(self.imputer_, "_fit_dtype", np.float64)
        imputed = self.imputer_.transform(matrix)
        scaled = self.scaler_.transform(imputed)

        return scaled

    def fit_transform(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> np.ndarray:
        return self.fit(X, y).transform(X)

    def save(self, filepath: Union[str, Path]) -> None:
        """Save preprocessor state to disk."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        logger.info("Saved preprocessor pipeline to %s", path)

    @classmethod
    def load(cls, filepath: Union[str, Path]) -> "CICDDataPreprocessor":
        """Load preprocessor state from disk."""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"Preprocessor file not found at {path}")
        preprocessor = joblib.load(path)
        logger.info("Loaded preprocessor pipeline from %s", path)
        return preprocessor


def temporal_train_test_split(
    df: pd.DataFrame,
    test_size: float = 0.2,
    time_col: str = "gh_build_started_at",
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Chronological train/test split.
    NO random shuffling: builds in the past are used to predict future builds.
    
    Args:
        df: Input DataFrame
        test_size: Proportion of latest builds reserved for evaluation
        time_col: Timestamp column
        
    Returns:
        Tuple of (train_df, test_df)
    """
    df_sorted = df.copy()
    if time_col in df_sorted.columns:
        df_sorted[time_col] = pd.to_datetime(df_sorted[time_col], errors="coerce")
        df_sorted = df_sorted.sort_values(by=time_col).reset_index(drop=True)

    n_total = len(df_sorted)
    split_idx = int(n_total * (1.0 - test_size))

    train_df = df_sorted.iloc[:split_idx].copy().reset_index(drop=True)
    test_df = df_sorted.iloc[split_idx:].copy().reset_index(drop=True)

    logger.info(
        "Temporal split completed: %d train samples (%.1f%%), %d test samples (%.1f%%)",
        len(train_df), (1 - test_size) * 100, len(test_df), test_size * 100
    )

    return train_df, test_df
