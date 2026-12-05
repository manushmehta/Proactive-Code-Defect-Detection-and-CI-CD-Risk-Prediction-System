"""
Extract Python-only rows from full TravisTorrent (3.5 GB) in chunks,
map real column names to our model schema, save clean CSV, then retrain.

Run this script locally — it reads the full file in 50k-row chunks so RAM is safe.
"""

from __future__ import annotations
import logging
import json
from pathlib import Path
import pandas as pd
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Paths ──────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path("E:/Final Year Project")
FULL_CSV     = PROJECT_ROOT / "data/travistorrent/final-2017-01-25.csv/final-2017-01-25.csv"
OUT_CSV      = PROJECT_ROOT / "data/travistorrent/travistorrent_python_real.csv"
MODELS_DIR   = PROJECT_ROOT / "models/cicd"

CHUNK_SIZE   = 50_000   # rows per chunk — safe for 8 GB RAM


# ── Column mapping: real TravisTorrent → our model schema ──────────────────────
# Real dataset uses slightly different column names in some cases
COL_MAP = {
    "gh_diff_files_added":    "gh_files_added",
    "gh_diff_files_deleted":  "gh_files_deleted",
    "gh_diff_files_modified": "gh_files_modified",
    "gh_diff_tests_added":    "gh_tests_added",
    "gh_diff_tests_deleted":  "gh_tests_deleted",
}

# Columns we want to keep (our feature set + metadata + target)
KEEP_COLS = [
    # Metadata / target
    "tr_build_id", "gh_project_name", "gh_lang", "git_branch",
    "gh_build_started_at", "tr_status",
    # Post-execution (leakage — kept for completeness, excluded during training)
    "tr_log_num_tests_ok", "tr_log_num_tests_failed",
    "tr_log_num_tests_run", "tr_log_num_tests_skipped",
    "tr_log_testduration", "tr_log_buildduration",
    # Pre-execution features
    "git_num_all_built_commits",
    "git_diff_src_churn", "git_diff_test_churn",
    "gh_num_commits_on_files_touched",
    "gh_sloc", "gh_test_lines_per_kloc",
    "gh_files_added", "gh_files_deleted", "gh_files_modified",
    "gh_tests_added", "gh_tests_deleted",
    "gh_is_pr", "gh_num_commits_in_push",
]

# Derived columns (computed after loading)
DERIVED_COLS = ["gh_test_churn", "gh_src_churn", "prev_build_failed",
                "recent_failure_count", "consecutive_failures"]


def extract_python_rows() -> pd.DataFrame:
    """Read full CSV in chunks, keep only Python rows, map columns."""
    logger.info("Reading %s in %d-row chunks...", FULL_CSV.name, CHUNK_SIZE)

    python_chunks = []
    total_read    = 0
    total_python  = 0

    reader = pd.read_csv(
        FULL_CSV,
        chunksize=CHUNK_SIZE,
        low_memory=False,
        on_bad_lines="skip",
    )

    for i, chunk in enumerate(reader):
        total_read += len(chunk)

        # Filter Python only
        if "gh_lang" in chunk.columns:
            mask   = chunk["gh_lang"].astype(str).str.lower().str.strip() == "python"
            py_chunk = chunk[mask].copy()
        else:
            py_chunk = chunk.copy()

        if py_chunk.empty:
            if i % 10 == 0:
                logger.info("Chunk %d: %d rows read, %d Python so far", i, total_read, total_python)
            continue

        # Rename columns to match our schema
        py_chunk.rename(columns=COL_MAP, inplace=True)

        # Keep only relevant columns (those that exist)
        available = [c for c in KEEP_COLS if c in py_chunk.columns]
        py_chunk   = py_chunk[available]

        # Compute derived columns
        src_churn  = py_chunk.get("git_diff_src_churn",  pd.Series(0, index=py_chunk.index)).fillna(0)
        test_churn = py_chunk.get("git_diff_test_churn", pd.Series(0, index=py_chunk.index)).fillna(0)
        py_chunk["gh_src_churn"]  = (src_churn + py_chunk.get("gh_files_modified", pd.Series(0, index=py_chunk.index)).fillna(0))
        py_chunk["gh_test_churn"] = test_churn

        python_chunks.append(py_chunk)
        total_python += len(py_chunk)

        if i % 5 == 0:
            logger.info("Chunk %d: %d rows read, %d Python rows collected", i, total_read, total_python)

    logger.info("Done reading. Total rows: %d | Python rows: %d (%.1f%%)",
                total_read, total_python, 100 * total_python / max(total_read, 1))

    df = pd.concat(python_chunks, ignore_index=True)
    return df


def add_historical_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add prev_build_failed, recent_failure_count, consecutive_failures chronologically."""
    logger.info("Computing historical build features...")

    df["gh_build_started_at"] = pd.to_datetime(df["gh_build_started_at"], errors="coerce", utc=True)
    df = df.sort_values("gh_build_started_at").reset_index(drop=True)

    # Binary target
    status = df["tr_status"].astype(str).str.strip().str.lower()
    df = df[status.isin(["passed", "failed", "errored"])].copy()
    df["is_failed"] = df["tr_status"].astype(str).str.strip().str.lower().isin(["failed", "errored"]).astype(int)

    prev_failed   = []
    recent_count  = []
    consecutive   = []
    proj_history: dict = {}

    for _, row in df.iterrows():
        proj    = str(row.get("gh_project_name", "unknown"))
        is_fail = int(row["is_failed"])
        history = proj_history.get(proj, [])

        prev_failed.append(history[-1] if history else 0)
        recent_count.append(sum(history[-5:]) if history else 0)

        consec = 0
        for h in reversed(history):
            if h == 1:
                consec += 1
            else:
                break
        consecutive.append(consec)

        history.append(is_fail)
        proj_history[proj] = history[-20:]

    df["prev_build_failed"]    = prev_failed
    df["recent_failure_count"] = recent_count
    df["consecutive_failures"] = consecutive
    return df


def retrain_cicd(df: pd.DataFrame) -> None:
    """Retrain CI/CD models on the real TravisTorrent Python subset."""
    import sys
    sys.path.insert(0, str(PROJECT_ROOT))

    from ml.cicd_prediction.preprocessing import CICDDataPreprocessor, temporal_train_test_split
    from ml.cicd_prediction.evaluate import evaluate_models_on_dataset, save_evaluation_report
    import joblib

    logger.info("=== Retraining CI/CD models on real TravisTorrent Python data ===")
    logger.info("Dataset size: %d rows | Failure rate: %.1f%%",
                len(df), df["is_failed"].mean() * 100)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # Temporal split
    train_df, test_df = temporal_train_test_split(df, test_size=0.20)
    y_train = train_df["is_failed"].values
    y_test  = test_df["is_failed"].values

    logger.info("Train: %d | Test: %d", len(train_df), len(test_df))

    # Preprocess
    preprocessor = CICDDataPreprocessor()
    X_train = preprocessor.fit_transform(train_df, y_train)
    X_test  = preprocessor.transform(test_df)

    # Train 3 models
    from sklearn.linear_model    import LogisticRegression
    from sklearn.ensemble        import RandomForestClassifier, GradientBoostingClassifier

    pos  = int(y_train.sum())
    neg  = len(y_train) - pos
    ratio = float(neg / max(pos, 1))
    logger.info("Class ratio: %.2f", ratio)

    models = {
        "LogisticRegression": LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42),
        "RandomForest":       RandomForestClassifier(n_estimators=100, max_depth=10,
                                                     class_weight="balanced_subsample",
                                                     random_state=42, n_jobs=-1),
        "GradientBoosting":   GradientBoostingClassifier(n_estimators=100, max_depth=5,
                                                          learning_rate=0.1, random_state=42),
    }

    metrics_all = []
    best_f1, best_name, best_model = -1, "", None

    for name, model in models.items():
        logger.info("Training %s ...", name)
        model.fit(X_train, y_train)

        from ml.cicd_prediction.evaluate import compute_metrics
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else np.zeros(len(y_test))
        m = compute_metrics(y_test, y_pred, y_prob, model_name=name, dataset_name="Real TravisTorrent Python")
        metrics_all.append(m)
        logger.info("  %s → P=%.3f R=%.3f F1=%.3f AUC=%.3f", name, m.precision, m.recall, m.f1, m.roc_auc)

        joblib.dump(model, MODELS_DIR / f"{name.lower()}.joblib")
        if m.f1 > best_f1:
            best_f1, best_name, best_model = m.f1, name, model

    # Save artifacts
    preprocessor.save(MODELS_DIR / "preprocessor.joblib")

    schema_info = {
        "features":       preprocessor.feature_names_,
        "feature_count":  len(preprocessor.feature_names_),
        "medians":        preprocessor.feature_medians_,
    }
    with open(MODELS_DIR / "feature_schema.json", "w") as f:
        json.dump(schema_info, f, indent=2)

    best_meta = {
        "best_model_name":       best_name,
        "best_model_path":       f"{best_name.lower()}.joblib",
        "evaluation":            {"f1": best_f1},
        "total_records_trained": len(train_df),
        "total_records_tested":  len(test_df),
        "data_source":           "Real TravisTorrent final-2017-01-25 (Python subset)",
    }
    with open(MODELS_DIR / "best_model_metadata.json", "w") as f:
        json.dump(best_meta, f, indent=2)

    save_evaluation_report(metrics_all, MODELS_DIR)
    logger.info("=== Best model: %s (F1=%.3f) — saved to %s ===", best_name, best_f1, MODELS_DIR)


def main():
    # Step 1 — Extract Python rows from full dataset
    if OUT_CSV.exists():
        logger.info("Python subset CSV already exists (%s). Loading it...", OUT_CSV)
        df = pd.read_csv(OUT_CSV, low_memory=False)
        df["gh_build_started_at"] = pd.to_datetime(df["gh_build_started_at"], errors="coerce", utc=True)
    else:
        df = extract_python_rows()

        # Step 2 — Add historical features
        df = add_historical_features(df)

        # Fill missing numeric cols with 0
        num_cols = ["git_num_all_built_commits", "git_diff_src_churn", "git_diff_test_churn",
                    "gh_num_commits_on_files_touched", "gh_sloc", "gh_test_lines_per_kloc",
                    "gh_files_added", "gh_files_deleted", "gh_files_modified",
                    "gh_tests_added", "gh_tests_deleted", "gh_test_churn", "gh_src_churn",
                    "gh_num_commits_in_push", "gh_is_pr",
                    "prev_build_failed", "recent_failure_count", "consecutive_failures",
                    "tr_log_num_tests_ok", "tr_log_num_tests_failed",
                    "tr_log_num_tests_run", "tr_log_num_tests_skipped",
                    "tr_log_testduration", "tr_log_buildduration"]
        for col in num_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        # Save Python subset (for future fast reuse)
        OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(OUT_CSV, index=False)
        logger.info("Saved Python subset: %d rows → %s", len(df), OUT_CSV)

    logger.info("Python subset: %d rows | Failure rate: %.1f%%",
                len(df), df["is_failed"].mean() * 100 if "is_failed" in df.columns else 0)

    # Step 3 — Retrain
    retrain_cicd(df)

    # Step 4 — Update default data loader path to point to real file
    logger.info("All done! Models saved to %s", MODELS_DIR)


if __name__ == "__main__":
    main()
