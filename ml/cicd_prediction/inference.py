"""
Inference Engine for CI/CD Failure Prediction.

Loads trained preprocessors and classifiers, validates input feature dictionaries,
handles missing values gracefully, computes failure probability and risk tiers,
and attributes predictions to top risk drivers.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import joblib
import numpy as np
import pandas as pd

from ml.cicd_prediction.preprocessing import CICDDataPreprocessor

logger = logging.getLogger(__name__)


@dataclass
class RiskFactor:
    """Individual feature contributing to the predicted risk."""
    feature_name: str
    feature_value: float
    importance_weight: float
    direction: str  # 'increases_risk' or 'decreases_risk'
    description: str


@dataclass
class CICDPredictionResult:
    """Comprehensive output of the CI/CD failure predictor."""
    predicted_failure: bool
    failure_probability: float
    risk_level: str  # 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'
    model_name: str
    top_risk_factors: List[Dict[str, Any]]
    features_used: Dict[str, Any]
    recommendation: str
    warnings: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CICDFailurePredictor:
    """Predicts whether an incoming commit/build will fail CI before job execution."""

    def __init__(
        self,
        models_dir: Optional[Union[str, Path]] = None,
        preferred_model: Optional[str] = None,
    ) -> None:
        if models_dir is None:
            project_root = Path(__file__).resolve().parents[2]
            self.models_dir = project_root / "models" / "cicd"
        else:
            self.models_dir = Path(models_dir)

        self.preferred_model = preferred_model
        self.preprocessor: Optional[CICDDataPreprocessor] = None
        self.model: Optional[Any] = None
        self.model_name: str = ""
        self.feature_schema: List[str] = []
        self.feature_medians: Dict[str, float] = {}

        self._load_artifacts()

    def _load_artifacts(self) -> None:
        """Load preprocessor, schema, and trained model from disk."""
        preproc_path = self.models_dir / "preprocessor.joblib"
        schema_path = self.models_dir / "feature_schema.json"
        meta_path = self.models_dir / "best_model_metadata.json"

        if not preproc_path.exists() or not schema_path.exists():
            logger.info("Model artifacts not found in '%s'. Executing automated pipeline...", self.models_dir)
            from ml.cicd_prediction.train import run_pipeline
            run_pipeline(output_dir=str(self.models_dir))

        # 1. Load Preprocessor
        self.preprocessor = CICDDataPreprocessor.load(preproc_path)

        # 2. Load Feature Schema
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_data = json.load(f)
            self.feature_schema = schema_data.get("features", [])
            self.feature_medians = schema_data.get("medians", {})

        # 3. Determine Model to load
        if self.preferred_model:
            model_target = self.preferred_model.lower()
            model_file = self.models_dir / f"{model_target}.joblib"
            self.model_name = self.preferred_model
        else:
            if meta_path.exists():
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                    self.model_name = meta.get("best_model_name", "RandomForest")
                    model_file = self.models_dir / meta.get("best_model_path", "randomforest.joblib")
            else:
                self.model_name = "RandomForest"
                model_file = self.models_dir / "randomforest.joblib"

        if not model_file.exists():
            # Fallback to any existing model file
            fallback_files = list(self.models_dir.glob("*.joblib"))
            fallback_files = [p for p in fallback_files if p.name != "preprocessor.joblib"]
            if not fallback_files:
                raise FileNotFoundError(f"No trained classifier joblib found in '{self.models_dir}'")
            model_file = fallback_files[0]
            self.model_name = model_file.stem.capitalize()

        logger.info("Loading model '%s' from %s", self.model_name, model_file)
        self.model = joblib.load(model_file)

    def predict(self, features: Dict[str, Any]) -> CICDPredictionResult:
        """
        Predict CI build failure risk for a single commit / build payload.
        """
        if self.preprocessor is None or self.model is None:
            raise RuntimeError("Predictor is not properly initialized.")

        warnings: List[str] = []
        clean_features = dict(features)

        # Detect and flag missing critical features
        missing_keys = [f for f in self.feature_schema if f not in clean_features]
        if missing_keys:
            warnings.append(
                f"Missing {len(missing_keys)} expected features. Imputed using dataset medians: {missing_keys[:5]}"
            )
            for k in missing_keys:
                clean_features[k] = self.feature_medians.get(k, 0.0)

        # Preprocess features into normalized feature matrix
        scaled_x = self.preprocessor.transform(clean_features)

        # Predict probability
        if hasattr(self.model, "predict_proba"):
            probs = self.model.predict_proba(scaled_x)[0]
            fail_prob = float(probs[1]) if len(probs) > 1 else float(probs[0])
        elif hasattr(self.model, "decision_function"):
            score = float(self.model.decision_function(scaled_x)[0])
            fail_prob = float(1.0 / (1.0 + np.exp(-score)))
        else:
            pred = int(self.model.predict(scaled_x)[0])
            fail_prob = 1.0 if pred == 1 else 0.0

        is_failed = fail_prob >= 0.50

        # Categorize risk level
        if fail_prob < 0.20:
            risk_level = "LOW"
            recommendation = "Low failure probability. Standard CI pipeline can proceed safely."
        elif fail_prob < 0.45:
            risk_level = "MEDIUM"
            recommendation = "Moderate risk. Run standard unit and integration test suites."
        elif fail_prob < 0.70:
            risk_level = "HIGH"
            recommendation = (
                "Elevated failure risk. Prioritize targeted regression tests, verify dependencies, "
                "and inspect recently modified components before running complete matrix."
            )
        else:
            risk_level = "CRITICAL"
            recommendation = (
                "Critical failure risk detected! High churn or consecutive prior failures. "
                "Trigger fast pre-commit static analysis and run affected tests in priority order."
            )

        # Extract feature attributions
        top_factors = self._explain_prediction(clean_features, scaled_x[0])

        return CICDPredictionResult(
            predicted_failure=is_failed,
            failure_probability=round(fail_prob, 4),
            risk_level=risk_level,
            model_name=self.model_name,
            top_risk_factors=[asdict(f) for f in top_factors],
            features_used={k: clean_features.get(k) for k in self.feature_schema[:10]},
            recommendation=recommendation,
            warnings=warnings,
        )

    def _explain_prediction(
        self,
        raw_features: Dict[str, Any],
        scaled_row: np.ndarray,
        top_k: int = 4,
    ) -> List[RiskFactor]:
        """Extract top feature drivers explaining the failure probability."""
        factors: List[RiskFactor] = []

        importances: np.ndarray
        if hasattr(self.model, "feature_importances_"):
            importances = self.model.feature_importances_
        elif hasattr(self.model, "coef_"):
            importances = np.abs(self.model.coef_[0])
        else:
            importances = np.ones(len(self.feature_schema))

        # Weight contribution by feature value deviation
        contributions = []
        for idx, fname in enumerate(self.feature_schema):
            weight = float(importances[idx]) if idx < len(importances) else 0.0
            val = float(raw_features.get(fname, 0.0))
            score = weight * abs(scaled_row[idx]) if idx < len(scaled_row) else 0.0
            contributions.append((fname, val, weight, score))

        # Sort by contribution score descending
        contributions.sort(key=lambda x: x[3], reverse=True)

        feature_descriptions = {
            "prev_build_failed": "Previous build on repository failed",
            "consecutive_failures": "Streak of consecutive failed builds",
            "recent_failure_count": "Multiple failures in recent build window",
            "gh_src_churn": "High volume of source code lines changed",
            "git_diff_src_churn": "Significant source churn in Git diff",
            "test_to_src_churn_ratio": "Low or unbalanced ratio of test updates to source code churn",
            "gh_files_modified": "Broad file modification footprint across repository",
            "gh_is_pr": "Pull request validation build across fork/branch",
            "gh_num_commits_in_push": "Large batch of commits pushed together",
        }

        for fname, val, weight, _ in contributions[:top_k]:
            direction = "increases_risk" if val > self.feature_medians.get(fname, 0) else "decreases_risk"
            desc = feature_descriptions.get(fname, f"Feature '{fname}' value was {val}")
            factors.append(
                RiskFactor(
                    feature_name=fname,
                    feature_value=val,
                    importance_weight=round(weight, 4),
                    direction=direction,
                    description=desc,
                )
            )

        return factors

    def predict_batch(self, features_list: List[Dict[str, Any]]) -> List[CICDPredictionResult]:
        """Run predictions for multiple builds."""
        return [self.predict(f) for f in features_list]


def predict_build_risk(features: Dict[str, Any]) -> Dict[str, Any]:
    """Convenience helper function for quick prediction invocation."""
    predictor = CICDFailurePredictor()
    return predictor.predict(features).to_dict()
