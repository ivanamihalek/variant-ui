"""Routes and response models of the API. The contract is described in docs/dev/api.md."""

import hashlib
import json
from dataclasses import asdict
from functools import partial
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from variant_ui.gene_models import GeneModel, GeneModels, GeneState
from variant_ui.models import AnalysisType, Dataset, Flavor, GenomeBuild
from variant_ui.neighborhood import NeighborhoodSource, region_around
from variant_ui.query_pool import IndexReplacedError, QueryPool
from variant_ui.sort_orders import NO_SAMPLE
from variant_ui.store import OPEN_ATTEMPTS, ROW_COLUMNS, IndexState, OpenIndex, Store
from variant_ui.views import BusyError, ViewCache, ViewRequest, choose_sample, make_view

# increase whenever a response changes for the same index, so that browsers do not use what they have stored
API_VERSION = 3
MAX_LIMIT = 500
MAX_OFFSET = 2 ** 53 - 1
METHODS = ["GET", "HEAD"]


class RowsRequest(ViewRequest):
    offset: int = Field(0, ge=0, le=MAX_OFFSET)
    limit: int = Field(100, ge=1, le=MAX_LIMIT)


class Health(BaseModel):
    status: str


class FlavorSummary(BaseModel):
    flavor: Flavor
    build: GenomeBuild
    index: IndexState
    fingerprint: Optional[str]


class DatasetSummary(BaseModel):
    base: str
    title: str
    description: str
    build: GenomeBuild
    analysis: AnalysisType
    flavors: List[FlavorSummary]
    preferred: Flavor
    unprioritized: Optional[Flavor]


class DatasetList(BaseModel):
    datasets: List[DatasetSummary]


class SampleInfo(BaseModel):
    name: str
    role: Optional[str]


class IndexDetails(BaseModel):
    base: str
    flavor: Flavor
    build: GenomeBuild
    analysis: AnalysisType
    fingerprint: str
    is_stale: bool
    row_count: int
    samples: List[SampleInfo]
    default_sample: Optional[str]
    columns_with_data: List[str]
    annotation_source: Optional[str]
    max_variant_length: int
    skipped: Dict[str, int]
    created: str


class RowPage(BaseModel):
    fingerprint: str
    is_stale: bool
    total: int
    offset: int
    sample: Optional[str]
    columns: List[str]
    rows: List[List[Any]]


class VariantDetails(BaseModel):
    fingerprint: str
    is_stale: bool
    variant: Dict[str, Any]
    calls: List[Dict[str, Any]]


class VariantGene(BaseModel):
    """`gene` is set only if the state is `ready`, and `source` if there are usable gene models for the build."""
    fingerprint: str
    is_stale: bool
    build: GenomeBuild
    state: GeneState
    source: Optional[str]
    gene: Optional[GeneModel]


def _index_etag(index: OpenIndex, extra: str = "") -> str:
    # weak, because the same content is sent both with and without compression
    return f'W/"{API_VERSION}-{index.info.fingerprint}{extra}{"-stale" if index.is_stale else ""}"'


def _is_not_modified(request: Request, response: Response, etag: str) -> bool:
    """Set the headers for caching. Return whether the client already has this version."""
    response.headers["ETag"] = etag
    known = request.headers.get("if-none-match", "").split(",")
    return etag.removeprefix("W/") in [item.strip().removeprefix("W/") for item in known]


def _not_modified(etag: str) -> Response:
    headers = {"ETag": etag}
    return Response(status_code=304, headers=headers)


def _summarize(store: Store, dataset: Dataset) -> DatasetSummary:
    flavors = []
    for flavor, file in dataset.files.items():
        state, info = store.state(dataset, flavor)
        fingerprint = info.fingerprint if info else None
        flavors.append(FlavorSummary(flavor=flavor, build=file.build, index=state, fingerprint=fingerprint))
    return DatasetSummary(base=dataset.base, title=dataset.title, description=dataset.description, build=dataset.build,
                          analysis=dataset.analysis, flavors=flavors, preferred=dataset.preferred,
                          unprioritized=dataset.unprioritized)


def _describe(index: OpenIndex) -> IndexDetails:
    info, meta = index.info, index.info.meta
    default_sample = info.default_sample
    samples = [SampleInfo(name=sample.name, role=sample.role) for sample in info.samples]
    return IndexDetails(base=meta["base"], flavor=info.flavor, build=meta["build"], analysis=meta["analysis"],
                        fingerprint=info.fingerprint, is_stale=index.is_stale, row_count=info.row_count,
                        samples=samples, default_sample=default_sample.name if default_sample else None,
                        columns_with_data=json.loads(meta["columns_with_data"]),
                        annotation_source=meta["annotation_source"], max_variant_length=meta["max_variant_length"],
                        skipped=info.skipped, created=meta["created"])


def _read_page(index: OpenIndex, views: ViewCache, pool: QueryPool, query: RowsRequest) -> RowPage:
    info = index.info
    sample = choose_sample(query.sample, info)
    sample_idx = sample.idx if sample else NO_SAMPLE
    view = make_view(query, info)
    if view is None:
        total = info.row_count
        # a page past the end must not reach SQLite, whose integers are smaller than Python's
        is_past_end = query.offset >= total
        rows = [] if is_past_end else index.rows_in_range(query.offset + 1, query.offset + query.limit, sample_idx)
    elif view.is_whole_table:
        total = info.row_count
        rows = index.rows_by_id(index.ids_in_order(view.order, query.offset, query.limit), sample_idx)
    else:
        ids = views.get(info.fingerprint, view, partial(pool.find_ids, index, view))
        total = len(ids)
        rows = index.rows_by_id(ids[query.offset:query.offset + query.limit], sample_idx)
    return RowPage(fingerprint=info.fingerprint, is_stale=index.is_stale, total=total, offset=query.offset,
                   sample=sample.name if sample else None, columns=list(ROW_COLUMNS), rows=[list(row) for row in rows])


def make_router(store: Store, views: ViewCache, pool: QueryPool, genes: GeneModels,
                neighborhood: NeighborhoodSource) -> APIRouter:
    router = APIRouter(prefix="/api")

    def open_index(base: str, flavor: str) -> OpenIndex:
        return store.open(*store.find(base, flavor))

    @router.api_route("/health", methods=METHODS)
    def health() -> Health:
        return Health(status="ok")

    @router.api_route("/datasets", methods=METHODS, response_model=DatasetList)
    def list_datasets(request: Request, response: Response) -> Any:
        datasets = store.catalog.datasets().values()
        result = DatasetList(datasets=[_summarize(store, dataset) for dataset in datasets])
        # the content includes the fingerprints of all indexes
        digest = hashlib.sha256(result.model_dump_json().encode()).hexdigest()[:16]
        etag = f'W/"{API_VERSION}-{digest}"'
        return _not_modified(etag) if _is_not_modified(request, response, etag) else result

    @router.api_route("/datasets/{base}/{flavor}", methods=METHODS, response_model=IndexDetails)
    def describe_index(base: str, flavor: str, request: Request, response: Response) -> Any:
        index = open_index(base, flavor)
        etag = _index_etag(index)
        return _not_modified(etag) if _is_not_modified(request, response, etag) else _describe(index)

    @router.api_route("/datasets/{base}/{flavor}/rows", methods=METHODS, response_model=RowPage)
    def read_rows(base: str, flavor: str, query: Annotated[RowsRequest, Query()], request: Request,
                  response: Response) -> Any:
        for _ in range(OPEN_ATTEMPTS):
            index = open_index(base, flavor)
            etag = _index_etag(index)
            if _is_not_modified(request, response, etag):
                return _not_modified(etag)
            try:
                return _read_page(index, views, pool, query)
            except IndexReplacedError:
                continue
        message = "The index is being replaced. Try again in a moment."
        raise BusyError(message)

    @router.api_route("/datasets/{base}/{flavor}/variants/{variant_id}", methods=METHODS,
                      response_model=VariantDetails)
    def read_variant(base: str, flavor: str, variant_id: int, request: Request, response: Response) -> Any:
        dataset, known_flavor = store.find(base, flavor)
        index = store.open(dataset, known_flavor)
        variant, calls = index.variant(variant_id)
        etag = _index_etag(index)
        if _is_not_modified(request, response, etag):
            return _not_modified(etag)
        region = region_around(variant["contig"], variant["pos"], variant["ref"])
        for call in calls:
            summary = neighborhood.summarize(dataset, call["sample"], region)
            call["neighborhood"] = asdict(summary) if summary else None
        return VariantDetails(fingerprint=index.info.fingerprint, is_stale=index.is_stale, variant=variant, calls=calls)

    @router.api_route("/datasets/{base}/{flavor}/variants/{variant_id}/gene", methods=METHODS,
                      response_model=VariantGene)
    def read_gene(base: str, flavor: str, variant_id: int, request: Request, response: Response) -> Any:
        index = open_index(base, flavor)
        variant, _ = index.variant(variant_id)
        build = GenomeBuild(index.info.meta["build"])
        etag = _index_etag(index, f"-{genes.fingerprint(build)}")
        if _is_not_modified(request, response, etag):
            return _not_modified(etag)
        answer = genes.look_up(build, variant["contig"], variant["pos"], variant["gene"], variant["transcript"])
        return VariantGene(fingerprint=index.info.fingerprint, is_stale=index.is_stale, build=build, state=answer.state,
                           source=answer.source, gene=answer.gene)

    return router
