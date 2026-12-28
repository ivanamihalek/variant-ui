"""Shared enums and dataclasses."""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Dict, Optional, Tuple


class Flavor(StrEnum):
    RAW = "raw"
    ANNOTATED = "annotated"
    PRIORITIZED = "prioritized"


class GenomeBuild(StrEnum):
    GRCH37 = "GRCh37"
    GRCH38 = "GRCh38"
    UNKNOWN = "unknown"


class AnalysisType(StrEnum):
    GERMLINE = "germline"
    SOMATIC_TUMOR_NORMAL = "somatic_tumor_normal"
    SOMATIC_TUMOR_ONLY = "somatic_tumor_only"


class SampleRole(StrEnum):
    GERMLINE = "germline"
    TUMOR = "tumor"
    NORMAL = "normal"


# most preferred first
FLAVOR_PREFERENCE: Tuple[Flavor, ...] = (Flavor.PRIORITIZED, Flavor.ANNOTATED, Flavor.RAW)


@dataclass(frozen=True)
class VcfFile:
    path: Path
    flavor: Flavor
    build: GenomeBuild = GenomeBuild.UNKNOWN


@dataclass(frozen=True)
class Dataset:
    """Up to three VCF files sharing a base name. There is always at least one file.

    `build` is that of the most preferred file with a known build; each file also keeps its own.
    `sample_roles` is empty if it could not be established which sample is the tumor.
    """
    base: str
    title: str
    files: Dict[Flavor, VcfFile]
    description: str = ""
    build: GenomeBuild = GenomeBuild.UNKNOWN
    analysis: AnalysisType = AnalysisType.GERMLINE
    sample_roles: Dict[str, SampleRole] = field(default_factory=dict)

    @property
    def preferred(self) -> Flavor:
        return next(flavor for flavor in FLAVOR_PREFERENCE if flavor in self.files)

    @property
    def unprioritized(self) -> Optional[Flavor]:
        candidates = (Flavor.ANNOTATED, Flavor.RAW)
        return next((flavor for flavor in candidates if flavor in self.files), None)
