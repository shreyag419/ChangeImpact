"""Dataset quality summaries without predictive or future-aware features."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def dataset_quality(commits: pd.DataFrame, files: pd.DataFrame) -> dict:
    files_per_commit = commits["files_changed_count"] if not commits.empty else pd.Series(dtype="float64")
    return {
        "commit_count": int(len(commits)),
        "file_change_count": int(len(files)),
        "unique_files": int(files["file_path"].nunique()) if not files.empty else 0,
        "date_range_utc": {"start": commits["timestamp"].min() if not commits.empty else None, "end": commits["timestamp"].max() if not commits.empty else None},
        "missing_values": {"commit_history": {key: int(value) for key, value in commits.isna().sum().items()}, "file_changes": {key: int(value) for key, value in files.isna().sum().items()}},
        "files_changed_per_commit": {"min": int(files_per_commit.min()) if not files_per_commit.empty else 0, "max": int(files_per_commit.max()) if not files_per_commit.empty else 0, "mean": float(files_per_commit.mean()) if not files_per_commit.empty else 0.0, "median": float(files_per_commit.median()) if not files_per_commit.empty else 0.0},
    }


def write_quality(raw_commits: pd.DataFrame, raw_files: pd.DataFrame, filtered_commits: pd.DataFrame, filtered_files: pd.DataFrame, artifacts_dir: Path) -> Path:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    destination = artifacts_dir / "dataset_quality.json"
    destination.write_text(json.dumps({"raw": dataset_quality(raw_commits, raw_files), "filtered": dataset_quality(filtered_commits, filtered_files)}, indent=2), encoding="utf-8")
    return destination
