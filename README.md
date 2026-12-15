# ChangeImpact — Phases 1–2

Phase 1 mines Git repositories into chronological commit and file-change datasets for later research on software change impact. Historical co-change is only a proxy for potential impact; it does not establish causal impact.

Phase 2 adds AST-only static dependency analysis, temporal historical co-change graphs, metrics, GraphML/CSV exports, and an optional PyVis view. No ML model, GNN, API, or dashboard is implemented.

## Prerequisites

- Python 3.11
- Git available on `PATH`

## Windows PowerShell

```powershell
cd C:\Users\Shrey\OneDrive\Desktop\changeimpact
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e . --no-deps
python -m pytest
python -m changeimpact.cli mine --repositories flask --output-dir data
python -m changeimpact.cli graphs --repository flask --repos-dir data/repositories --data-dir data/filtered --artifacts-dir artifacts
```

To mine both supported repositories:

```powershell
python -m changeimpact.cli mine --repositories flask requests --output-dir data
```

Use `--repos-dir` to place full-history clones elsewhere, and `--config path\to\config.json` to override filters or repository URLs.

For a quick smoke run over an existing full-history clone, use `--max-commits 25`. This limits extraction only; cloning is always full-history.

For Phase 2.5, run the following from the project root after setting up the Python 3.11 virtual environment above. This requests up to 625 commits per repository, or 5,000 total before filtering. A per-commit, configuration- and schema-versioned cache in `data/cache` allows the same command to resume after interruption. CSVs are written only after all requested repositories finish; the command replaces the prior output CSVs upon successful completion.

```powershell
python -m changeimpact.cli mine --repositories flask requests click fastapi httpx rich pydantic pytest --max-commits 625
python -m changeimpact.cli readiness
```

The readiness output includes a chronological split manifest. Pydantic and Pytest are reserved for unseen-repository evaluation. See [dataset report](docs/dataset_report.md) for current measured coverage and limitations.

Build a historical graph through a commit, or a leakage-safe feature graph for a target commit:

```powershell
python -m changeimpact.cli graphs --repository requests --cutoff-commit <commit-sha>
python -m changeimpact.cli graphs --repository requests --prediction-commit <target-commit-sha>
python -m changeimpact.cli graphs --repository requests --visualize --focus src/requests/api.py --neighborhood-depth 2
```

## Outputs

- `data/raw/commit_history.csv` and `data/raw/file_changes.csv`: all extracted records, including records later excluded by filtering.
- `data/filtered/commit_history.csv` and `data/filtered/file_changes.csv`: records accepted by configured rules.
- `artifacts/dataset_quality.json`: quality statistics for raw and filtered datasets.
- `artifacts/graphs/<repository>/<snapshot-sha>/`: repository- and snapshot-specific Phase 2 graph artifacts.

Rows retain UTC commit timestamps and are sorted chronologically. The pipeline deliberately creates no aggregate features, preventing future-aware features and temporal leakage at this stage.

## Modules

- `config.py`: defaults and JSON configuration loading.
- `cloning.py`: validates and fully clones supported repositories.
- `mining.py`: extracts commits and file diffs using GitPython.
- `filters.py`: configurable exclusion rules.
- `datasets.py`: stable CSV schemas and writing.
- `statistics.py`: dataset quality summaries.
- `cli.py`: command-line entry point.
- `static_analysis.py`: AST import extraction, module resolution, and immutable Git-snapshot dependency graphs.
- `graphs.py`: temporal co-change, relationship-preserving combined graphs, metrics, and exports.
- `visualization.py`: optional interactive PyVis rendering.

## Phase 2 outputs

Each graph artifact directory contains `nodes.csv`, `dependency_edges.csv`, `cochange_edges.csv`, `graph_metrics.csv`, three GraphML files, and `graph_report.json`. `graph_visualization.html` is generated only with `--visualize`.

Dependency edges point importer → imported file. Co-change is undirected with `weight` (number of commits) and Jaccard similarity; the combined `MultiDiGraph` stores each relation under a distinct relationship type rather than merging them.

Metrics are exact for the current small/medium repositories: dependency in/out-degree, degree centrality, directed betweenness and PageRank; co-change clustering, connected-component id, neighbor count, and weighted degree. For very large repositories, replace exact betweenness with an explicitly configured approximation before use.

## Temporal behavior and limitations

Static analysis reads Git blobs from the selected commit—no repository worktree is modified. `--prediction-commit` uses its first parent and excludes the target commit; historical file records must be strictly earlier than the target timestamp. The snapshot restricts nodes, so files added later and files deleted before it are not prediction-time nodes. Rename paths are advanced through retained rename records to the snapshot name.

The resolver supports root and `src/` layouts, absolute/from/relative imports and package initializers. It cannot resolve dynamic imports, runtime `sys.path` changes, namespace-package ambiguity, imports guarded by runtime conditions, or some compatibility shims. Co-change remains association rather than proven causal impact.

## Dataset schema

`commit_history.csv`

| Column | Meaning |
| --- | --- |
| repository | Supported repository key |
| commit_hash | Full Git SHA |
| parent_hashes | JSON list of parent commit SHAs |
| timestamp | UTC ISO-8601 author timestamp |
| commit_message | Commit subject/body normalized to one line |
| changed_files | JSON list of changed paths |
| files_changed_count | Number of extracted changed files |
| is_merge | Whether the commit has more than one parent |
| excluded | Whether configured filtering excluded it |
| exclusion_reasons | JSON list of filter reasons |

`file_changes.csv`

| Column | Meaning |
| --- | --- |
| repository, commit_hash, timestamp | Link to chronological commit data |
| file_path, old_file_path | Current and pre-change paths; both retained for renames/deletions |
| change_type | `A`, `M`, `D`, `R`, `C`, or `T` from Git |
| lines_added, lines_deleted | Git numstat counts; blank for binary files |
| is_binary, is_generated, is_python_source, is_python_test | File classifications |
| excluded, exclusion_reasons | Filtering result inherited from its commit/file |

## Configuration

An optional JSON file may override any `MiningConfig` field, for example:

```json
{
  "max_files_per_commit": 100,
  "exclude_merge_commits": true,
  "generated_path_patterns": ["**/migrations/**", "**/vendor/**"]
}
```

Cloned repositories and generated datasets are intentionally ignored by Git.
