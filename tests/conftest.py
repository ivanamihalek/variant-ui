from pathlib import Path

import pytest

from synthetic import write_examples


@pytest.fixture
def vcf_dir(tmp_path: Path) -> Path:
    """An empty VCF directory, inside tmp_path so that a test can also place files outside it."""
    directory = tmp_path / "vcf"
    directory.mkdir()
    return directory


@pytest.fixture
def example_dir(vcf_dir: Path) -> Path:
    write_examples(vcf_dir)
    return vcf_dir
