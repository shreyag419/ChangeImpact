"""Configuration defaults and JSON overrides for repository mining."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path


SUPPORTED_REPOSITORIES = {
    "flask": "https://github.com/pallets/flask.git",
    "requests": "https://github.com/psf/requests.git",
    "click": "https://github.com/pallets/click.git",
    "fastapi": "https://github.com/fastapi/fastapi.git",
    "httpx": "https://github.com/encode/httpx.git",
    "rich": "https://github.com/Textualize/rich.git",
    "pydantic": "https://github.com/pydantic/pydantic.git",
    "pytest": "https://github.com/pytest-dev/pytest.git",
}


@dataclass
class MiningConfig:
    repositories: dict[str, str] = field(default_factory=lambda: SUPPORTED_REPOSITORIES.copy())
    exclude_merge_commits: bool = True
    max_files_per_commit: int = 250
    generated_path_patterns: list[str] = field(default_factory=lambda: [
        "**/migrations/**", "**/vendor/**", "**/node_modules/**", "**/dist/**",
        "**/build/**", "**/__pycache__/**", "*.min.js", "*.map",
    ])
    generated_file_suffixes: list[str] = field(default_factory=lambda: [".pyc", ".pyo"])

    @classmethod
    def from_json(cls, path: str | Path | None) -> "MiningConfig":
        if path is None:
            return cls()
        with Path(path).open(encoding="utf-8") as handle:
            supplied = json.load(handle)
        valid = {item.name for item in fields(cls)}
        unknown = set(supplied) - valid
        if unknown:
            raise ValueError(f"Unknown configuration field(s): {', '.join(sorted(unknown))}")
        return cls(**supplied)
