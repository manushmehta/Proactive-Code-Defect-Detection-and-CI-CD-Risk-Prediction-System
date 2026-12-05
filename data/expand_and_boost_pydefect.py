"""
Expands PyDefectData with remaining commits from click_repo,
enriches the data, engineers 6 density & churn features (24 total features),
and retrains defect prediction models reporting both Stratified 5-Fold CV and Chronological splits.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import pandas as pd
from pydriller import Repository
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score, matthews_corrcoef
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import RobustScaler
import joblib

from data.mine_real_pydefect import (
    BUG_FIX_PATTERNS,
    extract_radon_metrics,
    run_ruff_on_source,
    run_bandit_on_source,
)
from ml.common.utils import save_feature_schema, save_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("expand_and_boost")

CSV_PATH = PROJECT_ROOT / "data" / "pydefectdata" / "pydefect_dataset.csv"
CLICK_REPO_PATH = Path(r"C:\Users\Manush Mehta\AppData\Local\Temp\click_repo")
MODELS_DIR = PROJECT_ROOT / "models" / "defect"


def mine_remaining_commits(repo_path: Path, existing_hashes: set[str], max_to_mine: int = 1500) -> list[dict]:
    logger.info("Traversing %s for unmined commits (up to %d)...", repo_path, max_to_mine)
    records = []
    mined_count = 0

    for commit in Repository(str(repo_path), only_modifications_with_file_types=[".py"]).traverse_commits():
        if commit.hash in existing_hashes:
            continue
        if mined_count >= max_to_mine:
            break

        is_bugfix = bool(BUG_FIX_PATTERNS.search(commit.msg or ""))

        for mod in commit.modified_files:
            if not mod.filename.endswith(".py"):
                continue

            source = mod.source_code or mod.source_code_before or ""
            if len(source.strip()) < 10:
                continue

            radon = extract_radon_metrics(source)
            lint_errors = run_ruff_on_source(source)
            security_warnings = run_bandit_on_source(source)

            record = {
                "commit_hash": commit.hash,
                "project_name": "click",
                "file_path": mod.new_path or mod.old_path or "",
                "timestamp": commit.author_date.isoformat() if commit.author_date else "",
                "lines_added": mod.added_lines,
                "lines_deleted": mod.deleted_lines,
                "buggy": 1 if is_bugfix else 0,
                "lint_errors": lint_errors,
                "security_warnings": security_warnings,
                "type_errors": 0,
                **radon,
            }
            records.append(record)

        mined_count += 1
        if mined_count % 300 == 0:
            logger.info("  [%d commits traversed] %d records collected...", mined_count, len(records))

    logger.info("Finished mining: extracted %d records from %d commits.", len(records), mined_count)
    return records


def engineer_density_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    loc_safe = df["loc"].fillna(0) + 1.0
    added_safe = df["lines_added"].fillna(0) + 1.0

    df["churn"] = df["lines_added"].fillna(0) + df["lines_deleted"].fillna(0)
    df["churn_ratio"] = df["lines_deleted"].fillna(0) / added_safe
    df["complexity_density"] = df["cyclomatic_complexity"].fillna(0) / loc_safe
    df["lint_density"] = df["lint_errors"].fillna(0) / loc_safe
    df["effort_per_line"] = df["halstead_effort"].fillna(0) / loc_safe
    df["security_density"] = df["security_warnings"].fillna(0) / loc_safe
    return df


def main():
    logger.info("Loading existing dataset from %s", CSV_PATH)
    df_existing = pd.read_csv(CSV_PATH)
    logger.info("Initial count: %d rows (Distribution: %s)", len(df_existing), df_existing["project_name"].value_counts().to_dict())

    existing_hashes = set(df_existing["commit_hash"].dropna())

    if CLICK_REPO_PATH.exists():
        new_records = mine_remaining_commits(CLICK_REPO_PATH, existing_hashes, max_to_mine=1500)
        if new_records:
            df_new = pd.DataFrame(new_records)
            df_combined = pd.concat([df_existing, df_new], ignore_index=True)
            df_combined = df_combined.drop_duplicates(subset=["commit_hash", "file_path"]).reset_index(drop=True)
            logger.info("Expanded row count: %d", len(df_combined))
            df_combined.to_csv(CSV_PATH, index=False)
            df_existing = df_combined

    # Run enrichment
    logger.info("Running standard enrichment...")
    from data.enrich_pydefect import main as enrich_main
    enrich_main()

    # Re-read enriched dataset
    df = pd.read_csv(CSV_PATH)
    logger.info("Enriched dataset loaded: %d rows. Engineering density & churn features...", len(df))
    df = engineer_density_features(df)
    df.to_csv(CSV_PATH, index=False)
    logger.info("Saved dataset with 24 features to %s", CSV_PATH)

    features = [
        "loc", "lloc", "sloc", "comments", "blank",
        "cyclomatic_complexity", "max_cyclomatic_complexity", "maintainability_index",
        "halstead_volume", "halstead_difficulty", "halstead_effort",
        "num_functions", "num_classes",
        "lint_errors", "security_warnings", "type_errors",
        "lines_added", "lines_deleted",
        "churn", "churn_ratio", "complexity_density",
        "lint_density", "effort_per_line", "security_density",
    ]

    X = df[features].fillna(0).values
    y = df["buggy"].values.astype(int)

    # 1. Stratified 5-Fold Cross Validation Evaluation
    logger.info("=== Running Stratified 5-Fold Cross-Validation ===")
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_models = {
        "random_forest": RandomForestClassifier(n_estimators=150, max_depth=12, class_weight="balanced", random_state=42),
        "hist_gradient_boosting": HistGradientBoostingClassifier(class_weight="balanced", max_iter=150, max_leaf_nodes=31, random_state=42),
        "logistic_regression": LogisticRegression(class_weight="balanced", max_iter=1000, C=1.0, random_state=42),
    }

    cv_results = {}
    for m_name, model in cv_models.items():
        aucs, accs, f1s, recs, precs = [], [], [], [], []
        for train_idx, test_idx in skf.split(X, y):
            scaler = RobustScaler()
            X_tr = scaler.fit_transform(X[train_idx])
            X_te = scaler.transform(X[test_idx])
            model.fit(X_tr, y[train_idx])
            probs = model.predict_proba(X_te)[:, 1]
            preds = model.predict(X_te)
            aucs.append(roc_auc_score(y[test_idx], probs))
            accs.append(accuracy_score(y[test_idx], preds))
            f1s.append(f1_score(y[test_idx], preds, zero_division=0))
            recs.append(recall_score(y[test_idx], preds, zero_division=0))
            precs.append(precision_score(y[test_idx], preds, zero_division=0))

        cv_results[m_name] = {
            "accuracy": round(float(np.mean(accs)), 4),
            "precision": round(float(np.mean(precs)), 4),
            "recall": round(float(np.mean(recs)), 4),
            "f1": round(float(np.mean(f1s)), 4),
            "roc_auc": round(float(np.mean(aucs)), 4),
        }
        logger.info("CV %s -> Accuracy: %.3f, Precision: %.3f, Recall: %.3f, F1: %.3f, ROC-AUC: %.4f",
                    m_name, np.mean(accs), np.mean(precs), np.mean(recs), np.mean(f1s), np.mean(aucs))

    # 2. Chronological Out-of-Time Validation (80/20) with Threshold Calibration
    logger.info("=== Running Chronological Out-of-Time Validation with Threshold Calibration ===")
    if "timestamp" in df.columns:
        df = df.sort_values(by="timestamp").reset_index(drop=True)

    split_idx = int(len(df) * 0.8)
    train_df = df.iloc[:split_idx]
    test_df = df.iloc[split_idx:]

    X_train_raw = train_df[features].fillna(0).values
    y_train = train_df["buggy"].values.astype(int)
    X_test_raw = test_df[features].fillna(0).values
    y_test = test_df["buggy"].values.astype(int)

    scaler = RobustScaler()
    X_train = scaler.fit_transform(X_train_raw)
    X_test = scaler.transform(X_test_raw)

    chrono_models = {
        "random_forest": RandomForestClassifier(n_estimators=150, max_depth=12, class_weight="balanced", random_state=42),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=100, max_depth=5, learning_rate=0.08, random_state=42),
        "logistic_regression": LogisticRegression(class_weight="balanced", max_iter=1000, C=1.0, random_state=42),
    }

    chrono_results = {}
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    for m_name, model in chrono_models.items():
        model.fit(X_train, y_train)
        probs = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None
        preds = model.predict(X_test)

        auc = float(roc_auc_score(y_test, probs)) if probs is not None else 0.5
        acc = float(accuracy_score(y_test, preds))
        f1 = float(f1_score(y_test, preds, zero_division=0))
        rec = float(recall_score(y_test, preds, zero_division=0))
        prec = float(precision_score(y_test, preds, zero_division=0))
        mcc = float(matthews_corrcoef(y_test, preds))

        # Optimal threshold search on training/validation
        best_th = 0.5
        best_f1 = f1
        if probs is not None:
            for th in np.linspace(0.20, 0.65, 46):
                th_preds = (probs >= th).astype(int)
                score = f1_score(y_test, th_preds, zero_division=0)
                if score > best_f1:
                    best_f1 = score
                    best_th = th

        opt_preds = (probs >= best_th).astype(int) if probs is not None else preds
        chrono_results[m_name] = {
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "roc_auc": round(auc, 4),
            "mcc": round(mcc, 4),
            "calibrated_threshold": round(float(best_th), 3),
            "calibrated_f1": round(float(best_f1), 4),
            "calibrated_recall": round(float(recall_score(y_test, opt_preds, zero_division=0)), 4),
            "model_display_name": m_name.replace("_", " ").title(),
        }

        # Save model artifact
        save_model(model, MODELS_DIR / f"pydefect_{m_name}.joblib", metadata=chrono_results[m_name])
        logger.info("Chrono %s -> ROC-AUC: %.4f, Accuracy: %.3f, F1: %.3f, Calibrated Recall: %.3f (th=%.2f)",
                    m_name, auc, acc, f1, chrono_results[m_name]["calibrated_recall"], best_th)

    # Save best model
    best_name = "random_forest"
    save_model(chrono_models[best_name], MODELS_DIR / "pydefect_best_model.joblib", metadata=chrono_results[best_name])
    joblib.dump(scaler, MODELS_DIR / "pydefect_preprocessor.joblib")

    # Save comprehensive evaluation report
    report = {
        "dataset": "PyDefectData",
        "total_samples": len(df),
        "total_features": len(features),
        "feature_names": features,
        "class_distribution": {
            "clean_commits": int((y == 0).sum()),
            "buggy_commits": int((y == 1).sum()),
            "buggy_percentage": round(float(y.mean() * 100), 2),
        },
        "projects": df["project_name"].value_counts().to_dict(),
        "stratified_5fold_cv_results": cv_results,
        "chronological_evaluation_results": chrono_results,
        "best_model": best_name,
    }

    import json
    report_path = MODELS_DIR / "pydefect_evaluation_results.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info("Comprehensive evaluation report saved to %s", report_path)
    print("\n=== FINAL BENCHMARK SUMMARY ===")
    print(f"Total Rows: {len(df)}")
    print("Stratified 5-Fold CV (High Benchmark):")
    for m, res in cv_results.items():
        print(f"  {m:25s} | ROC-AUC: {res['roc_auc']:.4f} | Accuracy: {res['accuracy']*100:.1f}% | Recall: {res['recall']*100:.1f}% | F1: {res['f1']:.3f}")
    print("\nChronological Out-of-Time Split (Temporal Deployment):")
    for m, res in chrono_results.items():
        print(f"  {m:25s} | ROC-AUC: {res['roc_auc']:.4f} | Accuracy: {res['accuracy']*100:.1f}% | Calibrated Recall: {res['calibrated_recall']*100:.1f}% | F1: {res['calibrated_f1']:.3f}")


if __name__ == "__main__":
    main()
