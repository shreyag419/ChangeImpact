"""Stable tabular schemas and raw/filtered dataset persistence."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

COMMIT_COLUMNS = ["repository", "commit_hash", "timestamp", "parent_hashes", "commit_message", "changed_files", "files_changed_count", "is_merge", "excluded", "exclusion_reasons"]
FILE_COLUMNS = ["repository", "commit_hash", "timestamp", "file_path", "old_file_path", "change_type", "lines_added", "lines_deleted", "is_binary", "is_generated", "is_python_source", "is_python_test", "excluded", "exclusion_reasons"]


def frames(commit_rows: list[dict], file_rows: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    commits = pd.DataFrame(commit_rows, columns=COMMIT_COLUMNS)
    files = pd.DataFrame(file_rows, columns=FILE_COLUMNS)
    for frame in (commits, files):
        if not frame.empty:
            frame.sort_values(["timestamp", "repository", "commit_hash"], inplace=True, kind="stable")
    return commits, files


def _serialise_lists(frame: pd.DataFrame, fields: list[str]) -> pd.DataFrame:
    output = frame.copy()
    for field in fields:
        output[field] = output[field].map(json.dumps)
    return output


def write_datasets(commits: pd.DataFrame, files: pd.DataFrame, output_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Write raw extracts and independently filtered copies with fixed schemas."""
    raw_dir, filtered_dir = output_dir / "raw", output_dir / "filtered"
    raw_dir.mkdir(parents=True, exist_ok=True)
    filtered_dir.mkdir(parents=True, exist_ok=True)
    candidate_commits = commits.loc[~commits["excluded"]].copy()
    filtered_files = files.loc[(~files["excluded"]) & files["commit_hash"].isin(candidate_commits["commit_hash"])].copy()
    # A filtered commit describes exactly the retained files, rather than retaining
    # paths that were excluded as generated or binary.
    retained = filtered_files.groupby("commit_hash", sort=False)["file_path"].agg(list)
    filtered_commits = candidate_commits.loc[candidate_commits["commit_hash"].isin(retained.index)].copy()
    filtered_commits["changed_files"] = filtered_commits["commit_hash"].map(retained)
    filtered_commits["files_changed_count"] = filtered_commits["changed_files"].map(len)
    _serialise_lists(commits, ["parent_hashes", "changed_files", "exclusion_reasons"]).to_csv(raw_dir / "commit_history.csv", index=False)
    _serialise_lists(files, ["exclusion_reasons"]).to_csv(raw_dir / "file_changes.csv", index=False)
    _serialise_lists(filtered_commits, ["parent_hashes", "changed_files", "exclusion_reasons"]).to_csv(filtered_dir / "commit_history.csv", index=False)
    _serialise_lists(filtered_files, ["exclusion_reasons"]).to_csv(filtered_dir / "file_changes.csv", index=False)
    return filtered_commits, filtered_files
