from pathlib import Path
from typing import List, Optional, Tuple

import pytest
from fastapi.testclient import TestClient

from synthetic import write_vcf
from variant_ui.app import create_app
from variant_ui.catalog import discover_datasets
from variant_ui.config import Settings
from variant_ui.index_builder import build_index
from variant_ui.models import Dataset
from variant_ui.neighborhood import MARGIN, NeighborhoodSummary, Region, region_around

SAMPLES = ("CHILD", "MOTHER")
URL = "/api/datasets/x/raw/variants/1"


class FakeSource:
    """Knows only the first sample."""

    def __init__(self) -> None:
        self.calls: List[Tuple[str, str, Region]] = []

    def summarize(self, dataset: Dataset, sample: str, region: Region) -> Optional[NeighborhoodSummary]:
        self.calls.append((dataset.base, sample, region))
        return NeighborhoodSummary(region.start, region.end, 31.5, 4) if sample == SAMPLES[0] else None


@pytest.fixture
def settings(vcf_dir: Path, tmp_path: Path) -> Settings:
    write_vcf(vcf_dir / "x.vcf", samples=SAMPLES)
    [dataset] = discover_datasets(vcf_dir)
    [file] = dataset.files.values()
    build_index(dataset, file, tmp_path / "index", 10, report=lambda text: None)
    return Settings(vcf_dir, tmp_path / "index", ui_dir=tmp_path / "ui")


def test_default_is_null(settings: Settings) -> None:
    calls = TestClient(create_app(settings)).get(URL).json()["calls"]
    assert [call["neighborhood"] for call in calls] == [None, None]


def test_source_reaches_the_response(settings: Settings) -> None:
    source = FakeSource()
    details = TestClient(create_app(settings, neighborhood=source)).get(URL).json()
    variant = details["variant"]
    region = region_around(variant["contig"], variant["pos"], variant["ref"])
    assert source.calls == [("x", name, region) for name in SAMPLES]
    expected = {"start": region.start, "end": region.end, "mean_depth": 31.5, "min_depth": 4,
                "mean_mapping_quality": None}
    assert [call["neighborhood"] for call in details["calls"]] == [expected, None]


def test_region() -> None:
    assert region_around("chr1", 1000, "GTA") == Region("chr1", 1000 - MARGIN, 1002 + MARGIN)
    assert region_around("chr1", 5, "A").start == 1
