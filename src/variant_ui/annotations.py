"""VEP and SnpEff annotation behind one interface, and the lookup of gnomAD and phenotype values."""

import math
import re
import tomllib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from importlib import resources
from typing import Any, Collection, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import unquote

from variant_ui.normalize import trim

MAX_PHENOTYPES = 3
PHENOTYPE_SEPARATOR = "; "
PHENOTYPE_PLACEHOLDERS = {"", ".", "-", "not provided", "not specified", "none provided", "not applicable", "see cases"}

# Sequence Ontology terms, the most severe first, in the order used by Ensembl. SnpEff uses the same terms.
SEVERITY_ORDER: Tuple[str, ...] = (
    "transcript_ablation", "splice_acceptor_variant", "splice_donor_variant", "stop_gained", "frameshift_variant",
    "stop_lost", "start_lost", "transcript_amplification", "feature_elongation", "feature_truncation",
    "disruptive_inframe_insertion", "disruptive_inframe_deletion", "conservative_inframe_insertion",
    "conservative_inframe_deletion", "inframe_insertion", "inframe_deletion", "missense_variant",
    "protein_altering_variant", "splice_donor_5th_base_variant", "splice_region_variant",
    "splice_donor_region_variant", "splice_polypyrimidine_tract_variant", "incomplete_terminal_codon_variant",
    "start_retained_variant", "stop_retained_variant", "synonymous_variant", "coding_sequence_variant",
    "mature_miRNA_variant", "5_prime_UTR_premature_start_codon_gain_variant", "5_prime_UTR_variant",
    "3_prime_UTR_variant", "non_coding_transcript_exon_variant", "intron_variant", "NMD_transcript_variant",
    "non_coding_transcript_variant", "coding_transcript_variant", "upstream_gene_variant", "downstream_gene_variant",
    "TFBS_ablation", "TFBS_amplification", "TF_binding_site_variant", "regulatory_region_ablation",
    "regulatory_region_amplification", "regulatory_region_variant", "intergenic_region", "intergenic_variant",
    "sequence_variant")
SEVERITY: Dict[str, int] = {term: rank for rank, term in enumerate(SEVERITY_ORDER)}
# where a term missing from the list goes, by its impact
IMPACT_SEVERITY: Dict[str, int] = {"HIGH": SEVERITY["start_lost"], "MODERATE": SEVERITY["protein_altering_variant"],
                                   "LOW": SEVERITY["synonymous_variant"], "MODIFIER": SEVERITY["intron_variant"]}


@dataclass(frozen=True)
class Annotation:
    """The chosen transcript of one ALT allele. `fields` has all the values of its entry, as in the file."""
    gene: Optional[str] = None
    transcript: Optional[str] = None
    cds_change: Optional[str] = None
    protein_change: Optional[str] = None
    consequence: Optional[str] = None
    impact: Optional[str] = None
    protein_accession: Optional[str] = None
    fields: Mapping[str, str] = field(default_factory=dict)


def _clean(text: str) -> Optional[str]:
    text = text.strip()
    if "%" in text:
        text = unquote(text)
    return None if text in ("", ".") else text


def _split_hgvs(text: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Split ENST00000000001.2:c.5A>G into its accession and its change. Either may be missing."""
    if text is None:
        return None, None
    accession, separator, change = text.rpartition(":")
    return (accession or None, change or None) if separator else (None, text)


def _severity(consequence: str, impact: str) -> int:
    unknown = IMPACT_SEVERITY.get(impact, len(SEVERITY))
    return min(SEVERITY.get(term, unknown) for term in consequence.split("&"))


def vep_alleles(ref: str, alts: Sequence[str]) -> List[str]:
    """ALT alleles as VEP writes them.

    If the site has an insertion or a deletion, and all its alleles start with the same base, then that base is
    dropped from each of them. An allele left empty is written as "-". The `*` allele takes no part in this.
    """
    sequences = [alt for alt in alts if alt != "*"]
    is_indel = any(len(alt) != len(ref) for alt in alts)
    if not is_indel or any(alt[:1] != ref[:1] for alt in sequences):
        return list(alts)
    return [alt if alt == "*" else alt[1:] or "-" for alt in alts]


class AnnotationReader(ABC):
    """Reads one INFO field of comma-separated entries, whose values are separated by `|` in the header's order."""
    source: str = ""
    allele_name: str = "Allele"

    def __init__(self, info_key: str, names: Sequence[str]) -> None:
        self.info_key = info_key
        self.names = tuple(names)
        self.positions: Dict[str, int] = {name: position for position, name in enumerate(names)}

    def value(self, entry: Sequence[str], name: str) -> str:
        """The value as in the file. Empty if the layout lacks the field or the entry is cut short."""
        position = self.positions.get(name)
        return entry[position] if position is not None and position < len(entry) else ""

    @abstractmethod
    def _allele_names(self, ref: str, alts: Sequence[str]) -> List[str]:
        """How the annotation tool writes each ALT allele."""

    def _by_number(self, entries: Sequence[Sequence[str]], alt_count: int) -> Optional[List[List[Sequence[str]]]]:
        """Entries of each ALT allele by an explicit allele number, or None if there are no usable numbers."""
        return None

    @abstractmethod
    def _rank(self, entry: Sequence[str]) -> Tuple[int, ...]:
        """Sort key of an entry: the smallest one is chosen."""

    @abstractmethod
    def _to_annotation(self, entry: Sequence[str]) -> Annotation:
        pass

    def _match(self, entries: Sequence[Sequence[str]], ref: str, alts: Sequence[str]) -> List[List[Sequence[str]]]:
        by_number = self._by_number(entries, len(alts))
        if by_number is not None:
            return by_number
        by_allele: Dict[str, List[Sequence[str]]] = {}
        for entry in entries:
            by_allele.setdefault(self.value(entry, self.allele_name).strip().upper(), []).append(entry)
        names = [name.upper() for name in self._allele_names(ref, alts)]
        matched = []
        for alt, name in zip(alts, names):
            # the second and third forms are for files changed after annotation, and for VEP's --minimal;
            # they must not take the entries of another allele
            minimal = trim(ref.upper(), alt.upper())[1] or "-"
            candidates = [name, *(text for text in (alt.upper(), minimal) if text not in names)]
            matched.append(next((by_allele[text] for text in candidates if text in by_allele), []))
        if len(alts) == 1 and not matched[0] and len(by_allele) == 1:
            return [list(entries)]
        return matched

    def annotate(self, text: Optional[str], ref: str, alts: Sequence[str]) -> List[Optional[Annotation]]:
        """The annotation of each ALT allele, or None for an allele that has none."""
        if not text:
            return [None] * len(alts)
        entries = [entry.split("|") for entry in text.split(",") if entry]
        matched = self._match(entries, ref, alts)
        return [self._to_annotation(min(group, key=self._rank)) if group else None for group in matched]


class VepReader(AnnotationReader):
    source = "VEP"

    def _allele_names(self, ref: str, alts: Sequence[str]) -> List[str]:
        return vep_alleles(ref, alts)

    def _by_number(self, entries: Sequence[Sequence[str]], alt_count: int) -> Optional[List[List[Sequence[str]]]]:
        if "ALLELE_NUM" not in self.positions:
            return None
        groups: List[List[Sequence[str]]] = [[] for _ in range(alt_count)]
        for entry in entries:
            text = self.value(entry, "ALLELE_NUM")
            # numbers past the last allele are left over from before a multi-allelic record was split
            if not text.isdecimal() or not 1 <= int(text) <= alt_count:
                return None
            groups[int(text) - 1].append(entry)
        return groups

    def _rank(self, entry: Sequence[str]) -> Tuple[int, ...]:
        is_mane = bool(self.value(entry, "MANE_SELECT")) or self.value(entry, "MANE") == "MANE_Select"
        is_canonical = self.value(entry, "CANONICAL") == "YES"
        is_pick = self.value(entry, "PICK") == "1"
        severity = _severity(self.value(entry, "Consequence"), self.value(entry, "IMPACT"))
        return not is_mane, not is_canonical, not is_pick, severity

    def _to_annotation(self, entry: Sequence[str]) -> Annotation:
        fields = dict(zip(self.names, entry))
        hgvs_transcript, cds_change = _split_hgvs(_clean(fields.get("HGVSc", "")))
        _, protein_change = _split_hgvs(_clean(fields.get("HGVSp", "")))
        transcript = None
        if fields.get("Feature_type", "Transcript") == "Transcript":
            transcript = _clean(fields.get("Feature", ""))
            # HGVSc is where VEP gives the version of the transcript
            if transcript and hgvs_transcript and hgvs_transcript.split(".")[0] == transcript:
                transcript = hgvs_transcript
        uniprot = _clean(fields.get("SWISSPROT", "")) or _clean(fields.get("TREMBL", ""))
        accession = uniprot.split("&")[0].split(".")[0] if uniprot else None
        gene = _clean(fields.get("SYMBOL", "")) or _clean(fields.get("Gene", ""))
        return Annotation(gene, transcript, cds_change, protein_change, _clean(fields.get("Consequence", "")),
                          _clean(fields.get("IMPACT", "")), accession, fields)


class SnpEffReader(AnnotationReader):
    source = "SnpEff"

    def _allele_names(self, ref: str, alts: Sequence[str]) -> List[str]:
        return list(alts)

    def _rank(self, entry: Sequence[str]) -> Tuple[int, ...]:
        return (_severity(self.value(entry, "Annotation"), self.value(entry, "Annotation_Impact")),)

    def _to_annotation(self, entry: Sequence[str]) -> Annotation:
        fields = dict(zip(self.names, entry))
        is_transcript = fields.get("Feature_Type", "transcript").strip().lower() == "transcript"
        transcript = _clean(fields.get("Feature_ID", "")) if is_transcript else None
        _, cds_change = _split_hgvs(_clean(fields.get("HGVS.c", "")))
        _, protein_change = _split_hgvs(_clean(fields.get("HGVS.p", "")))
        gene = _clean(fields.get("Gene_Name", "")) or _clean(fields.get("Gene_ID", ""))
        return Annotation(gene, transcript, cds_change, protein_change, _clean(fields.get("Annotation", "")),
                          _clean(fields.get("Annotation_Impact", "")), None, fields)


def make_annotation_reader(meta_lines: Sequence[str]) -> Optional[AnnotationReader]:
    """The reader for the annotation described in the header, or None. VEP is preferred if there are both."""
    descriptions: Dict[str, str] = {}
    for line in meta_lines:
        match = re.match(r'##INFO=<ID=(CSQ|ANN),.*Description="(.*)"', line)
        if match:
            descriptions[match.group(1)] = match.group(2)
    # VEP can be told to write to ANN, so the description decides rather than the name
    for key in ("CSQ", "ANN"):
        layout = re.search(r"Format:\s*([^\s\"]+)", descriptions.get(key, ""))
        if layout and "|" in layout.group(1):
            return VepReader(key, layout.group(1).split("|"))
    layout = re.search(r"'([^']*\|[^']*)'", descriptions.get("ANN", ""))
    if layout:
        return SnpEffReader("ANN", [name.strip() for name in layout.group(1).split("|")])
    return None


def to_number(value: Any) -> Optional[float]:
    """A finite number, or None. Values in 32 bits are cut to the six digits they are good for."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return float(f"{number:.6g}") if math.isfinite(number) else None


def load_field_map() -> Dict[str, List[str]]:
    text = resources.files("variant_ui").joinpath("field_map.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)


def parse_phenotypes(text: str) -> List[str]:
    """Distinct phenotypes, at most three, without placeholders. Handles both ClinVar's and VEP's separators."""
    # VEP turns a comma inside a name into "&", which leaves the next piece starting with an underscore
    pieces = re.split(r"[|&]", text.replace("&_", ",_"))
    phenotypes: Dict[str, str] = {}
    for piece in pieces:
        name = unquote(piece).replace("_", " ").strip()
        if name.lower() not in PHENOTYPE_PLACEHOLDERS:
            phenotypes.setdefault(name.lower(), name)
    return list(phenotypes.values())[:MAX_PHENOTYPES]


def _allele_value(value: Any, allele_index: int, alt_count: int) -> Any:
    """The value of one ALT allele from an INFO field that has one value per ALT allele."""
    values = value.split(",") if isinstance(value, str) else value if isinstance(value, tuple) else (value,)
    return values[allele_index] if len(values) == alt_count else None


class FieldFinder:
    """Finds gnomAD and phenotype values under the names listed in field_map.toml."""

    def __init__(self, info_names: Collection[str], annotation_names: Collection[str]) -> None:
        # only the names which the header declares, each with whether it is an INFO field
        self.sources: Dict[str, List[Tuple[str, bool]]] = {}
        for target, names in load_field_map().items():
            self.sources[target] = [(name, is_info) for name in names for is_info in (True, False)
                                    if name in (info_names if is_info else annotation_names)]

    def number(self, target: str, info: Any, annotation: Optional[Annotation], allele_index: int,
               alt_count: int) -> Optional[float]:
        for name, is_info in self.sources[target]:
            if is_info:
                number = to_number(_allele_value(info.get(name), allele_index, alt_count))
            else:
                # VEP joins the values of several matching gnomAD records with "&"
                texts = annotation.fields.get(name, "").split("&") if annotation else []
                number = max((value for value in map(to_number, texts) if value is not None), default=None)
            if number is not None:
                return number
        return None

    def phenotypes(self, info: Any, annotation: Optional[Annotation]) -> Optional[str]:
        for name, is_info in self.sources["phenotypes"]:
            value = info.get(name) if is_info else annotation.fields.get(name) if annotation else None
            found = parse_phenotypes(value) if isinstance(value, str) else []
            if found:
                return PHENOTYPE_SEPARATOR.join(found)
        return None
