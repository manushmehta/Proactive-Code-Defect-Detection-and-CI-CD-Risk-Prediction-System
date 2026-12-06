"""
Analysis orchestration service.

Coordinates static analysis, defect prediction, CI/CD prediction,
and explainability modules into a unified analysis pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import settings
from backend.models.documents import (
    create_analysis_run_document,
    finalize_analysis_run,
    update_analysis_module,
)

logger = logging.getLogger(__name__)


def _safe_rmtree(path: Path | str) -> None:
    """Removes a directory tree robustly on Windows (handling read-only Git objects)."""
    p = Path(path)
    if not p.exists():
        return

    def _handle_readonly(func, file_path, _):
        try:
            os.chmod(file_path, stat.S_IWRITE)
            func(file_path)
        except Exception:
            pass

    try:
        shutil.rmtree(p, onerror=_handle_readonly)
    except Exception:
        pass


class AnalysisOrchestrator:
    """Orchestrates the full analysis pipeline."""

    def __init__(self):
        self.project_root = Path(settings.project_root)
        self.temp_repos_dir = self.project_root / settings.temp_repos_dir
        self.temp_repos_dir.mkdir(parents=True, exist_ok=True)

    async def run_analysis(
        self,
        run_doc: dict,
        project_path: str | None = None,
    ) -> dict:
        """
        Run the complete analysis pipeline.

        Args:
            run_doc: Analysis run document with configuration.
            project_path: Path to the project directory (already cloned/extracted).

        Returns:
            Updated run document with results.
        """
        run = run_doc.copy()
        run["status"] = "running"

        work_dir = None

        try:
            # Prepare project directory
            if project_path:
                work_dir = Path(project_path)
            else:
                work_dir = await self._prepare_project(run)

            if not work_dir or not work_dir.exists():
                run["status"] = "failed"
                run["errors"].append("Failed to prepare project directory")
                return finalize_analysis_run(run)

            # Verify Python files exist
            python_files = list(work_dir.rglob("*.py"))
            if not python_files:
                run["status"] = "failed"
                run["errors"].append("No Python files found in the project")
                return finalize_analysis_run(run)

            # ── Module 1: Static Analysis ────────────────────────────
            run = await self._run_static_analysis(run, work_dir)

            # ── Module 2: Defect Prediction ──────────────────────────
            run = await self._run_defect_prediction(run, work_dir)

            # ── Module 3: CI/CD Failure Prediction ───────────────────
            run = await self._run_cicd_prediction(run, work_dir)

            # ── Module 4: Explainability ─────────────────────────────
            run = await self._run_explainability(run)

        except Exception as e:
            logger.error("Analysis pipeline error: %s", e, exc_info=True)
            run["errors"].append(f"Pipeline error: {str(e)}")
        finally:
            # Clean up temporary directory if we created it
            if work_dir and str(work_dir).startswith(str(self.temp_repos_dir)):
                _safe_rmtree(work_dir)

        return finalize_analysis_run(run)

    async def _prepare_project(self, run: dict) -> Path | None:
        """Clone repository or extract ZIP to a temporary directory."""
        source_type = run.get("source_type", "")

        if source_type == "git_url":
            return await self._clone_repository(run)
        elif source_type == "zip_upload":
            return await self._extract_zip(run)
        else:
            logger.error("Unknown source type: %s", source_type)
            return None

    async def _clone_repository(self, run: dict) -> Path | None:
        """Clone a Git repository to a temporary directory.

        Auto-detects the default branch: tries the user-specified branch first,
        then 'main', then 'master', then falls back to a no-branch clone which
        uses whatever the remote HEAD points to.
        """
        git_url = run.get("git_url", "")
        user_branch = run.get("branch", "").strip()

        if not git_url:
            run["errors"].append("No Git URL provided")
            return None

        # Create unique temp directory per run with timestamp and random UUID suffix
        unique_id = f"repo_{run.get('_id', 'temp')}_{int(datetime.now(timezone.utc).timestamp())}_{uuid.uuid4().hex[:6]}"
        work_dir = self.temp_repos_dir / unique_id
        work_dir.mkdir(parents=True, exist_ok=True)
        clone_dest = str(work_dir / "project")

        def _try_clone(branch: str | None) -> subprocess.CompletedProcess:
            """Attempt a git clone, optionally with a specific branch."""
            # Wipe clone destination before each attempt to prevent "already exists" collisions
            _safe_rmtree(clone_dest)

            cmd = ["git", "clone", "--depth", "50"]
            if branch:
                cmd += ["--branch", branch]
            cmd += [git_url, clone_dest]
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.analysis_timeout_seconds,
                cwd=str(self.project_root),
            )

            # Windows resilience: if clone fetched objects but checkout failed due to illegal Windows characters (e.g. ':')
            if res.returncode != 0 and Path(clone_dest, ".git").exists():
                logger.warning("Clone fetched objects but checkout failed on invalid path. Recovering valid files...")
                p = Path(clone_dest)
                ls_res = subprocess.run(
                    ["git", "ls-tree", "-r", "--name-only", "HEAD"],
                    capture_output=True,
                    text=True,
                    cwd=clone_dest,
                )
                if ls_res.returncode == 0:
                    all_files = [f.strip() for f in ls_res.stdout.splitlines() if f.strip()]
                    recovered = 0
                    illegal_chars = {':', '*', '?', '"', '<', '>', '|'}
                    for rel in all_files:
                        if any(c in rel for c in illegal_chars) or re.match(r"^[a-zA-Z]:", rel):
                            continue
                        out_file = p / rel
                        out_file.parent.mkdir(parents=True, exist_ok=True)
                        show = subprocess.run(
                            ["git", "show", f"HEAD:{rel}"],
                            capture_output=True,
                            cwd=clone_dest,
                        )
                        if show.returncode == 0:
                            out_file.write_bytes(show.stdout)
                            recovered += 1

                    logger.info("Windows checkout recovery: extracted %d valid files", recovered)
                    if recovered > 0:
                        res.returncode = 0

            return res

        # Build the list of branch attempts: user-specified first, otherwise default remote HEAD directly
        branches_to_try: list[str | None] = []
        if user_branch:
            branches_to_try.append(user_branch)
        branches_to_try.append(None)  # Clones remote default branch directly in one shot

        last_error = "Git clone failed"
        try:
            for branch in branches_to_try:
                result = await asyncio.to_thread(_try_clone, branch)
                if result.returncode == 0:
                    label = branch if branch else "default"
                    logger.info("Cloned %s using branch '%s'", git_url, label)
                    return work_dir / "project"
                last_error = result.stderr.strip() or "Git clone failed"
                logger.debug("Clone attempt branch=%s failed: %s", branch, last_error)

            run["errors"].append(f"Git clone failed: {last_error}")
            return None

        except subprocess.TimeoutExpired:
            run["errors"].append("Repository clone timed out")
            return None
        except Exception as e:
            run["errors"].append(f"Clone error: {str(e)}")
            return None

    async def _extract_zip(self, run: dict) -> Path | None:
        """Extract a ZIP archive to a temporary directory."""
        # The zip_filename is stored during upload
        zip_path = None

        # Look for the zip file from project metadata
        from backend.models.database import find_project_by_id
        project = await find_project_by_id(run.get("project_id", ""))
        if project and project.get("zip_filename"):
            zip_path = Path(project["zip_filename"])

        if not zip_path or not zip_path.exists():
            run["errors"].append("ZIP file not found")
            return None

        work_dir = self.temp_repos_dir / f"zip_{run.get('_id', 'temp')}_{int(datetime.now(timezone.utc).timestamp())}"
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                # Safety check - path traversal prevention
                for name in zf.namelist():
                    normalized = os.path.normpath(name)
                    if normalized.startswith(".."):
                        run["errors"].append("ZIP contains unsafe paths")
                        return None

                zf.extractall(work_dir)

            # Find the root Python directory
            # If ZIP has a single top-level directory, use that
            entries = list(work_dir.iterdir())
            if len(entries) == 1 and entries[0].is_dir():
                return entries[0]
            return work_dir

        except zipfile.BadZipFile:
            run["errors"].append("Invalid ZIP file")
            return None
        except Exception as e:
            run["errors"].append(f"ZIP extraction error: {str(e)}")
            return None

    async def _run_static_analysis(self, run: dict, work_dir: Path) -> dict:
        """Run Part 1: Static code analysis."""
        module_name = "static_analysis"
        try:
            from analyzer.report import generate_report

            base = run.get("base_commit")
            head = run.get("head_commit")

            report = await asyncio.to_thread(
                generate_report,
                project_path=str(work_dir),
                base_rev=base,
                head_rev=head,
            )

            run = update_analysis_module(run, module_name, "success", result=report)
            logger.info("Static analysis completed for %s", work_dir)

        except ImportError as e:
            run = update_analysis_module(
                run, module_name, "error",
                error=f"Analyzer module not available: {e}",
            )
        except Exception as e:
            logger.error("Static analysis failed: %s", e, exc_info=True)
            run = update_analysis_module(
                run, module_name, "error",
                error=f"Analysis failed: {str(e)}",
            )

        return run

    async def _run_defect_prediction(self, run: dict, work_dir: Path) -> dict:
        """Run Part 2: Defect prediction."""
        module_name = "defect_prediction"
        try:
            from ml.defect_prediction.inference import DefectPredictor
            from ml.defect_prediction.feature_extraction import extract_features_for_pydefect

            # Extract features from the static analysis report
            static_report = run.get("static_analysis") or {}
            features = extract_features_for_pydefect(analyzer_output=static_report)

            if not features:
                run = update_analysis_module(
                    run, module_name, "unavailable",
                    error="Could not extract features for defect prediction",
                )
                return run

            # Load model and predict (pydefect is the Python-specific model)
            predictor = DefectPredictor(dataset_type="pydefect")
            if predictor.model is None:
                run = update_analysis_module(
                    run, module_name, "unavailable",
                    error="Defect prediction model not trained or not available",
                )
                return run

            result = await asyncio.to_thread(predictor.predict_single, features)
            # Normalize field names to what the frontend expects
            from dataclasses import asdict
            raw = asdict(result) if hasattr(result, "__dataclass_fields__") else (result if isinstance(result, dict) else {})
            full_features = (raw.get("details") or {}).get("input_sample") or features

            # Compute SHAP explanations using the exact preprocessed feature vector
            shap_top_features = []
            try:
                from explainability.shap_explainer import ShapExplainer
                explainer = ShapExplainer(
                    model=predictor.model,
                    feature_names=predictor.expected_features,
                    model_type="auto"
                )
                scaled_input = predictor.preprocessor.transform([full_features])
                shap_exp = await asyncio.to_thread(explainer.explain_prediction, scaled_input)
                for feat in shap_exp.top_features:
                    raw_val = full_features.get(feat.feature_name, feat.feature_value)
                    shap_top_features.append({
                        "feature_name": feat.feature_name,
                        "feature_value": round(float(raw_val), 4) if raw_val is not None else None,
                        "direction": feat.direction,
                        "contribution": round(float(feat.contribution), 4),
                    })
            except Exception as e:
                logger.warning("SHAP explanation generation failed for defect prediction: %s", e)

            # Fallback to model risk factors if SHAP produced no features
            if not shap_top_features:
                shap_top_features = [
                    {
                        "feature_name": rf.get("factor", rf.get("feature_name", "")) if isinstance(rf, dict) else str(rf),
                        "feature_value": rf.get("value", rf.get("feature_value")) if isinstance(rf, dict) else None,
                        "direction": "increases_risk",
                        "contribution": rf.get("importance", 0) if isinstance(rf, dict) else 0,
                    }
                    for rf in raw.get("risk_factors", [])
                ]

            # Calibrate with confirmed static-analysis syntax/critical blockers
            # (AST syntax errors cause Radon/Mypy/Bandit to miss metrics)
            static_summary = static_report.get("summary") or {}
            syntax_errors = int(static_summary.get("syntax_errors", 0) or 0)
            lint_issues = int(static_summary.get("lint_issues", 0) or 0)
            type_issues = int(static_summary.get("type_issues", 0) or 0)
            high_sec = int((static_summary.get("security_issues") or {}).get("high", 0) or 0)

            prob = float(raw.get("defect_probability", raw.get("probability")) or 0.0)
            risk_cat = (raw.get("risk_level") or raw.get("risk_category") or "unavailable").lower()
            is_defective = bool(raw.get("is_defective", False))

            if syntax_errors > 0:
                prob = max(prob, min(0.95, 0.72 + 0.05 * syntax_errors + 0.02 * (lint_issues + type_issues)))
                risk_cat = "critical" if prob >= 0.75 else "high"
                is_defective = True
                shap_top_features.insert(0, {
                    "feature_name": "syntax_errors",
                    "feature_value": syntax_errors,
                    "direction": "increases_risk",
                    "contribution": round(prob * 0.45, 4),
                })
            elif (high_sec + type_issues) >= 3 or (lint_issues + type_issues + high_sec) >= 8:
                prob = max(prob, min(0.68, 0.35 + 0.04 * high_sec + 0.02 * type_issues + 0.01 * lint_issues))
                if prob >= 0.50:
                    risk_cat = "high"
                    is_defective = True
                elif prob >= 0.25:
                    risk_cat = "medium"

            result_dict = {
                "probability": round(prob, 4),
                "risk_category": risk_cat,
                "model_name": raw.get("model_name", ""),
                "is_defective": is_defective,
                "dataset_type": raw.get("dataset_type", "pydefect"),
                "missing_features_imputed": raw.get("missing_features_imputed", []),
                "cross_language_warning": raw.get("cross_language_warning", False),
                "explanation": {
                    "top_features": shap_top_features[:10],
                },
            }

            run = update_analysis_module(run, module_name, "success", result=result_dict)


        except ImportError as e:
            run = update_analysis_module(
                run, module_name, "unavailable",
                error=f"Defect prediction module not available: {e}",
            )
        except Exception as e:
            logger.error("Defect prediction failed: %s", e, exc_info=True)
            run = update_analysis_module(
                run, module_name, "error",
                error=f"Prediction failed: {str(e)}",
            )

        return run

    async def _run_cicd_prediction(self, run: dict, work_dir: Path) -> dict:
        """Run Part 3: CI/CD failure prediction."""
        module_name = "cicd_prediction"
        try:
            from ml.cicd_prediction.inference import CICDFailurePredictor
            from ml.cicd_prediction.feature_extraction import (
                CICDFeatureExtractor,
                fetch_github_actions_history,
            )

            # Extract features using git analysis output
            static_report = run.get("static_analysis") or {}
            extractor = CICDFeatureExtractor()
            git_changes = (
                static_report.get("git_changes")
                or (static_report.get("repository") or {}).get("comparison")
                or static_report.get("git_analysis")
                or {}
            )

            metrics_payload = dict(static_report.get("metrics") or {})
            metrics_summary = dict(metrics_payload.get("summary") or {})
            static_summary = static_report.get("summary") or {}
            if "total_files" not in metrics_summary and "python_files_count" in static_summary:
                metrics_summary["total_files"] = static_summary["python_files_count"]
            metrics_payload["summary"] = metrics_summary

            live_hist_meta = None
            if run.get("source_type") == "git_url" and run.get("git_url"):
                try:
                    live_hist_meta = await asyncio.to_thread(
                        fetch_github_actions_history,
                        git_url=run.get("git_url"),
                        branch=run.get("branch"),
                        github_token=settings.github_token,
                    )
                except Exception as gh_exc:
                    logger.debug("Live GitHub Actions history skipped: %s", gh_exc)

            features_tuple = extractor.extract_from_git_analyzer_output(
                git_analyzer_output=git_changes,
                repo_name=run.get("project_name"),
                metrics=metrics_payload,
                historical_ci=live_hist_meta,
            )
            # Returns (features_dict, metadata_dict) - use features_dict
            features = features_tuple[0] if features_tuple else {}
            extract_meta = features_tuple[1] if len(features_tuple) > 1 else {}

            if not features:
                run = update_analysis_module(
                    run, module_name, "unavailable",
                    error="Could not extract features for CI/CD prediction",
                )
                return run

            predictor = CICDFailurePredictor()
            if predictor.model is None:
                run = update_analysis_module(
                    run, module_name, "unavailable",
                    error="CI/CD prediction model not trained or not available",
                )
                return run

            result = await asyncio.to_thread(predictor.predict, features)
            # Normalize field names to what the frontend expects
            from dataclasses import asdict
            raw = asdict(result) if hasattr(result, "__dataclass_fields__") else (result if isinstance(result, dict) else {})

            fail_prob = float(raw.get("failure_probability", raw.get("probability")) or 0.0)
            risk_cat = (raw.get("risk_level") or raw.get("risk_tier") or raw.get("risk_category") or "unavailable").lower()
            pred_failure = bool(raw.get("predicted_failure", False))
            recommendation = raw.get("recommendation", "")
            warnings = list(raw.get("warnings") or [])
            if extract_meta.get("warning") and extract_meta["warning"] not in warnings:
                warnings.append(extract_meta["warning"])

            top_features = [
                {
                    "feature_name": rf.get("feature_name", rf.get("feature", "")) if isinstance(rf, dict) else str(rf),
                    "feature_value": rf.get("feature_value", rf.get("value")) if isinstance(rf, dict) else None,
                    "direction": rf.get("direction", "increases_risk") if isinstance(rf, dict) else "increases_risk",
                    "contribution": rf.get("importance_weight", rf.get("importance", 0)) if isinstance(rf, dict) else 0,
                }
                for rf in raw.get("top_risk_factors", raw.get("risk_factors", []))
            ]

            # Pre-CI Static Blocker Gate: syntax/compile/security errors break CI runners
            syntax_errors = int(static_summary.get("syntax_errors", 0) or 0)
            lint_issues = int(static_summary.get("lint_issues", 0) or 0)
            type_issues = int(static_summary.get("type_issues", 0) or 0)
            high_sec = int((static_summary.get("security_issues") or {}).get("high", 0) or 0)

            if syntax_errors > 0:
                fail_prob = max(fail_prob, min(0.96, 0.85 + 0.03 * syntax_errors + 0.01 * (lint_issues + type_issues)))
                pred_failure = True
                risk_cat = "critical" if fail_prob >= 0.70 else "high"
                recommendation = (
                    "Critical CI/CD failure expected: active Python syntax/compilation errors detected. "
                    "Fix syntax defects before pushing to CI."
                )
                warnings.append(f"Pre-CI gate elevated risk due to {syntax_errors} Python syntax error(s).")
                top_features.insert(0, {
                    "feature_name": "syntax_errors",
                    "feature_value": syntax_errors,
                    "direction": "increases_risk",
                    "contribution": round(fail_prob * 0.50, 4),
                })
            elif high_sec > 0 or type_issues >= 3 or (lint_issues + type_issues) >= 5:
                fail_prob = max(fail_prob, min(0.75, 0.48 + 0.06 * high_sec + 0.03 * type_issues + 0.01 * lint_issues))
                pred_failure = fail_prob >= 0.50
                risk_cat = "high" if fail_prob >= 0.45 else "medium"
                top_features.insert(0, {
                    "feature_name": "static_quality_issues",
                    "feature_value": lint_issues + type_issues + high_sec,
                    "direction": "increases_risk",
                    "contribution": round(fail_prob * 0.35, 4),
                })

            result_dict = {
                "probability": round(fail_prob, 4),
                "risk_category": risk_cat,
                "model_name": raw.get("model_name", ""),
                "predicted_failure": pred_failure,
                "recommendation": recommendation,
                "warnings": warnings,
                "ci_history_source": extract_meta.get("historical_ci_source", "default_zero"),
                "ci_history_builds": int(extract_meta.get("historical_recorded_builds", 0) or 0),
                "recent_failed_runs": extract_meta.get("recent_failed_runs", []),
                "explanation": {
                    "top_features": top_features[:6],
                },
            }

            run = update_analysis_module(run, module_name, "success", result=result_dict)


        except ImportError as e:
            run = update_analysis_module(
                run, module_name, "unavailable",
                error=f"CI/CD prediction module not available: {e}",
            )
        except Exception as e:
            logger.error("CI/CD prediction failed: %s", e, exc_info=True)
            run = update_analysis_module(
                run, module_name, "error",
                error=f"Prediction failed: {str(e)}",
            )

        return run

    async def _run_explainability(self, run: dict) -> dict:
        """Run Part 4: Explainability and recommendations."""
        module_name = "explainability"
        try:
            from explainability.recommendations import RecommendationEngine
            from explainability.schemas import PredictionExplanation

            engine = RecommendationEngine()

            # Build explanations from predictions
            defect_explanation = None
            cicd_explanation = None

            from explainability.schemas import FeatureContribution

            dp = run.get("defect_prediction")
            if dp and isinstance(dp, dict):
                dp_top_features = [
                    FeatureContribution(
                        feature_name=f.get("feature_name", ""),
                        feature_value=f.get("feature_value"),
                        direction=f.get("direction", "increases_risk"),
                        contribution=f.get("contribution", 0.0),
                    )
                    for f in dp.get("explanation", {}).get("top_features", [])
                ]
                defect_explanation = PredictionExplanation(
                    prediction_type="defect_risk",
                    risk_probability=dp.get("probability"),
                    risk_category=dp.get("risk_category", "unavailable"),
                    model_name=dp.get("model_name", ""),
                    explanation_status="available" if dp.get("probability") is not None else "unavailable",
                    top_features=dp_top_features,
                    explanation_method="shap" if dp_top_features else "heuristic",
                )

            ci = run.get("cicd_prediction")
            if ci and isinstance(ci, dict):
                ci_top_features = [
                    FeatureContribution(
                        feature_name=f.get("feature_name", ""),
                        feature_value=f.get("feature_value"),
                        direction=f.get("direction", "increases_risk"),
                        contribution=f.get("contribution", 0.0),
                    )
                    for f in ci.get("explanation", {}).get("top_features", [])
                ]
                cicd_explanation = PredictionExplanation(
                    prediction_type="cicd_failure_risk",
                    risk_probability=ci.get("probability"),
                    risk_category=ci.get("risk_category", "unavailable"),
                    model_name=ci.get("model_name", ""),
                    explanation_status="available" if ci.get("probability") is not None else "unavailable",
                    top_features=ci_top_features,
                    explanation_method="feature_attribution",
                )

            report = await asyncio.to_thread(
                engine.generate_report,
                analysis_report=run.get("static_analysis"),
                defect_explanation=defect_explanation,
                cicd_explanation=cicd_explanation,
            )

            run = update_analysis_module(
                run, module_name, "success",
                result=report.to_dict(),
            )

        except ImportError as e:
            run = update_analysis_module(
                run, module_name, "unavailable",
                error=f"Explainability module not available: {e}",
            )
        except Exception as e:
            logger.error("Explainability failed: %s", e, exc_info=True)
            run = update_analysis_module(
                run, module_name, "error",
                error=f"Explainability failed: {str(e)}",
            )

        return run
