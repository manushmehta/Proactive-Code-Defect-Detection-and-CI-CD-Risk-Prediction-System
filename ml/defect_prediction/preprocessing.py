"""Preprocessing pipelines for Software Defect Prediction datasets.

Implements dedicated, self-contained preprocessors for ApacheJIT and PyDefectData:
- Separate preprocessors for each data source to prevent structural data leakage
- Robust missing value imputation, log transformations for skewed code metrics, and scaling
- Strict separation of fitting (training set only) and transforming (evaluation / production)
- Exportable feature schemas for validation and API documentation
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import RobustScaler, StandardScaler

logger = logging.getLogger(__name__)


class BaseDefectPreprocessor(ABC, BaseEstimator, TransformerMixin):
    """Abstract base class for dataset-specific defect preprocessors."""

    @abstractmethod
    def fit(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> BaseDefectPreprocessor:
        """Fit preprocessor parameters on training data only."""
        pass

    @abstractmethod
    def transform(self, X: pd.DataFrame) -> np.ndarray:
        """Transform input features using fitted statistics."""
        pass

    def fit_transform(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> np.ndarray:
        """Fit and transform training features in a single call."""
        return self.fit(X, y).transform(X)

    @abstractmethod
    def get_feature_names(self) -> List[str]:
        """Return ordered list of expected feature names."""
        pass

    @abstractmethod
    def get_feature_schema(self) -> Dict[str, Any]:
        """Return comprehensive metadata schema describing features."""
        pass

    def save(self, filepath: Union[str, Path]) -> Path:
        """Save fitted preprocessor pipeline to disk using joblib."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        logger.info("Saved preprocessor to %s", path.resolve())
        return path

    @classmethod
    def load(cls, filepath: Union[str, Path]) -> BaseDefectPreprocessor:
        """Load fitted preprocessor from disk."""
        path = Path(filepath)
        if not path.is_file():
            raise FileNotFoundError(f"Preprocessor artifact not found: {path.resolve()}")
        obj = joblib.load(path)
        if not isinstance(obj, cls):
            raise TypeError(f"Loaded artifact {type(obj)} is not an instance of {cls.__name__}")
        return obj


class ApacheJITPreprocessor(BaseDefectPreprocessor):
    """Preprocessing pipeline for ApacheJIT change-level defect prediction.

    Processes 14 change-level metrics:
    - Size: la, ld, lt
    - Diffusion: ns, nd, nf, entropy
    - History: ndev, age, nuc
    - Experience: aexp, arexp, asexp
    - Flag: fix
    """

    FEATURE_NAMES: List[str] = [
        "la",
        "ld",
        "lt",
        "ns",
        "nd",
        "nf",
        "entropy",
        "ndev",
        "age",
        "nuc",
        "aexp",
        "arexp",
        "asexp",
        "fix",
    ]

    SKEWED_FEATURES: List[str] = [
        "la",
        "ld",
        "lt",
        "ndev",
        "age",
        "nuc",
        "aexp",
        "arexp",
        "asexp",
    ]

    def __init__(self) -> None:
        self.imputer: Optional[SimpleImputer] = None
        self.scaler: Optional[RobustScaler] = None
        self.feature_medians_: Dict[str, float] = {}
        self.is_fitted_: bool = False

    def get_feature_names(self) -> List[str]:
        return list(self.FEATURE_NAMES)

    def fit(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> ApacheJITPreprocessor:
        """Fit imputation medians and scaling parameters on training data."""
        if not isinstance(X, pd.DataFrame):
            X = pd.DataFrame(X, columns=self.FEATURE_NAMES)

        df = X.copy()
        # Ensure all required features are present
        for col in self.FEATURE_NAMES:
            if col not in df.columns:
                df[col] = np.nan

        # Select only expected features in exact canonical order
        df_selected = df[self.FEATURE_NAMES].astype(float)

        # Store feature medians for fast fallback
        self.feature_medians_ = {
            col: float(df_selected[col].median(skipna=True))
            if not np.isnan(df_selected[col].median(skipna=True))
            else 0.0
            for col in self.FEATURE_NAMES
        }

        # Step 1: Fit median imputer
        self.imputer = SimpleImputer(strategy="median")
        imputed_array = self.imputer.fit_transform(df_selected)
        df_imputed = pd.DataFrame(imputed_array, columns=self.FEATURE_NAMES)

        # Step 2: Log1p transformation for heavy-tailed metrics
        for col in self.SKEWED_FEATURES:
            df_imputed[col] = np.log1p(np.maximum(df_imputed[col], 0.0))

        # Step 3: Fit RobustScaler (resistant to software churn outliers)
        self.scaler = RobustScaler()
        self.scaler.fit(df_imputed.values)

        self.is_fitted_ = True
        return self

    def transform(self, X: Union[pd.DataFrame, Dict[str, Any], np.ndarray]) -> np.ndarray:
        """Transform features using fitted pipeline parameters."""
        if not self.is_fitted_ or self.imputer is None or self.scaler is None:
            raise RuntimeError("ApacheJITPreprocessor must be fitted before calling transform.")

        if isinstance(X, dict):
            X = pd.DataFrame([X])
        elif isinstance(X, list):
            X = pd.DataFrame(X)
        elif isinstance(X, np.ndarray):
            X = pd.DataFrame(X, columns=self.FEATURE_NAMES[: X.shape[1]])
        elif isinstance(X, pd.DataFrame):
            X = X.copy()
        else:
            X = pd.DataFrame(X)

        # Handle missing columns by filling with training median defaults
        for col in self.FEATURE_NAMES:
            if col not in X.columns:
                X[col] = self.feature_medians_.get(col, 0.0)

        df_selected = X[self.FEATURE_NAMES].astype(float)

        # Apply imputation
        imputed_array = self.imputer.transform(df_selected)
        df_imputed = pd.DataFrame(imputed_array, columns=self.FEATURE_NAMES)

        # Apply log1p on skewed features
        for col in self.SKEWED_FEATURES:
            df_imputed[col] = np.log1p(np.maximum(df_imputed[col], 0.0))

        # Apply scaling
        scaled_array = self.scaler.transform(df_imputed.values)
        return scaled_array

    def get_feature_schema(self) -> Dict[str, Any]:
        """Return standardized JSON schema describing ApacheJIT features."""
        return {
            "dataset": "ApacheJIT",
            "type": "commit_level_jit",
            "language": "Java (Targeted), Cross-language compatible",
            "total_features": len(self.FEATURE_NAMES),
            "features": {
                "la": {"type": "integer", "min": 0, "default": 0, "description": "Lines of code added"},
                "ld": {"type": "integer", "min": 0, "default": 0, "description": "Lines of code deleted"},
                "lt": {"type": "integer", "min": 0, "default": 0, "description": "Lines of code in file prior to change"},
                "ns": {"type": "integer", "min": 1, "default": 1, "description": "Number of modified subsystems"},
                "nd": {"type": "integer", "min": 1, "default": 1, "description": "Number of modified directories"},
                "nf": {"type": "integer", "min": 1, "default": 1, "description": "Number of modified files"},
                "entropy": {"type": "float", "min": 0.0, "max": 1.0, "default": 0.0, "description": "Distribution entropy of change across files"},
                "ndev": {"type": "integer", "min": 1, "default": 1, "description": "Number of distinct developers for modified files"},
                "age": {"type": "float", "min": 0.0, "default": 1.0, "description": "Average age (days) since modified files were last changed"},
                "nuc": {"type": "integer", "min": 1, "default": 1, "description": "Number of unique previous changes to modified files"},
                "aexp": {"type": "integer", "min": 0, "default": 0, "description": "Author overall experience in commits"},
                "arexp": {"type": "float", "min": 0.0, "default": 0.0, "description": "Author recent experience in commits"},
                "asexp": {"type": "integer", "min": 0, "default": 0, "description": "Author subsystem experience in commits"},
                "fix": {"type": "integer", "min": 0, "max": 1, "default": 0, "description": "Flag indicating if commit is a bug fix (1) or not (0)"},
            },
            "preprocessing": {
                "imputation": "median",
                "skew_transform": "log1p",
                "skewed_features": self.SKEWED_FEATURES,
                "scaler": "RobustScaler",
            },
        }


class PyDefectPreprocessor(BaseDefectPreprocessor):
    """Preprocessing pipeline for Python module and static analysis defect prediction.

    Processes 18 code complexity, maintainability, and quality metrics:
    - Size: loc, lloc, sloc, comments, blank
    - Complexity: cyclomatic_complexity, max_cyclomatic_complexity, halstead_volume, halstead_difficulty, halstead_effort
    - Maintainability: maintainability_index
    - Structure: num_functions, num_classes
    - Static Tool Alerts: lint_errors, security_warnings, type_errors
    - Churn: lines_added, lines_deleted
    """

    FEATURE_NAMES: List[str] = [
        "loc",
        "lloc",
        "sloc",
        "comments",
        "blank",
        "cyclomatic_complexity",
        "max_cyclomatic_complexity",
        "maintainability_index",
        "halstead_volume",
        "halstead_difficulty",
        "halstead_effort",
        "num_functions",
        "num_classes",
        "lint_errors",
        "security_warnings",
        "type_errors",
        "lines_added",
        "lines_deleted",
        "churn",
        "churn_ratio",
        "complexity_density",
        "lint_density",
        "effort_per_line",
        "security_density",
    ]

    SKEWED_FEATURES: List[str] = [
        "loc",
        "lloc",
        "sloc",
        "halstead_volume",
        "halstead_effort",
        "lines_added",
        "lines_deleted",
        "churn",
    ]

    def __init__(self) -> None:
        self.imputer: Optional[SimpleImputer] = None
        self.scaler: Optional[StandardScaler] = None
        self.feature_medians_: Dict[str, float] = {}
        self.is_fitted_: bool = False

    def get_feature_names(self) -> List[str]:
        return list(self.FEATURE_NAMES)

    def _derive_density_features(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        loc_safe = pd.to_numeric(df.get("loc", 0), errors="coerce").fillna(0.0) + 1.0
        added = pd.to_numeric(df.get("lines_added", 0), errors="coerce").fillna(0.0)
        deleted = pd.to_numeric(df.get("lines_deleted", 0), errors="coerce").fillna(0.0)
        added_safe = added + 1.0

        def _needs_compute(col: str) -> bool:
            return col not in df.columns or df[col].isna().all()

        if _needs_compute("churn"):
            df["churn"] = added + deleted
        if _needs_compute("churn_ratio"):
            df["churn_ratio"] = deleted / added_safe
        if _needs_compute("complexity_density"):
            cc = pd.to_numeric(df.get("cyclomatic_complexity", 0), errors="coerce").fillna(0.0)
            df["complexity_density"] = cc / loc_safe
        if _needs_compute("lint_density"):
            lint = pd.to_numeric(df.get("lint_errors", 0), errors="coerce").fillna(0.0)
            df["lint_density"] = lint / loc_safe
        if _needs_compute("effort_per_line"):
            effort = pd.to_numeric(df.get("halstead_effort", 0), errors="coerce").fillna(0.0)
            df["effort_per_line"] = effort / loc_safe
        if _needs_compute("security_density"):
            sec = pd.to_numeric(df.get("security_warnings", 0), errors="coerce").fillna(0.0)
            df["security_density"] = sec / loc_safe
        return df

    def fit(self, X: pd.DataFrame, y: Optional[pd.Series] = None) -> PyDefectPreprocessor:
        """Fit imputation medians and scaling parameters on training data."""
        if not isinstance(X, pd.DataFrame):
            X = pd.DataFrame(X)

        df = self._derive_density_features(X)
        for col in self.FEATURE_NAMES:
            if col not in df.columns:
                df[col] = np.nan

        df_selected = df[self.FEATURE_NAMES].astype(float)

        self.feature_medians_ = {
            col: float(df_selected[col].median(skipna=True))
            if not np.isnan(df_selected[col].median(skipna=True))
            else 0.0
            for col in self.FEATURE_NAMES
        }

        # Step 1: Median imputer
        self.imputer = SimpleImputer(strategy="median")
        imputed_array = self.imputer.fit_transform(df_selected)
        df_imputed = pd.DataFrame(imputed_array, columns=self.FEATURE_NAMES)

        # Step 2: Log1p transformation for high variance counts
        for col in self.SKEWED_FEATURES:
            if col in df_imputed.columns:
                df_imputed[col] = np.log1p(np.maximum(df_imputed[col], 0.0))

        # Step 3: Fit StandardScaler
        self.scaler = StandardScaler()
        self.scaler.fit(df_imputed.values)

        self.is_fitted_ = True
        return self

    def transform(self, X: Union[pd.DataFrame, Dict[str, Any], np.ndarray]) -> np.ndarray:
        """Transform features using fitted pipeline parameters."""
        if not self.is_fitted_ or self.imputer is None or self.scaler is None:
            raise RuntimeError("PyDefectPreprocessor must be fitted before calling transform.")

        if isinstance(X, dict):
            X = pd.DataFrame([X])
        elif isinstance(X, list):
            X = pd.DataFrame(X)
        elif isinstance(X, np.ndarray):
            X = pd.DataFrame(X, columns=self.FEATURE_NAMES[: X.shape[1]])
        elif isinstance(X, pd.DataFrame):
            X = X.copy()
        else:
            X = pd.DataFrame(X)

        X = self._derive_density_features(X)

        for col in self.FEATURE_NAMES:
            if col not in X.columns:
                X[col] = self.feature_medians_.get(col, 0.0)

        df_selected = X[self.FEATURE_NAMES].astype(float)

        imputed_array = self.imputer.transform(df_selected)
        df_imputed = pd.DataFrame(imputed_array, columns=self.FEATURE_NAMES)

        for col in self.SKEWED_FEATURES:
            if col in df_imputed.columns:
                df_imputed[col] = np.log1p(np.maximum(df_imputed[col], 0.0))

        scaled_array = self.scaler.transform(df_imputed.values)
        return scaled_array

    def get_feature_schema(self) -> Dict[str, Any]:
        """Return standardized JSON schema describing PyDefectData features."""
        return {
            "dataset": "PyDefectData",
            "type": "module_level_defect",
            "language": "Python",
            "total_features": len(self.FEATURE_NAMES),
            "features": {
                "loc": {"type": "integer", "min": 1, "default": 50, "description": "Total lines of code"},
                "lloc": {"type": "integer", "min": 1, "default": 30, "description": "Logical lines of code"},
                "sloc": {"type": "integer", "min": 1, "default": 40, "description": "Source lines of code"},
                "comments": {"type": "integer", "min": 0, "default": 5, "description": "Comment lines count"},
                "blank": {"type": "integer", "min": 0, "default": 5, "description": "Blank lines count"},
                "cyclomatic_complexity": {"type": "float", "min": 1.0, "default": 2.0, "description": "Average Cyclomatic Complexity"},
                "max_cyclomatic_complexity": {"type": "integer", "min": 1, "default": 3, "description": "Maximum Cyclomatic Complexity in a single block"},
                "maintainability_index": {"type": "float", "min": 0.0, "max": 100.0, "default": 80.0, "description": "Radon Maintainability Index"},
                "halstead_volume": {"type": "float", "min": 0.0, "default": 500.0, "description": "Halstead Program Volume"},
                "halstead_difficulty": {"type": "float", "min": 0.0, "default": 5.0, "description": "Halstead Difficulty"},
                "halstead_effort": {"type": "float", "min": 0.0, "default": 2500.0, "description": "Halstead Effort"},
                "num_functions": {"type": "integer", "min": 0, "default": 2, "description": "Number of defined functions"},
                "num_classes": {"type": "integer", "min": 0, "default": 1, "description": "Number of defined classes"},
                "lint_errors": {"type": "integer", "min": 0, "default": 0, "description": "Count of Ruff / linter violations"},
                "security_warnings": {"type": "integer", "min": 0, "default": 0, "description": "Count of Bandit security warnings"},
                "type_errors": {"type": "integer", "min": 0, "default": 0, "description": "Count of Mypy static type errors"},
                "lines_added": {"type": "integer", "min": 0, "default": 10, "description": "Lines of code added in change"},
                "lines_deleted": {"type": "integer", "min": 0, "default": 2, "description": "Lines of code deleted in change"},
            },
            "preprocessing": {
                "imputation": "median",
                "skew_transform": "log1p",
                "skewed_features": self.SKEWED_FEATURES,
                "scaler": "StandardScaler",
            },
        }
