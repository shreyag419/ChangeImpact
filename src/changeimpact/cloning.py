"""Full-history cloning and validation of configured source repositories."""

from __future__ import annotations

import logging
from pathlib import Path

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError, NoSuchPathError

LOGGER = logging.getLogger(__name__)


def valid_repository(path: Path) -> bool:
    """Return whether *path* is an accessible Git worktree with at least one commit."""
    try:
        repo = Repo(path)
        repo.git.rev_parse("HEAD")
        return not repo.bare
    except (InvalidGitRepositoryError, NoSuchPathError, GitCommandError):
        return False


def clone_repository(name: str, url: str, destination_root: Path) -> Path:
    """Clone one repository with complete history, or reuse a valid existing clone."""
    destination = destination_root / name
    if valid_repository(destination):
        LOGGER.info("Using existing valid clone: %s", destination)
        return destination
    if destination.exists():
        raise RuntimeError(f"Existing path is not a valid Git repository: {destination}")
    destination_root.mkdir(parents=True, exist_ok=True)
    try:
        LOGGER.info("Cloning %s from %s", name, url)
        Repo.clone_from(url, destination)  # no depth argument: retain complete history
    except GitCommandError as exc:
        raise RuntimeError(f"Could not clone {name} from {url}: {exc}") from exc
    return destination
