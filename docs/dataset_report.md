# Dataset readiness: current measured sample

The regenerated dataset contains 25 newest raw commits each from Flask and Requests. The eight-repository 625-commit extraction was started but interrupted during Flask; its completed per-commit cache entries are reusable. The existing CSVs still contain only the 50-commit sample. This dataset is not yet ready for the planned full evaluation.

| Repository | Raw | Filtered | Multi-file commits | Potential multi-Python events | Unique historical Python pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flask | 25 | 18 | 10 | 8 | 29 |
| Requests | 25 | 25 | 9 | 3 | 39 |

Potential events are commits with at least two distinct retained Python paths. This is a descriptive upper bound; it does not verify that every path exists in the parent snapshot or that an event is suitable for a particular prediction task. Pair counts use path strings in the extracted sample, not full-history rename-resolved identities. Co-change is association, not causal impact.

The sample manifest contains Flask 12 train / 3 validation / 3 test commits and Requests 17 / 4 / 4. Counts are chronological within each repository, not guaranteed to respect topology when Git timestamps are misleading; future experimental work must enforce ancestry at feature construction. Pydantic and Pytest are assigned exclusively to `unseen_repository_test` when present. These sample counts are not a substitute for the planned six-repository development dataset.

The sample has zero duplicate commit keys and duplicate file keys in either repository, and zero missing values in filtered rows. Detailed counts, distributions, dates and missing values are in `artifacts/readiness/dataset_readiness.json`. Graph construction measured 4.66 and 4.52 seconds for Flask HEAD and HEAD~5 prediction targets, and 4.56 and 4.68 seconds for Requests, using the small sample. Each run reads the snapshot, traverses ancestors, computes exact betweenness, and writes graph files; scaling to thousands of snapshots requires profiling and possibly safe snapshot/blob caching or incremental processing. Do not reuse a later graph for an earlier cutoff.

Python 3.11 was not available in the execution environment; tests used Python 3.13. Create a separate Python 3.11 environment using the PowerShell commands in the README, without deleting an existing environment. Full repository extraction, complete quality statistics, held-out manifests and large-scale readiness remain pending.

At the time of this report, the raw and filtered files occupied 106,355 bytes, commit-cache files 873,523 bytes (401 Flask and 25 Requests cache entries), and the two existing repository directories 34,517,266 bytes. These are sample measurements, not estimates for all eight repositories. The extraction took approximately 109 seconds before interruption, with 376 of 625 Flask commits processed in that invocation; its previously cached 25 commits brought the total Flask cache count to 401.
