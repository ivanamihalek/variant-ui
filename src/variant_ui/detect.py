"""Genome build and analysis type, from the text of a VCF header."""

import gzip
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from variant_ui.models import AnalysisType, GenomeBuild, SampleRole

# chromosome: (length in GRCh37, length in GRCh38)
CHROMOSOME_LENGTHS: Dict[str, Tuple[int, int]] = {
    "1": (249250621, 248956422), "2": (243199373, 242193529), "3": (198022430, 198295559),
    "4": (191154276, 190214555), "5": (180915260, 181538259), "6": (171115067, 170805979),
    "7": (159138663, 159345973), "8": (146364022, 145138636), "9": (141213431, 138394717),
    "10": (135534747, 133797422), "11": (135006516, 135086622), "12": (133851895, 133275309),
    "13": (115169878, 114364328), "14": (107349540, 107043718), "15": (102531392, 101991189),
    "16": (90354753, 90338345), "17": (81195210, 83257441), "18": (78077248, 80373285),
    "19": (59128983, 58617616), "20": (63025520, 64444167), "21": (48129895, 46709983),
    "22": (51304566, 50818468), "X": (155270560, 156040895), "Y": (59373566, 57227415)}

BUILD_PATTERNS: Dict[GenomeBuild, re.Pattern] = {
    GenomeBuild.GRCH37: re.compile(r"grch37|hg19|hs37|g1k_v37|(?<![a-z0-9])b37", re.IGNORECASE),
    GenomeBuild.GRCH38: re.compile(r"grch38|hg38|hs38|(?<![a-z0-9])b38", re.IGNORECASE)}

TUMOR_COLUMNS = ("TUMOR", "TUMOUR")
NORMAL_COLUMNS = ("NORMAL",)

# Anchored to the lines in which callers identify themselves, so that a file path or an INFO description
# which happens to mention a caller does not count. Strelka and LoFreq also have germline modes.
SOMATIC_CALLER = re.compile(r"##source=.*(mutect|\bmuse\b|somaticsniper|deepsomatic|\bclairs\b|caveman)"
                            r"|##source=.*(strelka|lofreq|varscan).*somatic"
                            r"|##GATKCommandLine[^=]*=<ID=\w*mutect"
                            r"|##(mutect|muse)_?version"
                            r"|##content=strelka somatic"
                            r"|##cmdline=.*StrelkaSomatic", re.IGNORECASE)


@dataclass(frozen=True)
class VcfHeader:
    meta_lines: Tuple[str, ...] = ()
    samples: Tuple[str, ...] = ()


@dataclass(frozen=True)
class AnalysisInfo:
    """`sample_roles` is empty if the tumor cannot be told from the normal."""
    analysis: AnalysisType = AnalysisType.GERMLINE
    sample_roles: Dict[str, SampleRole] = field(default_factory=dict)


def read_header(path: Path) -> VcfHeader:
    """Read a plain or gzipped VCF up to its #CHROM line. Raise ValueError if there is no such line."""
    opener = gzip.open if path.name.endswith(".gz") else open
    meta_lines: List[str] = []
    with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line.startswith("##"):
                meta_lines.append(line)
                continue
            if line.startswith("#CHROM"):
                return VcfHeader(tuple(meta_lines), tuple(line.split("\t")[9:]))
            break
    message = "no #CHROM line found, this does not look like a VCF file"
    raise ValueError(message)


def build_from_text(text: str) -> GenomeBuild:
    """The build named in the text, or unknown if it names none, or both."""
    matches = [build for build, pattern in BUILD_PATTERNS.items() if pattern.search(text)]
    return matches[0] if len(matches) == 1 else GenomeBuild.UNKNOWN


def _build_from_contigs(meta_lines: Sequence[str]) -> GenomeBuild:
    matches = set()
    for line in meta_lines:
        if not line.startswith("##contig="):
            continue
        name = re.search(r"[<,]ID=([^,>]+)", line)
        length = re.search(r"[<,]length=(\d+)", line)
        if not name or not length:
            continue
        lengths = CHROMOSOME_LENGTHS.get(name.group(1).removeprefix("chr"))
        if lengths and int(length.group(1)) in lengths:
            is_grch37 = int(length.group(1)) == lengths[0]
            matches.add(GenomeBuild.GRCH37 if is_grch37 else GenomeBuild.GRCH38)
    return matches.pop() if len(matches) == 1 else GenomeBuild.UNKNOWN


def detect_build(header: VcfHeader) -> GenomeBuild:
    """Contig lengths first, then the ##reference and ##assembly text."""
    build = _build_from_contigs(header.meta_lines)
    if build != GenomeBuild.UNKNOWN:
        return build
    lines = [line for line in header.meta_lines if line.startswith(("##reference=", "##assembly="))]
    return build_from_text("\n".join(lines))


def _declared_names(header: VcfHeader, key: str) -> List[str]:
    prefix = f"##{key}="
    return [line.removeprefix(prefix).strip() for line in header.meta_lines if line.startswith(prefix)]


def _assign_roles(samples: Sequence[str], analysis: AnalysisType, tumors: Sequence[str],
                  normals: Sequence[str]) -> Dict[str, SampleRole]:
    if analysis == AnalysisType.GERMLINE:
        return {sample: SampleRole.GERMLINE for sample in samples}
    if any(sample in normals for sample in samples):
        return {sample: SampleRole.NORMAL if sample in normals else SampleRole.TUMOR for sample in samples}
    if analysis == AnalysisType.SOMATIC_TUMOR_ONLY:
        return {sample: SampleRole.TUMOR for sample in samples}
    if any(sample in tumors for sample in samples):
        return {sample: SampleRole.TUMOR if sample in tumors else SampleRole.NORMAL for sample in samples}
    return {}


def detect_analysis(header: VcfHeader, analysis: Optional[AnalysisType] = None, tumor_sample: Optional[str] = None,
                    normal_sample: Optional[str] = None) -> AnalysisInfo:
    """Analysis type and the role of each sample. The optional arguments override what the header says.

    In order: Mutect2's ##tumor_sample and ##normal_sample, columns named TUMOR and NORMAL, a known somatic
    caller, else germline.
    """
    samples = header.samples
    tumors = [tumor_sample] if tumor_sample else _declared_names(header, "tumor_sample")
    normals = [normal_sample] if normal_sample else _declared_names(header, "normal_sample")
    if not tumors:
        tumors = [sample for sample in samples if sample.upper() in TUMOR_COLUMNS]
    if not normals:
        normals = [sample for sample in samples if sample.upper() in NORMAL_COLUMNS]

    has_somatic_caller = any(SOMATIC_CALLER.match(line) for line in header.meta_lines)
    if analysis is None:
        if normal_sample or (tumors and normals):
            analysis = AnalysisType.SOMATIC_TUMOR_NORMAL
        elif has_somatic_caller and len(samples) > 1 and not _declared_names(header, "tumor_sample"):
            analysis = AnalysisType.SOMATIC_TUMOR_NORMAL
        elif tumors or has_somatic_caller:
            analysis = AnalysisType.SOMATIC_TUMOR_ONLY
        else:
            analysis = AnalysisType.GERMLINE
    # an override of one role also corrects the other one
    if tumor_sample and not normal_sample:
        normals = [name for name in normals if name != tumor_sample]
    if normal_sample:
        tumors = [name for name in tumors if name != normal_sample]
    return AnalysisInfo(analysis, _assign_roles(samples, analysis, tumors, normals))
