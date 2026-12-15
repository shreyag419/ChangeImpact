"""Chronological Git commit and file-level change extraction."""

from __future__ import annotations

import logging
import hashlib
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from git import NULL_TREE, Repo
from tqdm import tqdm

from .config import MiningConfig
from .filters import commit_exclusion_reasons, file_exclusion_reasons, is_generated_file

LOGGER = logging.getLogger(__name__)


def _timestamp(commit) -> str:
    return datetime.fromtimestamp(commit.committed_date, tz=UTC).isoformat()


def _line_stats(commit, diff, current_path: str, old_path: str | None) -> tuple[int | None, int | None]:
    """Read Git's per-commit numstat once, matching either side of a rename."""
    if diff.change_type == "R" and diff.a_blob and diff.b_blob and diff.a_blob.hexsha == diff.b_blob.hexsha:
        return 0, 0
    stats = commit.stats.files
    for candidate in (current_path, old_path):
        if candidate and candidate in stats:
            item = stats[candidate]
            return int(item["insertions"]), int(item["deletions"])
    # Git abbreviates some renamed path names in numstat. Preserve the record even
    # when it cannot be matched precisely, rather than inventing line counts.
    return None, None


def _classify_python(path: str) -> tuple[bool, bool]:
    lower = path.lower()
    is_python = lower.endswith(".py")
    name = Path(lower).name
    is_test = is_python and (name.startswith("test_") or name.endswith("_test.py") or "/tests/" in f"/{lower}")
    return is_python, is_test


def _is_binary(diff) -> bool:
    """Detect Git-style binary content without treating ordinary text as binary."""
    blob = diff.b_blob or diff.a_blob
    if blob is None:
        return False
    mime_type = getattr(blob, "mime_type", "")
    if mime_type.startswith("text/") or mime_type in {"application/json", "application/xml", "application/javascript"}:
        return False
    if mime_type.startswith(("image/", "audio/", "video/")) or mime_type in {"application/pdf", "application/zip", "application/gzip"}:
        return True
    try:
        return b"\x00" in blob.data_stream.read(8192)
    except OSError:
        LOGGER.warning("Could not inspect possible binary file: %s", diff.b_path or diff.a_path)
        return False


def mine_repository(repository_name: str, repository_path: Path, config: MiningConfig, max_commits: int | None = None, cache_dir: Path | None = None) -> tuple[list[dict], list[dict]]:
    """Extract raw commit/file records in oldest-to-newest order from one repository."""
    repo = Repo(repository_path)
    commits = list(repo.iter_commits("HEAD", max_count=max_commits))
    commit_rows: list[dict] = []
    file_rows: list[dict] = []
    fingerprint = hashlib.sha256(json.dumps({"schema": 1, "config": asdict(config)}, sort_keys=True).encode()).hexdigest()
    cache_root = cache_dir / repository_name / fingerprint if cache_dir else None
    if cache_root:
        cache_root.mkdir(parents=True, exist_ok=True)
    for commit in tqdm(reversed(commits), total=len(commits), desc=f"Mining {repository_name}", unit="commit"):
        cache_file = cache_root / f"{commit.hexsha}.json" if cache_root else None
        if cache_file and cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached["schema"] == 1 and cached["commit"]["commit_hash"] == commit.hexsha and cached["commit"]["repository"] == repository_name:
                    commit_rows.append(cached["commit"])
                    file_rows.extend(cached["files"])
                    continue
            except (ValueError, KeyError, OSError, TypeError):
                LOGGER.warning("Ignoring invalid cache entry %s", cache_file)
        parent = commit.parents[0] if commit.parents else None
        # Git's -M switch is required for reliable rename status rather than
        # representing a move as an unrelated deletion and addition.
        # Commit.diff is expressed from the commit back to its comparison point;
        # reverse it so paths and A/D statuses describe parent -> commit.
        diffs = commit.diff(parent if parent else NULL_TREE, R=True, M=True)
        timestamp = _timestamp(commit)
        changes: list[dict] = []
        for diff in diffs:
            path = (diff.b_path or diff.a_path or "").replace("\\", "/")
            old_path = (diff.a_path or "").replace("\\", "/") or None
            change_type = diff.change_type or "M"
            added, deleted = _line_stats(commit, diff, path, old_path)
            binary = _is_binary(diff)
            generated = is_generated_file(path, config)
            python_source, python_test = _classify_python(path)
            changes.append({
                "repository": repository_name, "commit_hash": commit.hexsha, "timestamp": timestamp,
                "file_path": path, "old_file_path": old_path, "change_type": change_type,
                "lines_added": added, "lines_deleted": deleted, "is_binary": binary,
                "is_generated": generated, "is_python_source": python_source, "is_python_test": python_test,
            })
        is_merge = len(commit.parents) > 1
        commit_reasons = commit_exclusion_reasons(is_merge, len(changes), config)
        changed_paths = [change["file_path"] for change in changes]
        commit_rows.append({
            "repository": repository_name, "commit_hash": commit.hexsha, "timestamp": timestamp,
            "parent_hashes": [parent_commit.hexsha for parent_commit in commit.parents],
            "commit_message": " ".join(commit.message.split()), "changed_files": changed_paths,
            "files_changed_count": len(changes), "is_merge": is_merge,
            "excluded": bool(commit_reasons), "exclusion_reasons": commit_reasons,
        })
        for change in changes:
            reasons = commit_reasons + file_exclusion_reasons(change["is_binary"], change["is_generated"])
            change["excluded"] = bool(reasons)
            change["exclusion_reasons"] = reasons
            file_rows.append(change)
        if cache_file:
            temporary = cache_file.with_suffix(f".{os.getpid()}.tmp")
            temporary.write_text(json.dumps({"schema": 1, "commit": commit_rows[-1], "files": changes}), encoding="utf-8")
            os.replace(temporary, cache_file)
    LOGGER.info("Mined %d commits and %d file changes from %s", len(commit_rows), len(file_rows), repository_name)
    return commit_rows, file_rows
