"""Read-only access to the datasets and their indexes. Nothing here depends on the web framework."""

import hashlib
import json
import logging
import shlex
import sqlite3
import threading
import time
from array import array
from collections import OrderedDict
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from variant_ui.catalog import META_SUFFIX, discover_datasets, split_name
from variant_ui.index_builder import SCHEMA_VERSION, describe_source, index_path, is_up_to_date
from variant_ui.models import Dataset, Flavor, SampleRole
from variant_ui.sort_orders import NO_SAMPLE, Order, read_order
from variant_ui.vcf_reader import CallRow, VariantRow

logger = logging.getLogger(__name__)

# seconds for which the list of datasets is taken to be unchanged
CATALOG_INTERVAL = 2.0
# each of the server's threads keeps this many indexes open
MAX_OPEN_PER_THREAD = 4
OPEN_ATTEMPTS = 5

# of the matched normal, next to the call of the chosen sample
NORMAL_COLUMNS: Dict[str, str] = {"normal_depth": "depth", "normal_vaf": "vaf"}
ROW_COLUMNS: Tuple[str, ...] = ("id", "contig", *VariantRow._fields, *CallRow._fields, *NORMAL_COLUMNS)
VARIANT_SQL = f"v.id, k.name AS contig, {', '.join(f'v.{column}' for column in VariantRow._fields)}"
CALL_SQL = ", ".join(f"c.{column}" for column in CallRow._fields)
NORMAL_SQL = ", ".join(f"n.{column} AS {name}" for name, column in NORMAL_COLUMNS.items())

# file number, size and modification time
Identity = Tuple[int, int, int]
Key = Tuple[str, Flavor]


class IndexState(StrEnum):
    READY = "ready"
    STALE = "stale"
    MISSING = "missing"
    INCOMPATIBLE = "incompatible"


class NotFoundError(Exception):
    """There is no such dataset, flavor or variant."""


class IndexUnavailableError(Exception):
    """The dataset exists, but its index cannot be used."""

    def __init__(self, state: IndexState, message: str) -> None:
        super().__init__(message)
        self.state = state


@dataclass(frozen=True)
class Sample:
    idx: int
    name: str
    role: Optional[str]


@dataclass(frozen=True)
class IndexInfo:
    """The small tables of an index. The fingerprint is different for every build of an index."""
    fingerprint: str
    meta: Mapping[str, Optional[str]]
    samples: Tuple[Sample, ...]
    contigs: Mapping[str, int]
    skipped: Mapping[str, int]

    @property
    def row_count(self) -> int:
        return int(self.meta["row_count"])

    @property
    def flavor(self) -> Flavor:
        return Flavor(self.meta["flavor"])

    @property
    def default_sample(self) -> Optional[Sample]:
        """The first tumor sample if there is one, else the first sample."""
        tumors = (sample for sample in self.samples if sample.role == SampleRole.TUMOR)
        return next(tumors, self.samples[0] if self.samples else None)

    @property
    def normal_sample(self) -> Optional[Sample]:
        """The first normal sample, if it is known which one that is."""
        return next((sample for sample in self.samples if sample.role == SampleRole.NORMAL), None)


@dataclass(frozen=True)
class OpenIndex:
    """An index together with the connection of the current thread. Do not pass it to another thread."""
    info: IndexInfo
    connection: sqlite3.Connection
    is_stale: bool
    path: Path
    identity: Identity

    def _rows(self, condition: str, values: Sequence[int], sample_idx: int) -> List[Tuple[Any, ...]]:
        # CROSS JOIN makes SQLite start from the ids, and not from the contigs
        sql = (f"SELECT {VARIANT_SQL}, {CALL_SQL}, {NORMAL_SQL} FROM variant v "
               "CROSS JOIN contig k ON k.id = v.contig_id "
               "LEFT JOIN call c ON c.variant_id = v.id AND c.sample_idx = ? "
               f"LEFT JOIN call n ON n.variant_id = v.id AND n.sample_idx = ? WHERE {condition} ORDER BY v.id")
        normal = self.info.normal_sample
        normal_idx = normal.idx if normal else NO_SAMPLE
        return self.connection.execute(sql, (sample_idx, normal_idx, *values)).fetchall()

    def rows_in_range(self, first_id: int, last_id: int, sample_idx: int) -> List[Tuple[Any, ...]]:
        return self._rows("v.id BETWEEN ? AND ?", (first_id, last_id), sample_idx)

    def rows_by_id(self, ids: Sequence[int], sample_idx: int) -> List[Tuple[Any, ...]]:
        """The rows in the order of the ids."""
        rows = {row[0]: row for row in self._rows(f"v.id IN ({', '.join('?' * len(ids))})", ids, sample_idx)}
        return [rows[variant_id] for variant_id in ids]

    def ids_in_order(self, order: Order, offset: int, limit: int) -> array:
        """The ids of one page of the whole table, from the orders stored in the index."""
        return read_order(self.connection, order, offset, limit, self.info.row_count)

    def variant(self, variant_id: int) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """All fields of one variant, and the calls of all samples."""
        if not 1 <= variant_id <= self.info.row_count:
            message = f"There is no variant {variant_id} in this file."
            raise NotFoundError(message)
        sql = f"SELECT {VARIANT_SQL} FROM variant v JOIN contig k ON k.id = v.contig_id WHERE v.id = ?"
        row = self.connection.execute(sql, (variant_id,)).fetchone()
        fields = dict(zip(("id", "contig", *VariantRow._fields), row))
        sql = (f"SELECT s.name, s.role, {CALL_SQL} FROM sample s "
               "LEFT JOIN call c ON c.variant_id = ? AND c.sample_idx = s.idx ORDER BY s.idx")
        rows = self.connection.execute(sql, (variant_id,))
        return fields, [dict(zip(("sample", "role", *CallRow._fields), row)) for row in rows]


class Catalog:
    """The list of datasets, read again when the VCF directory changes."""

    def __init__(self, vcf_dir: Path, interval: float = CATALOG_INTERVAL) -> None:
        self.vcf_dir = vcf_dir
        self.interval = interval
        self._lock = threading.Lock()
        self._checked: Optional[float] = None
        self._signature: Optional[List[Tuple]] = None
        self._datasets: Dict[str, Dataset] = {}

    def _read_signature(self) -> Optional[List[Tuple]]:
        """What the list of datasets depends on. None if the directory cannot be read."""
        signature = []
        try:
            for path in self.vcf_dir.iterdir():
                if split_name(path.name) or path.name.endswith(META_SUFFIX):
                    signature.append((path.name, file_identity(path)))
        except OSError:
            return None
        return sorted(signature, key=lambda item: item[0])

    def datasets(self) -> Dict[str, Dataset]:
        """Datasets by base name. Raise CatalogError if the directory cannot be read."""
        with self._lock:
            now = time.monotonic()
            if self._checked is None or now - self._checked >= self.interval:
                # taken before reading the files, so that a change in between is noticed the next time
                signature = self._read_signature()
                if signature is None or signature != self._signature:
                    self._datasets = {dataset.base: dataset for dataset in discover_datasets(self.vcf_dir)}
                    self._signature = signature
                self._checked = now
            return self._datasets


class _ThreadConnections(threading.local):
    def __init__(self) -> None:
        self.by_key: "OrderedDict[Key, Tuple[Identity, sqlite3.Connection]]" = OrderedDict()


def file_identity(path: Path) -> Optional[Identity]:
    """Changes whenever a file is replaced or modified. None if there is no file."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def connect_to(path: Path, identity: Identity) -> Optional[sqlite3.Connection]:
    """Open an index read-only. None if it is not the file with this identity, but one that has replaced it."""
    connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    if file_identity(path) == identity:
        return connection
    connection.close()
    return None


def _read_info(connection: sqlite3.Connection, identity: Identity) -> IndexInfo:
    """Raise IndexUnavailableError if the schema version is not the one of this program."""
    meta = dict(connection.execute("SELECT key, value FROM meta"))
    if meta.get("schema_version") != str(SCHEMA_VERSION):
        message = "The index was made by another version of Variant UI."
        raise IndexUnavailableError(IndexState.INCOMPATIBLE, message)
    samples = tuple(Sample(*row) for row in connection.execute("SELECT idx, name, role FROM sample ORDER BY idx"))
    contigs = dict(connection.execute("SELECT name, id FROM contig ORDER BY id"))
    skipped = dict(connection.execute("SELECT type, count FROM skipped ORDER BY type"))
    content = json.dumps([identity, sorted(meta.items())])
    return IndexInfo(hashlib.sha256(content.encode()).hexdigest()[:16], meta, samples, contigs, skipped)


class Store:
    """Finds datasets by name and opens their indexes. Paths come from the catalog, never from the caller."""

    def __init__(self, vcf_dir: Path, index_dir: Path, max_variant_length: int,
                 catalog_interval: float = CATALOG_INTERVAL) -> None:
        self.index_dir = index_dir
        self.max_variant_length = max_variant_length
        self.catalog = Catalog(vcf_dir, catalog_interval)
        self._threads = _ThreadConnections()
        # replaced as a whole, one key at a time, so it needs no lock
        self._infos: Dict[Key, Tuple[Identity, IndexInfo]] = {}

    def find(self, base: str, flavor: str) -> Tuple[Dataset, Flavor]:
        dataset = self.catalog.datasets().get(base)
        if dataset is None:
            message = "There is no dataset with this name."
            raise NotFoundError(message)
        found = next((known for known in dataset.files if known == flavor), None)
        if found is None:
            message = f"This dataset has no such file, only: {', '.join(dataset.files)}."
            raise NotFoundError(message)
        return dataset, found

    def _connect(self, key: Key, path: Path, identity: Identity) -> Optional[sqlite3.Connection]:
        """The connection of this thread, or None if the file was replaced while it was being opened."""
        connections = self._threads.by_key
        if key in connections:
            opened, connection = connections[key]
            if opened == identity:
                connections.move_to_end(key)
                return connection
            del connections[key]
            connection.close()
        connection = connect_to(path, identity)
        if connection is None:
            return None
        connections[key] = (identity, connection)
        while len(connections) > MAX_OPEN_PER_THREAD:
            _, (_, oldest) = connections.popitem(last=False)
            oldest.close()
        return connection

    def _info(self, key: Key, identity: Identity, connection: sqlite3.Connection) -> IndexInfo:
        known = self._infos.get(key)
        if known and known[0] == identity:
            return known[1]
        info = _read_info(connection, identity)
        self._infos[key] = (identity, info)
        return info

    def _is_stale(self, info: IndexInfo, dataset: Dataset, flavor: Flavor) -> bool:
        try:
            source = describe_source(dataset, dataset.files[flavor], self.max_variant_length)
        except OSError:
            return True
        roles = [(sample.name, sample.role) for sample in info.samples]
        return not is_up_to_date(info.meta, roles, dataset, source)

    def open(self, dataset: Dataset, flavor: Flavor) -> OpenIndex:
        """Open an index for use in the current thread. Raise IndexUnavailableError if that is not possible."""
        key = (dataset.base, flavor)
        path = index_path(self.index_dir, dataset.base, flavor)
        name = dataset.files[flavor].path.name
        advice = f"Ask your instructor to run: variant-ui index --only {shlex.quote(dataset.base)}"
        try:
            for _ in range(OPEN_ATTEMPTS):
                identity = file_identity(path)
                if identity is None:
                    message = f"{name} has not been indexed yet. {advice}"
                    raise IndexUnavailableError(IndexState.MISSING, message)
                connection = self._connect(key, path, identity)
                if connection is not None:
                    info = self._info(key, identity, connection)
                    return OpenIndex(info, connection, self._is_stale(info, dataset, flavor), path, identity)
        except IndexUnavailableError as error:
            if error.state == IndexState.MISSING:
                raise
            message = f"{name}: {error} {advice}"
            raise IndexUnavailableError(error.state, message) from error
        except sqlite3.Error as error:
            log_message = f"{path}: cannot read the index: {error}"
            logger.error(log_message)
            message = f"{name}: the index cannot be read. {advice}"
            raise IndexUnavailableError(IndexState.INCOMPATIBLE, message) from error
        message = f"The index of {name} is being replaced. Try again in a moment."
        raise IndexUnavailableError(IndexState.MISSING, message)

    def state(self, dataset: Dataset, flavor: Flavor) -> Tuple[IndexState, Optional[IndexInfo]]:
        """The state of an index, without opening it if its content is known already."""
        known = self._infos.get((dataset.base, flavor))
        if known and known[0] == file_identity(index_path(self.index_dir, dataset.base, flavor)):
            info, is_stale = known[1], self._is_stale(known[1], dataset, flavor)
        else:
            try:
                index = self.open(dataset, flavor)
            except IndexUnavailableError as error:
                return error.state, None
            info, is_stale = index.info, index.is_stale
        return IndexState.STALE if is_stale else IndexState.READY, info
