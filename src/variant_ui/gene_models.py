"""Genes and transcripts from a GFF3 file: a small SQLite file per genome build, and the lookup in it.

The instructor downloads the file, from MANE or Ensembl, and runs `variant-ui genes`. The server only reads the result.
"""

import gzip
import hashlib
import json
import re
import sqlite3
import tempfile
import time
import zlib
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple
from urllib.parse import unquote

from variant_ui.detect import CHROMOSOME_LENGTHS, build_from_text
from variant_ui.models import GenomeBuild
from variant_ui.normalize import plain_contig
from variant_ui.store import connect_to, file_identity

# increase whenever the tables, or the meaning of their contents, change
GENE_SCHEMA_VERSION = 1
BATCH_SIZE = 5000
OPEN_ATTEMPTS = 3
GZIP_MAGIC = b"\x1f\x8b"

TABLES = """
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE gene (
    id INTEGER PRIMARY KEY, accession TEXT NOT NULL, symbol TEXT COLLATE NOCASE, biotype TEXT, contig TEXT NOT NULL,
    start INTEGER NOT NULL, end INTEGER NOT NULL);
CREATE TABLE transcript (
    id INTEGER PRIMARY KEY, gene_id INTEGER NOT NULL REFERENCES gene (id), accession TEXT NOT NULL, version INTEGER,
    biotype TEXT, strand TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL, rank INTEGER NOT NULL);
CREATE TABLE exon (
    transcript_id INTEGER NOT NULL REFERENCES transcript (id), start INTEGER NOT NULL, end INTEGER NOT NULL,
    PRIMARY KEY (transcript_id, start)) WITHOUT ROWID;
CREATE TABLE coding (
    transcript_id INTEGER NOT NULL REFERENCES transcript (id), start INTEGER NOT NULL, end INTEGER NOT NULL,
    PRIMARY KEY (transcript_id, start)) WITHOUT ROWID;
"""
FINISH = """
DELETE FROM transcript WHERE id NOT IN (SELECT transcript_id FROM exon);
DELETE FROM gene WHERE id NOT IN (SELECT gene_id FROM transcript);
CREATE INDEX gene_symbol ON gene (symbol);
CREATE INDEX gene_accession ON gene (accession);
CREATE INDEX transcript_accession ON transcript (accession);
CREATE INDEX transcript_gene ON transcript (gene_id);
"""
PART_TABLES: Dict[str, str] = {"exon": "exon", "CDS": "coding"}
# the best transcript to show for a gene, if the one of the file is not known
MANE_RANK, CANONICAL_RANK, OTHER_RANK = 0, 1, 2

PARENT = re.compile(r"(?:^|;)Parent=([^;]+)")
VERSIONED = re.compile(r"(.+)\.(\d+)")
# in GRCh37 files, chrM is often an older sequence with other positions than the MT of Ensembl
OTHER_MITOCHONDRION = "chrm"


class GeneModelError(Exception):
    """The gene models could not be built. Those that existed before are still in place."""


class GeneState(StrEnum):
    READY = "ready"
    NO_GENE = "no_gene"
    UNKNOWN_BUILD = "unknown_build"
    OTHER_SEQUENCE = "other_sequence"
    MISSING = "missing"
    UNUSABLE = "unusable"
    NOT_FOUND = "not_found"


class TranscriptMatch(StrEnum):
    """How the transcript was found. `gene_only`: by its gene, as the models lack the transcript of the VCF file."""
    SAME_VERSION = "same_version"
    OTHER_VERSION = "other_version"
    UNKNOWN_VERSION = "unknown_version"
    GENE_ONLY = "gene_only"


@dataclass(frozen=True)
class GeneModel:
    """One transcript and its gene. Positions are genomic, with both ends included, and ascend on either strand."""
    symbol: Optional[str]
    accession: str
    biotype: Optional[str]
    transcript: str
    transcript_version: Optional[int]
    transcript_biotype: Optional[str]
    is_mane_select: bool
    match: TranscriptMatch
    strand: str
    start: int
    end: int
    exons: List[Tuple[int, int]]
    coding: List[Tuple[int, int]]


@dataclass(frozen=True)
class GeneAnswer:
    """`source` is the name of the annotation file."""
    state: GeneState
    source: Optional[str] = None
    gene: Optional[GeneModel] = None


@dataclass(frozen=True)
class GeneBuildResult:
    path: Path
    gene_count: int
    transcript_count: int
    seconds: float


class Feature(NamedTuple):
    """A line of a GFF3 file."""
    number: int
    contig: str
    type: str
    start: int
    end: int
    strand: str
    attributes: str


def gene_models_path(index_dir: Path, build: GenomeBuild) -> Path:
    return index_dir / f"genes.{build}.sqlite"


def split_accession(text: str) -> Tuple[str, Optional[int]]:
    """ENST00000000001.2 to its accession and its version, which may be missing."""
    # GENCODE marks the copy on Y of the genes that are on both X and Y
    match = VERSIONED.fullmatch(text.removesuffix("_PAR_Y"))
    return (match[1], int(match[2])) if match else (text.removesuffix("_PAR_Y"), None)


def _parse_attributes(text: str) -> Dict[str, str]:
    pairs = (item.partition("=") for item in text.split(";"))
    return {key.strip(): unquote(value) for key, _, value in pairs if value}


def _check_build(line: str, build: GenomeBuild) -> None:
    """Refuse a file whose header shows that it is for another build."""
    found = build_from_text(line) if line.startswith("#!genome-build") else GenomeBuild.UNKNOWN
    fields = line.split()
    if fields[0] == "##sequence-region" and len(fields) == 4:
        lengths = CHROMOSOME_LENGTHS.get(fields[1].removeprefix("chr"), ())
        by_length = dict(zip(map(str, lengths), (GenomeBuild.GRCH37, GenomeBuild.GRCH38)))
        found = by_length.get(fields[3], GenomeBuild.UNKNOWN)
    if found not in (build, GenomeBuild.UNKNOWN):
        message = f"this file is for {found}, not for {build}"
        raise GeneModelError(message)


def _read_features(path: Path, build: GenomeBuild) -> Iterator[Feature]:
    with open(path, "rb") as handle:
        is_compressed = handle.read(2) == GZIP_MAGIC
    opener = gzip.open if is_compressed else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.rstrip("\r\n")
            if line.startswith("##FASTA"):
                return
            if line.startswith("#") or not line:
                if line:
                    _check_build(line, build)
                continue
            columns = line.split("\t")
            if len(columns) != 9 or not (columns[3].isdecimal() and columns[4].isdecimal()):
                message = f"line {number} is not GFF3"
                raise GeneModelError(message)
            contig, _, kind, start, end, _, strand, _, attributes = columns
            yield Feature(number, contig, kind, int(start), int(end), strand, attributes)


class _Loader:
    """Puts the features into the tables. Genes have to come before their transcripts, and these before their exons."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        # ids of the file to those of the tables
        self.genes: Dict[str, int] = {}
        self.transcripts: Dict[str, int] = {}
        self.gene_count = 0
        self.transcript_count = 0
        self.parts: Dict[str, List[Tuple[int, int, int]]] = {table: [] for table in PART_TABLES.values()}

    def _add_gene(self, feature: Feature, attributes: Dict[str, str]) -> None:
        self.gene_count += 1
        # Ensembl writes ID=gene:ENSG..., and NCBI ID=gene-TP53
        name = re.sub(r"^gene[:-]", "", attributes["ID"])
        accession, _ = split_accession(attributes.get("gene_id", name))
        symbol = attributes.get("gene_name") or attributes.get("Name")
        biotype = next((attributes[key] for key in ("biotype", "gene_type", "gene_biotype") if key in attributes), None)
        self.genes[attributes["ID"]] = self.gene_count
        row = (self.gene_count, accession, symbol, biotype, plain_contig(feature.contig), feature.start, feature.end)
        self.connection.execute("INSERT INTO gene VALUES (?, ?, ?, ?, ?, ?, ?)", row)

    def _add_transcript(self, feature: Feature, attributes: Dict[str, str], gene_id: int) -> None:
        self.transcript_count += 1
        name = re.sub(r"^(transcript:|rna-)", "", attributes["ID"])
        accession, version = split_accession(attributes.get("transcript_id", name))
        if version is None and attributes.get("version", "").isdecimal():
            version = int(attributes["version"])
        biotype = attributes.get("biotype") or attributes.get("transcript_type") or feature.type
        tags = attributes.get("tag", "").replace(" ", "_").split(",")
        rank = MANE_RANK if "MANE_Select" in tags else CANONICAL_RANK if "Ensembl_canonical" in tags else OTHER_RANK
        self.transcripts[attributes["ID"]] = self.transcript_count
        row = (self.transcript_count, gene_id, accession, version, biotype, feature.strand, feature.start, feature.end,
               rank)
        self.connection.execute("INSERT INTO transcript VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)

    def _flush(self, table: str) -> None:
        self.connection.executemany(f"INSERT OR IGNORE INTO {table} VALUES (?, ?, ?)", self.parts[table])
        self.parts[table].clear()

    def _add_part(self, feature: Feature, table: str) -> None:
        match = PARENT.search(feature.attributes)
        for parent in unquote(match[1]).split(",") if match else ():
            if parent in self.transcripts:
                self.parts[table].append((self.transcripts[parent], feature.start, feature.end))
        if len(self.parts[table]) >= BATCH_SIZE:
            self._flush(table)

    def add(self, feature: Feature) -> None:
        if feature.type in PART_TABLES:
            self._add_part(feature, PART_TABLES[feature.type])
            return
        attributes = _parse_attributes(feature.attributes)
        parent = attributes.get("Parent")
        if "ID" not in attributes:
            return
        if parent is None and "gene" in feature.type:
            self._add_gene(feature, attributes)
        elif parent in self.genes and feature.strand in ("+", "-"):
            self._add_transcript(feature, attributes, self.genes[parent])

    def finish(self) -> Tuple[int, int]:
        """The numbers of genes and transcripts that are left without those that have no exons."""
        for table in self.parts:
            self._flush(table)
        self.connection.commit()
        self.connection.executescript(FINISH)
        [gene_count] = self.connection.execute("SELECT COUNT(*) FROM gene").fetchone()
        [transcript_count] = self.connection.execute("SELECT COUNT(*) FROM transcript").fetchone()
        return gene_count, transcript_count


def _load(source: Path, build: GenomeBuild, target: Path) -> Tuple[int, int]:
    with closing(sqlite3.connect(target)) as connection:
        connection.executescript(TABLES)
        loader = _Loader(connection)
        for feature in _read_features(source, build):
            loader.add(feature)
        gene_count, transcript_count = loader.finish()
        if not transcript_count:
            message = "there are no transcripts with exons in this file"
            raise GeneModelError(message)
        meta = {"schema_version": str(GENE_SCHEMA_VERSION), "build": str(build), "source_name": source.name,
                "created": datetime.now(UTC).isoformat(timespec="seconds")}
        connection.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
        connection.commit()
        connection.executescript("ANALYZE;")
    return gene_count, transcript_count


def build_gene_models(source: Path, build: GenomeBuild, index_dir: Path) -> GeneBuildResult:
    """Replace the gene models of a build by those of a GFF3 file. Raise GeneModelError on failure."""
    target = gene_models_path(index_dir, build)
    start = time.monotonic()
    try:
        index_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".building-", dir=index_dir) as work_dir:
            path = Path(work_dir) / target.name
            gene_count, transcript_count = _load(source, build, path)
            path.replace(target)
    except GeneModelError as error:
        message = f"{source.name}: {error}"
        raise GeneModelError(message) from error
    except (OSError, EOFError, ValueError, zlib.error, sqlite3.Error) as error:
        message = f"{source.name}: cannot build the gene models: {error}"
        raise GeneModelError(message) from error
    return GeneBuildResult(target, gene_count, transcript_count, time.monotonic() - start)


# bases between a position and a feature, 0 if it is inside
DISTANCE = "MAX({table}.start - :pos, :pos - {table}.end, 0)"
FIND_SQL = ("SELECT t.id, g.symbol, g.accession, g.biotype, t.accession, t.version, t.biotype, t.rank, t.strand, "
            "t.start, t.end FROM transcript t JOIN gene g ON g.id = t.gene_id WHERE g.contig = :contig AND ")
BY_TRANSCRIPT = (f"{FIND_SQL} t.accession = :accession "
                 f"ORDER BY t.version IS NOT :version, {DISTANCE.format(table='t')}, t.id LIMIT 1")
CODING_LENGTH = "(SELECT TOTAL(c.end - c.start + 1) FROM coding c WHERE c.transcript_id = t.id)"
BY_GENE = (f"{FIND_SQL} (g.symbol = :gene OR g.accession = :gene_accession) "
           f"ORDER BY {DISTANCE.format(table='g')}, g.id, t.rank, {CODING_LENGTH} DESC, "
           "t.end - t.start DESC, t.id LIMIT 1")


def _read_parts(connection: sqlite3.Connection, table: str, transcript_id: int) -> List[Tuple[int, int]]:
    sql = f"SELECT start, end FROM {table} WHERE transcript_id = ? ORDER BY start"
    return connection.execute(sql, (transcript_id,)).fetchall()


def find_gene(connection: sqlite3.Connection, contig: str, pos: int, gene: Optional[str],
              transcript: Optional[str]) -> Optional[GeneModel]:
    """The transcript with this accession, if possible in the same version, else the best one of the gene."""
    accession, version = split_accession(transcript) if transcript else (None, None)
    values: Dict[str, Any] = {"contig": plain_contig(contig), "pos": pos, "accession": accession, "version": version,
                              "gene": gene, "gene_accession": split_accession(gene)[0] if gene else None}
    row = connection.execute(BY_TRANSCRIPT, values).fetchone() if accession else None
    is_by_gene = row is None
    if is_by_gene:
        row = connection.execute(BY_GENE, values).fetchone() if gene else None
    if row is None:
        return None
    transcript_id, symbol, gene_accession, biotype, found, found_version, found_biotype, rank, strand, start, end = row
    if is_by_gene:
        match = TranscriptMatch.GENE_ONLY
    elif version is None or found_version is None:
        match = TranscriptMatch.UNKNOWN_VERSION
    else:
        match = TranscriptMatch.SAME_VERSION if version == found_version else TranscriptMatch.OTHER_VERSION
    exons, coding = (_read_parts(connection, table, transcript_id) for table in ("exon", "coding"))
    return GeneModel(symbol, gene_accession, biotype, found, found_version, found_biotype, rank == MANE_RANK, match, strand,
                     start, end, exons, coding)


class GeneModels:
    """Looks up genes for the server. A new file is noticed at the next request."""

    def __init__(self, index_dir: Path) -> None:
        self.index_dir = index_dir

    def _connect(self, build: GenomeBuild) -> Optional[sqlite3.Connection]:
        """None if there are no gene models for the build."""
        path = gene_models_path(self.index_dir, build)
        for _ in range(OPEN_ATTEMPTS):
            identity = file_identity(path)
            if identity is None:
                return None
            connection = connect_to(path, identity)
            if connection is not None:
                return connection
        return None

    def fingerprint(self, build: GenomeBuild) -> str:
        """Changes whenever the gene models of a build are added, replaced or removed."""
        content = json.dumps(file_identity(gene_models_path(self.index_dir, build)))
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def look_up(self, build: GenomeBuild, contig: str, pos: int, gene: Optional[str],
                transcript: Optional[str]) -> GeneAnswer:
        """The gene of a variant, by the names that its VCF file gives to the gene and the transcript."""
        if gene is None and transcript is None:
            return GeneAnswer(GeneState.NO_GENE)
        if build == GenomeBuild.UNKNOWN:
            return GeneAnswer(GeneState.UNKNOWN_BUILD)
        if build == GenomeBuild.GRCH37 and contig.lower() == OTHER_MITOCHONDRION:
            return GeneAnswer(GeneState.OTHER_SEQUENCE)
        try:
            connection = self._connect(build)
            if connection is None:
                return GeneAnswer(GeneState.MISSING)
            with closing(connection):
                meta = dict(connection.execute("SELECT key, value FROM meta"))
                if meta.get("schema_version") != str(GENE_SCHEMA_VERSION):
                    return GeneAnswer(GeneState.UNUSABLE)
                found = find_gene(connection, contig, pos, gene, transcript)
        except sqlite3.Error:
            return GeneAnswer(GeneState.UNUSABLE)
        return GeneAnswer(GeneState.READY if found else GeneState.NOT_FOUND, meta["source_name"], found)
