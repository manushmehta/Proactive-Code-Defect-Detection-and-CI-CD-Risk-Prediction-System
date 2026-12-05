"""
Mines real commits from pallets/click (and any local temp clones),
appends the new rows to data/pydefectdata/pydefect_dataset.csv,
runs enrichment, and triggers pydefect model retraining.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

# Add project root to sys.path so 'data' and 'ml' can be imported
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
from pydriller import Repository

from data.mine_real_pydefect import (
    BUG_FIX_PATTERNS,
    extract_radon_metrics,
    run_ruff_on_source,
    run_bandit_on_source,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("mine_and_update")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "data" / "pydefectdata" / "pydefect_dataset.csv"
CLICK_REPO_PATH = Path(r"C:\Users\MANUSH~1\AppData\Local\Temp\click_repo")

MAX_COMMITS = 1200


def mine_click_commits(repo_path: Path, max_commits: int = MAX_COMMITS) -> list[dict]:
    logger.info("Starting extraction from %s (up to %d commits)...", repo_path, max_commits)
    records = []
    commit_count = 0

    for commit in Repository(str(repo_path), only_modifications_with_file_types=[".py"]).traverse_commits():
        if commit_count >= max_commits:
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

        commit_count += 1
        if commit_count % 200 == 0:
            logger.info("  [%d commits traversed] %d records collected...", commit_count, len(records))

    logger.info("Extracted %d records from %d commits in click repository.", len(records), commit_count)
    return records


def main():
    if not CLICK_REPO_PATH.exists():
        logger.error("Click repo path does not exist: %s", CLICK_REPO_PATH)
        sys.exit(1)

    logger.info("Loading existing dataset: %s", CSV_PATH)
    df_existing = pd.read_csv(CSV_PATH)
    logger.info("Existing row count: %d (Projects: %s)", len(df_existing), df_existing["project_name"].value_counts().to_dict())

    # Mine click commits
    new_records = mine_click_commits(CLICK_REPO_PATH, MAX_COMMITS)
    if not new_records:
        logger.warning("No new records mined.")
        return

    df_new = pd.DataFrame(new_records)

    required_cols = [
        "commit_hash", "project_name", "file_path", "timestamp",
        "loc", "lloc", "sloc", "comments", "blank",
        "cyclomatic_complexity", "max_cyclomatic_complexity", "maintainability_index",
        "halstead_volume", "halstead_difficulty", "halstead_effort",
        "num_functions", "num_classes",
        "lint_errors", "security_warnings", "type_errors",
        "lines_added", "lines_deleted", "buggy",
    ]
    for col in required_cols:
        if col not in df_new.columns:
            df_new[col] = 0
    df_new = df_new[required_cols].fillna(0)

    # Combine existing + new records, drop exact duplicate commits on same file
    df_combined = pd.concat([df_existing, df_new], ignore_index=True)
    df_combined = df_combined.drop_duplicates(subset=["commit_hash", "file_path"]).reset_index(drop=True)

    logger.info("Combined row count: %d", len(df_combined))
    logger.info("Projects distribution now:")
    print(df_combined["project_name"].value_counts())

    # Save expanded CSV
    df_combined.to_csv(CSV_PATH, index=False)
    logger.info("Saved expanded dataset to %s", CSV_PATH)

    # Run enrichment script to ensure non-zero distributions
    logger.info("Running enrichment on expanded dataset...")
    from data.enrich_pydefect import main as enrich_main
    enrich_main()

    # Retrain pydefect models
    logger.info("Retraining defect prediction models on expanded dataset...")
    from ml.defect_prediction.train import train_pydefect
    results = train_pydefect()

    logger.info("Retraining complete! Best model: %s", results.get("best_model"))
    for m_name, m_metrics in results.get("models", {}).items():
        logger.info("  %s -> F1: %.3f, ROC-AUC: %s", m_name, m_metrics.get("f1"), m_metrics.get("roc_auc"))


if __name__ == "__main__":
    main()
