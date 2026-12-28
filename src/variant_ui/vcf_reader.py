"""VCF records to index rows, one row per ALT allele. Records are streamed, never collected."""

import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

from cyvcf2 import VCF

from variant_ui.annotations import FieldFinder, make_annotation_reader, to_number
from variant_ui.detect import read_header
from variant_ui.normalize import SkipType, classify

# declared if the header lacks them, since htslib takes undeclared fields for text
FORMAT_FIELDS: Dict[str, Tuple[str, str]] = {
    "GT": ("1", "String"), "AD": ("R", "Integer"), "DP": ("1", "Integer"), "AF": ("A", "Float"),
    "GQ": ("1", "Integer"), "PS": ("1", "Integer"), "PID": ("1", "String"), "PGT": ("1", "String")}
HAPLOTYPES = ("0|1", "1|0")
MAX_REPORTED = 5


class VcfReadError(Exception):
    """The VCF file cannot be read to its end."""


class VariantRow(NamedTuple):
    pos: int
    ref: str
    alt: str
    type: str
    size: int
    qual: Optional[float]
    filter: Optional[str]
    gene: Optional[str]
    transcript: Optional[str]
    cds_change: Optional[str]
    protein_change: Optional[str]
    consequence: Optional[str]
    impact: Optional[str]
    protein_accession: Optional[str]
    gnomad_af: Optional[float]
    gnomad_hom: Optional[int]
    phenotypes: Optional[str]


class CallRow(NamedTuple):
    genotype: Optional[str]
    depth: Optional[int]
    ref_depth: Optional[int]
    alt_depth: Optional[int]
    vaf: Optional[float]
    genotype_quality: Optional[float]
    phase_set: Optional[str]
    haplotype: Optional[str]


class IndexRow(NamedTuple):
    contig: str
    variant: VariantRow
    calls: List[CallRow]


class SampleCall(NamedTuple):
    """The values of one sample in one record, for all its alleles."""
    alleles: Sequence[int]
    is_phased: bool
    allele_depths: Sequence[Optional[float]]
    depth: Optional[int]
    fractions: Sequence[Optional[float]]
    quality: Optional[float]
    phase_set: Optional[str]
    physical_id: Optional[str]
    physical_genotype: Optional[str]


def _declared(meta_lines: Sequence[str], kind: str) -> Set[str]:
    pattern = re.compile(rf"##{kind}=<(?:.*?,)?ID=([^,>]+)")
    return {match.group(1) for match in map(pattern.match, meta_lines) if match}


def _header_contigs(meta_lines: Sequence[str]) -> List[Tuple[str, Optional[int]]]:
    contigs: Dict[str, Optional[int]] = {}
    for line in meta_lines:
        name = re.match(r"##contig=<(?:.*?,)?ID=([^,>]+)", line)
        length = re.search(r"[<,]length=(\d+)", line)
        if name:
            contigs[name.group(1)] = int(length.group(1)) if length else None
    return list(contigs.items())


def _whole(number: Optional[float]) -> Optional[int]:
    return None if number is None else int(number)


def _numbers(record: Any, present: Sequence[str], name: str, sample_count: int) -> List[List[Optional[float]]]:
    """Values of a FORMAT field for each sample, missing ones as None, whatever type the header gives it."""
    values = record.format(name) if name in present else None
    if values is None:
        return [[]] * sample_count
    if values.dtype.kind in "US":
        return [[to_number(text) for text in str(value).split(",")] for value in values]
    if values.dtype.kind == "i":
        # htslib marks missing values and padding with the most negative integers
        return [[value if value >= 0 else None for value in row] for row in values.tolist()]
    return [[to_number(value) for value in row] for row in values.tolist()]


def _texts(record: Any, present: Sequence[str], name: str, sample_count: int) -> List[Optional[str]]:
    values = record.format(name) if name in present else None
    if values is None:
        return [None] * sample_count
    if values.dtype.kind == "i":
        return [str(row[0]) if row[0] >= 0 else None for row in values.tolist()]
    return [text if text not in ("", ".") else None for text in map(str, values)]


def _first(values: Sequence[Optional[float]]) -> Optional[float]:
    return values[0] if values else None


def _phase(call: SampleCall, allele: int) -> Tuple[Optional[str], Optional[str]]:
    """Phase set, and haplotype of the allele. The latter only if the sample has it on one of two copies."""
    carried = [number == allele for number in call.alleles]
    is_het = len(carried) == 2 and sum(carried) == 1
    genotype = "|".join(str(int(is_carried)) for is_carried in carried) if is_het else None
    if call.is_phased and call.phase_set:
        return call.phase_set, genotype
    if call.physical_id and call.physical_genotype and "|" in call.physical_genotype:
        is_usable = is_het and call.physical_genotype in HAPLOTYPES
        return call.physical_id, call.physical_genotype if is_usable else None
    return (None, genotype) if call.is_phased else (None, None)


def _make_call(call: SampleCall, allele: int, alt_count: int) -> CallRow:
    """The row of one sample for the ALT allele with the given number, which is 1 for the first one."""
    separator = "|" if call.is_phased else "/"
    genotype = separator.join("." if number < 0 else str(number) for number in call.alleles) or None
    has_depths = len(call.allele_depths) == alt_count + 1
    ref_depth = call.allele_depths[0] if has_depths else None
    alt_depth = call.allele_depths[allele] if has_depths else None
    vaf = call.fractions[allele - 1] if len(call.fractions) == alt_count else None
    if vaf is None and alt_depth is not None:
        total = sum(depth for depth in call.allele_depths if depth is not None)
        vaf = to_number(alt_depth / total) if total else None
    phase_set, haplotype = _phase(call, allele)
    return CallRow(genotype, call.depth, _whole(ref_depth), _whole(alt_depth), vaf, call.quality, phase_set, haplotype)


class VcfReader:
    """Reads one VCF file. `skipped` and `malformed` are complete once `rows` is exhausted."""

    def __init__(self, path: Path, max_length: int) -> None:
        self.path = path
        self.max_length = max_length
        header = read_header(path)
        self.samples = header.samples
        self.contigs = _header_contigs(header.meta_lines)
        self.annotation = make_annotation_reader(header.meta_lines)
        annotation_names = self.annotation.names if self.annotation else ()
        self.finder = FieldFinder(_declared(header.meta_lines, "INFO"), annotation_names)
        self.missing_formats = [name for name in FORMAT_FIELDS if name not in _declared(header.meta_lines, "FORMAT")]
        self.header_line_count = len(header.meta_lines) + 1
        self.record_count = 0
        self.skipped: Counter = Counter()
        self.malformed: List[str] = []

    def _add_malformed(self, reason: str) -> None:
        self.skipped[SkipType.MALFORMED] += 1
        if len(self.malformed) < MAX_REPORTED:
            message = f"line {self.header_line_count + self.record_count}: {reason}"
            self.malformed.append(message)

    def _sample_calls(self, record: Any) -> List[SampleCall]:
        count = len(self.samples)
        if not count:
            return []
        present = record.FORMAT or []
        genotypes = record.genotypes if "GT" in present else [[False]] * count
        allele_depths = _numbers(record, present, "AD", count)
        depths = [_whole(_first(values)) for values in _numbers(record, present, "DP", count)]
        fractions = _numbers(record, present, "AF", count)
        qualities = [_first(values) for values in _numbers(record, present, "GQ", count)]
        phase_sets = _texts(record, present, "PS", count)
        physical_ids = _texts(record, present, "PID", count)
        physical_genotypes = _texts(record, present, "PGT", count)
        for index, values in enumerate(allele_depths):
            known = [value for value in values if value is not None]
            if depths[index] is None and known:
                depths[index] = int(sum(known))
        if count == 1 and depths[0] is None:
            depths[0] = _whole(to_number(record.INFO.get("DP")))
        return [SampleCall(genotype[:-1], genotype[-1], *values) for genotype, *values
                in zip(genotypes, allele_depths, depths, fractions, qualities, phase_sets, physical_ids,
                       physical_genotypes)]

    def _convert(self, record: Any) -> List[IndexRow]:
        """The rows of one record. Skipped alleles are counted."""
        ref, alts, info = record.REF, record.ALT, record.INFO
        if not alts:
            self.skipped[SkipType.REFERENCE] += 1
            return []
        classes = [classify(ref, alt, self.max_length) for alt in alts]
        self.skipped.update(allele.skipped for allele in classes if allele.skipped)
        if all(allele.skipped for allele in classes):
            return []
        annotations = [None] * len(alts)
        if self.annotation:
            annotations = self.annotation.annotate(info.get(self.annotation.info_key), ref, alts)
        sample_calls = self._sample_calls(record)
        qual = to_number(record.QUAL)
        filters = record.FILTER or ("PASS" if "PASS" in record.FILTERS else None)
        rows = []
        for index, (alt, allele, annotation) in enumerate(zip(alts, classes, annotations)):
            if allele.skipped:
                continue
            gnomad_af = self.finder.number("gnomad_af", info, annotation, index, len(alts))
            gnomad_hom = _whole(self.finder.number("gnomad_hom", info, annotation, index, len(alts)))
            phenotypes = self.finder.phenotypes(info, annotation)
            described = (None,) * 7
            if annotation:
                described = (annotation.gene, annotation.transcript, annotation.cds_change, annotation.protein_change,
                             annotation.consequence, annotation.impact, annotation.protein_accession)
            variant = VariantRow(record.POS, ref, alt, allele.type, allele.size, qual, filters, *described, gnomad_af,
                                 gnomad_hom, phenotypes)
            calls = [_make_call(call, index + 1, len(alts)) for call in sample_calls]
            rows.append(IndexRow(record.CHROM, variant, calls))
        return rows

    def _open(self, descriptor: int) -> VCF:
        try:
            vcf = VCF(descriptor)
        except Exception as error:
            message = f"cannot read the VCF header: {error}"
            raise VcfReadError(message) from error
        for name in self.missing_formats:
            number, value_type = FORMAT_FIELDS[name]
            definition = {"ID": name, "Number": number, "Type": value_type, "Description": name}
            vcf.add_format_to_header(definition)
        return vcf

    def _read(self, descriptor: int) -> Iterator[IndexRow]:
        records = iter(self._open(descriptor))
        while True:
            self.record_count += 1
            try:
                record = next(records)
            except StopIteration:
                self.record_count -= 1
                return
            except Exception:
                # cyvcf2 raises plain exceptions; it can go on with the next record
                self._add_malformed("not a valid record")
                continue
            try:
                rows = self._convert(record)
            except ValueError as error:
                self._add_malformed(f"{record.CHROM}:{record.POS}: {error}")
                continue
            yield from rows

    def rows(self) -> Iterator[IndexRow]:
        """Rows in file order. Raise VcfReadError if the file cannot be read to its end."""
        command = [sys.executable, "-P", "-m", "variant_ui.vcf_feed", str(self.path.absolute())]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as feeder:
            try:
                # cyvcf2 closes the descriptor it is given
                yield from self._read(os.dup(feeder.stdout.fileno()))
                error_text = feeder.stderr.read().decode(errors="replace").strip()
                if feeder.wait() != 0:
                    message = f"reading stopped after {self.record_count} records: {error_text}"
                    raise VcfReadError(message)
            finally:
                feeder.kill()
