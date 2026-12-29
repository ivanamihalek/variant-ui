"""The place to attach how well the surroundings of a variant were sequenced. See docs/dev/extending.md.

A VCF file does not have this information, and it must not be estimated from the variants nearby.
"""

from dataclasses import dataclass
from typing import Optional, Protocol

from variant_ui.models import Dataset

# bases on each side of the variant
MARGIN = 100


@dataclass(frozen=True)
class Region:
    """Both ends are included, and counted from 1."""
    contig: str
    start: int
    end: int


@dataclass(frozen=True)
class NeighborhoodSummary:
    """Depth and mapping quality of one sample, over all positions of the region. None where it is not known."""
    start: int
    end: int
    mean_depth: Optional[float] = None
    min_depth: Optional[int] = None
    mean_mapping_quality: Optional[float] = None


class NeighborhoodSource(Protocol):
    def summarize(self, dataset: Dataset, sample: str, region: Region) -> Optional[NeighborhoodSummary]:
        """None if nothing is known. Called for each sample when a variant is opened, by several threads at once."""


class NoNeighborhood:
    """The default: nothing is known."""

    def summarize(self, dataset: Dataset, sample: str, region: Region) -> Optional[NeighborhoodSummary]:
        return None


def region_around(contig: str, pos: int, ref: str) -> Region:
    """The region of a variant, given as in the VCF file. It may reach beyond the end of the contig."""
    return Region(contig, max(1, pos - MARGIN), pos + len(ref) - 1 + MARGIN)
