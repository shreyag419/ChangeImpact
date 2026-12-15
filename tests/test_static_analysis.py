from pathlib import Path

from git import Repo

from changeimpact.static_analysis import build_dependency_graph, extract_imports, module_index


def _commit_files(repo: Repo, files: dict[str, str], message: str):
    for name, content in files.items():
        path = Path(repo.working_tree_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        repo.index.add([name])
    return repo.index.commit(message)


def test_extracts_and_resolves_absolute_relative_and_src_imports(tmp_path):
    repo = Repo.init(tmp_path / "repo")
    commit = _commit_files(repo, {
        "src/pkg/__init__.py": "",
        "src/pkg/helpers.py": "VALUE = 1\n",
        "src/pkg/main.py": "from . import helpers\nimport pkg.helpers\nimport json\nimport third_party\n",
        "tests/test_main.py": "from pkg import main\n",
    }, "initial")
    graph, issues = build_dependency_graph(repo, commit.hexsha)
    assert module_index(["src/pkg/main.py"])["pkg.main"] == "src/pkg/main.py"
    assert graph.has_edge("src/pkg/main.py", "src/pkg/helpers.py")
    assert graph.has_edge("tests/test_main.py", "src/pkg/main.py")
    assert graph.nodes["tests/test_main.py"]["is_test"]
    reasons = {item["reason"] for item in issues}
    assert "stdlib" in reasons and "external" in reasons
    refs, error = extract_imports("from ..pkg import x\n", "pkg/x.py")
    assert error is None and refs[0].level == 2


def test_syntax_errors_are_recorded_without_stopping_graph_build(tmp_path):
    repo = Repo.init(tmp_path / "repo")
    commit = _commit_files(repo, {"good.py": "import os\n", "broken.py": "def nope(:\n"}, "bad source")
    graph, issues = build_dependency_graph(repo, commit.hexsha)
    assert set(graph) == {"broken.py", "good.py"}
    assert any(item["reason"].startswith("syntax_error") for item in issues)
