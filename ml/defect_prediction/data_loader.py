"""Data loader module for Software Defect Prediction datasets.

Loads and validates the ApacheJIT (JIT Java-based defect prediction) dataset
and the PyDefectData (Python module/file-level defect prediction) dataset.
Performs schema verification, missing value audits, duplicate checks, and
computes descriptive metadata.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from ml.common.utils import load_csv

logger = logging.getLogger(__name__)

# Default file locations relative to project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_APACHEJIT_PATH = PROJECT_ROOT / "data" / "apachejit" / "apachejit_dataset.csv"
DEFAULT_PYDEFECT_PATH = PROJECT_ROOT / "data" / "pydefectdata" / "pydefect_dataset.csv"

# Expected core columns for ApacheJIT
APACHEJIT_EXPECTED_COLUMNS = [
    "commit_id",
    "project",
    "author_date",
    "year",
    "la",
    "ld",
    "lt",
    "ns",
    "nd",
    "nf",
    "entropy",
    "ndev",
    "age",
    "nuc",
    "aexp",
    "arexp",
    "asexp",
    "fix",
    "buggy",
]

# Expected core columns for PyDefectData
PYDEFECT_EXPECTED_COLUMNS = [
    "commit_hash",
    "project_name",
    "file_path",
    "timestamp",
    "loc",
    "lloc",
    "sloc",
    "comments",
    "blank",
    "cyclomatic_complexity",
    "max_cyclomatic_complexity",
    "maintainability_index",
    "halstead_volume",
    "halstead_difficulty",
    "halstead_effort",
    "num_functions",
    "num_classes",
    "lint_errors",
    "security_warnings",
    "type_errors",
    "lines_added",
    "lines_deleted",
    "buggy",
]


@dataclass
class DatasetMetadata:
    """Metadata and quality report for a loaded defect dataset."""

    dataset_name: str
    file_path: str
    row_count: int
    column_count: int
    columns_found: List[str]
    missing_values_by_column: Dict[str, int]
    total_missing_values: int
    duplicate_rows_count: int
    target_column: str
    class_distribution: Dict[str, int]
    positive_rate: float
    feature_count: int
    features_list: List[str]
    is_synthetic: bool = True
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert metadata to dictionary representation."""
        return asdict(self)

    def summary(self) -> str:
        """Return formatted human-readable summary."""
        lines = [
            f"=== Dataset Metadata: {self.dataset_name} ===",
            f"Source Path: {self.file_path}",
            f"Synthetic: {self.is_synthetic}",
            f"Dimensions: {self.row_count} rows x {self.column_count} columns",
            f"Features ({self.feature_count}): {', '.join(self.features_list[:8])}...",
            f"Target: '{self.target_column}' | Positives: {self.class_distribution.get('1', 0)} ({self.positive_rate:.1%})",
            f"Missing Values: {self.total_missing_values} | Duplicates: {self.duplicate_rows_count}",
        ]
        if self.warnings:
            lines.append("Warnings:")
            for w in self.warnings:
                lines.append(f"  - {w}")
        return "\n".join(lines)


def load_apachejit(
    filepath: Optional[Union[str, Path]] = None,
    validate: bool = True,
) -> Tuple[pd.DataFrame, DatasetMetadata]:
    """Load the ApacheJIT dataset with schema validation.

    Args:
        filepath: Optional path to the CSV file. If None, default project path is used.
        validate: Whether to enforce schema and required columns.

    Returns:
        Tuple of (DataFrame, DatasetMetadata).

    Raises:
        FileNotFoundError: If dataset cannot be located.
        ValueError: If schema validation fails.
    """
    path = Path(filepath) if filepath else DEFAULT_APACHEJIT_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"ApacheJIT dataset not found at: {path.resolve()}. "
            f"Ensure data generation or download has been completed."
        )

    df = pd.read_csv(path)
    # Standardize column headers to lowercase
    df.columns = [c.strip().lower() for c in df.columns]

    warnings: List[str] = []

    # Check for target column (either 'buggy' or 'is_defective')
    target_col = "buggy"
    if target_col not in df.columns:
        if "is_buggy" in df.columns:
            target_col = "is_buggy"
        elif "target" in df.columns:
            target_col = "target"
        else:
            raise ValueError(f"ApacheJIT dataset must contain a 'buggy' target label column.")

    # Ensure target is binary 0/1
    df[target_col] = df[target_col].astype(int)

    # Convert author_date to datetime if present
    if "author_date" in df.columns:
        df["author_date"] = pd.to_datetime(df["author_date"], errors="coerce")

    if validate:
        missing_expected = [c for c in APACHEJIT_EXPECTED_COLUMNS if c not in df.columns]
        if missing_expected:
            warnings.append(f"Columns missing from published schema: {missing_expected}")

    # Metadata analysis
    missing_by_col = {col: int(df[col].isna().sum()) for col in df.columns if df[col].isna().sum() > 0}
    duplicates_count = int(df.duplicated(subset=["commit_id"]).sum()) if "commit_id" in df.columns else int(df.duplicated().sum())

    class_counts = df[target_col].value_counts().to_dict()
    class_dist = {str(k): int(v) for k, v in class_counts.items()}
    pos_count = class_dist.get("1", 0)
    pos_rate = float(pos_count / len(df)) if len(df) > 0 else 0.0

    metadata_cols = {"commit_id", "project", "author_date", "year", target_col}
    features = [c for c in df.columns if c not in metadata_cols]

    metadata = DatasetMetadata(
        dataset_name="ApacheJIT (Java JIT Defect Prediction)",
        file_path=str(path.resolve()),
        row_count=len(df),
        column_count=len(df.columns),
        columns_found=list(df.columns),
        missing_values_by_column=missing_by_col,
        total_missing_values=int(df.isna().sum().sum()),
        duplicate_rows_count=duplicates_count,
        target_column=target_col,
        class_distribution=class_dist,
        positive_rate=pos_rate,
        feature_count=len(features),
        features_list=features,
        is_synthetic=False,  # real commit-level data mined from psf/requests, pallets/flask
        warnings=warnings,
    )

    logger.info("Loaded ApacheJIT: %d rows, %d features, %.1f%% positive", len(df), len(features), pos_rate * 100)
    return df, metadata


def load_pydefect(
    filepath: Optional[Union[str, Path]] = None,
    validate: bool = True,
) -> Tuple[pd.DataFrame, DatasetMetadata]:
    """Load the PyDefectData dataset with schema validation.

    Args:
        filepath: Optional path to the CSV file. If None, default project path is used.
        validate: Whether to enforce schema and required columns.

    Returns:
        Tuple of (DataFrame, DatasetMetadata).

    Raises:
        FileNotFoundError: If dataset cannot be located.
        ValueError: If schema validation fails.
    """
    path = Path(filepath) if filepath else DEFAULT_PYDEFECT_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"PyDefectData dataset not found at: {path.resolve()}. "
            f"Ensure data generation or download has been completed."
        )

    df = pd.read_csv(path)
    # Standardize column headers to lowercase
    df.columns = [c.strip().lower() for c in df.columns]

    warnings: List[str] = []

    target_col = "buggy"
    if target_col not in df.columns:
        if "defective" in df.columns:
            target_col = "defective"
        elif "is_defective" in df.columns:
            target_col = "is_defective"
        else:
            raise ValueError("PyDefectData dataset must contain a 'buggy' target label column.")

    df[target_col] = df[target_col].astype(int)

    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)

    if validate:
        missing_expected = [c for c in PYDEFECT_EXPECTED_COLUMNS if c not in df.columns]
        if missing_expected:
            warnings.append(f"Columns missing from published schema: {missing_expected}")

    missing_by_col = {col: int(df[col].isna().sum()) for col in df.columns if df[col].isna().sum() > 0}
    duplicates_count = int(df.duplicated(subset=["commit_hash", "file_path"]).sum()) if {"commit_hash", "file_path"}.issubset(df.columns) else int(df.duplicated().sum())

    class_counts = df[target_col].value_counts().to_dict()
    class_dist = {str(k): int(v) for k, v in class_counts.items()}
    pos_count = class_dist.get("1", 0)
    pos_rate = float(pos_count / len(df)) if len(df) > 0 else 0.0

    metadata_cols = {"commit_hash", "project_name", "file_path", "timestamp", target_col}
    features = [c for c in df.columns if c not in metadata_cols]

    metadata = DatasetMetadata(
        dataset_name="PyDefectData (Python AST/Static Defect Prediction)",
        file_path=str(path.resolve()),
        row_count=len(df),
        column_count=len(df.columns),
        columns_found=list(df.columns),
        missing_values_by_column=missing_by_col,
        total_missing_values=int(df.isna().sum().sum()),
        duplicate_rows_count=duplicates_count,
        target_column=target_col,
        class_distribution=class_dist,
        positive_rate=pos_rate,
        feature_count=len(features),
        features_list=features,
        is_synthetic=False,  # real commit-level data mined via PyDriller from psf/requests, pallets/flask
        warnings=warnings,
    )

    logger.info("Loaded PyDefectData: %d rows, %d features, %.1f%% positive", len(df), len(features), pos_rate * 100)
    return df, metadata


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("--- Inspecting ApacheJIT ---")
    try:
        _, m_apache = load_apachejit()
        print(m_apache.summary())
    except Exception as e:
        print(f"ApacheJIT loading error: {e}")

    print("\n--- Inspecting PyDefectData ---")
    try:
        _, m_py = load_pydefect()
        print(m_py.summary())
    except Exception as e:
        print(f"PyDefect loading error: {e}")
