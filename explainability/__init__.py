"""
Explainability module for the Proactive Code Defect Detection
and CI/CD Risk Prediction System.

Provides SHAP-based model explanations, feature importance analysis,
and actionable recommendations from static analysis and ML predictions.
"""

from explainability.schemas import (
    ExplainabilityReport,
    FeatureContribution,
    PredictionExplanation,
    Recommendation,
    RiskCategory,
    classify_risk,
)
from explainability.shap_explainer import ShapExplainer
from explainability.recommendations import RecommendationEngine

__all__ = [
    "ShapExplainer",
    "RecommendationEngine",
    "ExplainabilityReport",
    "FeatureContribution",
    "PredictionExplanation",
    "Recommendation",
    "RiskCategory",
    "classify_risk",
]
