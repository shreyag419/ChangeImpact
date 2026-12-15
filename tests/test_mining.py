from pathlib import Path

from git import Actor, Repo

from changeimpact.config import MiningConfig
from changeimpact.datasets import frames, write_datasets
from changeimpact.mining import mine_repository


def _commit(repo: Repo, filename: str, content: str, message: str) -> None:
    path = Path(repo.working_tree_dir) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    repo.index.add([filename])
    person = Actor("Test User", "test@example.com")
    repo.index.commit(message, author=person, committer=person)


def test_mining_classifies_changes_and_writes_raw_and_filtered(tmp_path):
    repo = Repo.init(tmp_path / "sample")
    _commit(repo, "src/app.py", "print('one')\n", "initial")
    _commit(repo, "tests/test_app.py", "def test_ok():\n    assert True\n", "add test")
    app = Path(repo.working_tree_dir) / "src/app.py"
    app.write_text("print('one')\nprint('two')\n", encoding="utf-8")
    repo.index.add(["src/app.py"])
    repo.index.commit("modify app")
    repo.git.mv("src/app.py", "src/renamed.py")
    repo.index.commit("rename app")
    repo.index.remove(["tests/test_app.py"], working_tree=True)
    repo.index.commit("delete test")

    commits, files = mine_repository("sample", Path(repo.working_tree_dir), MiningConfig())
    assert len(commits) == 5
    assert [row["timestamp"] for row in commits] == sorted(row["timestamp"] for row in commits)
    assert any(row["is_python_test"] for row in files)
    modification = next(row for row in files if row["change_type"] == "M")
    assert modification["lines_added"] == 1
    assert modification["lines_deleted"] == 0
    rename = next(row for row in files if row["change_type"] == "R" and row["old_file_path"] == "src/app.py")
    assert (rename["lines_added"], rename["lines_deleted"]) == (0, 0)
    assert any(row["change_type"] == "D" and row["file_path"] == "tests/test_app.py" for row in files)

    commit_frame, file_frame = frames(commits, files)
    write_datasets(commit_frame, file_frame, tmp_path / "output")
    assert (tmp_path / "output/raw/commit_history.csv").exists()
    assert (tmp_path / "output/filtered/file_changes.csv").exists()


def test_cached_extraction_matches_uncached_and_recovers_corruption(tmp_path):
    repo = Repo.init(tmp_path / "cache_repo")
    _commit(repo, "a.py", "a = 1\n", "one")
    path = Path(repo.working_tree_dir)
    cache = tmp_path / "cache"
    expected = mine_repository("sample", path, MiningConfig(), cache_dir=cache)
    assert mine_repository("sample", path, MiningConfig(), cache_dir=cache) == expected
    entry = next(cache.rglob("*.json"))
    entry.write_text("invalid", encoding="utf-8")
    assert mine_repository("sample", path, MiningConfig(), cache_dir=cache) == expected
