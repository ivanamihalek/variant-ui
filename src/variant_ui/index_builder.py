"""Builds one SQLite index per VCF file. The schema is described in docs/dev/index_schema.md."""

import json
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from variant_ui.models import Dataset, Flavor, VcfFile
from variant_ui.sort_orders import ORDER_TABLE, write_orders
from variant_ui.vcf_reader import CallRow, VariantRow, VcfReader, VcfReadError

# increase whenever the tables, or the meaning of their contents, change
SCHEMA_VERSION = 2
BATCH_SIZE = 5000
PROGRESS_INTERVAL = 250000

VARIANT_COLUMNS: Tuple[str, ...] = ("id", "contig_id", *VariantRow._fields)
CALL_COLUMNS: Tuple[str, ...] = ("variant_id", "sample_idx", *CallRow._fields)

TABLES = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE contig (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, length INTEGER, sort_order INTEGER NOT NULL);
CREATE TABLE variant (
    id INTEGER PRIMARY KEY, contig_id INTEGER NOT NULL REFERENCES contig (id), pos INTEGER NOT NULL,
    ref TEXT NOT NULL, alt TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, qual REAL, filter TEXT,
    gene TEXT, transcript TEXT, cds_change TEXT, protein_change TEXT, consequence TEXT, impact TEXT,
    protein_accession TEXT, gnomad_af REAL, gnomad_hom INTEGER, phenotypes TEXT);
CREATE TABLE sample (idx INTEGER PRIMARY KEY, name TEXT NOT NULL, role TEXT);
CREATE TABLE call (
    variant_id INTEGER NOT NULL REFERENCES variant (id), sample_idx INTEGER NOT NULL REFERENCES sample (idx),
    genotype TEXT, depth INTEGER, ref_depth INTEGER, alt_depth INTEGER, vaf REAL, genotype_quality REAL,
    phase_set TEXT, haplotype TEXT, PRIMARY KEY (variant_id, sample_idx)) WITHOUT ROWID;
CREATE TABLE skipped (type TEXT PRIMARY KEY, count INTEGER NOT NULL) WITHOUT ROWID;
"""

SQL_INDEXES = """
CREATE INDEX variant_position ON variant (contig_id, pos);
CREATE INDEX variant_gene ON variant (gene);
CREATE INDEX call_phase_set ON call (phase_set) WHERE phase_set IS NOT NULL;
"""

MAIN_CHROMOSOMES: Dict[str, int] = {name: order for order, name in enumerate(
    [*(str(number) for number in range(1, 23)), "X", "Y", "M"], start=1)}
MAIN_CHROMOSOMES["MT"] = MAIN_CHROMOSOMES["M"]

Report = Callable[[str], None]


class IndexBuildError(Exception):
    """One index could not be built. An index that existed before is still in place."""


@dataclass(frozen=True)
class BuildResult:
    """`is_built` is False if the existing index was up to date."""
    path: Path
    is_built: bool
    row_count: int = 0
    seconds: float = 0.0
    skipped: Dict[str, int] = field(default_factory=dict)
    malformed: List[str] = field(default_factory=list)


def index_path(index_dir: Path, base: str, flavor: Flavor) -> Path:
    return index_dir / f"{base}.{flavor}.sqlite"


class ContigTable:
    """Contigs, numbered in header order. Those missing from the header are added when they first appear.

    Genomic order is 1 to 22, X, Y, MT, then all others in the order of their ids.
    """

    def __init__(self, contigs: Iterable[Tuple[str, Optional[int]]]) -> None:
        self.rows: Dict[str, Tuple[int, str, Optional[int], int]] = {}
        for name, length in contigs:
            self.add(name, length)

    def add(self, name: str, length: Optional[int] = None) -> Tuple[int, str, Optional[int], int]:
        contig_id = len(self.rows) + 1
        sort_order = MAIN_CHROMOSOMES.get(name.removeprefix("chr"), len(MAIN_CHROMOSOMES) + contig_id)
        self.rows[name] = (contig_id, name, length, sort_order)
        return self.rows[name]

    def get(self, name: str) -> Tuple[int, str, Optional[int], int]:
        return self.rows.get(name) or self.add(name)


def _create(path: Path) -> sqlite3.Connection:
    """A new database, tuned for a single bulk load. It needs no crash safety, being renamed only when complete."""
    connection = sqlite3.connect(path)
    connection.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF; PRAGMA temp_store = FILE;"
                             "PRAGMA cache_size = -16000;")
    connection.executescript(TABLES + ORDER_TABLE)
    return connection


def _insert_statement(table: str, columns: Tuple[str, ...]) -> str:
    return f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"


def _load_rows(connection: sqlite3.Connection, reader: VcfReader, contigs: ContigTable, name: str,
               report: Report) -> Tuple[int, bool]:
    """Insert the rows in file order. Return their number, and whether they came in genomic order."""
    insert_variants = _insert_statement("variant", VARIANT_COLUMNS)
    insert_calls = _insert_statement("call", CALL_COLUMNS)
    variants: List[Tuple] = []
    calls: List[Tuple] = []
    row_id = 0
    is_sorted = True
    last_place = (0, 0, 0)
    for row in reader.rows():
        row_id += 1
        contig_id, _, _, sort_order = contigs.get(row.contig)
        place = (sort_order, contig_id, row.variant.pos)
        is_sorted = is_sorted and place >= last_place
        last_place = place
        variants.append((row_id, contig_id, *row.variant))
        calls.extend((row_id, sample_idx, *call) for sample_idx, call in enumerate(row.calls))
        if len(variants) >= BATCH_SIZE:
            connection.executemany(insert_variants, variants)
            connection.executemany(insert_calls, calls)
            variants.clear()
            calls.clear()
        if row_id % PROGRESS_INTERVAL == 0:
            report(f"{name}: {row_id} rows, at {row.contig}:{row.variant.pos}")
    connection.executemany(insert_variants, variants)
    connection.executemany(insert_calls, calls)
    connection.commit()
    return row_id, is_sorted


def _copy_sorted(source: Path, target: Path) -> sqlite3.Connection:
    """Copy variants and calls to a new database, with the ids in genomic order. SQLite sorts on disk."""
    connection = _create(target)
    connection.execute("ATTACH DATABASE ? AS source", (str(source),))
    connection.execute("CREATE TEMP TABLE id_map (new_id INTEGER PRIMARY KEY, old_id INTEGER NOT NULL)")
    connection.execute("INSERT INTO id_map (old_id) SELECT v.id FROM source.variant v "
                       "JOIN source.contig c ON c.id = v.contig_id ORDER BY c.sort_order, c.id, v.pos, v.id")
    # CROSS JOIN makes SQLite go through id_map in order, so that both tables are filled from start to end
    for table, columns in (("variant", VARIANT_COLUMNS), ("call", CALL_COLUMNS)):
        key, *others = columns
        connection.execute(f"INSERT INTO main.{table} ({', '.join(columns)}) "
                           f"SELECT m.new_id, {', '.join(f't.{column}' for column in others)} "
                           f"FROM id_map m CROSS JOIN source.{table} t ON t.{key} = m.old_id ORDER BY m.new_id")
    connection.commit()
    connection.execute("DROP TABLE id_map")
    connection.execute("DETACH DATABASE source")
    return connection


def _columns_with_data(connection: sqlite3.Connection) -> List[str]:
    found: List[str] = []
    for table, columns in (("variant", VariantRow._fields), ("call", CallRow._fields)):
        counts = connection.execute(f"SELECT {', '.join(f'COUNT({column})' for column in columns)} FROM {table}")
        found += [column for column, count in zip(columns, counts.fetchone()) if count]
    return found


def describe_source(dataset: Dataset, file: VcfFile, max_length: int) -> Dict[str, str]:
    """Everything the index depends on. If any of it changes, the index has to be built again."""
    stat = file.path.stat()
    return {"schema_version": str(SCHEMA_VERSION), "base": dataset.base, "flavor": str(file.flavor),
            "build": str(file.build), "analysis": str(dataset.analysis), "max_variant_length": str(max_length),
            "source_name": file.path.name, "source_size": str(stat.st_size), "source_mtime_ns": str(stat.st_mtime_ns)}


def is_up_to_date(meta: Mapping[str, Optional[str]], roles: Iterable[Tuple[str, Optional[str]]], dataset: Dataset,
                  source_meta: Mapping[str, str]) -> bool:
    """Whether an index with this `meta` table and these (sample, role) pairs matches the source as it is now."""
    is_same_source = all(meta.get(key) == value for key, value in source_meta.items())
    return is_same_source and all(role == dataset.sample_roles.get(name) for name, role in roles)


def _is_current(path: Path, dataset: Dataset, source_meta: Dict[str, str]) -> bool:
    if not path.is_file():
        return False
    try:
        with closing(sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)) as connection:
            meta = dict(connection.execute("SELECT key, value FROM meta"))
            roles = connection.execute("SELECT name, role FROM sample").fetchall()
    except sqlite3.Error:
        return False
    return is_up_to_date(meta, roles, dataset, source_meta)


def _finish(connection: sqlite3.Connection, dataset: Dataset, reader: VcfReader, meta: Dict[str, str]) -> None:
    """Fill the small tables, then create the SQL indexes and the sort orders."""
    samples = [(idx, name, dataset.sample_roles.get(name)) for idx, name in enumerate(reader.samples)]
    connection.executemany("INSERT INTO sample VALUES (?, ?, ?)", samples)
    connection.executemany("INSERT INTO skipped VALUES (?, ?)", sorted(reader.skipped.items()))
    columns_with_data = _columns_with_data(connection)
    details = {"annotation_source": reader.annotation.source if reader.annotation else None,
               "columns_with_data": json.dumps(columns_with_data),
               "malformed_examples": json.dumps(reader.malformed),
               "created": datetime.now(UTC).isoformat(timespec="seconds")}
    connection.executemany("INSERT INTO meta VALUES (?, ?)", [*meta.items(), *details.items()])
    connection.executescript(SQL_INDEXES)
    connection.executescript("PRAGMA analysis_limit = 1000; ANALYZE;")
    write_orders(connection, meta["flavor"] != Flavor.PRIORITIZED, columns_with_data)
    connection.commit()


def _build(dataset: Dataset, file: VcfFile, work_dir: Path, source_meta: Dict[str, str], max_length: int,
           report: Report) -> Tuple[Path, int, VcfReader]:
    """Build the index in the work directory. Return its path there, the row count and the exhausted reader."""
    path = work_dir / "index.sqlite"
    reader = VcfReader(file.path, max_length)
    contigs = ContigTable(reader.contigs)
    connection = _create(path)
    try:
        row_count, is_sorted = _load_rows(connection, reader, contigs, file.path.name, report)
        connection.executemany("INSERT INTO contig VALUES (?, ?, ?, ?)", contigs.rows.values())
        connection.commit()
        if not is_sorted and file.flavor != Flavor.PRIORITIZED:
            report(f"{file.path.name}: not in genomic order, sorting")
            connection.close()
            unsorted_path, path = path, work_dir / "sorted.sqlite"
            connection = _copy_sorted(unsorted_path, path)
            connection.executemany("INSERT INTO contig VALUES (?, ?, ?, ?)", contigs.rows.values())
        meta = {**source_meta, "row_count": str(row_count)}
        if row_count >= PROGRESS_INTERVAL:
            report(f"{file.path.name}: {row_count} rows read, storing the sort orders")
        _finish(connection, dataset, reader, meta)
    finally:
        connection.close()
    return path, row_count, reader


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def build_index(dataset: Dataset, file: VcfFile, index_dir: Path, max_length: int, force: bool = False,
                report: Report = print) -> BuildResult:
    """Build the index of one VCF, unless it is up to date. Raise IndexBuildError on failure."""
    target = index_path(index_dir, dataset.base, file.flavor)
    start = time.monotonic()
    try:
        source_meta = describe_source(dataset, file, max_length)
        if not force and _is_current(target, dataset, source_meta):
            return BuildResult(target, False)
        index_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".building-", dir=index_dir) as work_dir:
            path, row_count, reader = _build(dataset, file, Path(work_dir), source_meta, max_length, report)
            if describe_source(dataset, file, max_length) != source_meta:
                message = "the file has changed while it was being read"
                raise IndexBuildError(message)
            _sync(path)
            path.replace(target)
    except (VcfReadError, OSError, EOFError, ValueError, sqlite3.Error) as error:
        raise IndexBuildError(str(error)) from error
    skipped = {str(kind): count for kind, count in sorted(reader.skipped.items())}
    return BuildResult(target, True, row_count, time.monotonic() - start, skipped, reader.malformed)
