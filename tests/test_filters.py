from changeimpact.config import MiningConfig
from changeimpact.filters import commit_exclusion_reasons, file_exclusion_reasons, is_generated_file


def test_generated_and_commit_filters():
    config = MiningConfig(max_files_per_commit=2)
    assert is_generated_file("src/vendor/library.py", config)
    assert not is_generated_file("src/application.py", config)
    assert commit_exclusion_reasons(True, 3, config) == ["merge_commit", "large_commit"]
    assert file_exclusion_reasons(True, True) == ["binary_file", "generated_file"]
