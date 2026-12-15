from pathlib import Path

import pandas as pd
from git import Repo

from changeimpact.graphs import (build_cochange_graph, combined_graph, export_graphs,
                                 graph_metrics, historical_changes, resolve_snapshot)
from changeimpact.static_analysis import build_dependency_graph


def test_divergent_branch_and_merge_ancestry(tmp_path):
    from changeimpact.graphs import restrict_to_ancestry
    repo = Repo.init(tmp_path / "branches")
    root = _commit(repo, {"a.py": "a=1\n"}, "root")
    branch = repo.create_head("side")
    main = _commit(repo, {"b.py": "b=1\n"}, "main")
    repo.head.reference = branch
    repo.head.reset(index=True, working_tree=True)
    side = _commit(repo, {"c.py": "c=1\n"}, "side")
    merge = repo.index.commit("merge", parent_commits=(main, side))
    rows = pd.DataFrame(_rows(root.hexsha, "2024-01-01T00:00:00Z", ["a.py"]) +
                        _rows(main.hexsha, "2025-01-01T00:00:00Z", ["b.py"]) +
                        _rows(side.hexsha, "2020-01-01T00:00:00Z", ["c.py"]) +
                        _rows(merge.hexsha, "2019-01-01T00:00:00Z", ["a.py"]))
    assert set(restrict_to_ancestry(repo, main.hexsha, rows).commit_hash) == {root.hexsha, main.hexsha}
    assert set(restrict_to_ancestry(repo, merge.hexsha, rows).commit_hash) == {root.hexsha, main.hexsha, side.hexsha, merge.hexsha}


def _commit(repo: Repo, changes: dict[str, str], message: str):
    for name, content in changes.items():
        path = Path(repo.working_tree_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        repo.index.add([name])
    return repo.index.commit(message)


def _rows(commit_hash: str, timestamp: str, paths: list[str]):
    return [{"commit_hash": commit_hash, "timestamp": timestamp, "file_path": path, "old_file_path": None,
             "change_type": "M", "is_python_source": True, "excluded": False} for path in paths]


def test_cochange_deduplicates_pairs_and_calculates_jaccard():
    rows = _rows("one", "2024-01-01T00:00:00Z", ["a.py", "b.py", "a.py"]) + _rows("two", "2024-01-02T00:00:00Z", ["a.py", "b.py", "c.py"])
    graph = build_cochange_graph(pd.DataFrame(rows), {"a.py", "b.py", "c.py", "isolated.py"})
    assert graph["a.py"]["b.py"]["weight"] == 2
    assert graph["a.py"]["b.py"]["jaccard"] == 1.0
    assert graph.degree("isolated.py") == 0


def test_prediction_snapshot_and_history_prevent_future_leakage(tmp_path):
    repo = Repo.init(tmp_path / "repo")
    first = _commit(repo, {"a.py": "VALUE = 1\n"}, "first")
    target = _commit(repo, {"b.py": "import a\n"}, "target")
    future = _commit(repo, {"c.py": "import b\n"}, "future")
    snapshot, target_hash = resolve_snapshot(repo, prediction_commit=target.hexsha)
    graph, _ = build_dependency_graph(repo, snapshot)
    assert snapshot == first.hexsha and target_hash == target.hexsha
    assert set(graph) == {"a.py"}
    rows = _rows(first.hexsha, "2024-01-01T00:00:00Z", ["a.py"]) + _rows(target.hexsha, "2024-01-02T00:00:00Z", ["a.py", "b.py"]) + _rows(future.hexsha, "2024-01-03T00:00:00Z", ["a.py", "c.py"])
    historical = historical_changes(pd.DataFrame(rows), "2024-01-02T00:00:00Z", target.hexsha, {"a.py"})
    assert set(historical["commit_hash"]) == {first.hexsha}


def test_exports_graphml_and_combined_relations(tmp_path):
    dependency = __import__("networkx").DiGraph()
    dependency.add_node("a.py", is_test=False, is_package_init=False)
    dependency.add_node("b.py", is_test=True, is_package_init=False)
    dependency.add_edge("a.py", "b.py", relationship="dependency", import_count=1, import_kind="import", lines="1")
    cochange = build_cochange_graph(pd.DataFrame(_rows("one", "2024-01-01T00:00:00Z", ["a.py", "b.py"])), {"a.py", "b.py"})
    combined = combined_graph(dependency, cochange)
    metrics = graph_metrics(dependency, cochange, "sample", "abc")
    export_graphs(tmp_path, "sample", "abc", dependency, cochange, combined, metrics, [])
    loaded = __import__("networkx").read_graphml(tmp_path / "combined_graph.graphml")
    assert loaded.number_of_edges() == 3
    assert (tmp_path / "graph_report.json").exists()
