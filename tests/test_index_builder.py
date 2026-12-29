import gzip
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple

import pytest

from synthetic import MUTECT_TUMOR_NORMAL, MUTECT_TUMOR_ONLY, make_header, write_dataset, write_vcf
from variant_ui.catalog import discover_datasets
from variant_ui.cli import main
from variant_ui.index_builder import BuildResult, IndexBuildError, build_index, index_path
from variant_ui.models import Flavor
from variant_ui.sort_orders import CALL_SORTS, NO_SAMPLE, Order, SortColumn, read_order

EXTRA_FORMATS = ('##FORMAT=<ID=AF,Number=A,Type=Float,Description="Allele fraction">',
                 '##FORMAT=<ID=PS,Number=1,Type=Integer,Description="Phase set">',
                 '##FORMAT=<ID=PID,Number=1,Type=String,Description="Physical phasing ID">',
                 '##FORMAT=<ID=PGT,Number=1,Type=String,Description="Physical phasing genotype">')


@pytest.fixture
def index_dir(tmp_path: Path) -> Path:
    return tmp_path / "index"


def write_lines(path: Path, lines: Sequence[str], samples: Sequence[str] = ("SAMPLE1",),
                extra_lines: Sequence[str] = EXTRA_FORMATS, flavor: str = "raw") -> Path:
    """Write records given as text with spaces instead of tabs."""
    records = "".join(line.replace(" ", "\t") + "\n" for line in lines)
    path.write_text(make_header(samples=samples, extra_lines=extra_lines, flavor=flavor) + records, encoding="utf-8")
    return path


def build(vcf_dir: Path, index_dir: Path, flavor: Flavor = Flavor.RAW, **options: Any) -> BuildResult:
    [dataset] = discover_datasets(vcf_dir)
    return build_index(dataset, dataset.files[flavor], index_dir, 10, report=lambda text: None, **options)


def query(path: Path, sql: str) -> List[Dict[str, Any]]:
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql)]


def read_meta(path: Path) -> Dict[str, str]:
    return {row["key"]: row["value"] for row in query(path, "SELECT * FROM meta")}


def calls_of(vcf_dir: Path, index_dir: Path, lines: Sequence[str], **options: Any) -> List[Dict[str, Any]]:
    write_lines(vcf_dir / "x.vcf", lines, **options)
    return query(build(vcf_dir, index_dir).path, "SELECT * FROM call")


def places(path: Path) -> List[tuple]:
    rows = query(path, "SELECT name, pos, ref, alt FROM variant JOIN contig c ON c.id = contig_id ORDER BY variant.id")
    return [tuple(row.values()) for row in rows]


def orders_of(path: Path, row_count: int, samples: Iterable[int]) -> Set[Tuple[int, ...]]:
    """The distinct orders among all columns, samples and directions. None of them may be missing."""
    with closing(sqlite3.connect(path)) as connection:
        orders = [Order(column, descending, sample_idx) for column in SortColumn for descending in (False, True)
                  for sample_idx in (samples if column in CALL_SORTS else [NO_SAMPLE])]
        return {tuple(read_order(connection, order, 0, 100, row_count)) for order in orders}


def test_three_flavors(vcf_dir: Path, index_dir: Path) -> None:
    write_dataset(vcf_dir, "x", count=200)
    paths = {flavor: build(vcf_dir, index_dir, flavor).path for flavor in Flavor}
    assert len(set(paths.values())) == 3
    raw, annotated, prioritized = (places(paths[flavor]) for flavor in Flavor)
    assert raw == annotated
    assert raw != prioritized
    assert sorted(raw) == sorted(prioritized)
    file_order = [tuple(line.split("\t")[:2]) for line in (vcf_dir / "x.prioritized.vcf").read_text().splitlines()
                  if not line.startswith("#")]
    shown = list(dict.fromkeys((contig, str(pos)) for contig, pos, _, _ in prioritized))
    assert shown == [place for place in dict.fromkeys(file_order) if place in set(shown)]
    for flavor, path in paths.items():
        ids = [row["id"] for row in query(path, "SELECT id FROM variant ORDER BY id")]
        assert ids == list(range(1, len(raw) + 1))
        meta = read_meta(path)
        assert (meta["flavor"], meta["row_count"], meta["build"]) == (flavor, str(len(raw)), "GRCh38")
        assert ("gene" in json.loads(meta["columns_with_data"])) == (flavor != Flavor.RAW)
        assert meta["annotation_source"] == (None if flavor == Flavor.RAW else "VEP")


def test_unsorted_file_is_sorted(vcf_dir: Path, index_dir: Path) -> None:
    lines = ["chrX 5 . A T . . . GT:DP 0/1:1", "chr17 9 . A T . . . GT:DP 0/1:2", "chrOdd 1 . A T . . . GT:DP 0/1:3",
             "chr2 7 . A T . . . GT:DP 0/1:4", "chr2 3 . A G,T . . . GT:DP 1/2:5"]
    write_lines(vcf_dir / "x.vcf", lines)
    path = build(vcf_dir, index_dir).path
    assert places(path) == [("chr2", 3, "A", "G"), ("chr2", 3, "A", "T"), ("chr2", 7, "A", "T"),
                            ("chr17", 9, "A", "T"), ("chrX", 5, "A", "T"), ("chrOdd", 1, "A", "T")]
    calls = query(path, "SELECT variant_id, depth FROM call ORDER BY variant_id")
    assert [tuple(call.values()) for call in calls] == [(1, 5), (2, 5), (3, 4), (4, 2), (5, 1), (6, 3)]


def test_skipped_counts(vcf_dir: Path, index_dir: Path) -> None:
    lines = ["chr1 10 . A T,*,<NON_REF> . . . GT 0/1", "chr1 20 . A <DEL> . . . GT 0/1", "chr1 30 . A . . . . GT 0/0",
             f"chr1 40 . A A{'C' * 11} . . . GT 0/1", "chr1 50 . A A[chr2:33[ . . . GT 0/1"]
    write_lines(vcf_dir / "x.vcf", lines)
    result = build(vcf_dir, index_dir)
    expected = {"breakend": 1, "long_indel": 1, "reference": 2, "spanning_deletion": 1, "symbolic": 1}
    assert result.row_count == 1
    assert result.skipped == expected
    assert {row["type"]: row["count"] for row in query(result.path, "SELECT * FROM skipped")} == expected


def test_malformed_records(vcf_dir: Path, index_dir: Path) -> None:
    good = "chr1 10 . A T . . . GT 0/1"
    # without a tab, or with an empty line, cyvcf2 on its own would crash the process
    lines = [good, "chr1 abc . A T . . . GT 0/1", "no_tabs", "", good, "chr1 99999999999 . A T . . . GT 0/1",
             "chr1 20 . A T . . . GT:AD 0/1:5,x", good, "", ""]
    path = write_lines(vcf_dir / "x.vcf", lines)
    result = build(vcf_dir, index_dir)
    first = path.read_text().splitlines().index(good.replace(" ", "\t")) + 1
    assert result.row_count == 3
    assert result.skipped == {"malformed": 5}
    assert [text.split(":")[0] for text in result.malformed] == [f"line {first + n}" for n in (1, 2, 3, 5, 6)]


def test_line_cut_short_on_undeclared_contig(vcf_dir: Path, index_dir: Path) -> None:
    write_lines(vcf_dir / "x.vcf", ["chrOdd 10 . A", "chrOdd 10 . A T . . . GT 0/1"])
    result = build(vcf_dir, index_dir)
    assert (result.row_count, result.skipped) == (1, {"malformed": 1})


def test_variant_columns(vcf_dir: Path, index_dir: Path) -> None:
    lines = ["chr1 10 . A AT,G 12.5 PASS CSQ=T|intron_variant|MODIFIER|FAKE1|ENST01|0.25 GT 1/2",
             "chr1 20 . A T . q10;s50 . GT 0/1", "chr1 30 . A T 1 . . GT 0/1"]
    write_lines(vcf_dir / "x.annotated.vcf", lines, flavor="annotated")
    path = build(vcf_dir, index_dir, Flavor.ANNOTATED).path
    rows = query(path, "SELECT ref, alt, type, qual, filter, gene, gnomad_af FROM variant ORDER BY id")
    assert [tuple(row.values()) for row in rows] == [
        ("A", "AT", "insertion", 12.5, "PASS", "FAKE1", 0.25), ("A", "G", "snv", 12.5, "PASS", None, None),
        ("A", "T", "snv", None, "q10;s50", None, None), ("A", "T", "snv", 1.0, None, None, None)]


def test_depths_per_allele(vcf_dir: Path, index_dir: Path) -> None:
    first, second = calls_of(vcf_dir, index_dir, ["chr1 10 . A T,G . . . GT:AD:DP:AF:GQ 1/2:10,20,30:70:0.3,0.4:50"])
    assert (first["ref_depth"], first["alt_depth"], first["depth"], first["vaf"]) == (10, 20, 70, 0.3)
    assert (second["ref_depth"], second["alt_depth"], second["depth"], second["vaf"]) == (10, 30, 70, 0.4)
    assert (first["genotype"], first["genotype_quality"]) == ("1/2", 50)


def test_missing_depth(vcf_dir: Path, index_dir: Path) -> None:
    lines = ["chr1 10 . A T . . DP=99 GT:AD 0/1:30,10", "chr1 20 . A T . . DP=99 GT 0/1", "chr1 30 . A T . . . GT ./.",
             "chr1 40 . A T . . . GT:AD:DP 0/1:.:.", "chr1 50 . A T . . . GT:AD 0/1:0,0"]
    calls = calls_of(vcf_dir, index_dir, lines)
    assert [(call["depth"], call["alt_depth"], call["vaf"]) for call in calls] == [
        (40, 10, 0.25), (99, None, None), (None, None, None), (None, None, None), (0, 0, None)]
    assert calls[2]["genotype"] == "./."


def test_info_depth_is_not_used_for_several_samples(vcf_dir: Path, index_dir: Path) -> None:
    calls = calls_of(vcf_dir, index_dir, ["chr1 10 . A T . . DP=99 GT 0/1 0/1"], samples=("A", "B"))
    assert [call["depth"] for call in calls] == [None, None]


def test_undeclared_format_fields(vcf_dir: Path, index_dir: Path) -> None:
    [call] = calls_of(vcf_dir, index_dir, ["chr1 10 . A T . . . GT:PS:AF 0|1:7:0.5"], extra_lines=())
    assert (call["phase_set"], call["vaf"]) == ("7", 0.5)


@pytest.mark.parametrize("keys, values, phase_set, haplotype", [
    ("GT:PS", "0|1:123", "123", "0|1"),
    ("GT:PS", "1|0:123", "123", "1|0"),
    ("GT:PS", "1|1:123", "123", None),
    ("GT:PS", "0/1:123", None, None),
    ("GT:PID:PGT", "0/1:10_A_T:1|0", "10_A_T", "1|0"),
    ("GT:PID:PGT", "0|1:10_A_T:0|1", "10_A_T", "0|1"),
    ("GT:PID:PGT", "0/0:10_A_T:0|1", "10_A_T", None),
    ("GT", "0|1", None, "0|1"),
    ("GT", "0/1", None, None),
    ("GT", "1", None, None)])
def test_phasing(vcf_dir: Path, index_dir: Path, keys: str, values: str, phase_set: str, haplotype: str) -> None:
    [call] = calls_of(vcf_dir, index_dir, [f"chr1 10 . A T . . . {keys} {values}"])
    assert (call["phase_set"], call["haplotype"]) == (phase_set, haplotype)


def test_phasing_of_two_alts(vcf_dir: Path, index_dir: Path) -> None:
    calls = calls_of(vcf_dir, index_dir, ["chr1 10 . A T,G . . . GT:PS 1|2:5"])
    assert [(call["genotype"], call["haplotype"]) for call in calls] == [("1|2", "1|0"), ("1|2", "0|1")]


@pytest.mark.parametrize("samples, extra_lines, roles", [
    (("PT1_N", "PT1_T"), MUTECT_TUMOR_NORMAL, ["normal", "tumor"]),
    (("PT2_T",), MUTECT_TUMOR_ONLY, ["tumor"]),
    (("A", "B"), (), ["germline", "germline"]),
    (("A", "B"), ("##source=Mutect2",), [None, None]),
    ((), (), [])])
def test_sample_roles(vcf_dir: Path, index_dir: Path, samples: Sequence[str], extra_lines: Sequence[str],
                      roles: List[str]) -> None:
    write_vcf(vcf_dir / "x.vcf", samples=samples, extra_lines=extra_lines)
    result = build(vcf_dir, index_dir)
    assert [row["role"] for row in query(result.path, "SELECT * FROM sample ORDER BY idx")] == roles
    assert len(query(result.path, "SELECT * FROM call")) == result.row_count * len(samples)


def test_unchanged_file_is_skipped(vcf_dir: Path, index_dir: Path) -> None:
    write_vcf(vcf_dir / "x.vcf")
    assert build(vcf_dir, index_dir).is_built
    assert not build(vcf_dir, index_dir).is_built
    assert build(vcf_dir, index_dir, force=True).is_built
    (vcf_dir / "x.meta.toml").write_text('build = "GRCh37"')
    assert build(vcf_dir, index_dir).is_built
    write_vcf(vcf_dir / "x.vcf", count=60)
    assert build(vcf_dir, index_dir).is_built


def test_no_records(vcf_dir: Path, index_dir: Path) -> None:
    write_lines(vcf_dir / "x.vcf", [])
    result = build(vcf_dir, index_dir)
    assert result.row_count == 0
    assert orders_of(result.path, 0, [0]) == {()}


@pytest.mark.parametrize("samples", [(), ("A", "B")])
def test_columns_without_data_keep_the_order_of_ids(vcf_dir: Path, index_dir: Path, samples: Sequence[str]) -> None:
    write_lines(vcf_dir / "x.vcf", ["chr1 10 . A T . . . GT" + " ./." * len(samples)] * 3, samples)
    result = build(vcf_dir, index_dir)
    assert orders_of(result.path, 3, range(len(samples)) or [NO_SAMPLE]) == {(1, 2, 3)}
    assert query(result.path, "SELECT * FROM stored_order WHERE ids IS NOT NULL") == []


def test_failed_build_keeps_old_index(vcf_dir: Path, index_dir: Path) -> None:
    write_vcf(vcf_dir / "x.vcf.gz", count=5000)
    path = build(vcf_dir, index_dir).path
    before = path.read_bytes()
    content = (vcf_dir / "x.vcf.gz").read_bytes()
    (vcf_dir / "x.vcf.gz").write_bytes(content[:len(content) // 2])
    with pytest.raises(IndexBuildError, match="reading stopped after"):
        build(vcf_dir, index_dir)
    assert path.read_bytes() == before
    assert list(index_dir.iterdir()) == [path]


def test_compressed_file(vcf_dir: Path, index_dir: Path) -> None:
    write_vcf(vcf_dir / "x.vcf", count=300)
    plain = places(build(vcf_dir, index_dir).path)
    with gzip.open(vcf_dir / "x.vcf.gz", "wb") as handle:
        handle.write((vcf_dir / "x.vcf").read_bytes())
    (vcf_dir / "x.vcf").unlink()
    result = build(vcf_dir, index_dir)
    assert result.is_built
    assert places(result.path) == plain


def test_command(example_dir: Path, index_dir: Path, monkeypatch: pytest.MonkeyPatch,
                 capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setenv("VARIANT_UI_VCF_DIR", str(example_dir))
    monkeypatch.setenv("VARIANT_UI_INDEX_DIR", str(index_dir))
    assert main(["index", "--only", "tumor_only"]) == 0
    assert "2 indexed, 0 unchanged, 0 failed" in capsys.readouterr().out
    assert index_path(index_dir, "tumor_only", Flavor.PRIORITIZED).is_file()
    (example_dir / "bad.vcf").write_text("not a VCF")
    assert main(["index"]) == 1
    assert "6 indexed, 2 unchanged, 1 failed" in capsys.readouterr().out
    assert main(["index", "--only", "absent"]) == 1
