# Phase 2 graph construction

## Static dependencies

`static_analysis.py` parses only Python ASTs read from a Git tree. It never imports project code. A directed edge is `importing_file -> imported_file`; modules are resolved against root and `src/` Python layouts. Every snapshot Python file remains a node, including isolated files. Syntax, decode, standard-library, external and unresolved imports are reported in `graph_report.json`.

## Temporal policy

`--cutoff-commit` reads that snapshot. `--prediction-commit` reads its first parent and uses only records before the target timestamp, excluding the target itself. This avoids target/future information in prediction features. The repository worktree is not checked out or changed. Historical rename records advance old paths to their snapshot name; absent snapshot files (deleted or not yet added) are excluded.

## Co-change and metrics

Within each commit, Python paths are deduplicated before combinations are formed. An edge weight is the number of historical commits containing the pair; Jaccard is `pair_count / (left_commit_count + right_commit_count - pair_count)`. Co-change is correlation data, not causal impact.

Dependency metrics are directed; clustering and connected components are calculated on the undirected co-change graph. Exact betweenness is appropriate for the current small smoke data but should be replaced with a documented sampling configuration for large graphs.
