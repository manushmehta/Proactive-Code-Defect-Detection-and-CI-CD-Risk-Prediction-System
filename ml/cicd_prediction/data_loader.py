"""
TravisTorrent Dataset Loader for CI/CD Failure Prediction.

Handles loading, schema validation, leak detection, Python-subset filtering,
and binary label generation from TravisTorrent builds.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

logger = logging.getLogger(__name__)

# Official TravisTorrent columns that represent post-execution build output.
# These MUST NEVER be used as model inputs for pre-build failure prediction.
LEAKAGE_COLUMNS: Tuple[str, ...] = (
    "tr_status",
    "tr_log_num_tests_ok",
    "tr_log_num_tests_failed",
    "tr_log_num_tests_run",
    "tr_log_num_tests_skipped",
    "tr_log_testduration",
    "tr_log_buildduration",
)

# Legitimate pre-execution build, git, and repository features
CANDIDATE_FEATURE_COLUMNS: Tuple[str, ...] = (
    "git_num_all_built_commits",
    "git_diff_src_churn",
    "git_diff_test_churn",
    "gh_num_commits_on_files_touched",
    "gh_sloc",
    "gh_test_lines_per_kloc",
    "gh_files_added",
    "gh_files_deleted",
    "gh_files_modified",
    "gh_tests_added",
    "gh_tests_deleted",
    "gh_test_churn",
    "gh_src_churn",
    "gh_num_commits_in_push",
    "gh_is_pr",
    "prev_build_failed",
    "recent_failure_count",
    "consecutive_failures",
)


@dataclass
class DatasetMetadata:
    """Metadata and statistics describing the loaded TravisTorrent dataset."""
    total_records: int
    passed_count: int
    failed_count: int
    failure_rate: float
    python_count: int
    python_failure_rate: float
    detected_leakage_columns: List[str]
    available_feature_columns: List[str]
    filtered_for_python: bool
    is_python_subset_small: bool
    date_range: Tuple[str, str] = ("", "")


class TravisTorrentDataLoader:
    """Loads and validates TravisTorrent dataset for CI/CD failure prediction."""

    def __init__(self, data_path: Optional[Union[str, Path]] = None) -> None:
        if data_path is None:
            # Default to project data directory
            project_root = Path(__file__).resolve().parents[2]
            self.data_path = project_root / "data" / "travistorrent" / "travistorrent_sample_synthetic.csv"
        else:
            self.data_path = Path(data_path)

    def load_data(
        self,
        filter_python: bool = False,
        min_python_threshold: int = 50,
    ) -> Tuple[pd.DataFrame, DatasetMetadata]:
        """
        Load dataset, validate schema, apply chronological sorting,
        generate binary target `is_failed`, and optionally filter Python projects.

        Args:
            filter_python: If True, keep only rows where gh_lang == 'python'.
            min_python_threshold: Threshold below which a warning is flagged for small Python subset.

        Returns:
            Tuple of (prepared DataFrame, DatasetMetadata)
        """
        if not self.data_path.exists():
            raise FileNotFoundError(
                f"TravisTorrent dataset not found at '{self.data_path}'. "
                f"Please ensure dataset file exists or run dataset generator."
            )

        logger.info("Loading TravisTorrent data from %s", self.data_path)
        df = pd.read_csv(self.data_path)

        # 1. Validate Schema
        self._validate_schema(df)

        # 2. Identify Leakage Columns present in file
        detected_leakage = [col for col in LEAKAGE_COLUMNS if col in df.columns and col != "tr_status"]
        if detected_leakage:
            logger.info("Identified %d post-execution leakage columns to isolate: %s",
                        len(detected_leakage), detected_leakage)

        # 3. Create Binary Target Label: 1 = failed/errored, 0 = passed
        status_col = df["tr_status"].astype(str).str.strip().str.lower()
        valid_mask = status_col.isin(["passed", "failed", "errored"])
        if not valid_mask.all():
            invalid_count = (~valid_mask).sum()
            logger.warning("Dropping %d rows with unrecognized tr_status", invalid_count)
            df = df[valid_mask].copy()
            status_col = df["tr_status"].astype(str).str.strip().str.lower()

        df["is_failed"] = status_col.isin(["failed", "errored"]).astype(int)

        # 4. Chronological Sorting
        if "gh_build_started_at" in df.columns:
            df["gh_build_started_at"] = pd.to_datetime(df["gh_build_started_at"], errors="coerce")
            df = df.sort_values(by="gh_build_started_at").reset_index(drop=True)
            date_min = str(df["gh_build_started_at"].min())
            date_max = str(df["gh_build_started_at"].max())
        else:
            date_min, date_max = "unknown", "unknown"

        # Calculate dataset statistics before filtering
        total_records = len(df)
        failed_count = int(df["is_failed"].sum())
        passed_count = total_records - failed_count
        failure_rate = (failed_count / total_records) if total_records > 0 else 0.0

        python_count = 0
        python_failure_rate = 0.0
        if "gh_lang" in df.columns:
            py_mask = df["gh_lang"].astype(str).str.strip().str.lower() == "python"
            python_count = int(py_mask.sum())
            if python_count > 0:
                python_failure_rate = float(df.loc[py_mask, "is_failed"].mean())

        is_python_small = python_count < min_python_threshold

        # Filter for Python if requested
        if filter_python:
            if "gh_lang" not in df.columns:
                logger.warning("'gh_lang' column missing; cannot filter for Python projects.")
            else:
                if is_python_small:
                    logger.warning(
                        "Python project subset is very small (%d samples < %d threshold). "
                        "Model trained solely on Python projects may overfit.",
                        python_count, min_python_threshold
                    )
                df = df[df["gh_lang"].astype(str).str.strip().str.lower() == "python"].reset_index(drop=True)

        # Determine available feature columns (excluding identifiers, targets, and leakage)
        available_features = [
            col for col in CANDIDATE_FEATURE_COLUMNS if col in df.columns
        ]

        metadata = DatasetMetadata(
            total_records=total_records,
            passed_count=passed_count,
            failed_count=failed_count,
            failure_rate=round(failure_rate, 4),
            python_count=python_count,
            python_failure_rate=round(python_failure_rate, 4),
            detected_leakage_columns=detected_leakage,
            available_feature_columns=available_features,
            filtered_for_python=filter_python,
            is_python_subset_small=is_python_small,
            date_range=(date_min, date_max),
        )

        logger.info(
            "Loaded %d records (Failures: %d (%.2f%%), Python records: %d)",
            len(df), failed_count, failure_rate * 100, python_count
        )

        return df, metadata

    def _validate_schema(self, df: pd.DataFrame) -> None:
        """Validate presence of crucial columns."""
        required = ["tr_status"]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(f"Dataset missing mandatory target column(s): {missing}")


def load_travistorrent(
    data_path: Optional[Union[str, Path]] = None,
    filter_python: bool = False,
) -> Tuple[pd.DataFrame, DatasetMetadata]:
    """Convenience function to load and validate TravisTorrent data."""
    loader = TravisTorrentDataLoader(data_path=data_path)
    return loader.load_data(filter_python=filter_python)
