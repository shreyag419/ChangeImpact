# ChangeImpact contributor notes

- Phase 2 scope adds static dependency and temporal graph construction only.
- Preserve UTC timestamps and chronological ordering. Never derive features using future commits.
- Treat co-change as correlation/proxy data, never causal evidence.
- Keep raw extracts immutable in spirit; filtering produces separate outputs.
- Do not add ML models, GNN training, APIs, dashboards, or UI without an explicit new phase.
- Build static graphs from Git blobs, never by checking out a historical commit into the worktree.
- For prediction commits, use the first-parent snapshot and exclude the target commit from history.
- Run `python -m pytest` after changes.
