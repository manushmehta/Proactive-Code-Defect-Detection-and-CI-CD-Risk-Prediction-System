"""Tests for Explainability and Recommendation Engine (Part 4)."""

import pytest
from explainability import (
    ExplainabilityReport,
    FeatureContribution,
    PredictionExplanation,
    Recommendation,
    RecommendationEngine,
    ShapExplainer,
    classify_risk,
)


def test_classify_risk_thresholds():
    assert classify_risk(0.10) == "low"
    assert classify_risk(0.55) == "medium"
    assert classify_risk(0.75) == "high"
    assert classify_risk(0.95) == "critical"
    assert classify_risk(None) == "unavailable"


def test_recommendation_engine_static_analysis():
    engine = RecommendationEngine()
    part1_report = {
        "linting": {
            "status": "success",
            "findings": [
                {
                    "file": "main.py",
                    "line": 12,
                    "rule_id": "F401",
                    "message": "unused import 'os'",
                    "severity": "error",
                    "category": "Pyflakes",
                }
            ],
        },
        "type_checking": {
            "status": "success",
            "findings": [
                {
                    "file": "utils.py",
                    "line": 42,
                    "severity": "error",
                    "message": "Incompatible types in assignment",
                }
            ],
        },
        "security": {
            "status": "success",
            "findings": [
                {
                    "rule_id": "B602",
                    "severity": "HIGH",
                    "confidence": "HIGH",
                    "file": "main.py",
                    "line": 75,
                    "message": "subprocess call with shell=True",
                }
            ],
        },
        "metrics": {
            "files": {
                "main.py": {
                    "complexity": {
                        "functions": [
                            {
                                "name": "complex_calculator",
                                "line": 20,
                                "complexity": 18,
                                "rank": "C",
                            }
                        ]
                    }
                }
            }
        },
    }

    report = engine.generate_report(analysis_report=part1_report)
    assert isinstance(report, ExplainabilityReport)
    assert len(report.recommendations) >= 3

    sources = {r.source for r in report.recommendations}
    assert "static_analysis" in sources


def test_recommendation_engine_with_predictions():
    engine = RecommendationEngine()

    defect_expl = PredictionExplanation(
        prediction_type="defect_risk",
        risk_probability=0.82,
        risk_category="high",
        model_name="PyDefect_RandomForest",
        model_version="1.0.0",
        top_features=[
            FeatureContribution(
                feature_name="loc",
                feature_value=500,
                contribution=0.35,
                direction="increases_risk",
                description="High lines of code",
            )
        ],
        explanation_method="feature_importance",
        explanation_status="available",
        limitations=["Subject to training distribution."],
    )

    cicd_expl = PredictionExplanation(
        prediction_type="cicd_failure_risk",
        risk_probability=0.75,
        risk_category="high",
        model_name="TravisTorrent_LogisticRegression",
        model_version="1.0.0",
        top_features=[
            FeatureContribution(
                feature_name="consecutive_failures",
                feature_value=3,
                contribution=0.45,
                direction="increases_risk",
                description="Multiple build failures in a row",
            )
        ],
        explanation_method="linear_coefficients",
        explanation_status="available",
        limitations=["Temporal causality respected."],
    )

    report = engine.generate_report(
        defect_explanation=defect_expl,
        cicd_explanation=cicd_expl,
    )

    assert isinstance(report, ExplainabilityReport)
    assert report.defect_explanation is not None
    assert report.cicd_explanation is not None
    assert report.status == "complete"
    assert len(report.recommendations) >= 2


def test_shap_explainer_initialization():
    explainer = ShapExplainer(model=None, feature_names=["loc", "complexity"])
    assert explainer.feature_names == ["loc", "complexity"]
    global_imp = explainer.global_feature_importance(data=None, top_n=2)
    assert isinstance(global_imp, list)
