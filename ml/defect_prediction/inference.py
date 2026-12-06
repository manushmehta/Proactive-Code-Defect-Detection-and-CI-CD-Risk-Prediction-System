"""Inference service for Software Defect Prediction.

Loads trained models and preprocessing pipelines to provide low-latency,
robust defect predictions for Git commits (ApacheJIT) or Python source files (PyDefectData).
Includes input validation, graceful handling of missing features, risk tier classification,
and explanation of top risk factors.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd

from ml.common.utils import load_feature_schema, load_model
from ml.defect_prediction.preprocessing import (
    ApacheJITPreprocessor,
    PyDefectPreprocessor,
)

logger = logging.getLogger("ml.defect_prediction.inference")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODELS_DIR = PROJECT_ROOT / "models" / "defect"


@dataclass
class DefectPredictionResult:
    """Structured defect prediction result."""

    is_defective: bool
    defect_probability: float
    risk_level: str
    dataset_type: str
    model_name: str
    raw_prediction: int
    risk_factors: List[Dict[str, Any]] = field(default_factory=list)
    missing_features_imputed: List[str] = field(default_factory=list)
    cross_language_warning: bool = False
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary representation."""
        return asdict(self)


class DefectPredictor:
    """Defect prediction inference engine for commits and code files."""

    def __init__(
        self,
        dataset_type: str = "pydefect",
        model_name: str = "best_model",
        models_dir: Optional[Union[str, Path]] = None,
    ) -> None:
        """Initialize the inference predictor.

        Args:
            dataset_type: 'pydefect' for Python files or 'apachejit' for commit-level changes.
            model_name: Name of model ('best_model', 'random_forest', 'gradient_boosting', 'logistic_regression').
            models_dir: Directory containing trained model artifacts.
        """
        self.dataset_type = dataset_type.lower()
        self.model_name = model_name.lower()
        self.models_dir = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR

        if self.dataset_type not in ("pydefect", "apachejit"):
            raise ValueError(
                f"Unknown dataset_type '{dataset_type}'. Must be 'pydefect' or 'apachejit'."
            )

        self._load_pipeline()

    def _load_pipeline(self) -> None:
        """Load preprocessor, model artifact, and feature schema from disk."""
        prefix = "apachejit" if self.dataset_type == "apachejit" else "pydefect"

        # 1. Load Preprocessor
        prep_path = self.models_dir / f"{prefix}_preprocessor.joblib"
        if prep_path.is_file():
            if self.dataset_type == "apachejit":
                self.preprocessor = ApacheJITPreprocessor.load(prep_path)
            else:
                self.preprocessor = PyDefectPreprocessor.load(prep_path)
        else:
            logger.warning("Fitted preprocessor not found at %s. Initializing fresh preprocessor.", prep_path)
            if self.dataset_type == "apachejit":
                self.preprocessor = ApacheJITPreprocessor()
            else:
                self.preprocessor = PyDefectPreprocessor()

        # 2. Load Model
        model_file = f"{prefix}_{self.model_name}.joblib"
        model_path = self.models_dir / model_file
        if not model_path.is_file():
            # Fallback to best_model if requested model doesn't exist
            model_path = self.models_dir / f"{prefix}_best_model.joblib"

        if model_path.is_file():
            self.model, self.model_metadata = load_model(model_path)
            logger.info("Loaded defect model from %s", model_path.resolve())
            cls_name = type(self.model).__name__
            display_map = {
                "RandomForestClassifier": "Random Forest",
                "GradientBoostingClassifier": "Gradient Boosting",
                "HistGradientBoostingClassifier": "HistGradientBoosting",
                "LogisticRegression": "Logistic Regression",
            }
            if self.model_name in ("best_model", "") or cls_name in display_map:
                self.model_name = display_map.get(cls_name, cls_name)
        else:
            logger.warning("Model artifact not found at %s. Predictor operating in dummy mode.", model_path)
            self.model = None
            self.model_metadata = {}

        # 3. Load Schema
        schema_path = self.models_dir / f"{prefix}_feature_schema.json"
        if schema_path.is_file():
            self.schema = load_feature_schema(schema_path)
        else:
            self.schema = self.preprocessor.get_feature_schema()

        self.expected_features = self.preprocessor.get_feature_names()

    @staticmethod
    def _categorize_risk(probability: float) -> str:
        """Map defect probability to human-readable risk category."""
        if probability < 0.25:
            return "LOW"
        elif probability < 0.50:
            return "MEDIUM"
        elif probability < 0.75:
            return "HIGH"
        else:
            return "CRITICAL"

    def predict(
        self,
        features: Union[Dict[str, Any], pd.DataFrame, List[Dict[str, Any]]],
    ) -> List[DefectPredictionResult]:
        """Perform batch or single defect prediction.

        Args:
            features: Dictionary of feature values, list of dictionaries, or DataFrame.

        Returns:
            List of DefectPredictionResult instances.
        """
        if isinstance(features, dict):
            df_input = pd.DataFrame([features])
        elif isinstance(features, list):
            df_input = pd.DataFrame(features)
        elif isinstance(features, pd.DataFrame):
            df_input = features.copy()
        else:
            raise TypeError(f"Unsupported features type: {type(features)}")

        results: List[DefectPredictionResult] = []

        for idx, row in df_input.iterrows():
            row_dict = row.to_dict()

            # Auto-derive the 6 density/churn features before checking missing values
            # so they are never replaced with 0.0 defaults when base inputs are present.
            if self.dataset_type == "pydefect":
                loc_val = float(row_dict.get("loc") or 0.0)
                loc_safe = max(loc_val, 0.0) + 1.0
                added_val = float(row_dict.get("lines_added") or 0.0)
                deleted_val = float(row_dict.get("lines_deleted") or 0.0)
                derived_map = {
                    "churn": added_val + deleted_val,
                    "churn_ratio": deleted_val / (max(added_val, 0.0) + 1.0),
                    "complexity_density": float(row_dict.get("cyclomatic_complexity") or 0.0) / loc_safe,
                    "lint_density": float(row_dict.get("lint_errors") or 0.0) / loc_safe,
                    "effort_per_line": float(row_dict.get("halstead_effort") or 0.0) / loc_safe,
                    "security_density": float(row_dict.get("security_warnings") or 0.0) / loc_safe,
                }
                for dcol, dval in derived_map.items():
                    if dcol not in row_dict or pd.isna(row_dict[dcol]):
                        row_dict[dcol] = dval

            missing_features: List[str] = [
                f for f in self.expected_features if f not in row_dict or pd.isna(row_dict[f])
            ]

            # Construct clean sample dict with imputed defaults
            sample_clean: Dict[str, float] = {}
            for col in self.expected_features:
                val = row_dict.get(col)
                if val is not None and not pd.isna(val):
                    try:
                        sample_clean[col] = float(val)
                    except (ValueError, TypeError):
                        sample_clean[col] = 0.0
                else:
                    default_val = self.schema.get("features", {}).get(col, {}).get("default", 0.0)
                    sample_clean[col] = float(default_val)

            # Predict using model or heuristic fallback if unpickled
            if self.model is not None and getattr(self.preprocessor, "is_fitted_", False):
                try:
                    X_transformed = self.preprocessor.transform([sample_clean])
                    if hasattr(self.model, "predict_proba"):
                        proba = float(self.model.predict_proba(X_transformed)[0, 1])
                    else:
                        pred_val = int(self.model.predict(X_transformed)[0])
                        proba = 0.85 if pred_val == 1 else 0.15
                    pred_binary = int(proba >= 0.5)
                except Exception as ex:
                    logger.warning("Inference execution failed: %s; falling back to heuristic.", ex)
                    proba = self._heuristic_probability(sample_clean)
                    pred_binary = int(proba >= 0.5)
            else:
                proba = self._heuristic_probability(sample_clean)
                pred_binary = int(proba >= 0.5)

            risk_level = self._categorize_risk(proba)
            risk_factors = self._extract_risk_factors(sample_clean)

            is_cross_lang = (self.dataset_type == "apachejit")

            result = DefectPredictionResult(
                is_defective=bool(pred_binary == 1),
                defect_probability=round(proba, 4),
                risk_level=risk_level,
                dataset_type=self.dataset_type,
                model_name=self.model_name,
                raw_prediction=pred_binary,
                risk_factors=risk_factors,
                missing_features_imputed=missing_features,
                cross_language_warning=is_cross_lang,
                details={"input_sample": sample_clean},
            )
            results.append(result)

        return results

    def predict_single(self, features: Dict[str, Any]) -> DefectPredictionResult:
        """Perform prediction on a single feature dictionary."""
        return self.predict(features)[0]

    def _heuristic_probability(self, sample: Dict[str, float]) -> float:
        """Heuristic risk probability estimator used as reliable fallback."""
        if self.dataset_type == "apachejit":
            la = sample.get("la", 0.0)
            ld = sample.get("ld", 0.0)
            entropy = sample.get("entropy", 0.0)
            nf = sample.get("nf", 1.0)
            aexp = sample.get("aexp", 10.0)

            score = 0.20
            if (la + ld) > 200:
                score += 0.30
            elif (la + ld) > 50:
                score += 0.15
            if entropy > 0.8:
                score += 0.20
            if nf > 5:
                score += 0.15
            if aexp < 20:
                score += 0.15
            return float(min(score, 0.95))
        else:
            cc = sample.get("cyclomatic_complexity", 2.0)
            max_cc = sample.get("max_cyclomatic_complexity", 3.0)
            mi = sample.get("maintainability_index", 80.0)
            sec = sample.get("security_warnings", 0.0)
            lint = sample.get("lint_errors", 0.0)

            score = 0.15
            if cc > 8.0 or max_cc > 15:
                score += 0.35
            if mi < 50.0:
                score += 0.25
            if sec > 0:
                score += 0.20
            if lint > 5:
                score += 0.10
            return float(min(score, 0.95))

    def _extract_risk_factors(self, sample: Dict[str, float]) -> List[Dict[str, Any]]:
        """Identify key metrics that elevate defect likelihood."""
        factors: List[Dict[str, Any]] = []

        if self.dataset_type == "apachejit":
            churn = sample.get("la", 0) + sample.get("ld", 0)
            if churn > 150:
                factors.append({"factor": "High Code Churn", "value": churn, "threshold": ">150 lines"})
            if sample.get("entropy", 0.0) > 0.75:
                factors.append({"factor": "Scattered Change Distribution (Entropy)", "value": sample.get("entropy"), "threshold": ">0.75"})
            if sample.get("nf", 0) > 6:
                factors.append({"factor": "Broad Change Diffusion", "value": sample.get("nf"), "threshold": ">6 modified files"})
            if sample.get("aexp", 0) < 15:
                factors.append({"factor": "Low Author Historical Experience", "value": sample.get("aexp"), "threshold": "<15 commits"})
        else:
            if sample.get("cyclomatic_complexity", 0.0) > 6.0:
                factors.append({"factor": "High Cyclomatic Complexity", "value": sample.get("cyclomatic_complexity"), "threshold": ">6.0"})
            if sample.get("max_cyclomatic_complexity", 0) > 15:
                factors.append({"factor": "High Peak Function Complexity", "value": sample.get("max_cyclomatic_complexity"), "threshold": ">15"})
            if sample.get("maintainability_index", 100.0) < 60.0:
                factors.append({"factor": "Low Maintainability Index", "value": sample.get("maintainability_index"), "threshold": "<60.0"})
            if sample.get("security_warnings", 0) > 0:
                factors.append({"factor": "Active Security Analysis Warnings", "value": sample.get("security_warnings"), "threshold": ">0"})
            if sample.get("lint_errors", 0) > 5:
                factors.append({"factor": "Elevated Linter Violations", "value": sample.get("lint_errors"), "threshold": ">5"})

        return factors
