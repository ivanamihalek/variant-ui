"""Allele trimming, variant size and variant type, and names of contigs. The only place where the size limit applies."""

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from typing import Optional, Tuple

SEQUENCE = re.compile(r"[A-Za-z]+")
REFERENCE_ALLELES = (".", "<*>", "<NON_REF>")


class VariantType(StrEnum):
    SNV = "snv"
    MNV = "mnv"
    INSERTION = "insertion"
    DELETION = "deletion"
    DELINS = "delins"


class SkipType(StrEnum):
    LONG_INDEL = "long_indel"
    SYMBOLIC = "symbolic"
    BREAKEND = "breakend"
    SPANNING_DELETION = "spanning_deletion"
    REFERENCE = "reference"
    MALFORMED = "malformed"


@dataclass(frozen=True)
class AlleleClass:
    """Exactly one of `type` and `skipped` is set. The size is 0 if it is not known."""
    type: Optional[VariantType] = None
    size: int = 0
    skipped: Optional[SkipType] = None


def plain_contig(name: str) -> str:
    """The same for all spellings of a contig: without chr, in lower case, and m for the mitochondrion."""
    plain = name.lower().removeprefix("chr")
    return "m" if plain == "mt" else plain


def trim(ref: str, alt: str) -> Tuple[str, str]:
    """Remove the shared suffix, then the shared prefix. Either allele may end up empty."""
    end = 0
    shortest = min(len(ref), len(alt))
    while end < shortest and ref[-1 - end] == alt[-1 - end]:
        end += 1
    ref, alt = ref[:len(ref) - end], alt[:len(alt) - end]
    start = 0
    shortest = min(len(ref), len(alt))
    while start < shortest and ref[start] == alt[start]:
        start += 1
    return ref[start:], alt[start:]


def _variant_type(ref: str, alt: str) -> VariantType:
    """The type, from trimmed alleles."""
    if not ref:
        return VariantType.INSERTION
    if not alt:
        return VariantType.DELETION
    if len(ref) != len(alt):
        return VariantType.DELINS
    return VariantType.SNV if len(ref) == 1 else VariantType.MNV


@lru_cache(maxsize=4096)
def classify(ref: str, alt: str, max_length: int) -> AlleleClass:
    """Type and size of one ALT allele, or the reason to skip it."""
    if alt == "*":
        return AlleleClass(skipped=SkipType.SPANNING_DELETION)
    if alt in REFERENCE_ALLELES:
        return AlleleClass(skipped=SkipType.REFERENCE)
    if "[" in alt or "]" in alt or alt.startswith(".") or alt.endswith("."):
        return AlleleClass(skipped=SkipType.BREAKEND)
    if alt.startswith("<"):
        return AlleleClass(skipped=SkipType.SYMBOLIC)
    if not SEQUENCE.fullmatch(ref) or not SEQUENCE.fullmatch(alt):
        return AlleleClass(skipped=SkipType.MALFORMED)
    short_ref, short_alt = trim(ref.upper(), alt.upper())
    size = max(len(short_ref), len(short_alt))
    if size == 0:
        return AlleleClass(skipped=SkipType.REFERENCE)
    if size > max_length:
        return AlleleClass(size=size, skipped=SkipType.LONG_INDEL)
    return AlleleClass(_variant_type(short_ref, short_alt), size)
