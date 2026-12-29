"""Filtered and sorted views of an index, each kept in memory as an array of variant ids."""

import re
import sqlite3
import threading
from array import array
from collections import OrderedDict
from concurrent.futures import Future, wait
from dataclasses import dataclass
from enum import StrEnum
from itertools import chain, islice
from operator import itemgetter
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field

from variant_ui.models import Flavor
from variant_ui.normalize import VariantType
from variant_ui.sort_orders import CALL_SORTS, ID_TYPE, NO_SAMPLE, SORT_SQL, Order, SortColumn, read_blocks
from variant_ui.store import IndexInfo, Sample

REGION = re.compile(r"(?P<contig>.+):(?P<start>[0-9,]{1,15})(-(?P<end>[0-9,]{1,15}))?")
# the largest position in a VCF file
MAX_POSITION = 2 ** 31 - 1
# bookkeeping of one cached view, so that many empty views count as well
ENTRY_BYTES = 1000
WAIT_SECONDS = 30.0
BUSY_MESSAGE = "The server is busy with other searches. Try again in a moment."


class Impact(StrEnum):
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    MODIFIER = "MODIFIER"


# up to this many matching rows are sorted in memory, more by going through the stored order of the whole table
FEW_ROWS = 200000


class ViewError(ValueError):
    """The request does not fit the dataset, for example because it names an unknown sample."""


class BusyError(Exception):
    """Too many queries are running or waiting."""


class ViewRequest(BaseModel):
    """Filters and sorting as sent by the client. Unknown parameters are refused rather than ignored."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    sort: Optional[SortColumn] = None
    descending: bool = False
    sample: Optional[str] = Field(None, min_length=1, max_length=500)
    gene: Optional[str] = Field(None, min_length=1, max_length=100)
    region: Optional[str] = Field(None, min_length=1, max_length=200)
    impact: List[Impact] = Field([], max_length=20)
    type: List[VariantType] = Field([], max_length=20)
    pass_only: bool = False
    min_depth: Optional[int] = Field(None, ge=0, le=MAX_POSITION)
    min_quality: Optional[float] = Field(None, ge=0)
    max_gnomad_af: Optional[float] = Field(None, ge=0, le=1)
    include_missing_af: bool = True
    min_vaf: Optional[float] = Field(None, ge=0, le=1)
    phase_set: Optional[str] = Field(None, min_length=1, max_length=200)


@dataclass(frozen=True)
class View:
    """A normalized request: two requests with the same result are equal wherever that is easy to tell."""
    sort: Optional[SortColumn] = None
    descending: bool = False
    sample_idx: int = NO_SAMPLE
    gene: Optional[str] = None
    region: Optional[Tuple[int, int, int]] = None
    impacts: Tuple[str, ...] = ()
    types: Tuple[str, ...] = ()
    pass_only: bool = False
    min_depth: Optional[int] = None
    min_quality: Optional[float] = None
    max_gnomad_af: Optional[float] = None
    include_missing_af: bool = True
    min_vaf: Optional[float] = None
    phase_set: Optional[str] = None

    @property
    def is_whole_table(self) -> bool:
        """Whether there are no filters, so that the stored order has the answer and no query is needed."""
        return self == View(self.sort, self.descending, self.sample_idx)

    @property
    def order(self) -> Order:
        return Order(self.sort, self.descending, self.sample_idx if self.sort in CALL_SORTS else NO_SAMPLE)


def _plain_contig(name: str) -> str:
    plain = name.lower().removeprefix("chr")
    return "m" if plain == "mt" else plain


def _find_contig(name: str, contigs: Mapping[str, int]) -> Optional[int]:
    """The contig with this name, else one that differs only by letter case, the chr prefix, or M for MT."""
    if name in contigs:
        return contigs[name]
    wanted = _plain_contig(name)
    return next((contig_id for known, contig_id in contigs.items() if _plain_contig(known) == wanted), None)


def _position(text: str) -> int:
    digits = text.replace(",", "")
    return min(int(digits), MAX_POSITION) if digits else 0


def parse_region(text: str, contigs: Mapping[str, int]) -> Tuple[int, int, int]:
    """Contig id, first and last position of chr7, chr7:55000000 or chr7:55,000,000-55,200,000."""
    # the names of some contigs contain a colon
    contig_id = _find_contig(text, contigs)
    if contig_id is not None:
        return contig_id, 0, MAX_POSITION
    match = REGION.fullmatch(text)
    name = match["contig"] if match else text
    contig_id = _find_contig(name, contigs)
    if contig_id is None:
        message = f"region: there is no chromosome '{name}' in this file, write a region like chr7:55000000-55200000"
        raise ViewError(message)
    start = _position(match["start"])
    end = _position(match["end"]) if match["end"] else start
    if start > end:
        message = "region: the start is after the end"
        raise ViewError(message)
    return contig_id, start, end


def choose_sample(name: Optional[str], info: IndexInfo) -> Optional[Sample]:
    """The sample with this name, or the default one. None if the file has no samples."""
    if name is None:
        return info.default_sample
    sample = next((sample for sample in info.samples if sample.name == name), None)
    if sample is None:
        message = f"sample: there is no sample '{name}' in this file"
        raise ViewError(message)
    return sample


def make_view(request: ViewRequest, info: IndexInfo) -> Optional[View]:
    """The view to look up in the cache. None if it is the whole table in its own order."""
    sample = choose_sample(request.sample, info)
    region = parse_region(request.region, info.contigs) if request.region else None
    # all but the prioritized files are in genomic order already
    is_natural = (request.sort == SortColumn.POSITION and not request.descending and info.flavor != Flavor.PRIORITIZED)
    sort = None if is_natural else request.sort
    uses_calls = (sort in CALL_SORTS or request.min_depth is not None or request.min_vaf is not None
                  or request.phase_set is not None)
    has_af_limit = request.max_gnomad_af is not None
    view = View(sort, request.descending and sort is not None, sample.idx if sample and uses_calls else NO_SAMPLE,
                request.gene.upper() if request.gene else None, region, tuple(sorted(set(request.impact))),
                tuple(sorted(set(request.type))), request.pass_only, request.min_depth, request.min_quality,
                request.max_gnomad_af, request.include_missing_af or not has_af_limit, request.min_vaf,
                request.phase_set)
    return None if view == View() else view


def build_sql(view: View) -> Tuple[str, List[Any]]:
    """The query for the matching ids, in the order of ids and with the values to sort by.

    All values are bound; only names from this file are part of the text.
    """
    conditions: List[str] = []
    values: List[Any] = []

    def add(condition: str, *bound: Any) -> None:
        conditions.append(condition)
        values.extend(bound)

    tables = "variant v"
    if view.sort == SortColumn.POSITION:
        tables += " JOIN contig k ON k.id = v.contig_id"
    uses_calls = (view.sort in CALL_SORTS or view.min_depth is not None or view.min_vaf is not None
                  or view.phase_set is not None)
    if uses_calls:
        tables += " LEFT JOIN call c ON c.variant_id = v.id AND c.sample_idx = ?"
        values.append(view.sample_idx)
    if view.gene is not None:
        # the inner query finds the spelling used in the file, by reading only the index on genes
        add("v.gene IN (SELECT gene FROM variant WHERE gene = ? COLLATE NOCASE)", view.gene)
    if view.region is not None:
        add("v.contig_id = ? AND v.pos BETWEEN ? AND ?", *view.region)
    if view.impacts:
        add(f"v.impact IN ({', '.join('?' * len(view.impacts))})", *view.impacts)
    if view.types:
        add(f"v.type IN ({', '.join('?' * len(view.types))})", *view.types)
    if view.pass_only:
        add("v.filter = 'PASS'")
    if view.min_quality is not None:
        add("v.qual >= ?", view.min_quality)
    if view.max_gnomad_af is not None:
        add("(v.gnomad_af <= ? OR v.gnomad_af IS NULL)" if view.include_missing_af else "v.gnomad_af <= ?",
            view.max_gnomad_af)
    if view.min_depth is not None:
        add("c.depth >= ?", view.min_depth)
    if view.min_vaf is not None:
        add("c.vaf >= ?", view.min_vaf)
    if view.phase_set is not None:
        add("c.phase_set = ?", view.phase_set)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    columns = ", ".join(["v.id", *(SORT_SQL[view.sort] if view.sort else ())])
    return f"SELECT {columns} FROM {tables}{where} ORDER BY v.id", values


def _sort_by_value(rows: List[Tuple[Any, ...]], descending: bool) -> array:
    """Sort rows of an id and its values that come in the order of ids. Equal values keep it, missing ones go last."""
    present = [row for row in rows if row[1] is not None]
    if present:
        # reverse keeps the order of equal values, too
        present.sort(key=itemgetter(*range(1, len(present[0]))), reverse=descending)
    missing = (row for row in rows if row[1] is None)
    return array(ID_TYPE, (row[0] for row in chain(present, missing)))


def _sort_by_stored_order(connection: sqlite3.Connection, order: Order, rows: Iterable[Tuple[Any, ...]]) -> array:
    """Mark the matching ids, then go through the order of the whole table and keep the marked ones."""
    [row_count] = connection.execute("SELECT MAX(id) FROM variant").fetchone()
    is_match = bytearray(row_count + 1)
    for row in rows:
        is_match[row[0]] = 1
    ids = array(ID_TYPE)
    for block in read_blocks(connection, order, row_count):
        ids.extend(filter(is_match.__getitem__, block))
    return ids


def find_ids(connection: sqlite3.Connection, view: View) -> array:
    """The ids of all matching rows, in the order of the view. Only for views with a filter."""
    rows = connection.execute(*build_sql(view))
    if view.sort is None:
        return array(ID_TYPE, chain.from_iterable(rows))
    first = list(islice(rows, FEW_ROWS))
    if len(first) < FEW_ROWS:
        return _sort_by_value(first, view.descending)
    return _sort_by_stored_order(connection, view.order, chain(first, rows))


class ViewCache:
    """Least recently used views are dropped at the memory limit. Simultaneous equal requests share one query.

    Every request that has to wait, or runs a query, holds a thread of the server. A request is therefore refused at
    once if `max_held` are held already, or if its query would have to wait and `max_waiting` queries are waiting.
    """

    def __init__(self, max_bytes: int, max_queries: int, max_waiting: int = 8, max_held: int = 24,
                 wait_seconds: float = WAIT_SECONDS) -> None:
        self.max_bytes = max_bytes
        self.max_waiting = max_waiting
        self.max_held = max_held
        self.wait_seconds = wait_seconds
        self.used_bytes = 0
        # queries waiting for their turn, and requests that are not answered yet, whatever they wait for
        self.waiting = 0
        self.held = 0
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(max_queries)
        self._views: "OrderedDict[Tuple[str, View], array]" = OrderedDict()
        self._running: Dict[Tuple[str, View], "Future[array]"] = {}

    def _keep(self, key: Tuple[str, View], ids: array) -> None:
        size = len(ids) * ids.itemsize + ENTRY_BYTES
        if size > self.max_bytes:
            return
        self._views[key] = ids
        self.used_bytes += size
        while self.used_bytes > self.max_bytes:
            _, dropped = self._views.popitem(last=False)
            self.used_bytes -= len(dropped) * dropped.itemsize + ENTRY_BYTES

    def _admit(self, is_first: bool) -> bool:
        """Count the request, or raise BusyError. Return whether it has its turn already. Call this with the lock."""
        if self.held >= self.max_held:
            raise BusyError(BUSY_MESSAGE)
        # nobody overtakes the queries that are waiting
        has_turn = is_first and self.waiting == 0 and self._slots.acquire(blocking=False)
        if is_first and not has_turn:
            if self.waiting >= self.max_waiting:
                raise BusyError(BUSY_MESSAGE)
            self.waiting += 1
        self.held += 1
        return has_turn

    def _wait_for_turn(self) -> None:
        has_turn = self._slots.acquire(timeout=self.wait_seconds)
        with self._lock:
            self.waiting -= 1
        if not has_turn:
            raise BusyError(BUSY_MESSAGE)

    def _run(self, key: Tuple[str, View], has_turn: bool, compute: Callable[[], array]) -> array:
        """Run a query and pass the result, or the error, to the equal requests waiting for it."""
        future = self._running[key]
        try:
            if not has_turn:
                self._wait_for_turn()
            try:
                ids = compute()
            finally:
                self._slots.release()
        except BaseException as error:
            with self._lock:
                del self._running[key]
            future.set_exception(error)
            raise
        with self._lock:
            self._keep(key, ids)
            del self._running[key]
        future.set_result(ids)
        return ids

    def _wait_for_result(self, future: "Future[array]") -> array:
        finished, _ = wait([future], self.wait_seconds)
        if not finished:
            raise BusyError(BUSY_MESSAGE)
        return future.result()

    def get(self, fingerprint: str, view: View, compute: Callable[[], array]) -> array:
        """The ids of a view, from the cache or by calling `compute`. Raise BusyError if refused or after waiting."""
        key = (fingerprint, view)
        with self._lock:
            if key in self._views:
                self._views.move_to_end(key)
                return self._views[key]
            future = self._running.get(key)
            has_turn = self._admit(is_first=future is None)
            if future is None:
                self._running[key] = Future()
        try:
            return self._run(key, has_turn, compute) if future is None else self._wait_for_result(future)
        finally:
            with self._lock:
                self.held -= 1
