"""Optional PyVis rendering, intentionally separate from graph construction."""

from __future__ import annotations

from pathlib import Path

import networkx as nx


def write_visualization(graph: nx.MultiDiGraph, destination: Path, selected: set[str] | None = None, depth: int = 1) -> Path:
    """Write an interactive local HTML graph, optionally around selected nodes."""
    try:
        from pyvis.network import Network
    except ImportError as exc:
        raise RuntimeError("PyVis is required for visualization; install requirements.txt") from exc
    visible = set(graph)
    if selected:
        visible = set(selected)
        for node in selected:
            if node in graph:
                visible.update(nx.single_source_shortest_path_length(graph.to_undirected(), node, cutoff=depth))
    network = Network(height="800px", width="100%", directed=True, cdn_resources="in_line")
    for node, attrs in graph.subgraph(visible).nodes(data=True):
        network.add_node(node, label=node, color="#4C78A8" if not attrs.get("is_test") else "#F58518", title=str(dict(attrs)))
    for left, right, attrs in graph.subgraph(visible).edges(data=True):
        dependency = attrs.get("relationship") == "dependency"
        network.add_edge(left, right, color="#4C78A8" if dependency else "#54A24B", dashes=not dependency, value=float(attrs.get("weight", 1)), title=str(dict(attrs)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    # PyVis defaults to the active Windows code page; repository metadata may
    # contain Unicode that cannot be encoded there.
    destination.write_text(network.generate_html(notebook=False), encoding="utf-8")
    return destination
