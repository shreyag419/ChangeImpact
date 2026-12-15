"""AST-only dependency extraction from an immutable Git snapshot.

Dynamic imports, runtime path changes, namespace packages, and conditional imports
cannot be resolved reliably without executing code, and are recorded as unresolved.
"""

from __future__ import annotations

import ast
import logging
import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

import networkx as nx
from git import Repo

LOGGER = logging.getLogger(__name__)
STDLIB = set(getattr(sys, "stdlib_module_names", set())) | set(sys.builtin_module_names)


@dataclass(frozen=True)
class ImportReference:
    module: str
    level: int
    names: tuple[str, ...]
    kind: str
    line: int


def is_test_path(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return name.startswith("test_") or name.endswith("_test.py") or "/tests/" in f"/{path.lower()}"


def module_index(paths: list[str]) -> dict[str, str]:
    """Map importable module names to repository-relative Python file paths.

    Both root and conventional ``src/`` layouts are indexed. Ambiguous module
    names resolve deterministically to the lexicographically first path.
    """
    indexed: dict[str, str] = {}
    for path in sorted(paths):
        pure = PurePosixPath(path)
        if pure.suffix != ".py":
            continue
        parts = list(pure.with_suffix("").parts)
        if parts and parts[0] == "src":
            parts = parts[1:]
        if parts and parts[-1] == "__init__":
            parts.pop()
        if parts:
            indexed.setdefault(".".join(parts), path)
    return indexed


def extract_imports(source: str, path: str) -> tuple[list[ImportReference], str | None]:
    """Extract static import statements without importing or executing code."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return [], f"syntax_error:{exc.lineno}:{exc.msg}"
    references: list[ImportReference] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                references.append(ImportReference(alias.name, 0, (), "import", node.lineno))
        elif isinstance(node, ast.ImportFrom):
            references.append(ImportReference(node.module or "", node.level, tuple(alias.name for alias in node.names), "from", node.lineno))
    return references, None


def _current_package(source_path: str, modules: dict[str, str]) -> list[str]:
    module = next((name for name, path in modules.items() if path == source_path), "")
    if source_path.endswith("/__init__.py"):
        return module.split(".") if module else []
    return module.split(".")[:-1] if module else []


def _resolve_candidates(reference: ImportReference, source_path: str, modules: dict[str, str]) -> list[str]:
    if reference.level:
        package = _current_package(source_path, modules)
        # level=1 means the current package; each additional level goes up one.
        base_parts = package[: max(0, len(package) - reference.level + 1)]
        if reference.module:
            base_parts += reference.module.split(".")
        base = ".".join(base_parts)
    else:
        base = reference.module
    candidates: list[str] = []
    if base:
        candidates.append(base)
    for name in reference.names:
        if name != "*":
            candidates.append(f"{base}.{name}" if base else name)
    return candidates


def resolve_import(reference: ImportReference, source_path: str, modules: dict[str, str]) -> tuple[list[str], str]:
    """Return internal target paths and a classification for one import statement."""
    candidates = _resolve_candidates(reference, source_path, modules)
    targets: list[str] = []
    for candidate in candidates:
        target = modules.get(candidate)
        if target and target not in targets:
            targets.append(target)
    if targets:
        return targets, "internal"
    roots = {candidate.split(".")[0] for candidate in candidates if candidate}
    if roots and roots <= STDLIB:
        return [], "stdlib"
    return [], "external" if reference.level == 0 and roots else "unresolved"


def snapshot_python_files(repo: Repo, snapshot: str) -> tuple[dict[str, str], list[dict]]:
    """Read Python blobs from a commit tree without touching the worktree."""
    files: dict[str, str] = {}
    issues: list[dict] = []
    tree = repo.commit(snapshot).tree
    for blob in tree.traverse():
        if blob.type != "blob" or not blob.path.endswith(".py"):
            continue
        try:
            files[blob.path] = blob.data_stream.read().decode("utf-8")
        except UnicodeDecodeError:
            issues.append({"file_path": blob.path, "reason": "encoding_error"})
        except OSError as exc:
            issues.append({"file_path": blob.path, "reason": f"read_error:{exc}"})
    return files, issues


def build_dependency_graph(repo: Repo, snapshot: str) -> tuple[nx.DiGraph, list[dict]]:
    """Construct A -> B edges when file A statically imports internal file B."""
    contents, issues = snapshot_python_files(repo, snapshot)
    modules = module_index(list(contents))
    graph = nx.DiGraph(snapshot_commit=snapshot, graph_type="dependency")
    for path in sorted(contents):
        graph.add_node(path, file_path=path, is_test=is_test_path(path), is_package_init=path.endswith("/__init__.py"), module=next((name for name, item in modules.items() if item == path), ""))
    for path, source in contents.items():
        references, error = extract_imports(source, path)
        if error:
            issues.append({"file_path": path, "reason": error})
            continue
        for reference in references:
            targets, classification = resolve_import(reference, path, modules)
            if classification != "internal":
                issues.append({"file_path": path, "module": reference.module, "line": reference.line, "reason": classification})
                continue
            for target in targets:
                if path == target:
                    continue
                if graph.has_edge(path, target):
                    metadata = graph[path][target]
                    metadata["import_count"] += 1
                    metadata["lines"] = ",".join(sorted(set((metadata["lines"] + "," + str(reference.line)).split(",")), key=int))
                else:
                    graph.add_edge(path, target, relationship="dependency", import_count=1, import_kind=reference.kind, lines=str(reference.line))
    return graph, issues
