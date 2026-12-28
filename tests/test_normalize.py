import pytest

from variant_ui.normalize import classify, trim

TEN = "ACGTACGTAC"


@pytest.mark.parametrize("ref, alt, trimmed", [
    ("A", "T", ("A", "T")),
    ("A", "ATT", ("", "TT")),
    ("ATT", "A", ("TT", "")),
    ("GCA", "GTA", ("C", "T")),
    ("CAA", "CA", ("A", "")),
    ("ACGT", "ATTT", ("CG", "TT")),
    ("A", "A", ("", ""))])
def test_trim(ref: str, alt: str, trimmed: tuple) -> None:
    assert trim(ref, alt) == trimmed


@pytest.mark.parametrize("ref, alt, variant_type, size", [
    ("A", "T", "snv", 1),
    ("a", "T", "snv", 1),
    ("GCA", "GTA", "snv", 1),
    ("AC", "GT", "mnv", 2),
    ("A", f"A{TEN}", "insertion", 10),
    (f"A{TEN}", "A", "deletion", 10),
    (TEN, "TGCATGCATG", "mnv", 10),
    ("ACC", "ATTTT", "delins", 4)])
def test_shown(ref: str, alt: str, variant_type: str, size: int) -> None:
    allele = classify(ref, alt, 10)
    assert (allele.type, allele.size, allele.skipped) == (variant_type, size, None)


@pytest.mark.parametrize("ref, alt, skipped", [
    ("G", f"G{TEN}T", "long_indel"),
    (f"G{TEN}T", "G", "long_indel"),
    ("A" * 11, "C" * 11, "long_indel"),
    ("A", "<DEL>", "symbolic"),
    ("A", "<CNV>", "symbolic"),
    ("A", "A[chr2:100[", "breakend"),
    ("A", "]chr2:100]A", "breakend"),
    ("A", "A.", "breakend"),
    ("A", "*", "spanning_deletion"),
    ("A", ".", "reference"),
    ("A", "<NON_REF>", "reference"),
    ("A", "a", "reference"),
    ("A", "T?", "malformed"),
    (".", "T", "malformed")])
def test_skipped(ref: str, alt: str, skipped: str) -> None:
    allele = classify(ref, alt, 10)
    assert (allele.type, allele.skipped) == (None, skipped)


def test_limit_is_a_parameter() -> None:
    assert classify("A", "ACC", 1).skipped == "long_indel"
    assert classify("A", f"A{TEN}T", 11).size == 11
