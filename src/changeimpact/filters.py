"""Configurable commit and file exclusion rules."""

from __future__ import annotations

from pathlib import PurePosixPath

from .config import MiningConfig


def is_generated_file(path: str, config: MiningConfig) -> bool:
    normalized = path.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    return any(candidate.match(pattern) for pattern in config.generated_path_patterns) or normalized.endswith(tuple(config.generated_file_suffixes))


def commit_exclusion_reasons(is_merge: bool, files_changed_count: int, config: MiningConfig) -> list[str]:
    reasons: list[str] = []
    if config.exclude_merge_commits and is_merge:
        reasons.append("merge_commit")
    if files_changed_count > config.max_files_per_commit:
        reasons.append("large_commit")
    return reasons


def file_exclusion_reasons(is_binary: bool, is_generated: bool) -> list[str]:
    reasons: list[str] = []
    if is_binary:
        reasons.append("binary_file")
    if is_generated:
        reasons.append("generated_file")
    return reasons
