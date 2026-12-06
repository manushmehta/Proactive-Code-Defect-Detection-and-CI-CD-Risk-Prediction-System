"""
Actionable recommendations engine.

Generates evidence-based recommendations from static analysis findings,
defect predictions, and CI/CD failure predictions.
"""

from __future__ import annotations

import logging
from typing import Any

from explainability.schemas import (
    ExplainabilityReport,
    PredictionExplanation,
    Recommendation,
    RecommendationPriority,
    RecommendationSource,
    classify_risk,
)

logger = logging.getLogger(__name__)


class RecommendationEngine:
    """Generates actionable recommendations from analysis results."""

    def generate_report(
        self,
        analysis_report: dict | None = None,
        defect_explanation: PredictionExplanation | None = None,
        cicd_explanation: PredictionExplanation | None = None,
    ) -> ExplainabilityReport:
        """
        Generate a complete explainability report with recommendations.

        Args:
            analysis_report: Static analysis JSON report from Part 1.
            defect_explanation: Defect prediction explanation from Part 2.
            cicd_explanation: CI/CD prediction explanation from Part 3.

        Returns:
            ExplainabilityReport with all recommendations.
        """
        recommendations: list[Recommendation] = []
        errors: list[str] = []
        has_any_content = False

        # Part 1: Static analysis recommendations
        if analysis_report:
            try:
                sa_recs = self._recommendations_from_static_analysis(analysis_report)
                recommendations.extend(sa_recs)
                has_any_content = True
            except Exception as e:
                errors.append(f"Error generating static analysis recommendations: {e}")
                logger.error("Static analysis recommendations failed: %s", e)

        # Part 2: Defect prediction recommendations
        if defect_explanation and defect_explanation.explanation_status != "unavailable":
            try:
                dp_recs = self._recommendations_from_defect_prediction(defect_explanation)
                recommendations.extend(dp_recs)
                has_any_content = True
            except Exception as e:
                errors.append(f"Error generating defect prediction recommendations: {e}")
                logger.error("Defect prediction recommendations failed: %s", e)

        # Part 3: CI/CD prediction recommendations
        if cicd_explanation and cicd_explanation.explanation_status != "unavailable":
            try:
                ci_recs = self._recommendations_from_cicd_prediction(cicd_explanation)
                recommendations.extend(ci_recs)
                has_any_content = True
            except Exception as e:
                errors.append(f"Error generating CI/CD prediction recommendations: %s", e)
                logger.error("CI/CD prediction recommendations failed: %s", e)

        # Sort by priority
        priority_order = {
            RecommendationPriority.CRITICAL.value: 0,
            RecommendationPriority.HIGH.value: 1,
            RecommendationPriority.MEDIUM.value: 2,
            RecommendationPriority.LOW.value: 3,
        }
        recommendations.sort(key=lambda r: priority_order.get(r.priority, 99))

        # Build summary
        summary = self._build_summary(recommendations, defect_explanation, cicd_explanation)

        status = "complete" if has_any_content and not errors else (
            "partial" if has_any_content else "unavailable"
        )

        return ExplainabilityReport(
            defect_explanation=defect_explanation,
            cicd_explanation=cicd_explanation,
            recommendations=recommendations,
            summary=summary,
            status=status,
            errors=errors,
        )

    def _recommendations_from_static_analysis(
        self, report: dict
    ) -> list[Recommendation]:
        """Generate recommendations from Part 1 static analysis findings."""
        recommendations = []

        # 1. Syntax errors from AST analysis and Ruff error-recovering parser
        ast_analysis = report.get("ast_analysis", {})
        ast_files = ast_analysis.get("files", {})
        syntax_errors = []
        seen_syntax = set()
        if isinstance(ast_files, dict):
            for file_path, file_data in ast_files.items():
                if isinstance(file_data, dict) and (file_data.get("status") == "error" or file_data.get("syntax_error")):
                    se = file_data.get("syntax_error") or {}
                    line = se.get("line", 1)
                    seen_syntax.add((str(file_path), int(line)))
                    syntax_errors.append({
                        "file": file_path,
                        "line": line,
                        "rule": "invalid-syntax",
                        "message": se.get("message", "Syntax error in file"),
                        "code_snippet": se.get("code_snippet", ""),
                        "target_line": se.get("target_line", ""),
                    })

        linting = report.get("linting", {})
        all_lint_findings = linting.get("findings", [])
        for lf in all_lint_findings:
            rule = str(lf.get("rule_id") or lf.get("code") or "")
            if rule == "invalid-syntax" or "syntax" in rule.lower():
                fpath = lf.get("file", lf.get("filename", ""))
                line = lf.get("line", lf.get("location", {}).get("row", 0))
                key = (str(fpath), int(line or 0))
                if key not in seen_syntax:
                    seen_syntax.add(key)
                    syntax_errors.append({
                        "file": fpath,
                        "line": line,
                        "rule": rule or "invalid-syntax",
                        "message": lf.get("message", "Syntax error in file"),
                        "code_snippet": lf.get("code_snippet", ""),
                        "target_line": lf.get("target_line", ""),
                    })

        # Check summary syntax_errors or syntax_analysis errors
        syntax_count = max(report.get("summary", {}).get("syntax_errors", 0), len(syntax_errors))
        if syntax_errors or syntax_count > 0:
            recommendations.append(Recommendation(
                source=RecommendationSource.STATIC_ANALYSIS.value,
                priority=RecommendationPriority.CRITICAL.value,
                title="Fix Python Syntax Errors",
                description=(
                    f"Found {syntax_count} syntax error(s). "
                    "These files cannot be parsed, compiled, or executed by the Python runtime."
                ),
                action="Review all reported file and line numbers (also check the Static Analysis tab for every line), and correct syntax defects immediately.",
                evidence=syntax_errors[:10],
                category="syntax",
            ))

        # 2. Linting findings (excluding invalid-syntax already grouped above)
        findings = [
            f for f in all_lint_findings
            if str(f.get("rule_id") or f.get("code") or "") != "invalid-syntax"
        ]
        if findings:
            # Group critical/error findings
            error_findings = [
                f for f in findings
                if str(f.get("severity", "")).lower() in ("error", "e", "f", "critical", "high")
                or str(f.get("category", "")).lower() in ("error", "pyflakes")
            ]
            if error_findings:
                evidence = [
                    {
                        "file": f.get("file", f.get("filename", "")),
                        "line": f.get("line", f.get("location", {}).get("row", 0)),
                        "rule": f.get("rule_id", f.get("code", "")),
                        "message": f.get("message", ""),
                        "code_snippet": f.get("code_snippet", ""),
                        "target_line": f.get("target_line", ""),
                    }
                    for f in error_findings[:5]
                ]
                recommendations.append(Recommendation(
                    source=RecommendationSource.STATIC_ANALYSIS.value,
                    priority=RecommendationPriority.HIGH.value,
                    title="Fix Critical Linting Errors",
                    description=(
                        f"Found {len(error_findings)} critical linting error(s) "
                        "that may indicate runtime exceptions, undefined variables, or syntax issues."
                    ),
                    action=(
                        "Review and fix the reported errors. "
                        "Run `ruff check --fix` for auto-fixable issues."
                    ),
                    evidence=evidence,
                    category="linting",
                ))

            # Style/convention findings
            style_findings = [
                f for f in findings
                if str(f.get("severity", "")).lower() not in ("error", "e", "f", "critical", "high")
            ]
            if style_findings:
                recommendations.append(Recommendation(
                    source=RecommendationSource.STATIC_ANALYSIS.value,
                    priority=RecommendationPriority.LOW.value,
                    title="Address Code Style and Hygiene Issues",
                    description=(
                        f"Found {len(style_findings)} code style issue(s). "
                        "Consistent style improves readability and maintainability."
                    ),
                    action="Run `ruff check --fix` and `ruff format` to auto-fix style issues.",
                    evidence=[
                        {
                            "file": f.get("file", f.get("filename", "")),
                            "line": f.get("line", 0),
                            "rule": f.get("rule_id", f.get("code", "")),
                            "message": f.get("message", ""),
                            "code_snippet": f.get("code_snippet", ""),
                            "target_line": f.get("target_line", ""),
                        }
                        for f in style_findings[:5]
                    ],
                    category="linting",
                ))

        # 3. Type checking findings
        type_checking = report.get("type_checking", {})
        type_findings = type_checking.get("findings", [])
        if type_findings:
            evidence = [
                {
                    "file": f.get("file", ""),
                    "line": f.get("line", 0),
                    "rule": f.get("code", f.get("error_code", "type-check")),
                    "message": f.get("message", ""),
                    "code_snippet": f.get("code_snippet", ""),
                    "target_line": f.get("target_line", ""),
                }
                for f in type_findings[:5]
            ]
            recommendations.append(Recommendation(
                source=RecommendationSource.STATIC_ANALYSIS.value,
                priority=RecommendationPriority.MEDIUM.value,
                title="Resolve Type Checking Errors",
                description=(
                    f"Found {len(type_findings)} static type error(s). "
                    "Type errors can indicate logic bugs, API misuse, or unhandled None values."
                ),
                action=(
                    "Add or correct type annotations. "
                    "Review mypy errors and fix type inconsistencies."
                ),
                evidence=evidence,
                category="type_checking",
            ))

        # 4. Security findings
        security = report.get("security", {})
        sec_findings = security.get("findings", [])
        if sec_findings:
            high_findings = [
                f for f in sec_findings
                if str(f.get("severity", "")).upper() in ("HIGH", "MEDIUM")
            ]
            if high_findings:
                evidence = [
                    {
                        "file": f.get("file", f.get("filename", "")),
                        "line": f.get("line", f.get("line_number", 0)),
                        "rule_id": f.get("rule_id", f.get("test_id", "SECURITY")),
                        "severity": f.get("severity", ""),
                        "confidence": f.get("confidence", ""),
                        "message": f.get("message", ""),
                        "code_snippet": f.get("code_snippet", ""),
                        "target_line": f.get("target_line", ""),
                    }
                    for f in high_findings[:5]
                ]
                recommendations.append(Recommendation(
                    source=RecommendationSource.STATIC_ANALYSIS.value,
                    priority=RecommendationPriority.CRITICAL.value,
                    title="Address Security-Related Findings",
                    description=(
                        f"Found {len(high_findings)} medium/high severity security finding(s). "
                        "These patterns may indicate potential security vulnerabilities."
                    ),
                    action=(
                        "Review each finding carefully. Replace unsafe patterns "
                        "(e.g., eval, shell=True, hardcoded passwords) with safer alternatives."
                    ),
                    evidence=evidence,
                    category="security",
                ))
            else:
                recommendations.append(Recommendation(
                    source=RecommendationSource.STATIC_ANALYSIS.value,
                    priority=RecommendationPriority.LOW.value,
                    title="Review Low-Severity Security Practices",
                    description=f"Identified {len(sec_findings)} low-severity security finding(s).",
                    action="Review flagged modules for adherence to security best practices.",
                    evidence=[
                        {"rule_id": f.get("rule_id", f.get("test_id", "")), "message": f.get("message", "")}
                        for f in sec_findings[:3]
                    ],
                    category="security",
                ))

        # 5. Complexity findings
        metrics = report.get("metrics", {})
        files_metrics = metrics.get("files", {}) or metrics.get("file_metrics", [])
        high_complexity_functions = []
        if isinstance(files_metrics, dict):
            for file_path, fm in files_metrics.items():
                max_cc = fm.get("complexity_max", fm.get("max_complexity", 0))
                if max_cc > 10:
                    high_complexity_functions.append({
                        "file": file_path,
                        "complexity": max_cc,
                        "mi": fm.get("maintainability_index"),
                    })
        elif isinstance(files_metrics, list):
            for fm in files_metrics:
                for func in fm.get("functions", []):
                    cc = func.get("complexity", 0)
                    if cc > 10:
                        high_complexity_functions.append({
                            "file": fm.get("file", ""),
                            "function": func.get("name", ""),
                            "complexity": cc,
                            "line": func.get("line", 0),
                        })

        if high_complexity_functions:
            recommendations.append(Recommendation(
                source=RecommendationSource.STATIC_ANALYSIS.value,
                priority=RecommendationPriority.MEDIUM.value,
                title="Refactor High-Complexity Functions",
                description=(
                    f"Found {len(high_complexity_functions)} function(s)/module(s) with "
                    "cyclomatic complexity > 10. High complexity correlates "
                    "with increased defect probability and maintenance difficulty."
                ),
                action=(
                    "Consider breaking complex functions into smaller, "
                    "more focused functions. Extract conditional logic "
                    "into helper methods."
                ),
                evidence=high_complexity_functions[:5],
                category="complexity",
            ))

        return recommendations

    def _recommendations_from_defect_prediction(
        self, explanation: PredictionExplanation
    ) -> list[Recommendation]:
        """Generate recommendations from Part 2 defect prediction."""
        recommendations = []

        if explanation.risk_probability is None:
            return recommendations

        risk = (explanation.risk_category or "").lower()

        if risk in ("high", "critical"):
            top_features_text = ""
            if explanation.top_features:
                risk_features = [
                    f for f in explanation.top_features
                    if f.direction == "increases_risk"
                ][:3]
                if risk_features:
                    feature_names = ", ".join(f.feature_name for f in risk_features)
                    top_features_text = f" Key risk factors: {feature_names}."

            recommendations.append(Recommendation(
                source=RecommendationSource.DEFECT_PREDICTION.value,
                priority=RecommendationPriority.HIGH.value,
                title="High Defect Risk Detected",
                description=(
                    f"The model estimates a {explanation.risk_probability:.1%} probability "
                    f"of defect-proneness (category: {risk}).{top_features_text} "
                    "This is a statistical estimate based on code complexity and historical churn."
                ),
                action=(
                    "Prioritize thorough code review. Focus on the areas "
                    "identified by the risk factors. Consider additional unit and integration testing."
                ),
                category="defect_prediction",
            ))

        elif risk in ("medium", "moderate"):
            recommendations.append(Recommendation(
                source=RecommendationSource.DEFECT_PREDICTION.value,
                priority=RecommendationPriority.MEDIUM.value,
                title="Moderate Defect Risk Detected",
                description=(
                    f"The model estimates a {explanation.risk_probability:.1%} probability "
                    "of defect-proneness. This warrants attention but indicates manageable risk."
                ),
                action=(
                    "Ensure standard code review practices are followed. "
                    "Check test coverage for changed and complex files."
                ),
                category="defect_prediction",
            ))
        else:
            recommendations.append(Recommendation(
                source=RecommendationSource.DEFECT_PREDICTION.value,
                priority=RecommendationPriority.LOW.value,
                title="Low Defect Risk Profile",
                description=(
                    f"The model estimates a low {explanation.risk_probability:.1%} probability "
                    "of latent defects. Metrics indicate healthy code structure."
                ),
                action=(
                    "Maintain continuous unit testing and peer code reviews for newly introduced features."
                ),
                category="defect_prediction",
            ))

        # Feature-specific recommendations
        if explanation.top_features:
            for feat in explanation.top_features[:3]:
                if feat.direction == "increases_risk":
                    rec = self._feature_specific_recommendation(feat, "defect")
                    if rec:
                        recommendations.append(rec)

        return recommendations

    def _recommendations_from_cicd_prediction(
        self, explanation: PredictionExplanation
    ) -> list[Recommendation]:
        """Generate recommendations from Part 3 CI/CD failure prediction."""
        recommendations = []

        if explanation.risk_probability is None:
            return recommendations

        risk = (explanation.risk_category or "").lower()

        if risk in ("high", "critical"):
            top_risk = [
                f for f in (explanation.top_features or [])
                if f.direction == "increases_risk"
            ]
            driver_names = {f.feature_name.lower() for f in top_risk}
            steps: list[str] = []
            if "prev_build_failed" in driver_names or "consecutive_failures" in driver_names:
                steps.append(
                    "Inspect recent failing CI workflow logs (especially recurring failures or action_required checks) and fix or revert the breaking commit."
                )
            if "recent_failure_count" in driver_names:
                steps.append(
                    "Audit flaky tests, pinned dependencies, and GitHub Actions workflow permissions/timeouts across recent runs."
                )
            if "static_quality_issues" in driver_names or "syntax_errors" in driver_names:
                steps.append(
                    "Fix the flagged syntax, security, and type errors locally (via the Static Analysis / Recommendations AI Fix tools) before pushing to CI."
                )
            if not steps:
                steps.append(
                    "Check for test changes, dependency updates, or configuration modifications, and run tests locally before pushing."
                )

            recommendations.append(Recommendation(
                source=RecommendationSource.CICD_PREDICTION.value,
                priority=RecommendationPriority.CRITICAL.value if risk == "critical" else RecommendationPriority.HIGH.value,
                title="High CI/CD Failure Risk Predicted",
                description=(
                    f"The model estimates a {explanation.risk_probability:.1%} probability "
                    f"of build failure (category: {risk}). "
                    + (
                        f"Primary drivers: {', '.join(f.feature_name for f in top_risk[:4])}."
                        if top_risk
                        else "This prediction is based on historical patterns and code change metrics."
                    )
                ),
                action=" ".join(steps),
                category="cicd_prediction",
            ))
        else:
            recommendations.append(Recommendation(
                source=RecommendationSource.CICD_PREDICTION.value,
                priority=RecommendationPriority.LOW.value,
                title="Stable CI/CD Pipeline Health",
                description=(
                    f"Predicted build failure probability is low ({explanation.risk_probability:.1%}). "
                    "Commit batch size and test churn metrics suggest pipeline execution should succeed."
                ),
                action=(
                    "Continue running automated test suites on push and pull requests."
                ),
                category="cicd_prediction",
            ))

        # Feature-specific recommendations (cover top 5 drivers so streak/static blockers aren't skipped)
        if explanation.top_features:
            for feat in explanation.top_features[:5]:
                if feat.direction == "increases_risk":
                    rec = self._feature_specific_recommendation(feat, "cicd")
                    if rec:
                        recommendations.append(rec)

        return recommendations

    def _feature_specific_recommendation(
        self, feature: Any, context: str
    ) -> Recommendation | None:
        """Generate a recommendation based on a specific influential feature."""
        name = feature.feature_name.lower()

        # Map feature names to actionable recommendations
        feature_recs = {
            # Complexity-related
            "cyclomatic_complexity": (
                "Reduce code complexity",
                "High cyclomatic complexity increases maintenance difficulty and defect risk.",
                "Refactor complex functions into smaller, focused units.",
            ),
            "avg_complexity": (
                "Reduce average complexity",
                "High average complexity across files suggests widespread maintainability issues.",
                "Apply the Single Responsibility Principle to simplify functions.",
            ),
            # Size-related
            "loc": (
                "Review large files",
                "Large files are harder to maintain and more prone to defects.",
                "Consider splitting large files into focused modules.",
            ),
            "lines_added": (
                "Review large changes carefully",
                "Large code changes are more likely to introduce defects.",
                "Break large changes into smaller, reviewable commits.",
            ),
            # Churn-related
            "src_churn": (
                "Investigate high source code churn",
                "High code churn indicates instability and increases defect risk.",
                "Stabilize frequently-changed code through refactoring and better tests.",
            ),
            "test_churn": (
                "Review test changes",
                "Significant test changes may indicate evolving requirements or unstable tests.",
                "Ensure tests are robust and cover the intended behavior.",
            ),
            # CI-related
            "prev_build_failed": (
                "Address previous build failure",
                "A recently failed build increases the probability of subsequent failures.",
                "Review and fix the root cause of the previous failure before proceeding.",
            ),
            "consecutive_failures": (
                "Address recurring CI failures",
                "Multiple consecutive failures suggest a systemic issue.",
                "Investigate infrastructure, dependencies, and test reliability.",
            ),
            "recent_failure_rate": (
                "Improve build stability",
                "A high recent failure rate suggests ongoing CI issues.",
                "Audit the CI pipeline configuration and test suite reliability.",
            ),
            "recent_failure_count": (
                "Reduce recent CI failure frequency",
                "Multiple recent workflow runs failed in the active history window.",
                "Inspect recent failed runs, isolate flaky tests or broken PR branches, and fix recurring environment/dependency failures.",
            ),
            "static_quality_issues": (
                "Resolve static quality blockers before CI",
                "High lint, type, or high-severity security counts are elevating CI/CD failure risk.",
                "Run Ruff, Mypy, and Bandit locally (or apply AI Fixes in the Static Analysis tab) before triggering cloud CI runners.",
            ),
            "syntax_errors": (
                "Fix syntax blockers before CI",
                "Unparseable Python syntax guarantees an immediate CI failure.",
                "Correct all reported syntax errors locally before pushing to GitHub.",
            ),
        }

        for key, (title, desc, action) in feature_recs.items():
            if key in name:
                source = (
                    RecommendationSource.DEFECT_PREDICTION.value
                    if context == "defect"
                    else RecommendationSource.CICD_PREDICTION.value
                )
                return Recommendation(
                    source=source,
                    priority=RecommendationPriority.MEDIUM.value,
                    title=title,
                    description=desc,
                    action=action,
                    evidence=[{
                        "feature": feature.feature_name,
                        "value": feature.feature_value,
                        "contribution": feature.contribution,
                    }],
                    category=f"{context}_feature",
                )

        return None

    def _build_summary(
        self,
        recommendations: list[Recommendation],
        defect_explanation: PredictionExplanation | None,
        cicd_explanation: PredictionExplanation | None,
    ) -> dict:
        """Build a summary of the explainability report."""
        summary = {
            "total_recommendations": len(recommendations),
            "by_priority": {},
            "by_source": {},
        }

        for r in recommendations:
            summary["by_priority"][r.priority] = summary["by_priority"].get(r.priority, 0) + 1
            summary["by_source"][r.source] = summary["by_source"].get(r.source, 0) + 1

        if defect_explanation and defect_explanation.risk_probability is not None:
            summary["defect_risk"] = {
                "probability": defect_explanation.risk_probability,
                "category": defect_explanation.risk_category,
                "model": defect_explanation.model_name,
                "explanation_method": defect_explanation.explanation_method,
            }

        if cicd_explanation and cicd_explanation.risk_probability is not None:
            summary["cicd_risk"] = {
                "probability": cicd_explanation.risk_probability,
                "category": cicd_explanation.risk_category,
                "model": cicd_explanation.model_name,
                "explanation_method": cicd_explanation.explanation_method,
            }

        return summary
