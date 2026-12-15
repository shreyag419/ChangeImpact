"""Temporal co-change, combined graph, metrics, and reproducible exports."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx
import pandas as pd
from git import Repo


def restrict_to_ancestry(repo: Repo, snapshot: str, changes: pd.DataFrame) -> pd.DataFrame:
    """Keep only commits reachable from the exact snapshot, irrespective of clock skew."""
    ancestors = {commit.hexsha for commit in repo.iter_commits(snapshot)}
    return changes.loc[changes["commit_hash"].isin(ancestors)].copy()


def resolve_snapshot(repo: Repo, cutoff_commit: str | None = None, cutoff_date: str | None = None, prediction_commit: str | None = None) -> tuple[str, str | None]:
    """Choose immutable snapshot; prediction commits use their first parent."""
    if prediction_commit:
        commit = repo.commit(prediction_commit)
        if not commit.parents:
            raise ValueError("A root commit has no parent snapshot for prediction")
        return commit.parents[0].hexsha, commit.hexsha
    if cutoff_commit:
        return repo.commit(cutoff_commit).hexsha, None
    if cutoff_date:
        matches = list(repo.iter_commits("HEAD", before=cutoff_date, max_count=1))
        if not matches:
            raise ValueError(f"No commit exists before cutoff date {cutoff_date}")
        return matches[0].hexsha, None
    return repo.head.commit.hexsha, None


def _canonical_paths(changes: pd.DataFrame) -> dict[str, str]:
    renames: dict[str, str] = {}
    for row in changes.sort_values(["timestamp", "commit_hash"], kind="stable").itertuples():
        if row.change_type == "R" and isinstance(row.old_file_path, str):
            renames[row.old_file_path] = row.file_path
    def resolve(path: str) -> str:
        visited = set()
        while path in renames and path not in visited:
            visited.add(path)
            path = renames[path]
        return path
    return {path: resolve(path) for path in set(changes["file_path"]) | set(renames)}


def historical_changes(file_changes: pd.DataFrame, cutoff_timestamp: str | None, target_commit: str | None, available_nodes: set[str]) -> pd.DataFrame:
    """Select only records strictly available before a prediction cutoff.

    Renamed paths are advanced to their final name at the chosen snapshot. Deleted
    files are removed by the snapshot-node intersection; new files are absent until
    their snapshot introduces them.
    """
    changes = file_changes.copy()
    changes["timestamp"] = pd.to_datetime(changes["timestamp"], utc=True)
    if cutoff_timestamp:
        cutoff = pd.Timestamp(cutoff_timestamp)
        changes = changes.loc[changes["timestamp"] < cutoff]
    if target_commit:
        changes = changes.loc[changes["commit_hash"] != target_commit]
    python = changes["is_python_source"].astype(str).str.lower().eq("true")
    excluded = changes["excluded"].astype(str).str.lower().eq("true")
    changes = changes.loc[python & ~excluded]
    canonical = _canonical_paths(changes)
    changes["file_path"] = changes["file_path"].map(lambda path: canonical.get(path, path))
    return changes.loc[changes["file_path"].isin(available_nodes)].copy()


def build_cochange_graph(changes: pd.DataFrame, nodes: set[str]) -> nx.Graph:
    """Build an undirected, per-commit-deduplicated weighted co-change graph."""
    graph = nx.Graph(graph_type="cochange")
    graph.add_nodes_from(sorted(nodes))
    file_commit_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for _, group in changes.groupby("commit_hash", sort=False):
        paths = sorted(set(group["file_path"]) & nodes)
        for path in paths:
            file_commit_counts[path] += 1
        for left, right in combinations(paths, 2):
            pair_counts[(left, right)] += 1
    for (left, right), weight in pair_counts.items():
        union = file_commit_counts[left] + file_commit_counts[right] - weight
        graph.add_edge(left, right, relationship="cochange", weight=weight, jaccard=(weight / union if union else 0.0))
    nx.set_node_attributes(graph, dict(file_commit_counts), "commit_count")
    return graph


def combined_graph(dependency: nx.DiGraph, cochange: nx.Graph) -> nx.MultiDiGraph:
    """Keep directed dependency and undirected co-change relationships separate."""
    graph = nx.MultiDiGraph(graph_type="combined")
    for node, metadata in dependency.nodes(data=True):
        graph.add_node(node, **metadata)
    for node, metadata in cochange.nodes(data=True):
        if node not in graph:
            graph.add_node(node, file_path=node, is_test=False, is_package_init=False)
        graph.nodes[node]["cochange_commit_count"] = metadata.get("commit_count", 0)
    for left, right, metadata in dependency.edges(data=True):
        graph.add_edge(left, right, key="dependency", **metadata)
    for left, right, metadata in cochange.edges(data=True):
        attrs = dict(metadata)
        attrs["relationship"] = "cochange"
        attrs["undirected"] = True
        graph.add_edge(left, right, key="cochange", **attrs)
        graph.add_edge(right, left, key="cochange_reverse", **attrs)
    return graph


def graph_metrics(dependency: nx.DiGraph, cochange: nx.Graph, repository: str, snapshot: str) -> pd.DataFrame:
    """Compute exact metrics; documented for small/medium graphs only."""
    nodes = sorted(set(dependency) | set(cochange))
    pagerank = nx.pagerank(dependency) if dependency else {}
    between = nx.betweenness_centrality(dependency) if dependency else {}
    centrality = nx.degree_centrality(dependency) if dependency else {}
    cluster = nx.clustering(cochange, weight="weight") if cochange else {}
    components = {node: index for index, component in enumerate(nx.connected_components(cochange)) for node in component} if cochange else {}
    return pd.DataFrame([{
        "repository": repository, "snapshot_commit": snapshot, "file_path": node,
        "in_degree": dependency.in_degree(node) if node in dependency else 0,
        "out_degree": dependency.out_degree(node) if node in dependency else 0,
        "degree_centrality": centrality.get(node, 0.0), "betweenness_centrality": between.get(node, 0.0),
        "pagerank": pagerank.get(node, 0.0), "clustering_coefficient": cluster.get(node, 0.0),
        "cochange_component": components.get(node), "cochange_neighbor_count": cochange.degree(node) if node in cochange else 0,
        "weighted_cochange_degree": cochange.degree(node, weight="weight") if node in cochange else 0.0,
    } for node in nodes])


def _graphml_safe(graph: nx.Graph) -> nx.Graph:
    copy = graph.copy()
    for _, metadata in copy.nodes(data=True):
        for key, value in list(metadata.items()):
            if value is None:
                metadata[key] = ""
            elif isinstance(value, (list, dict, tuple, set)):
                metadata[key] = json.dumps(value, sort_keys=True)
    for *_, metadata in copy.edges(data=True):
        for key, value in list(metadata.items()):
            if value is None:
                metadata[key] = ""
            elif isinstance(value, (list, dict, tuple, set)):
                metadata[key] = json.dumps(value, sort_keys=True)
    return copy


def export_graphs(output_dir: Path, repository: str, snapshot: str, dependency: nx.DiGraph, cochange: nx.Graph, combined: nx.MultiDiGraph, metrics: pd.DataFrame, issues: list[dict], cutoff_metadata: dict | None = None) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    node_rows = [{"repository": repository, "snapshot_commit": snapshot, "file_path": node, **metadata} for node, metadata in dependency.nodes(data=True)]
    pd.DataFrame(node_rows).to_csv(output_dir / "nodes.csv", index=False)
    pd.DataFrame([{"repository": repository, "snapshot_commit": snapshot, "source": left, "target": right, **metadata} for left, right, metadata in dependency.edges(data=True)]).to_csv(output_dir / "dependency_edges.csv", index=False)
    pd.DataFrame([{"repository": repository, "snapshot_commit": snapshot, "source": left, "target": right, **metadata} for left, right, metadata in cochange.edges(data=True)]).to_csv(output_dir / "cochange_edges.csv", index=False)
    metrics.to_csv(output_dir / "graph_metrics.csv", index=False)
    for graph in (dependency, cochange, combined):
        graph.graph.update(repository=repository, snapshot_commit=snapshot, cutoff_metadata=json.dumps(cutoff_metadata or {}, sort_keys=True))
    nx.write_graphml(_graphml_safe(dependency), output_dir / "dependency_graph.graphml")
    nx.write_graphml(_graphml_safe(cochange), output_dir / "cochange_graph.graphml")
    nx.write_graphml(_graphml_safe(combined), output_dir / "combined_graph.graphml")
    report = {"repository": repository, "snapshot_commit": snapshot, "cutoff_metadata": cutoff_metadata or {}, "dependency": {"nodes": dependency.number_of_nodes(), "edges": dependency.number_of_edges()}, "cochange": {"nodes": cochange.number_of_nodes(), "edges": cochange.number_of_edges()}, "combined": {"nodes": combined.number_of_nodes(), "edges": combined.number_of_edges()}, "unresolved_imports_and_parse_issues": issues}
    (output_dir / "graph_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
