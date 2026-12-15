import json
import pandas as pd
from changeimpact.readiness import create_reports


def test_split_order_and_held_out_repositories(tmp_path):
    for sub in ("raw", "filtered"):
        (tmp_path / sub).mkdir()
    commits = pd.DataFrame([{"repository": repo, "commit_hash": f"{repo}-{i}", "timestamp": f"2024-01-{i+1:02}T00:00:00Z", "parent_hashes": "[]", "files_changed_count": 2} for repo in ("flask", "pydantic") for i in range(10)])
    changes = pd.DataFrame([{"repository": row.repository, "commit_hash": row.commit_hash, "file_path": path, "is_python_source": True, "is_python_test": False, "change_type": "M"} for row in commits.itertuples() for path in ("a.py", "b.py")])
    commits.to_csv(tmp_path / "raw/commit_history.csv", index=False)
    commits.to_csv(tmp_path / "filtered/commit_history.csv", index=False)
    changes.to_csv(tmp_path / "filtered/file_changes.csv", index=False)
    result = create_reports(tmp_path, tmp_path / "output")
    assert result["flask"]["split_counts"] == {"train": 7, "validation": 1, "test": 2}
    assert result["pydantic"]["split_counts"] == {"unseen_repository_test": 10}
    assert result["flask"]["potential_multi_python_events"] == 10
    manifest = pd.read_csv(tmp_path / "output/split_manifest.csv")
    assert not manifest.duplicated(["repository", "commit_hash"]).any()
