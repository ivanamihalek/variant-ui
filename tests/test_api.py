import os
import signal
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from synthetic import SUFFIXES, write_dataset, write_vcf
from variant_ui import cli
from variant_ui.app import CONTENT_POLICY, FREE_THREADS, SERVER_THREADS, create_app
from variant_ui.catalog import discover_datasets
from variant_ui.config import Settings, load_settings
from variant_ui.index_builder import build_index, index_path
from variant_ui.models import Flavor
from variant_ui.query_pool import IndexReplacedError, QueryPool
from variant_ui.sort_orders import SortColumn

RAW = "/api/datasets/x/raw"


@pytest.fixture
def settings(vcf_dir: Path, tmp_path: Path) -> Settings:
    return Settings(vcf_dir, tmp_path / "index", ui_dir=tmp_path / "ui")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """A client of a server that looks for new datasets on every request."""
    return TestClient(create_app(settings, catalog_interval=0), raise_server_exceptions=False)


def build_all(settings: Settings, force: bool = False) -> None:
    for dataset in discover_datasets(settings.vcf_dir):
        for file in dataset.files.values():
            build_index(dataset, file, settings.index_dir, settings.max_variant_length, force, lambda text: None)


@pytest.fixture
def raw(settings: Settings) -> Path:
    """One indexed raw file with a single sample. Returns the path of the index."""
    write_vcf(settings.vcf_dir / "x.vcf", count=100)
    build_all(settings)
    return index_path(settings.index_dir, "x", Flavor.RAW)


def get(client: TestClient, url: str, status: int = 200, **parameters: Any) -> Dict[str, Any]:
    response = client.get(url, params=parameters)
    assert response.status_code == status, response.text
    return response.json()


def ids(page: Dict[str, Any]) -> List[int]:
    return [row[page["columns"].index("id")] for row in page["rows"]]


def edit(path: Path, sql: str) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(sql)


def test_examples(example_dir: Path, settings: Settings, client: TestClient) -> None:
    build_all(settings)
    assert get(client, "/api/health") == {"status": "ok"}
    datasets = {dataset["base"]: dataset for dataset in get(client, "/api/datasets")["datasets"]}
    assert list(datasets) == ["gene_demo", "germline.demo", "germline_grch37", "tumor_normal", "tumor_only"]
    chosen = datasets["tumor_normal"]
    assert (chosen["title"], chosen["description"]) == ("Tumor with matched normal", "Synthetic Mutect2-style calls")
    assert (chosen["build"], chosen["analysis"]) == ("GRCh38", "somatic_tumor_normal")
    for base, dataset in datasets.items():
        for flavor in dataset["flavors"]:
            assert flavor["index"] == "ready"
            url = f"/api/datasets/{base}/{flavor['flavor']}"
            details, page = get(client, url), get(client, f"{url}/rows")
            assert details["row_count"] == page["total"] == len(page["rows"]) > 0
            assert details["fingerprint"] == page["fingerprint"] == flavor["fingerprint"]
            variant = get(client, f"{url}/variants/1")
            assert [call["sample"] for call in variant["calls"]] == [sample["name"] for sample in details["samples"]]


def test_describe_index(settings: Settings, client: TestClient, example_dir: Path) -> None:
    build_all(settings)
    details = get(client, "/api/datasets/tumor_normal/annotated")
    assert details["samples"] == [{"name": "PT1_N", "role": "normal"}, {"name": "PT1_T", "role": "tumor"}]
    assert details["default_sample"] == "PT1_T"
    assert details["annotation_source"] == "VEP"
    assert {"gene", "impact", "gnomad_af", "depth"} <= set(details["columns_with_data"])
    assert "phenotypes" not in details["columns_with_data"]
    assert not details["is_stale"]
    assert "gene" not in get(client, "/api/datasets/tumor_normal/raw")["columns_with_data"]


@pytest.mark.parametrize("flavors", [names for count in (1, 2, 3) for names in combinations(SUFFIXES, count)])
def test_preferred_flavor(flavors: List[str], settings: Settings, client: TestClient) -> None:
    write_dataset(settings.vcf_dir, "x", flavors, count=5)
    [dataset] = get(client, "/api/datasets")["datasets"]
    preferred = next(name for name in ("prioritized", "annotated", "raw") if name in flavors)
    unprioritized = next((name for name in ("annotated", "raw") if name in flavors), None)
    assert (dataset["preferred"], dataset["unprioritized"]) == (preferred, unprioritized)
    assert {flavor["flavor"] for flavor in dataset["flavors"]} == set(flavors)


@pytest.mark.parametrize("parameters", [{}, {"type": "snv"}, {"sort": "qual", "descending": True}])
def test_pages(raw: Path, client: TestClient, parameters: Dict[str, Any]) -> None:
    everything = get(client, f"{RAW}/rows", limit=500, **parameters)
    total = everything["total"]
    assert total == len(everything["rows"]) > 50
    assert len(set(ids(everything))) == total
    joined: List[List[Any]] = []
    for offset in range(0, total, 7):
        page = get(client, f"{RAW}/rows", offset=offset, limit=7, **parameters)
        assert (page["total"], page["offset"]) == (total, offset)
        joined += page["rows"]
    assert joined == everything["rows"]
    for offset in (total, total + 1, 2 ** 53 - 1):
        page = get(client, f"{RAW}/rows", offset=offset, **parameters)
        assert (page["total"], page["rows"]) == (total, [])


def test_sample_of_rows(settings: Settings, client: TestClient, example_dir: Path) -> None:
    build_all(settings)
    url = "/api/datasets/tumor_normal/annotated"
    calls = get(client, f"{url}/variants/3")["calls"]
    for parameters, name in (({}, "PT1_T"), ({"sample": "PT1_N"}, "PT1_N")):
        page = get(client, f"{url}/rows", **parameters)
        row = dict(zip(page["columns"], page["rows"][2]))
        [call] = [call for call in calls if call["sample"] == name]
        assert page["sample"] == name
        assert row["id"] == 3
        assert {key: row[key] for key in call if key in row} == {key: call[key] for key in call if key in row}


def test_normal_of_rows(settings: Settings, client: TestClient, example_dir: Path) -> None:
    build_all(settings)
    url = "/api/datasets/tumor_normal/annotated"
    [normal] = [call for call in get(client, f"{url}/variants/3")["calls"] if call["role"] == "normal"]
    for parameters in ({}, {"sample": "PT1_N"}, {"sort": "position", "descending": True, "limit": 500}):
        page = get(client, f"{url}/rows", **parameters)
        rows = [dict(zip(page["columns"], row)) for row in page["rows"]]
        [row] = [row for row in rows if row["id"] == 3]
        assert (row["normal_depth"], row["normal_vaf"]) == (normal["depth"], normal["vaf"])
    page = get(client, "/api/datasets/germline.demo/raw/rows")
    assert {row[page["columns"].index("normal_depth")] for row in page["rows"]} == {None}


def test_no_samples(settings: Settings, client: TestClient) -> None:
    write_vcf(settings.vcf_dir / "x.vcf", samples=())
    build_all(settings)
    assert get(client, RAW)["default_sample"] is None
    page = get(client, f"{RAW}/rows", sort="depth")
    assert page["sample"] is None
    assert page["total"] == len(page["rows"]) > 0
    assert get(client, f"{RAW}/rows", min_depth=1)["total"] == 0
    assert get(client, f"{RAW}/variants/1")["calls"] == []


def test_missing_index(settings: Settings, client: TestClient) -> None:
    write_vcf(settings.vcf_dir / "x.vcf")
    [flavor] = get(client, "/api/datasets")["datasets"][0]["flavors"]
    assert (flavor["index"], flavor["fingerprint"]) == ("missing", None)
    for path in ("", "/rows", "/variants/1"):
        detail = get(client, f"{RAW}{path}", 409)["detail"]
        assert "variant-ui index --only x" in detail
        assert str(settings.index_dir) not in detail
    build_all(settings)
    assert get(client, f"{RAW}/rows")["total"] > 0


def test_stale_index(raw: Path, settings: Settings, client: TestClient) -> None:
    before = client.get(f"{RAW}/rows")
    assert not before.json()["is_stale"]
    os.utime(settings.vcf_dir / "x.vcf", (1, 1))
    page = client.get(f"{RAW}/rows")
    assert page.json()["is_stale"]
    assert page.json()["rows"] == before.json()["rows"]
    assert page.headers["etag"] != before.headers["etag"]
    assert get(client, "/api/datasets")["datasets"][0]["flavors"][0]["index"] == "stale"


@pytest.mark.parametrize("damage", [
    lambda path: edit(path, "UPDATE meta SET value = '1' WHERE key = 'schema_version'"),
    lambda path: path.write_bytes(b"this is not a database" * 100), lambda path: path.write_bytes(b"")])
def test_unusable_index(raw: Path, client: TestClient, damage: Callable[[Path], Any]) -> None:
    damage(raw)
    assert "variant-ui index" in get(client, f"{RAW}/rows", 409)["detail"]
    assert get(client, "/api/datasets")["datasets"][0]["flavors"][0]["index"] == "incompatible"


def test_rebuilt_index(raw: Path, settings: Settings, client: TestClient) -> None:
    before = get(client, f"{RAW}/rows", type="snv")
    write_vcf(settings.vcf_dir / "x.vcf", count=200, seed=9)
    build_all(settings)
    after = get(client, f"{RAW}/rows", type="snv")
    assert after["total"] > before["total"]
    assert after["fingerprint"] != before["fingerprint"]
    assert not after["is_stale"]


def test_worker_processes(raw: Path, settings: Settings, client: TestClient) -> None:
    expected = get(client, f"{RAW}/rows", type="snv", sort="depth")
    with TestClient(create_app(settings, 0, small_row_count=0)) as other:
        assert get(other, f"{RAW}/rows", type="snv", sort="depth") == expected
        write_vcf(settings.vcf_dir / "x.vcf", count=200, seed=9)
        build_all(settings)
        after = get(other, f"{RAW}/rows", type="snv", sort="depth")
        assert after == get(client, f"{RAW}/rows", type="snv", sort="depth")
        assert after["total"] > expected["total"]


def test_killed_worker(raw: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    pools: List[QueryPool] = []
    get_executor = QueryPool._get_executor
    monkeypatch.setattr(QueryPool, "_get_executor", lambda pool: pools.append(pool) or get_executor(pool))
    with TestClient(create_app(settings, 0, small_row_count=0)) as client:
        assert get(client, f"{RAW}/rows", type="snv")["total"] > 0
        [worker_pid] = pools[0]._executor._processes
        os.kill(worker_pid, signal.SIGKILL)
        # whether the first request still meets the dead worker is a matter of timing
        client.get(f"{RAW}/rows", params={"min_depth": 1})
        assert get(client, f"{RAW}/rows", min_depth=2)["total"] > 0


def test_sorted_page_starts_no_search(raw: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*arguments: Any) -> None:
        raise AssertionError("a search was started")

    monkeypatch.setattr(QueryPool, "find_ids", fail)
    for column in SortColumn:
        for descending in (False, True):
            page = get(client, f"{RAW}/rows", sort=column, descending=descending, limit=500)
            assert sorted(ids(page)) == list(range(1, page["total"] + 1))


@pytest.mark.parametrize("are_equal, held", [(False, 5), (True, SERVER_THREADS - FREE_THREADS)])
def test_flood(raw: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch, are_equal: bool, held: int) -> None:
    """Two searches run and three wait, or all requests are for the same search. The surplus is refused at once."""
    request_count = 60
    release, is_blocked = threading.Event(), threading.Event()
    find_ids = QueryPool.find_ids

    def blocked(*arguments: Any) -> Any:
        assert not is_blocked.is_set() or release.wait(30)
        return find_ids(*arguments)

    monkeypatch.setattr(QueryPool, "find_ids", blocked)
    settings = replace(settings, max_queries=2, max_waiting=3)
    with TestClient(create_app(settings, 0)) as client, ThreadPoolExecutor(request_count) as executor:
        cached = get(client, f"{RAW}/rows", type="snv")
        is_blocked.set()
        try:
            depths = [1 if are_equal else number for number in range(request_count)]
            flood = [executor.submit(client.get, f"{RAW}/rows", params={"min_depth": depth}) for depth in depths]
            deadline = time.monotonic() + 20
            while sum(request.done() for request in flood) < request_count - held:
                assert time.monotonic() < deadline
                time.sleep(0.01)
            refused = [request.result() for request in flood if request.done()]
            assert len(refused) == request_count - held
            for response in refused:
                assert response.status_code == 503
                assert int(response.headers["retry-after"]) > 0
                assert "busy" in response.json()["detail"]
            assert get(client, f"{RAW}/rows")["total"] > 0
            assert get(client, f"{RAW}/rows", sort="depth", descending=True)["total"] > 0
            assert get(client, f"{RAW}/rows", type="snv") == cached
            assert get(client, f"{RAW}/variants/1")["calls"]
        finally:
            release.set()
        assert sorted(request.result().status_code for request in flood) == [200] * held + [503] * len(refused)
        assert get(client, f"{RAW}/rows", min_depth=99)["total"] >= 0


@pytest.mark.parametrize("cores, expected", [(None, 1), (1, 1), (2, 1), (4, 3), (16, 4)])
def test_number_of_searches(cores: Optional[int], expected: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.cpu_count", lambda: cores)
    assert load_settings({}).max_queries == expected
    chosen = load_settings({"VARIANT_UI_MAX_QUERIES": "7", "VARIANT_UI_MAX_WAITING": "2"})
    assert (chosen.max_queries, chosen.max_waiting) == (7, 2)


def test_index_replaced_during_query(raw: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    find_ids = QueryPool.find_ids
    calls: List[int] = []

    def replaced_once(*arguments: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise IndexReplacedError
        return find_ids(*arguments)

    monkeypatch.setattr(QueryPool, "find_ids", replaced_once)
    assert get(client, f"{RAW}/rows", type="snv")["total"] > 0
    assert len(calls) == 2


def test_new_and_removed_datasets(raw: Path, settings: Settings, client: TestClient) -> None:
    write_vcf(settings.vcf_dir / "new.vcf")
    assert [dataset["base"] for dataset in get(client, "/api/datasets")["datasets"]] == ["new", "x"]
    (settings.vcf_dir / "x.vcf").unlink()
    get(client, RAW, 404)


def test_unreadable_directory(settings: Settings, client: TestClient) -> None:
    settings.vcf_dir.rmdir()
    assert str(settings.vcf_dir) not in get(client, "/api/datasets", 503)["detail"]


def test_server_does_not_write(raw: Path, settings: Settings, client: TestClient) -> None:
    before = raw.read_bytes()
    get(client, f"{RAW}/rows", sort="depth")
    assert raw.read_bytes() == before
    assert list(settings.index_dir.iterdir()) == [raw]


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
@pytest.mark.parametrize("path", ["/api/datasets", f"{RAW}/rows", "/", "/api/absent"])
def test_other_methods_are_refused(raw: Path, client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path)
    assert response.status_code == 405
    assert response.headers["allow"] == "GET, HEAD"
    assert response.headers["content-security-policy"] == CONTENT_POLICY


def test_head(raw: Path, client: TestClient) -> None:
    for path in ("/api/health", "/api/datasets", RAW, f"{RAW}/rows", f"{RAW}/variants/1"):
        assert client.head(path).status_code == 200


@pytest.mark.parametrize("path", [
    "/api/datasets/absent/raw", "/api/datasets/x/annotated", "/api/datasets/x/other", "/api/datasets/x/RAW",
    "/api/datasets/..%2Fsecret/raw", "/api/datasets/%2e%2e%2fsecret/raw/rows", "/api/datasets/..%5Csecret/raw",
    "/api/datasets/x/raw%00/rows", "/api/datasets/x/raw.sqlite", f"{RAW}/variants/0", f"{RAW}/variants/-1",
    f"{RAW}/variants/100000", f"{RAW}/variants/{10 ** 30}", "/api", "/api/absent", "/api/datasets/"])
def test_unknown_names(raw: Path, settings: Settings, client: TestClient, path: str) -> None:
    write_vcf(settings.vcf_dir.parent / "secret.vcf")
    assert isinstance(get(client, path, 404)["detail"], str)


@pytest.mark.parametrize("parameters, name", [
    ({"limit": 501}, "limit"), ({"limit": 0}, "limit"), ({"offset": -1}, "offset"), ({"offset": 10 ** 30}, "offset"),
    ({"offset": "x"}, "offset"), ({"sort": "id; DROP TABLE variant"}, "sort"), ({"sort": "ref"}, "sort"),
    ({"descending": "maybe"}, "descending"), ({"impact": "SEVERE"}, "impact"), ({"type": "cnv"}, "type"),
    ({"min_depth": 10 ** 30}, "min_depth"), ({"min_quality": "nan"}, "min_quality"),
    ({"min_quality": "inf"}, "min_quality"), ({"max_gnomad_af": 2}, "max_gnomad_af"), ({"min_vaf": -1}, "min_vaf"),
    ({"region": "chr99:1-2"}, "region"), ({"region": "chr1:9-1"}, "region"), ({"sample": "absent"}, "sample"),
    ({"gene": ""}, "gene"), ({"gene": "A" * 101}, "gene"), ({"colour": "red"}, "colour")])
def test_bad_parameters(raw: Path, client: TestClient, parameters: Dict[str, Any], name: str) -> None:
    detail = get(client, f"{RAW}/rows", 422, **parameters)["detail"]
    assert detail.startswith(name)


@pytest.mark.parametrize("name", ["gene", "phase_set"])
def test_sql_injection(raw: Path, client: TestClient, name: str) -> None:
    for text in ("' OR '1'='1", "x'; DROP TABLE variant; --", '" OR 1=1 --', "%", "\x00"):
        response = client.get(f"{RAW}/rows", params={name: text})
        assert response.status_code == 200
        assert response.json()["total"] == 0
    assert get(client, f"{RAW}/rows")["total"] > 0


def test_etag(raw: Path, settings: Settings, client: TestClient) -> None:
    for path in ("/api/datasets", RAW, f"{RAW}/rows?type=snv", f"{RAW}/variants/1"):
        etag = client.get(path).headers["etag"]
        for sent in (etag, f'"other", {etag}', etag.removeprefix("W/")):
            headers = {"If-None-Match": sent}
            response = client.get(path, headers=headers)
            assert (response.status_code, response.content) == (304, b"")
            assert response.headers["etag"] == etag
        build_all(settings, force=True)
        headers = {"If-None-Match": etag}
        assert client.get(path, headers=headers).status_code == 200


def test_headers(raw: Path, client: TestClient) -> None:
    headers = {"Origin": "https://example.org"}
    for path in (f"{RAW}/rows", "/api/absent", f"{RAW}/rows?limit=0"):
        response = client.get(path, headers=headers)
        assert response.headers["content-security-policy"] == CONTENT_POLICY
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert not [name for name in response.headers if name.startswith("access-control")]
    assert client.get(f"{RAW}/rows").headers["content-encoding"] == "gzip"


def test_unexpected_error(raw: Path, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*arguments: Any) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("variant_ui.api._describe", fail)
    response = client.get(RAW)
    assert response.status_code == 500
    assert "secret" not in response.text
    assert response.headers["content-security-policy"] == CONTENT_POLICY


def test_ui(raw: Path, settings: Settings, tmp_path: Path) -> None:
    (settings.ui_dir / "assets").mkdir(parents=True)
    (settings.ui_dir / "index.html").write_text("<title>UI</title>")
    (settings.ui_dir / "assets" / "app-1a2b.js").write_text("let x")
    (tmp_path / "secret.txt").write_text("secret")
    client = TestClient(create_app(settings))
    for path in ("/", "/index.html", "/dataset/x", "/..%2Fsecret.txt", "/%2e%2e/secret.txt", "/assets/absent.js"):
        response = client.get(path)
        assert (response.status_code, response.text) == (200, "<title>UI</title>")
        assert response.headers["cache-control"] == "private, no-cache"
    asset = client.get("/assets/app-1a2b.js")
    assert asset.text == "let x"
    assert "javascript" in asset.headers["content-type"]
    assert "immutable" in asset.headers["cache-control"]
    assert get(client, f"{RAW}/rows")["total"] > 0
    for path in ("/api", "/api/absent"):
        get(client, path, 404)


def test_serve_command(raw: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch,
                       capsys: pytest.CaptureFixture) -> None:
    calls: List[Dict[str, Any]] = []
    monkeypatch.setenv("VARIANT_UI_VCF_DIR", str(settings.vcf_dir))
    monkeypatch.setenv("VARIANT_UI_INDEX_DIR", str(settings.index_dir))
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append(options))
    write_vcf(settings.vcf_dir / "new.vcf")
    assert cli.main(["serve", "--port", "8123"]) == 0
    assert (calls[0]["host"], calls[0]["port"]) == ("127.0.0.1", 8123)
    assert "not indexed yet, run 'variant-ui index': new.vcf" in capsys.readouterr().out
    monkeypatch.setenv("VARIANT_UI_VCF_DIR", str(settings.vcf_dir / "absent"))
    assert cli.main(["serve"]) == 1
