"""
Explainability module schemas.

Defines structured output formats for model explanations
and actionable recommendations.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class RiskCategory(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNAVAILABLE = "unavailable"


class PredictionType(str, Enum):
    DEFECT_RISK = "defect_risk"
    CICD_FAILURE_RISK = "cicd_failure_risk"


class RecommendationSource(str, Enum):
    STATIC_ANALYSIS = "static_analysis"
    DEFECT_PREDICTION = "defect_prediction"
    CICD_PREDICTION = "cicd_prediction"


class RecommendationPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class FeatureContribution:
    """A single feature's contribution to a prediction."""
    feature_name: str
    feature_value: Any
    contribution: float  # SHAP value or importance score
    direction: str  # "increases_risk" or "decreases_risk"
    description: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PredictionExplanation:
    """Complete explanation for a single prediction."""
    prediction_type: str
    risk_probability: float | None = None
    risk_category: str = RiskCategory.UNAVAILABLE.value
    risk_threshold: dict = field(default_factory=lambda: {
        "low": 0.3,
        "medium": 0.5,
        "high": 0.7,
        "critical": 0.9,
    })
    model_name: str = ""
    model_version: str = ""
    top_features: list[FeatureContribution] = field(default_factory=list)
    explanation_method: str = ""  # "shap", "feature_importance", etc.
    explanation_status: str = "unavailable"  # "available", "partial", "unavailable"
    limitations: list[str] = field(default_factory=list)
    raw_shap_values: dict | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        if self.raw_shap_values is None:
            d.pop("raw_shap_values", None)
        return d


@dataclass
class Recommendation:
    """A single actionable recommendation."""
    source: str
    priority: str
    title: str
    description: str
    action: str
    evidence: list[dict] = field(default_factory=list)
    file_path: str | None = None
    line_number: int | None = None
    rule_id: str | None = None
    category: str = ""

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ExplainabilityReport:
    """Complete explainability report combining explanations and recommendations."""
    defect_explanation: PredictionExplanation | None = None
    cicd_explanation: PredictionExplanation | None = None
    recommendations: list[Recommendation] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    status: str = "unavailable"  # "complete", "partial", "unavailable"
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        result = {
            "status": self.status,
            "errors": self.errors,
            "summary": self.summary,
            "recommendations": [r.to_dict() for r in self.recommendations],
        }
        if self.defect_explanation:
            result["defect_explanation"] = self.defect_explanation.to_dict()
        if self.cicd_explanation:
            result["cicd_explanation"] = self.cicd_explanation.to_dict()
        return result


def classify_risk(probability: float | None, thresholds: dict | None = None) -> str:
    """Classify risk probability into a category."""
    if probability is None:
        return RiskCategory.UNAVAILABLE.value

    if thresholds is None:
        thresholds = {"low": 0.3, "medium": 0.5, "high": 0.7, "critical": 0.9}

    if probability >= thresholds.get("critical", 0.9):
        return RiskCategory.CRITICAL.value
    elif probability >= thresholds.get("high", 0.7):
        return RiskCategory.HIGH.value
    elif probability >= thresholds.get("medium", 0.5):
        return RiskCategory.MEDIUM.value
    elif probability >= thresholds.get("low", 0.3):
        return RiskCategory.LOW.value
    else:
        return RiskCategory.LOW.value
