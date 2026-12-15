"""Descriptive dataset audit and chronological, repository-isolated splits."""
from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path

import pandas as pd

HELD_OUT = {"pydantic", "pytest"}


def create_reports(data_dir: Path, output_dir: Path) -> dict:
    raw = pd.read_csv(data_dir / "raw" / "commit_history.csv")
    commits = pd.read_csv(data_dir / "filtered" / "commit_history.csv")
    files = pd.read_csv(data_dir / "filtered" / "file_changes.csv")
    output_dir.mkdir(parents=True, exist_ok=True)
    report = {}
    manifests = []
    for name, group in commits.groupby("repository", sort=True):
        group = group.sort_values(["timestamp", "commit_hash"], kind="stable").copy()
        changes = files[files.repository == name]
        python = changes[changes.is_python_source.astype(str).str.lower().eq("true")]
        tests = python.is_python_test.astype(str).str.lower().eq("true")
        counts = python.groupby("commit_hash").file_path.nunique()
        pairs = set()
        for _, paths in python.groupby("commit_hash").file_path:
            pairs.update(combinations(sorted(set(paths)), 2))
        n = len(group)
        if name in HELD_OUT:
            group["split"] = "unseen_repository_test"
        else:
            train, validation = int(n * .70), int(n * .85)
            # A timestamp tie must stay within one split; otherwise a nominally
            # chronological boundary could place simultaneous events on both sides.
            while 0 < train < n and group.iloc[train - 1].timestamp == group.iloc[train].timestamp:
                train += 1
            validation = max(validation, train)
            while 0 < validation < n and group.iloc[validation - 1].timestamp == group.iloc[validation].timestamp:
                validation += 1
            group["split"] = ["train"] * train + ["validation"] * (validation - train) + ["test"] * (n - validation)
        manifests.append(group[["repository", "commit_hash", "timestamp", "parent_hashes", "split"]])
        sizes = group.files_changed_count
        report[name] = {
            "raw_commits": int((raw.repository == name).sum()), "filtered_commits": n,
            "unique_python_source_files": int(python.loc[~tests, "file_path"].nunique()),
            "unique_python_test_files": int(python.loc[tests, "file_path"].nunique()),
            "single_file_commits": int((sizes == 1).sum()), "multi_file_commits": int((sizes > 1).sum()),
            "potential_multi_python_events": int((counts > 1).sum()),
            "mean_files": float(sizes.mean()), "median_files": float(sizes.median()),
            "commit_size_distribution": {"1": int((sizes == 1).sum()), "2-5": int(sizes.between(2, 5).sum()), "6-10": int(sizes.between(6, 10).sum()), "11+": int((sizes > 10).sum())},
            "date_min": str(group.timestamp.min()), "date_max": str(group.timestamp.max()),
            "unique_cochange_pairs": len(pairs), "renames": int((changes.change_type == "R").sum()), "deletions": int((changes.change_type == "D").sum()),
            "duplicate_commits": int(group.duplicated(["commit_hash"]).sum()),
            "duplicate_file_records": int(changes.duplicated(["commit_hash", "file_path"]).sum()),
            "missing_commit_values": {k: int(v) for k, v in group.isna().sum().items()},
            "missing_file_values": {k: int(v) for k, v in changes.isna().sum().items()},
            "split_counts": {k: int(v) for k, v in group.split.value_counts().items()},
        }
    if manifests:
        pd.concat(manifests, ignore_index=True).to_csv(output_dir / "split_manifest.csv", index=False)
    (output_dir / "dataset_readiness.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
