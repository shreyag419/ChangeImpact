# Dataset schema

See the schema tables in the repository README. CSV list-valued fields (`changed_files`, `exclusion_reasons`) are JSON-encoded, so commas in paths/messages cannot corrupt the structure. Timestamps are UTC ISO-8601 and outputs are sorted oldest first.
