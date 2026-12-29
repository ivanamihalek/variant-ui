import sqlite3
import threading
import time
from array import array
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

import pytest

from synthetic import write_vcf
from variant_ui import sort_orders, views
from variant_ui.catalog import discover_datasets
from variant_ui.index_builder import build_index
from variant_ui.sort_orders import NATURAL_BLOCK, NO_SAMPLE, MissingOrderError, Order, SortColumn, write_orders
from variant_ui.store import OpenIndex, Store
from variant_ui.views import (ENTRY_BYTES, BusyError, View, ViewCache, ViewError, ViewRequest, build_sql, find_ids,
                              make_view, parse_region)

CONTIGS = {"chr1": 1, "chr2": 2, "chrX": 3, "chrM": 4, "HLA-A*01:01": 5}
IMPACT_ORDER = {"MODIFIER": 1, "LOW": 2, "MODERATE": 3, "HIGH": 4}
Row = Dict[str, Any]
BLOCK_SIZE = 50


@pytest.fixture(scope="module", autouse=True)
def small_blocks() -> Iterator[None]:
    """Blocks so small that the orders of the test files have several."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sort_orders, "BLOCK_SIZE", BLOCK_SIZE)
        yield


@pytest.fixture(scope="module", params=["annotated", "prioritized"])
def index(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory, small_blocks: None) -> OpenIndex:
    """An index with two samples, in which some values were removed and others made equal."""
    vcf_dir = tmp_path_factory.mktemp("vcf")
    write_vcf(vcf_dir / f"x.{request.param}.vcf", request.param, samples=("A", "B"), count=300)
    store = Store(vcf_dir, tmp_path_factory.mktemp("index"), 10)
    [dataset] = discover_datasets(vcf_dir)
    path = build_index(dataset, dataset.files[dataset.preferred], store.index_dir, 10, report=lambda text: None).path
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript("""
            UPDATE variant SET qual = NULL WHERE id % 7 = 0; UPDATE variant SET qual = 50 WHERE id % 7 = 1;
            UPDATE variant SET filter = 'q10' WHERE id % 5 = 0; UPDATE variant SET filter = NULL WHERE id % 5 = 1;
            UPDATE variant SET gene = NULL, impact = NULL, consequence = NULL WHERE id % 6 = 0;
            UPDATE variant SET gnomad_hom = id % 4 WHERE id % 3 = 0;
            UPDATE call SET depth = NULL, vaf = NULL WHERE variant_id % 9 = 0;
            UPDATE call SET phase_set = 'P' || (variant_id / 10) WHERE variant_id % 2 = 0 AND sample_idx = 1;
            DELETE FROM stored_order;""")
        write_orders(connection, request.param != "prioritized", list(SortColumn))
        connection.commit()
    return store.open(dataset, dataset.preferred)


def all_rows(index: OpenIndex, sample_idx: int) -> List[Row]:
    cursor = index.connection.execute(
        "SELECT *, k.name AS contig FROM variant v JOIN contig k ON k.id = v.contig_id "
        "JOIN call c ON c.variant_id = v.id WHERE c.sample_idx = ? ORDER BY v.id", (sample_idx,))
    names = [column[0] for column in cursor.description]
    # the id of the variant comes before that of the contig
    return [{**dict(zip(names, row)), "id": row[0]} for row in cursor]


def ids_of(index: OpenIndex, **parameters: Any) -> List[int]:
    view = make_view(ViewRequest(**parameters), index.info)
    if view is None:
        return list(range(1, index.info.row_count + 1))
    if view.is_whole_table:
        return list(index.ids_in_order(view.order, 0, index.info.row_count))
    return list(find_ids(index.connection, view))


def at_least(value: Optional[float], limit: float) -> bool:
    return value is not None and value >= limit


FILTERS = [
    ({"gene": "fake7"}, lambda row: row["gene"] == "FAKE7"),
    ({"region": "chr2:1000000-120000000"},
     lambda row: row["contig"] == "chr2" and 10 ** 6 <= row["pos"] <= 12 * 10 ** 7),
    ({"region": "17"}, lambda row: row["contig"] == "chr17"),
    ({"impact": ["HIGH", "LOW"]}, lambda row: row["impact"] in ("HIGH", "LOW")),
    ({"type": ["insertion"]}, lambda row: row["type"] == "insertion"),
    ({"pass_only": True}, lambda row: row["filter"] == "PASS"),
    ({"min_depth": 40}, lambda row: at_least(row["depth"], 40)),
    ({"min_quality": 500}, lambda row: at_least(row["qual"], 500)),
    ({"max_gnomad_af": 0.004}, lambda row: row["gnomad_af"] is None or row["gnomad_af"] <= 0.004),
    ({"max_gnomad_af": 0.004, "include_missing_af": False},
     lambda row: row["gnomad_af"] is not None and row["gnomad_af"] <= 0.004),
    ({"min_vaf": 0.6}, lambda row: at_least(row["vaf"], 0.6)),
    ({"pass_only": True, "min_depth": 30, "impact": ["HIGH"]},
     lambda row: row["filter"] == "PASS" and at_least(row["depth"], 30) and row["impact"] == "HIGH")]


@pytest.mark.parametrize("sample", ["A", "B"])
@pytest.mark.parametrize("parameters, is_match", FILTERS, ids=[" ".join(parameters) for parameters, _ in FILTERS])
def test_filters(index: OpenIndex, sample: str, parameters: Dict[str, Any], is_match: Callable[[Row], bool]) -> None:
    rows = all_rows(index, "AB".index(sample))
    expected = [row["id"] for row in rows if is_match(row)]
    assert 0 < len(expected) < len(rows)
    assert ids_of(index, sample=sample, **parameters) == expected


def test_phase_set(index: OpenIndex) -> None:
    assert ids_of(index, phase_set="P3", sample="B") == [30, 32, 34, 36, 38]
    assert ids_of(index, phase_set="P3", sample="A") == []


def sort_value(row: Row, column: SortColumn) -> Any:
    if column == SortColumn.POSITION:
        return ["chr1", "chr2", "chr17", "chrX"].index(row["contig"]), row["pos"]
    return IMPACT_ORDER.get(row["impact"]) if column == SortColumn.IMPACT else row[column]


@pytest.mark.parametrize("few_rows", [10, 10 ** 6])
@pytest.mark.parametrize("filters", [{}, {"pass_only": True}])
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("column", list(SortColumn))
@pytest.mark.parametrize("sample", ["A", "B"])
def test_sorting(index: OpenIndex, sample: str, column: SortColumn, descending: bool, filters: Dict[str, Any],
                 few_rows: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(views, "FEW_ROWS", few_rows)
    rows = [row for row in all_rows(index, "AB".index(sample)) if not filters or row["filter"] == "PASS"]
    present = [row for row in rows if sort_value(row, column) is not None]
    # Python keeps the order of equal values also in reverse
    present.sort(key=lambda row: sort_value(row, column), reverse=descending)
    missing = [row for row in rows if sort_value(row, column) is None]
    expected = [row["id"] for row in present + missing]
    assert ids_of(index, sort=column, descending=descending, sample=sample, **filters) == expected


def copy_index(index: OpenIndex) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    index.connection.backup(connection)
    return connection


def test_sorting_on_disk_gives_the_same_orders(index: OpenIndex, monkeypatch: pytest.MonkeyPatch) -> None:
    sql = "SELECT * FROM stored_order ORDER BY column_name, sample_idx, descending, block"
    with closing(copy_index(index)) as connection:
        expected = connection.execute(sql).fetchall()
        connection.execute("DELETE FROM stored_order")
        monkeypatch.setattr(sort_orders, "MAX_GROUPS", 0)
        write_orders(connection, index.info.flavor != "prioritized", list(SortColumn))
        assert connection.execute(sql).fetchall() == expected


@pytest.mark.parametrize("offset, limit", [
    (0, 1), (0, BLOCK_SIZE), (BLOCK_SIZE - 1, 2), (BLOCK_SIZE, BLOCK_SIZE), (BLOCK_SIZE - 5, 2 * BLOCK_SIZE), (-3, 100),
    (-1, 1)])
@pytest.mark.parametrize("column", [SortColumn.QUAL, SortColumn.POSITION])
def test_part_of_an_order(index: OpenIndex, column: SortColumn, offset: int, limit: int) -> None:
    row_count = index.info.row_count
    # negative offsets count from the end
    offset = offset if offset >= 0 else row_count + offset
    everything = index.ids_in_order(Order(column), 0, row_count)
    assert sorted(everything) == list(range(1, row_count + 1))
    page = index.ids_in_order(Order(column), offset, limit)
    assert len(page) == min(limit, row_count - offset)
    assert page == everything[offset:offset + limit]


def test_part_past_the_end(index: OpenIndex) -> None:
    for offset in (index.info.row_count, index.info.row_count + 1, 2 ** 53 - 1):
        assert not index.ids_in_order(Order(SortColumn.QUAL), offset, 100)


def test_order_of_ids_is_not_stored(index: OpenIndex) -> None:
    blocks = index.connection.execute("SELECT block, ids FROM stored_order WHERE column_name = 'position' "
                                      "AND NOT descending").fetchall()
    assert (blocks == [(NATURAL_BLOCK, None)]) == (index.info.flavor != "prioritized")


@pytest.mark.parametrize("condition", ["1", "block = 1", "block > 2"])
def test_missing_order_is_an_error(index: OpenIndex, condition: str) -> None:
    row_count = index.info.row_count
    with closing(copy_index(index)) as connection:
        connection.execute(f"DELETE FROM stored_order WHERE column_name = 'qual' AND {condition}")
        with pytest.raises(MissingOrderError):
            sort_orders.read_order(connection, Order(SortColumn.QUAL), 0, row_count, row_count)


@pytest.mark.parametrize("text, expected", [
    ("chr1", (1, 0, views.MAX_POSITION)), ("1", (1, 0, views.MAX_POSITION)), ("CHRx", (3, 0, views.MAX_POSITION)),
    ("MT:5", (4, 5, 5)), ("chr2:1,000-2,000", (2, 1000, 2000)), ("HLA-A*01:01", (5, 0, views.MAX_POSITION)),
    ("HLA-A*01:01:7-9", (5, 7, 9)), ("chr1:5-999999999999", (1, 5, views.MAX_POSITION))])
def test_region(text: str, expected: tuple) -> None:
    assert parse_region(text, CONTIGS) == expected


@pytest.mark.parametrize("text", ["chr3", "chr1:", "chr1:x-y", "chr1:20-10", "chr1:1-2-3", ":5", "chr1:-5"])
def test_bad_region(text: str) -> None:
    with pytest.raises(ViewError, match="^region: "):
        parse_region(text, CONTIGS)


def test_equal_requests_give_equal_views(index: OpenIndex) -> None:
    def view(**parameters: Any) -> Optional[View]:
        return make_view(ViewRequest(**parameters), index.info)

    assert view() is None
    assert view(sample="B", descending=True, include_missing_af=False) is None
    assert (view(sort="position") is None) == (index.info.flavor != "prioritized")
    assert view(impact=["LOW", "HIGH", "LOW"], sample="A") == view(impact=["HIGH", "LOW"], sample="B")
    assert view(gene="fake1") == view(gene=" FAKE1 ")
    assert view(min_depth=5, sample="A") == view(min_depth=5) != view(min_depth=5, sample="B")


def test_values_are_bound(index: OpenIndex) -> None:
    attack = "x' OR 1=1 --"
    sql, values = build_sql(make_view(ViewRequest(gene=attack, phase_set=attack), index.info))
    assert "1=1" not in sql
    assert values.count(attack) == 2 - (attack != attack.upper())
    assert ids_of(index, gene=attack) == ids_of(index, phase_set=attack) == []


def test_eviction() -> None:
    size = 100 * array("I").itemsize + ENTRY_BYTES
    cache = ViewCache(2 * size, 1)
    computed: List[str] = []

    def get(gene: str, length: int = 100) -> array:
        def compute() -> array:
            computed.append(gene)
            return array("I", range(length))
        return cache.get("fingerprint", View(gene=gene), compute)

    # A is used again before C arrives, so B is the one to go
    for gene in "ABACAB":
        assert len(get(gene)) == 100
    assert computed == ["A", "B", "C", "B"]
    assert cache.used_bytes == 2 * size
    # a view over the limit is returned, but neither kept nor allowed to push out the others
    assert len(get("D", 10000)) == len(get("D", 10000)) == 10000
    assert computed[4:] == ["D", "D"]
    assert cache.used_bytes == 2 * size
    cache.get("other fingerprint", View(gene="A"), lambda: computed.append("rebuilt") or array("I"))
    assert computed[-1] == "rebuilt"


def start(call: Callable[[], Any], results: List[Any]) -> threading.Thread:
    def run() -> None:
        try:
            results.append(call())
        except Exception as error:
            results.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    return thread


@pytest.mark.parametrize("fails", [False, True])
def test_simultaneous_requests_share_one_query(fails: bool) -> None:
    cache = ViewCache(10 ** 6, 4)
    started, release = threading.Event(), threading.Event()
    count: List[int] = []

    def compute() -> array:
        count.append(1)
        started.set()
        assert release.wait(10)
        if fails:
            raise sqlite3.OperationalError("disk I/O error")
        return array("I", [1, 2])

    results: List[Any] = []
    threads = [start(lambda: cache.get("f", View(gene="A"), compute), results)]
    assert started.wait(10)
    threads += [start(lambda: cache.get("f", View(gene="A"), compute), results) for _ in range(5)]
    time.sleep(0.1)
    release.set()
    for thread in threads:
        thread.join(10)
    assert len(count) == 1
    assert len(results) == 6
    assert all(isinstance(result, sqlite3.OperationalError) if fails else list(result) == [1, 2] for result in results)
    # neither the slot nor the entry of a failed query stays behind
    assert (cache.held, cache.waiting) == (0, 0)
    assert list(cache.get("f", View(gene="A"), lambda: array("I", [1, 2]))) == [1, 2]


def test_whole_table_needs_no_query(index: OpenIndex) -> None:
    for column in SortColumn:
        view = make_view(ViewRequest(sort=column, descending=True, sample="A"), index.info)
        assert view.is_whole_table
        assert (view.order.sample_idx == NO_SAMPLE) == (column not in sort_orders.CALL_SORTS)
        assert not make_view(ViewRequest(sort=column, min_depth=1), index.info).is_whole_table


def test_limit_on_running_queries() -> None:
    cache = ViewCache(10 ** 6, 1, wait_seconds=0.05)
    cache.get("f", View(gene="cached"), lambda: array("I", [7]))
    started, release = threading.Event(), threading.Event()

    def compute() -> array:
        started.set()
        assert release.wait(10)
        return array("I")

    thread = start(lambda: cache.get("f", View(gene="A"), compute), [])
    assert started.wait(10)
    with pytest.raises(BusyError):
        cache.get("f", View(gene="B"), lambda: array("I"))
    # an equal request does not wait for ever either
    with pytest.raises(BusyError):
        cache.get("f", View(gene="A"), lambda: array("I"))
    assert (cache.held, cache.waiting) == (1, 0)
    release.set()
    thread.join(10)
    assert list(cache.get("f", View(gene="B"), lambda: array("I", [3]))) == [3]
    assert (cache.held, cache.waiting) == (0, 0)


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.005)


@pytest.mark.parametrize("fails", [False, True])
def test_waiting_line(fails: bool) -> None:
    cache = ViewCache(10 ** 6, max_queries=2, max_waiting=3, max_held=8)
    release = threading.Event()
    cache.get("f", View(gene="cached"), lambda: array("I", [7]))

    def compute() -> array:
        assert release.wait(10)
        if fails:
            raise sqlite3.OperationalError("disk I/O error")
        return array("I", [1])

    def ask(gene: str) -> array:
        return cache.get("f", View(gene=gene), compute)

    results: List[Any] = []
    threads = [start(lambda gene=gene: ask(gene), results) for gene in "ABCDE"]
    wait_until(lambda: (cache.held, cache.waiting) == (5, 3))
    # refused, as three searches are waiting; an equal request may still join
    with pytest.raises(BusyError):
        ask("F")
    threads += [start(lambda: ask("A"), results) for _ in range(3)]
    wait_until(lambda: cache.held == 8)
    # refused, as eight requests are held up
    with pytest.raises(BusyError):
        ask("A")
    assert list(ask("cached")) == [7]
    assert (cache.held, cache.waiting) == (8, 3)
    release.set()
    for thread in threads:
        thread.join(10)
    assert len(results) == 8
    assert all(isinstance(result, sqlite3.OperationalError) if fails else list(result) == [1] for result in results)
    assert (cache.held, cache.waiting) == (0, 0)
    assert list(cache.get("f", View(gene="F"), lambda: array("I", [2]))) == [2]
