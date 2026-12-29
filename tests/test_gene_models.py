import gzip
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
from fastapi.testclient import TestClient

from synthetic import write_gene_models, write_vcf
from variant_ui import cli
from variant_ui.app import create_app
from variant_ui.catalog import discover_datasets
from variant_ui.config import Settings
from variant_ui.gene_models import (GeneModelError, GeneModels, GeneState, TranscriptMatch, build_gene_models,
                                    gene_models_path, split_accession)
from variant_ui.index_builder import build_index
from variant_ui.models import GenomeBuild

BUILD = GenomeBuild.GRCH38
URL = "/api/datasets/gene_demo/annotated/variants"

# the two forms in which MANE is distributed, shortened; the lines are as long as they are in such files
MANE_ENSEMBL = """##gff-version 3
##sequence-region\tchr1\t1\t248956422
chr1\thavana\tgene\t100\t900\t.\t-\t.\tID=ENSG00000000001.7;gene_id=ENSG00000000001.7;gene_type=protein_coding;gene_name=FAKE1
chr1\thavana\ttranscript\t100\t900\t.\t-\t.\tID=ENST00000000001.4;Parent=ENSG00000000001.7;transcript_id=ENST00000000001.4;tag=MANE_Select
chr1\thavana\texon\t800\t900\t.\t-\t.\tID=exon:ENST00000000001.4:1;Parent=ENST00000000001.4
chr1\thavana\tCDS\t800\t850\t.\t-\t0\tID=CDS:ENST00000000001.4;Parent=ENST00000000001.4
chr1\thavana\tstart_codon\t848\t850\t.\t-\t0\tID=start_codon:ENST00000000001.4;Parent=ENST00000000001.4
chr1\thavana\texon\t100\t300\t.\t-\t.\tID=exon:ENST00000000001.4:2;Parent=ENST00000000001.4
"""
MANE_REFSEQ = """##gff-version 3
#!genome-build GRCh38.p14
chr1\tBestRefSeq\tgene\t100\t900\t.\t-\t.\tID=gene-FAKE1;Name=FAKE1;gene=FAKE1;gene_biotype=protein_coding
chr1\tBestRefSeq\tmRNA\t100\t900\t.\t-\t.\tID=rna-NM_000001.4;Parent=gene-FAKE1;Name=NM_000001.4;tag=MANE Select;transcript_id=NM_000001.4
chr1\tBestRefSeq\texon\t800\t900\t.\t-\t.\tID=exon-NM_000001.4-1;Parent=rna-NM_000001.4
chr1\tBestRefSeq\texon\t100\t300\t.\t-\t.\tID=exon-NM_000001.4-2;Parent=rna-NM_000001.4
chr1\tBestRefSeq\tCDS\t800\t850\t.\t-\t0\tID=cds-NP_000001.1;Parent=rna-NM_000001.4
"""


def transcript_lines(gene: str, contig: str, start: int, transcripts: Dict[str, str]) -> str:
    """A gene with one exon per transcript, each of 100 bases. The values are more attributes of the transcripts."""
    lines = [f"{contig}\tx\tgene\t{start}\t{start + 99}\t.\t+\t.\tID=gene:{gene}@{start};Name={gene}"]
    for name, more in transcripts.items():
        lines += [f"{contig}\tx\tmRNA\t{start}\t{start + 99}\t.\t+\t.\t"
                  f"ID=transcript:{name}@{start};Parent=gene:{gene}@{start};transcript_id={name};{more}",
                  f"{contig}\tx\texon\t{start}\t{start + 99}\t.\t+\t.\tParent=transcript:{name}@{start}"]
    return "\n".join(lines) + "\n"


@pytest.fixture
def models(tmp_path: Path) -> GeneModels:
    build_gene_models(write_gene_models(tmp_path / "genes.gff3"), BUILD, tmp_path / "index")
    return GeneModels(tmp_path / "index")


def build_text(tmp_path: Path, text: str) -> GeneModels:
    source = tmp_path / "text.gff3"
    source.write_text(text, encoding="utf-8")
    build_gene_models(source, BUILD, tmp_path / "index")
    return GeneModels(tmp_path / "index")


def test_forward_strand(models: GeneModels) -> None:
    answer = models.look_up(BUILD, "chr1", 1002077, "FAKE51", "ENST00000000051.2")
    gene = answer.gene
    assert (answer.state, answer.source) == (GeneState.READY, "genes.gff3")
    assert (gene.symbol, gene.accession, gene.strand) == ("FAKE51", "ENSG00000000051", "+")
    assert (gene.start, gene.end) == (1000001, 1025800)
    assert (gene.transcript, gene.transcript_version) == ("ENST00000000051", 2)
    assert gene.match == TranscriptMatch.SAME_VERSION
    assert gene.is_mane_select
    assert gene.exons == [(1000001, 1000300), (1002001, 1002150), (1010001, 1010120), (1025001, 1025800)]
    assert gene.coding == [(1000201, 1000300), (1002001, 1002150), (1010001, 1010120), (1025001, 1025200)]


def test_reverse_strand(models: GeneModels) -> None:
    gene = models.look_up(BUILD, "1", 1108050, "FAKE52", "ENST00000000052.3").gene
    assert gene.strand == "-"
    # in genomic order, though the file has them in the direction of the gene
    assert gene.exons == [(1100001, 1100500), (1103001, 1103100), (1108001, 1108200)]
    assert gene.coding == [(1100301, 1100500), (1103001, 1103100), (1108001, 1108090)]


def test_noncoding_gene(models: GeneModels) -> None:
    gene = models.look_up(BUILD, "chr2", 500450, "FAKE53", "ENST00000000053").gene
    assert (gene.biotype, gene.exons, gene.coding) == ("lncRNA", [(500001, 500900)], [])


@pytest.mark.parametrize("name, transcript, match", [
    ("FAKE51", "ENST00000000051.2", "same_version"), ("FAKE51", "ENST00000000051.9", "other_version"),
    ("FAKE51", "ENST00000000051", "unknown_version"), ("OLDNAME", "ENST00000000051.2", "same_version"),
    (None, "ENST00000000051.2", "same_version"), ("FAKE51", "NM_000051.2", "gene_only"), ("fake51", None, "gene_only"),
    ("ENSG00000000051.4", None, "gene_only"), ("FAKE99", "ENST00000000099.1", None)])
def test_matching(models: GeneModels, name: Optional[str], transcript: Optional[str], match: Optional[str]) -> None:
    answer = models.look_up(BUILD, "chr1", 1002077, name, transcript)
    if match is None:
        assert (answer.state, answer.gene) == (GeneState.NOT_FOUND, None)
    else:
        assert (answer.gene.symbol, answer.gene.match) == ("FAKE51", match)


def test_version_is_preferred(tmp_path: Path) -> None:
    text = transcript_lines("A", "1", 100, {"T1.1": ""}) + transcript_lines("A", "1", 5000, {"T1.2": ""})
    models = build_text(tmp_path, text)
    assert models.look_up(BUILD, "1", 100, "A", "T1.2").gene.start == 5000
    assert models.look_up(BUILD, "1", 100, "A", "T1.3").gene.start == 100


def test_best_transcript_of_the_nearest_gene(tmp_path: Path) -> None:
    transcripts = {"T1": "", "T2": "tag=Ensembl_canonical", "T3": "tag=basic,MANE_Select"}
    text = (transcript_lines("A", "1", 100, {"T0": "tag=MANE_Select"}) + transcript_lines("A", "1", 9000, transcripts)
            + transcript_lines("A", "X", 9000, {"T9": ""}))
    models = build_text(tmp_path, text)
    assert models.look_up(BUILD, "chr1", 8900, "A", None).gene.transcript == "T3"
    assert models.look_up(BUILD, "chrX", 1, "A", None).gene.transcript == "T9"
    # the same name on another chromosome is not the gene of this variant
    assert models.look_up(BUILD, "chr2", 9000, "A", "T1").state == GeneState.NOT_FOUND


@pytest.mark.parametrize("text, transcript", [(MANE_ENSEMBL, "ENST00000000001"), (MANE_REFSEQ, "NM_000001")])
def test_mane_files(tmp_path: Path, text: str, transcript: str) -> None:
    gene = build_text(tmp_path, text).look_up(BUILD, "chr1", 820, "FAKE1", f"{transcript}.4").gene
    assert (gene.transcript, gene.transcript_version, gene.is_mane_select) == (transcript, 4, True)
    assert (gene.symbol, gene.biotype, gene.strand) == ("FAKE1", "protein_coding", "-")
    assert (gene.exons, gene.coding) == ([(100, 300), (800, 900)], [(800, 850)])


def test_split_accession() -> None:
    assert split_accession("ENST00000381192.10_PAR_Y") == ("ENST00000381192", 10)
    assert split_accession("NM_000546.6") == ("NM_000546", 6)
    assert split_accession("rna-x") == ("rna-x", None)


def test_other_states(models: GeneModels, tmp_path: Path) -> None:
    def state(build: GenomeBuild, contig: str = "chr1", gene: Optional[str] = "FAKE51") -> GeneState:
        return models.look_up(build, contig, 1002077, gene, None).state

    assert state(BUILD, gene=None) == GeneState.NO_GENE
    assert state(GenomeBuild.UNKNOWN) == GeneState.UNKNOWN_BUILD
    assert state(GenomeBuild.GRCH37) == GeneState.MISSING
    assert state(GenomeBuild.GRCH37, "chrM") == GeneState.OTHER_SEQUENCE
    path = gene_models_path(tmp_path / "index", BUILD)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("UPDATE meta SET value = '0' WHERE key = 'schema_version'")
        connection.commit()
    assert state(BUILD) == GeneState.UNUSABLE
    path.write_bytes(b"this is not a database" * 100)
    assert state(BUILD) == GeneState.UNUSABLE


@pytest.mark.parametrize("text, problem", [
    ("#!genome-build GRCh37.p13\n", "for GRCh37, not for GRCh38"),
    ("##sequence-region   1 1 249250621\n", "for GRCh37, not for GRCh38"), ("##gff-version 3\n", "no transcripts"),
    ("1\tx\tgene\n", "line 1 is not GFF3"), ("1\tx\tgene\ta\t9\t.\t+\t.\tID=x\n", "line 1 is not GFF3")])
def test_refused_files(models: GeneModels, tmp_path: Path, text: str, problem: str) -> None:
    path = gene_models_path(tmp_path / "index", BUILD)
    before = path.read_bytes()
    with pytest.raises(GeneModelError, match=problem):
        build_text(tmp_path, text)
    assert path.read_bytes() == before
    assert list(path.parent.iterdir()) == [path]


def test_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setenv("VARIANT_UI_INDEX_DIR", str(tmp_path / "index"))
    source = tmp_path / "genes.gff3.gz"
    source.write_bytes(gzip.compress(write_gene_models(tmp_path / "genes.gff3").read_bytes()))
    assert cli.main(["genes", "--build", "GRCh38", str(source)]) == 0
    assert "genes.GRCh38.sqlite: 3 genes, 3 transcripts" in capsys.readouterr().out
    assert cli.main(["genes", "--build", "GRCh37", str(source)]) == 1
    assert "for GRCh38, not for GRCh37" in capsys.readouterr().err
    assert cli.main(["genes", "--build", "GRCh38", str(tmp_path / "absent.gff3")]) == 1
    source.write_bytes(source.read_bytes()[:200])
    assert cli.main(["genes", "--build", "GRCh38", str(source)]) == 1


def test_api(example_dir: Path, tmp_path: Path) -> None:
    settings = Settings(example_dir, tmp_path / "index", ui_dir=tmp_path / "ui")
    write_vcf(example_dir / "plain.vcf")
    for dataset in discover_datasets(example_dir):
        for file in dataset.files.values():
            build_index(dataset, file, settings.index_dir, 10, report=lambda text: None)
    client = TestClient(create_app(settings))

    def get(path: str) -> Dict[str, Any]:
        response = client.get(path)
        assert response.status_code == 200, response.text
        return response.json()

    missing = client.get(f"{URL}/3/gene")
    assert (missing.json()["state"], missing.json()["gene"], missing.json()["build"]) == ("missing", None, "GRCh38")
    build_gene_models(example_dir / "gene_demo.gff3", BUILD, settings.index_dir)
    # new gene models are noticed at once, also by a browser that has stored the previous answer
    headers = {"If-None-Match": missing.headers["etag"]}
    found = client.get(f"{URL}/3/gene", headers=headers)
    assert (found.status_code, found.json()["state"], found.json()["source"]) == (200, "ready", "gene_demo.gff3")
    assert found.json()["gene"]["exons"][0] == [1000001, 1000300]
    headers = {"If-None-Match": found.headers["etag"]}
    assert client.get(f"{URL}/3/gene", headers=headers).status_code == 304
    assert get(f"{URL}/8/gene")["gene"]["match"] == "other_version"
    assert get(f"{URL}/10/gene")["state"] == "not_found"
    assert get("/api/datasets/plain/raw/variants/1/gene")["state"] == "no_gene"
    assert client.get(f"{URL}/99/gene").status_code == 404
