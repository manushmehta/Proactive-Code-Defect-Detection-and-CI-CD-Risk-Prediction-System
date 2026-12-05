"""
SHAP-based model explainability.

Provides global and local explanations for ML model predictions
using SHAP (SHapley Additive exPlanations) and built-in feature importance.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from explainability.schemas import (
    FeatureContribution,
    PredictionExplanation,
    PredictionType,
    classify_risk,
)

logger = logging.getLogger(__name__)


class ShapExplainer:
    """Generates SHAP-based explanations for model predictions."""

    def __init__(self, model: Any, feature_names: list[str], model_type: str = "tree"):
        """
        Initialize the SHAP explainer.

        Args:
            model: Trained sklearn/xgboost model or pipeline.
            feature_names: List of feature names the model expects.
            model_type: Type of model - 'tree' for tree-based, 'linear' for linear models.
        """
        self.model = model
        self.feature_names = feature_names
        self.model_type = model_type
        self._explainer = None
        self._initialized = False
        self._init_error: str | None = None

    def _initialize_explainer(self, background_data: np.ndarray | pd.DataFrame | None = None) -> bool:
        """Lazily initialize the SHAP explainer."""
        if self._initialized:
            return self._init_error is None

        try:
            import shap

            # Extract the actual estimator from a pipeline if needed
            estimator = self.model
            if hasattr(estimator, "named_steps"):
                # sklearn Pipeline - get the last step
                last_step_name = list(estimator.named_steps.keys())[-1]
                estimator = estimator.named_steps[last_step_name]
            elif hasattr(estimator, "steps"):
                estimator = estimator.steps[-1][1]

            cls_name = estimator.__class__.__name__.lower()
            effective_type = self.model_type
            if effective_type == "auto" or not effective_type or effective_type == "tree":
                if any(k in cls_name for k in ["linear", "logistic", "ridge", "lasso", "sgd"]):
                    effective_type = "linear"
                elif any(k in cls_name for k in ["forest", "tree", "gradient", "xgb", "boost"]):
                    effective_type = "tree"

            if effective_type == "tree":
                self._explainer = shap.TreeExplainer(estimator)
            elif effective_type == "linear":
                if background_data is not None:
                    if isinstance(background_data, pd.DataFrame):
                        background_data = background_data.values
                    # Use a sample for background
                    sample_size = min(100, len(background_data))
                    bg_sample = background_data[:sample_size]
                    self._explainer = shap.LinearExplainer(estimator, bg_sample)
                else:
                    self._explainer = shap.LinearExplainer(estimator, np.zeros((1, len(self.feature_names))))
            else:
                # Kernel SHAP as fallback
                if background_data is not None:
                    if isinstance(background_data, pd.DataFrame):
                        background_data = background_data.values
                    sample_size = min(50, len(background_data))
                    bg_sample = background_data[:sample_size]
                else:
                    bg_sample = np.zeros((1, len(self.feature_names)))

                def predict_fn(x):
                    if hasattr(self.model, "predict_proba"):
                        return self.model.predict_proba(x)[:, 1]
                    return self.model.predict(x)

                self._explainer = shap.KernelExplainer(predict_fn, bg_sample)

            self._initialized = True
            return True

        except Exception as e:
            self._init_error = str(e)
            self._initialized = True
            logger.warning("Failed to initialize SHAP explainer: %s", e)
            return False

    def explain_prediction(
        self,
        features: dict[str, Any] | np.ndarray | pd.DataFrame,
        prediction_type: str = PredictionType.DEFECT_RISK.value,
        top_n: int = 10,
        background_data: np.ndarray | pd.DataFrame | None = None,
    ) -> PredictionExplanation:
        """
        Generate a local explanation for a single prediction.

        Args:
            features: Feature values for the instance to explain.
            prediction_type: Type of prediction being explained.
            top_n: Number of top features to include.
            background_data: Optional background data for SHAP initialization.

        Returns:
            PredictionExplanation with feature contributions and risk assessment.
        """
        # Convert features to array
        if isinstance(features, dict):
            feature_values = np.array([[features.get(f, 0) for f in self.feature_names]])
        elif isinstance(features, pd.DataFrame):
            feature_values = features[self.feature_names].values
            if feature_values.ndim == 1:
                feature_values = feature_values.reshape(1, -1)
        else:
            feature_values = np.array(features)
            if feature_values.ndim == 1:
                feature_values = feature_values.reshape(1, -1)

        # Get prediction probability
        probability = None
        try:
            if hasattr(self.model, "predict_proba"):
                proba = self.model.predict_proba(feature_values)
                probability = float(proba[0][1]) if proba.shape[1] > 1 else float(proba[0][0])
            elif hasattr(self.model, "predict"):
                pred = self.model.predict(feature_values)
                probability = float(pred[0])
        except Exception as e:
            logger.warning("Failed to get prediction probability: %s", e)

        risk_category = classify_risk(probability)

        # Try SHAP explanation
        shap_succeeded = False
        top_features = []
        raw_shap_values = None

        if self._initialize_explainer(background_data):
            try:
                shap_values = self._explainer.shap_values(feature_values)

                # Handle different SHAP output formats (list, Explanation, or 3D binary array)
                if isinstance(shap_values, list):
                    sv = shap_values[1][0] if len(shap_values) > 1 else shap_values[0][0]
                elif hasattr(shap_values, 'values'):
                    sv = shap_values.values[0]
                else:
                    sv = shap_values[0]

                sv = np.asarray(sv)
                if sv.ndim == 2:
                    sv = sv[:, 1] if sv.shape[1] >= 2 else sv[:, 0]

                raw_shap_values = {
                    self.feature_names[i]: float(sv[i])
                    for i in range(len(self.feature_names))
                }

                # Get top features by absolute SHAP value
                feature_importance = list(zip(self.feature_names, sv, feature_values[0]))
                feature_importance.sort(key=lambda x: abs(x[1]), reverse=True)

                for name, shap_val, feat_val in feature_importance[:top_n]:
                    direction = "increases_risk" if shap_val > 0 else "decreases_risk"
                    top_features.append(FeatureContribution(
                        feature_name=name,
                        feature_value=float(feat_val) if not np.isnan(feat_val) else None,
                        contribution=float(shap_val),
                        direction=direction,
                        description=_get_feature_description(name, float(shap_val), direction),
                    ))

                shap_succeeded = True

            except Exception as e:
                logger.warning("SHAP explanation failed: %s", e)

        # Fallback to built-in feature importance
        if not shap_succeeded:
            top_features = self._fallback_feature_importance(feature_values, top_n)

        explanation_method = "shap" if shap_succeeded else "feature_importance"
        explanation_status = "available" if top_features else "unavailable"

        limitations = []
        if not shap_succeeded:
            limitations.append("SHAP explanations unavailable; using model feature importance as fallback.")
        if self._init_error:
            limitations.append(f"SHAP initialization error: {self._init_error}")
        limitations.append(
            "Feature importance indicates correlation, not causation. "
            "High importance does not prove a feature causes defects."
        )

        return PredictionExplanation(
            prediction_type=prediction_type,
            risk_probability=probability,
            risk_category=risk_category,
            model_name=type(self.model).__name__,
            top_features=top_features,
            explanation_method=explanation_method,
            explanation_status=explanation_status,
            limitations=limitations,
            raw_shap_values=raw_shap_values,
        )

    def _fallback_feature_importance(
        self, feature_values: np.ndarray, top_n: int
    ) -> list[FeatureContribution]:
        """Use built-in feature importance as fallback."""
        try:
            estimator = self.model
            if hasattr(estimator, "named_steps"):
                last_step_name = list(estimator.named_steps.keys())[-1]
                estimator = estimator.named_steps[last_step_name]
            elif hasattr(estimator, "steps"):
                estimator = estimator.steps[-1][1]

            if hasattr(estimator, "feature_importances_"):
                importances = estimator.feature_importances_
            elif hasattr(estimator, "coef_"):
                importances = np.abs(estimator.coef_).flatten()
            else:
                return []

            indexed = list(zip(self.feature_names, importances, feature_values[0]))
            indexed.sort(key=lambda x: abs(x[1]), reverse=True)

            contributions = []
            for name, imp, val in indexed[:top_n]:
                contributions.append(FeatureContribution(
                    feature_name=name,
                    feature_value=float(val) if not np.isnan(val) else None,
                    contribution=float(imp),
                    direction="increases_risk" if imp > 0 else "neutral",
                    description=f"Feature importance: {imp:.4f}",
                ))
            return contributions

        except Exception as e:
            logger.warning("Fallback feature importance failed: %s", e)
            return []

    def global_feature_importance(
        self,
        data: np.ndarray | pd.DataFrame | None = None,
        top_n: int = 20,
    ) -> list[FeatureContribution]:
        """
        Compute global feature importance across the dataset.

        Args:
            data: Dataset to compute SHAP values over. If None, uses built-in importance.
            top_n: Number of top features to return.

        Returns:
            List of FeatureContribution sorted by importance.
        """
        # Try SHAP global importance
        if data is not None and self._initialize_explainer(data):
            try:
                if isinstance(data, pd.DataFrame):
                    sample = data[self.feature_names].head(min(200, len(data)))
                    data_array = sample.values
                else:
                    data_array = data[:min(200, len(data))]

                shap_values = self._explainer.shap_values(data_array)

                if isinstance(shap_values, list):
                    sv = shap_values[1] if len(shap_values) > 1 else shap_values[0]
                elif hasattr(shap_values, 'values'):
                    sv = shap_values.values
                else:
                    sv = shap_values

                mean_abs_shap = np.mean(np.abs(sv), axis=0)
                indexed = list(zip(self.feature_names, mean_abs_shap))
                indexed.sort(key=lambda x: x[1], reverse=True)

                contributions = []
                for name, importance in indexed[:top_n]:
                    contributions.append(FeatureContribution(
                        feature_name=name,
                        feature_value=None,
                        contribution=float(importance),
                        direction="global_importance",
                        description=f"Mean |SHAP|: {importance:.4f}",
                    ))
                return contributions

            except Exception as e:
                logger.warning("Global SHAP failed: %s", e)

        # Fallback
        return self._fallback_feature_importance(
            np.zeros((1, len(self.feature_names))), top_n
        )


def _get_feature_description(name: str, shap_value: float, direction: str) -> str:
    """Generate human-readable description for a feature contribution."""
    magnitude = abs(shap_value)
    if magnitude > 0.5:
        strength = "strongly"
    elif magnitude > 0.1:
        strength = "moderately"
    else:
        strength = "slightly"

    if direction == "increases_risk":
        return f"This feature {strength} increases the predicted risk."
    else:
        return f"This feature {strength} decreases the predicted risk."
