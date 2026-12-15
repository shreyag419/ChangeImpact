"""Command-line interface for Phase 1 repository mining."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .cloning import clone_repository
from .config import MiningConfig
from .datasets import frames, write_datasets
from .mining import mine_repository
from .statistics import write_quality


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Mine full Git history into ChangeImpact Phase 1 datasets.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    mine = subparsers.add_parser("mine", help="clone/reuse and mine configured repositories")
    mine.add_argument("--repositories", nargs="+", default=["flask", "requests"], help="Repository keys from configuration")
    mine.add_argument("--repos-dir", type=Path, default=Path("data/repositories"))
    mine.add_argument("--output-dir", type=Path, default=Path("data"))
    mine.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    mine.add_argument("--config", type=Path, help="Optional JSON configuration")
    mine.add_argument("--max-commits", type=int, help="Optional newest-commit limit, useful for smoke tests")
    mine.add_argument("--cache-dir", type=Path, default=Path("data/cache"), help="Versioned per-commit resume cache")
    mine.add_argument("--verbose", action="store_true")
    graph = subparsers.add_parser("graphs", help="construct Phase 2 temporal dependency and co-change graphs")
    graph.add_argument("--repository", required=True, help="Repository key, for example flask or requests")
    graph.add_argument("--repos-dir", type=Path, default=Path("data/repositories"))
    graph.add_argument("--data-dir", type=Path, default=Path("data/filtered"))
    graph.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    choices = graph.add_mutually_exclusive_group()
    choices.add_argument("--cutoff-commit", help="Snapshot and include history through this commit time")
    choices.add_argument("--cutoff-date", help="UTC ISO cutoff; uses latest snapshot before it")
    choices.add_argument("--prediction-commit", help="Use this commit's parent snapshot and exclude target history")
    graph.add_argument("--visualize", action="store_true", help="Also generate optional PyVis HTML")
    graph.add_argument("--focus", nargs="*", help="Optional file paths around which to limit visualization")
    graph.add_argument("--neighborhood-depth", type=int, default=1)
    audit = subparsers.add_parser("readiness", help="generate descriptive audit and chronological split manifest")
    audit.add_argument("--data-dir", type=Path, default=Path("data"))
    audit.add_argument("--artifacts-dir", type=Path, default=Path("artifacts/readiness"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.command == "readiness":
        from .readiness import create_reports
        create_reports(args.data_dir, args.artifacts_dir)
        return 0
    if args.command == "graphs":
        return graph_main(args)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = MiningConfig.from_json(args.config)
    unknown = set(args.repositories) - set(config.repositories)
    if unknown:
        raise SystemExit(f"Unsupported repository key(s): {', '.join(sorted(unknown))}")
    all_commits, all_files = [], []
    for name in args.repositories:
        checkout = clone_repository(name, config.repositories[name], args.repos_dir)
        commits, files = mine_repository(name, checkout, config, max_commits=args.max_commits, cache_dir=args.cache_dir)
        all_commits.extend(commits)
        all_files.extend(files)
    commits_frame, files_frame = frames(all_commits, all_files)
    filtered_commits, filtered_files = write_datasets(commits_frame, files_frame, args.output_dir)
    quality_path = write_quality(commits_frame, files_frame, filtered_commits, filtered_files, args.artifacts_dir)
    logging.getLogger(__name__).info("Wrote datasets to %s and statistics to %s", args.output_dir, quality_path)
    return 0


def graph_main(args: argparse.Namespace) -> int:
    """Run Phase 2 without altering a checked-out repository worktree."""
    import pandas as pd
    from datetime import UTC
    from git import Repo

    from .graphs import (build_cochange_graph, combined_graph, export_graphs, graph_metrics,
                         historical_changes, resolve_snapshot, restrict_to_ancestry)
    from .static_analysis import build_dependency_graph
    from .visualization import write_visualization

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    checkout = args.repos_dir / args.repository
    if not checkout.exists():
        raise SystemExit(f"Repository clone does not exist: {checkout}. Run the Phase 1 mine command first.")
    commit_history = pd.read_csv(args.data_dir / "commit_history.csv")
    file_changes = pd.read_csv(args.data_dir / "file_changes.csv")
    repository_commits = commit_history.loc[commit_history["repository"] == args.repository].copy()
    repository_changes = file_changes.loc[file_changes["repository"] == args.repository].copy()
    if repository_commits.empty:
        raise SystemExit(f"No Phase 1 commits for repository '{args.repository}' in {args.data_dir}")
    repo = Repo(checkout)
    snapshot, target = resolve_snapshot(repo, args.cutoff_commit, args.cutoff_date, args.prediction_commit)
    cutoff_timestamp = None
    if target:
        cutoff_timestamp = repo.commit(target).committed_datetime.astimezone(UTC).isoformat()
    elif args.cutoff_date:
        cutoff_timestamp = args.cutoff_date
    elif args.cutoff_commit:
        cutoff_timestamp = repo.commit(snapshot).committed_datetime.astimezone(UTC).isoformat()
    dependency, issues = build_dependency_graph(repo, snapshot)
    # A timestamp alone cannot establish ancestry: unrelated branches may have
    # earlier commit dates. Restrict history to commits reachable from snapshot.
    repository_changes = restrict_to_ancestry(repo, snapshot, repository_changes)
    changes = historical_changes(repository_changes, cutoff_timestamp, target, set(dependency))
    cochange = build_cochange_graph(changes, set(dependency))
    combined = combined_graph(dependency, cochange)
    metrics = graph_metrics(dependency, cochange, args.repository, snapshot)
    output = args.artifacts_dir / "graphs" / args.repository / snapshot
    report = export_graphs(output, args.repository, snapshot, dependency, cochange, combined, metrics, issues, {
        "cutoff_commit": args.cutoff_commit, "cutoff_date": args.cutoff_date, "prediction_commit": args.prediction_commit,
        "history_cutoff_timestamp": cutoff_timestamp,
    })
    if args.visualize:
        write_visualization(combined, output / "graph_visualization.html", set(args.focus or []), args.neighborhood_depth)
    logging.getLogger(__name__).info("Graph artifacts: %s", output)
    logging.getLogger(__name__).info(
        "Graph summary: dependency=%s cochange=%s combined=%s issues=%d",
        report["dependency"], report["cochange"], report["combined"], len(report["unresolved_imports_and_parse_issues"]),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
