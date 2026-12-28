from typing import List, Optional, Sequence

import pytest

from variant_ui.annotations import AnnotationReader, FieldFinder, make_annotation_reader, parse_phenotypes, vep_alleles

SNPEFF_LAYOUT = ("Allele | Annotation | Annotation_Impact | Gene_Name | Gene_ID | Feature_Type | Feature_ID | "
                 "Transcript_BioType | Rank | HGVS.c | HGVS.p | cDNA.pos / cDNA.length | CDS.pos / CDS.length | "
                 "AA.pos / AA.length | Distance | ERRORS / WARNINGS / INFO")


def vep_line(layout: str, key: str = "CSQ") -> str:
    return (f'##INFO=<ID={key},Number=.,Type=String,Description="Consequence annotations from Ensembl VEP. '
            f'Format: {layout}">')


def snpeff_line(layout: str = SNPEFF_LAYOUT) -> str:
    return f"##INFO=<ID=ANN,Number=.,Type=String,Description=\"Functional annotations: '{layout}' \">"


def reader(line: str) -> AnnotationReader:
    result = make_annotation_reader([line])
    assert result is not None
    return result


def genes(line: str, text: str, ref: str, alts: Sequence[str]) -> List[Optional[str]]:
    return [found.gene if found else None for found in reader(line).annotate(text, ref, alts)]


def test_choice_of_reader() -> None:
    assert make_annotation_reader([]) is None
    assert make_annotation_reader(['##INFO=<ID=CSQ,Number=.,Type=String,Description="no layout">']) is None
    assert reader(vep_line("Allele|SYMBOL")).source == "VEP"
    assert reader(vep_line("Allele|SYMBOL", "ANN")).source == "VEP"
    assert reader(snpeff_line()).source == "SnpEff"


def test_vep_fields_in_any_order() -> None:
    layout = "SYMBOL|HGVSp|HGVSc|Feature|Allele|IMPACT|Consequence|SWISSPROT|Feature_type"
    text = "FAKE1|ENSP01.2:p.Leu5%3D|ENST01.3:c.15A>G|ENST01|G|LOW|synonymous_variant|P00001.7|Transcript"
    [found] = reader(vep_line(layout)).annotate(text, "A", ["G"])
    assert (found.gene, found.transcript, found.cds_change) == ("FAKE1", "ENST01.3", "c.15A>G")
    assert (found.protein_change, found.protein_accession) == ("p.Leu5=", "P00001")
    assert (found.consequence, found.impact) == ("synonymous_variant", "LOW")


def test_vep_entry_cut_short_or_empty() -> None:
    annotation = reader(vep_line("Allele|Consequence|IMPACT|SYMBOL|HGVSc"))
    [found] = annotation.annotate("G|intron_variant", "A", ["G"])
    assert (found.consequence, found.gene, found.cds_change) == ("intron_variant", None, None)
    assert annotation.annotate(None, "A", ["G", "T"]) == [None, None]


def test_regulatory_feature_is_not_a_transcript() -> None:
    line = vep_line("Allele|Consequence|Feature_type|Feature")
    [found] = reader(line).annotate("G|regulatory_region_variant|RegulatoryFeature|ENSR01", "A", ["G"])
    assert found.transcript is None


@pytest.mark.parametrize("ref, alts, expected", [
    ("A", ["G", "T"], ["G", "T"]),
    ("A", ["ATT"], ["TT"]),
    ("ATT", ["A"], ["-"]),
    ("ATT", ["A", "ATTG", "GTT"], ["A", "ATTG", "GTT"]),
    ("ATT", ["A", "ATTG"], ["-", "TTG"]),
    ("ATT", ["A", "*"], ["-", "*"]),
    ("AC", ["GT"], ["GT"])])
def test_vep_alleles(ref: str, alts: List[str], expected: List[str]) -> None:
    assert vep_alleles(ref, alts) == expected


@pytest.mark.parametrize("text, ref, alts, expected", [
    ("G|one,T|two", "A", ["T", "G"], ["two", "one"]),
    ("TT|one", "A", ["ATT"], ["one"]),
    ("-|one", "ATT", ["A"], ["one"]),
    ("-|one,TTG|two", "ATT", ["ATTG", "A"], ["two", "one"]),
    ("G|one", "A", ["G", "T"], ["one", None]),
    ("T|one", "A", ["AT", "T"], [None, "one"]),
    ("T|one,-|two", "ACG", ["ATCG", "A"], ["one", "two"]),
    # split after annotation: the entries of the other allele are still there
    ("G|one,T|two", "A", ["T"], ["two"]),
    # a single allele, written in a way that is not recognized
    ("odd|one,odd|one", "A", ["ATT"], ["one"])])
def test_vep_matching(text: str, ref: str, alts: List[str], expected: List[Optional[str]]) -> None:
    assert genes(vep_line("Allele|SYMBOL"), text, ref, alts) == expected


def test_allele_number() -> None:
    line = vep_line("Allele|SYMBOL|ALLELE_NUM")
    assert genes(line, "x|one|1,x|two|2", "A", ["T", "G"]) == ["one", "two"]
    assert genes(line, "T|one|1,G|two|2", "A", ["G"]) == ["two"]


def test_transcript_choice() -> None:
    line = vep_line("Allele|Consequence|SYMBOL|MANE_SELECT|CANONICAL|PICK")
    entries = ["G|stop_gained|severe|||", "G|intron_variant|pick|||1", "G|intron_variant|canonical||YES|",
               "G|intron_variant|mane|NM_1.1||"]
    assert genes(line, ",".join(entries), "A", ["G"]) == ["mane"]
    assert genes(line, ",".join(entries[:3]), "A", ["G"]) == ["canonical"]
    assert genes(line, ",".join(entries[:2]), "A", ["G"]) == ["pick"]
    assert genes(line, "G|intron_variant|mild|||,G|splice_region_variant&stop_gained|severe|||", "A",
                 ["G"]) == ["severe"]


def test_snpeff() -> None:
    text = ("ATT|upstream_gene_variant|MODIFIER|FAKE2|G2|transcript|T2|protein_coding||c.-5A>G|||||10|,"
            "ATT|frameshift_variant|HIGH|FAKE1|G1|transcript|T1.1|protein_coding|1/2|c.5_6insTT|p.Leu2fs|5/9|5/9|2/3||,"
            "T|missense_variant|MODERATE|FAKE1|G1|transcript|T1.1|protein_coding|1/2|c.5A>T|p.Leu2Phe|5/9|5/9|2/3||")
    insertion, substitution = reader(snpeff_line()).annotate(text, "A", ["ATT", "T"])
    assert (insertion.gene, insertion.transcript, insertion.impact) == ("FAKE1", "T1.1", "HIGH")
    assert (insertion.cds_change, insertion.protein_change) == ("c.5_6insTT", "p.Leu2fs")
    assert substitution.protein_change == "p.Leu2Phe"


@pytest.mark.parametrize("text, expected", [
    ("Fake_disease|not_provided|Fake_disease|Other", ["Fake disease", "Other"]),
    ("Fake_cancer&_familial&not_specified", ["Fake cancer, familial"]),
    ("A1|B1|C1|D1", ["A1", "B1", "C1"]),
    ("not_provided|.", [])])
def test_phenotypes(text: str, expected: List[str]) -> None:
    assert parse_phenotypes(text) == expected


def test_field_finder() -> None:
    line = vep_line("Allele|gnomADg_AF|gnomADe_AF|CLNDN")
    finder = FieldFinder({"nhomalt", "gnomADe_AF"}, ("Allele", "gnomADg_AF", "gnomADe_AF", "CLNDN"))
    info = {"nhomalt": (3, 4), "gnomADe_AF": "0.1,0.2"}
    first, second = reader(line).annotate("G|1e-3&2e-3||Fake_disease,T||0.5|not_provided", "A", ["G", "T"])
    assert finder.number("gnomad_af", info, first, 0, 2) == 0.002
    assert finder.number("gnomad_af", info, second, 1, 2) == 0.2
    assert finder.number("gnomad_af", {}, second, 1, 2) == 0.5
    assert finder.number("gnomad_hom", info, second, 1, 2) == 4
    assert finder.number("gnomad_hom", {"nhomalt": 3}, second, 1, 2) is None
    assert finder.phenotypes({}, first) == "Fake disease"
    assert finder.phenotypes({}, second) is None
