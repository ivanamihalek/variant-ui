"""The sort columns, and the order of the whole table for each of them, computed while indexing and stored in the index.

Used by both the indexer and the server, so it must not import either of them.
"""

import sqlite3
import sys
from array import array
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from itertools import batched, count
from operator import eq
from typing import Any, Collection, Dict, Iterable, Iterator, Optional, Tuple

# unsigned integers of 4 bytes, little-endian in the index
ID_TYPE = "I"
NO_SAMPLE = -1
# ids in one stored block; a change needs a new SCHEMA_VERSION
BLOCK_SIZE = 4096
# marks an order that equals the order of ids, so that it can be told from one that is missing
NATURAL_BLOCK = -1
# columns with more distinct values than this are sorted by SQLite on disk, others are grouped in memory
MAX_GROUPS = 1000000
BATCH_SIZE = 50000

ORDER_TABLE = """
CREATE TABLE stored_order (
    column_name TEXT NOT NULL, sample_idx INTEGER NOT NULL, descending INTEGER NOT NULL, block INTEGER NOT NULL,
    ids BLOB, PRIMARY KEY (column_name, sample_idx, descending, block));
"""


class SortColumn(StrEnum):
    POSITION = "position"
    TYPE = "type"
    SIZE = "size"
    QUAL = "qual"
    FILTER = "filter"
    GENE = "gene"
    CONSEQUENCE = "consequence"
    IMPACT = "impact"
    GNOMAD_AF = "gnomad_af"
    GNOMAD_HOM = "gnomad_hom"
    GENOTYPE = "genotype"
    DEPTH = "depth"
    ALT_DEPTH = "alt_depth"
    VAF = "vaf"
    GENOTYPE_QUALITY = "genotype_quality"


CALL_SORTS = (SortColumn.GENOTYPE, SortColumn.DEPTH, SortColumn.ALT_DEPTH, SortColumn.VAF, SortColumn.GENOTYPE_QUALITY)
SORT_SQL: Dict[SortColumn, Tuple[str, ...]] = {
    column: (f"c.{column}" if column in CALL_SORTS else f"v.{column}",) for column in SortColumn}
SORT_SQL[SortColumn.POSITION] = ("k.sort_order", "k.id", "v.pos")
# by severity, so that the descending order starts with HIGH
SORT_SQL[SortColumn.IMPACT] = ("CASE v.impact WHEN 'MODIFIER' THEN 1 WHEN 'LOW' THEN 2 WHEN 'MODERATE' THEN 3 "
                               "WHEN 'HIGH' THEN 4 END",)


class MissingOrderError(Exception):
    """The index lacks an order that it should have, or a part of it."""


@dataclass(frozen=True)
class Order:
    """One way to sort the whole table. `sample_idx` is NO_SAMPLE unless the column belongs to a sample."""
    column: SortColumn
    descending: bool = False
    sample_idx: int = NO_SAMPLE


@dataclass(frozen=True)
class SortedIds:
    """All ids in ascending order of their values, the missing ones last.

    `bounds` has the start of every group of equal values, and at its end the start of the missing ones.
    """
    ids: array
    bounds: array

    def descending(self) -> array:
        """Not simply reversed: equal values stay in the order of ids, and missing ones stay last."""
        result = array(ID_TYPE)
        for group in range(len(self.bounds) - 1, 0, -1):
            result.extend(self.ids[self.bounds[group - 1]:self.bounds[group]])
        result.extend(self.ids[self.bounds[-1]:])
        return result


def _group_in_memory(rows: Iterable[Tuple[int, Any]]) -> Optional[SortedIds]:
    """Sort (id, value) pairs that come in the order of ids. None if there are too many distinct values."""
    groups: Dict[Any, array] = defaultdict(partial(array, ID_TYPE))
    for batch in batched(rows, BATCH_SIZE):
        for variant_id, value in batch:
            groups[value].append(variant_id)
        if len(groups) > MAX_GROUPS:
            return None
    missing = groups.pop(None, array(ID_TYPE))
    ids, bounds = array(ID_TYPE), array(ID_TYPE, [0])
    for value in sorted(groups):
        ids.extend(groups.pop(value))
        bounds.append(len(ids))
    ids.extend(missing)
    return SortedIds(ids, bounds)


def _find_groups(rows: Iterable[Tuple[Any, ...]]) -> SortedIds:
    """The groups of rows that are sorted already. Each row is an id followed by one or more values."""
    ids, bounds = array(ID_TYPE), array(ID_TYPE)
    last: Optional[Tuple[Any, ...]] = None
    for row in rows:
        values = row[1:]
        if values != last:
            bounds.append(len(ids))
            last = values
        ids.append(row[0])
    if last is None or last[0] is not None:
        bounds.append(len(ids))
    return SortedIds(ids, bounds)


def _sort_table(connection: sqlite3.Connection, column: SortColumn, sample_idx: int, is_genomic: bool) -> SortedIds:
    tables, bound = "variant v", ()
    if column in CALL_SORTS:
        tables, bound = "variant v LEFT JOIN call c ON c.variant_id = v.id AND c.sample_idx = ?", (sample_idx,)
    if column == SortColumn.POSITION:
        tables = "variant v CROSS JOIN contig k ON k.id = v.contig_id"
    sql = f"SELECT v.id, {', '.join(SORT_SQL[column])} FROM {tables} ORDER BY "
    if column == SortColumn.POSITION and is_genomic:
        return _find_groups(connection.execute(f"{sql} v.id"))
    if column != SortColumn.POSITION:
        result = _group_in_memory(connection.execute(f"{sql} v.id", bound))
        if result is not None:
            return result
    terms = ", ".join(f"{term} NULLS LAST" for term in SORT_SQL[column])
    return _find_groups(connection.execute(f"{sql} {terms}, v.id", bound))


def _swap_if_big_endian(ids: array) -> array:
    if sys.byteorder == "big":
        ids.byteswap()
    return ids


def _store(connection: sqlite3.Connection, order: Order, ids: array) -> None:
    key = (order.column, order.sample_idx, order.descending)
    if all(map(eq, ids, count(1))):
        blocks: Iterable[Tuple] = [(*key, NATURAL_BLOCK, None)]
    else:
        # a slice is a copy, so the ids themselves are not swapped
        blocks = ((*key, block, _swap_if_big_endian(ids[start:start + BLOCK_SIZE]).tobytes())
                  for block, start in enumerate(range(0, len(ids), BLOCK_SIZE)))
    connection.executemany("INSERT INTO stored_order VALUES (?, ?, ?, ?, ?)", blocks)


def write_orders(connection: sqlite3.Connection, is_genomic: bool, columns_with_data: Collection[str]) -> None:
    """Compute and store all orders. `is_genomic` tells that the ids are in the order of positions."""
    samples = [idx for (idx,) in connection.execute("SELECT idx FROM sample ORDER BY idx")] or [NO_SAMPLE]
    for column in SortColumn:
        has_data = column == SortColumn.POSITION or column in columns_with_data
        for sample_idx in samples if column in CALL_SORTS else [NO_SAMPLE]:
            ascending, descending = Order(column, False, sample_idx), Order(column, True, sample_idx)
            if not has_data:
                # all values are missing, so the ids keep their order
                _store(connection, ascending, array(ID_TYPE))
                _store(connection, descending, array(ID_TYPE))
                continue
            result = _sort_table(connection, column, sample_idx, is_genomic)
            _store(connection, ascending, result.ids)
            _store(connection, descending, result.descending())


def read_order(connection: sqlite3.Connection, order: Order, offset: int, limit: int, row_count: int) -> array:
    """A part of an order. Past the end it is empty. Raise MissingOrderError if the index does not have it."""
    end = min(offset + limit, row_count)
    if offset >= end:
        return array(ID_TYPE)
    first_block = offset // BLOCK_SIZE
    condition = "column_name = ? AND sample_idx = ? AND descending = ?"
    key = (order.column, order.sample_idx, order.descending)
    sql = f"SELECT ids FROM stored_order WHERE {condition} AND block BETWEEN ? AND ? ORDER BY block"
    rows = connection.execute(sql, (*key, first_block, (end - 1) // BLOCK_SIZE))
    ids = array(ID_TYPE)
    for (block,) in rows:
        ids.frombytes(block)
    if not ids:
        found = connection.execute(f"SELECT 1 FROM stored_order WHERE {condition} AND block = ?", (*key, NATURAL_BLOCK))
        if found.fetchone():
            return array(ID_TYPE, range(offset + 1, end + 1))
    start = first_block * BLOCK_SIZE
    page = _swap_if_big_endian(ids)[offset - start:end - start]
    if len(page) != end - offset:
        message = f"the index has no complete order for {order}"
        raise MissingOrderError(message)
    return page


def read_blocks(connection: sqlite3.Connection, order: Order, row_count: int) -> Iterator[array]:
    """A whole order, one block at a time."""
    for offset in range(0, row_count, BLOCK_SIZE):
        yield read_order(connection, order, offset, BLOCK_SIZE, row_count)
