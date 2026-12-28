from pathlib import Path
from typing import Dict, Optional, Sequence

import pytest

from synthetic import MUTECT_TUMOR_NORMAL, MUTECT_TUMOR_ONLY, write_vcf
from variant_ui.detect import CHROMOSOME_LENGTHS, VcfHeader, detect_analysis, detect_build, read_header
from variant_ui.models import AnalysisType, GenomeBuild, SampleRole

GERMLINE = AnalysisType.GERMLINE
TUMOR_NORMAL = AnalysisType.SOMATIC_TUMOR_NORMAL
TUMOR_ONLY = AnalysisType.SOMATIC_TUMOR_ONLY
TUMOR, NORMAL = SampleRole.TUMOR, SampleRole.NORMAL


@pytest.mark.parametrize("build", ["GRCh37", "GRCh38"])
@pytest.mark.parametrize("chr_prefix", ["", "chr"])
@pytest.mark.parametrize("name", ["x.vcf", "x.vcf.gz"])
def test_build_from_contigs(tmp_path: Path, build: str, chr_prefix: str, name: str) -> None:
    path = write_vcf(tmp_path / name, build=build, chr_prefix=chr_prefix)
    assert detect_build(read_header(path)) == build


def test_build_unknown(tmp_path: Path) -> None:
    path = write_vcf(tmp_path / "x.vcf", build="other")
    assert detect_build(read_header(path)) == GenomeBuild.UNKNOWN


def test_chromosome_lengths_tell_builds_apart() -> None:
    assert len(CHROMOSOME_LENGTHS) == 24
    assert all(grch37 != grch38 for grch37, grch38 in CHROMOSOME_LENGTHS.values())


@pytest.mark.parametrize("line, expected", [
    ("##reference=file:///refs/hg19.fa", GenomeBuild.GRCH37),
    ("##reference=human_g1k_v37.fasta", GenomeBuild.GRCH37),
    ("##reference=hs37d5.fa", GenomeBuild.GRCH37),
    ("##assembly=b37", GenomeBuild.GRCH37),
    ("##reference=GRCh38.primary_assembly.fa", GenomeBuild.GRCH38),
    ("##assembly=hg38", GenomeBuild.GRCH38),
    ("##reference=/refs/hg19/lifted_to_hg38.fa", GenomeBuild.UNKNOWN),
    ("##reference=chm13v2.fa", GenomeBuild.UNKNOWN),
    ("##source=hg38_caller", GenomeBuild.UNKNOWN)])
def test_build_from_text(line: str, expected: GenomeBuild) -> None:
    assert detect_build(VcfHeader((line,))) == expected


def test_contig_lengths_win_over_text() -> None:
    header = VcfHeader(("##reference=hg19.fa", "##contig=<ID=chr1,length=248956422>"))
    assert detect_build(header) == GenomeBuild.GRCH38


@pytest.mark.parametrize("lines, samples, analysis, roles", [
    ((), ("S1", "S2"), GERMLINE, {"S1": SampleRole.GERMLINE, "S2": SampleRole.GERMLINE}),
    ((), (), GERMLINE, {}),
    (MUTECT_TUMOR_NORMAL, ("PT1_N", "PT1_T"), TUMOR_NORMAL, {"PT1_N": NORMAL, "PT1_T": TUMOR}),
    (MUTECT_TUMOR_ONLY, ("PT2_T",), TUMOR_ONLY, {"PT2_T": TUMOR}),
    ((), ("NORMAL", "TUMOR"), TUMOR_NORMAL, {"NORMAL": NORMAL, "TUMOR": TUMOR}),
    ((), ("Tumor",), TUMOR_ONLY, {"Tumor": TUMOR}),
    # a caller is known, but nothing says which sample is the tumor
    (("##source=Mutect2",), ("A", "B"), TUMOR_NORMAL, {}),
    (("##GATKCommandLine=<ID=Mutect2,CommandLine=x>",), ("A",), TUMOR_ONLY, {"A": TUMOR}),
    (('##MuSE_version="v1.0rc"',), ("A",), TUMOR_ONLY, {"A": TUMOR}),
    # one name was changed after calling
    (MUTECT_TUMOR_NORMAL, ("blood", "PT1_T"), TUMOR_NORMAL, {"blood": NORMAL, "PT1_T": TUMOR}),
    # these only look somatic
    (("##source=strelka", "##content=strelka germline small variant calls"), ("A",), GERMLINE,
     {"A": SampleRole.GERMLINE}),
    (('##INFO=<ID=X,Number=1,Type=String,Description="Seen by Mutect2">',), ("A",), GERMLINE,
     {"A": SampleRole.GERMLINE})])
def test_analysis(lines: Sequence[str], samples: Sequence[str], analysis: AnalysisType,
                  roles: Dict[str, SampleRole]) -> None:
    info = detect_analysis(VcfHeader(tuple(lines), tuple(samples)))
    assert (info.analysis, info.sample_roles) == (analysis, roles)


@pytest.mark.parametrize("analysis, tumor, normal, expected, roles", [
    (GERMLINE, None, None, GERMLINE, {"PT1_N": SampleRole.GERMLINE, "PT1_T": SampleRole.GERMLINE}),
    # the header has the two samples swapped, and naming either one is enough to correct it
    (None, "PT1_N", None, TUMOR_NORMAL, {"PT1_N": TUMOR, "PT1_T": NORMAL}),
    (None, None, "PT1_T", TUMOR_NORMAL, {"PT1_N": TUMOR, "PT1_T": NORMAL}),
    (None, "PT1_N", "PT1_T", TUMOR_NORMAL, {"PT1_N": TUMOR, "PT1_T": NORMAL})])
def test_analysis_overrides(analysis: Optional[AnalysisType], tumor: Optional[str], normal: Optional[str],
                            expected: AnalysisType, roles: Dict[str, SampleRole]) -> None:
    header = VcfHeader(MUTECT_TUMOR_NORMAL, ("PT1_N", "PT1_T"))
    info = detect_analysis(header, analysis, tumor, normal)
    assert (info.analysis, info.sample_roles) == (expected, roles)


def test_header_reading_stops_before_records(tmp_path: Path) -> None:
    path = tmp_path / "x.vcf"
    path.write_text("##source=a\r\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\r\n##tumor_sample=S1\n")
    assert read_header(path) == VcfHeader(("##source=a",), ("S1",))


def test_header_missing(tmp_path: Path) -> None:
    path = tmp_path / "x.vcf"
    path.write_text("chr1\t100\t.\tA\tC\n")
    with pytest.raises(ValueError, match="does not look like a VCF"):
        read_header(path)
