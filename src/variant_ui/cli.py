"""Command line interface."""

import argparse
import logging
import sys
from functools import partial
from pathlib import Path
from typing import List, Optional, Sequence

from variant_ui.catalog import CatalogError, discover_datasets
from variant_ui.config import Settings, load_settings
from variant_ui.gene_models import GeneModelError, build_gene_models
from variant_ui.index_builder import BuildResult, IndexBuildError, build_index, index_path
from variant_ui.models import FLAVOR_PREFERENCE, Dataset, GenomeBuild

logger = logging.getLogger(__name__)

LIST_COLUMNS = ("DATASET", "TITLE", "FILES", "PREFERRED", "BUILD", "ANALYSIS", "SAMPLES")
MAX_SAMPLES_LISTED = 3


def _format_samples(dataset: Dataset) -> str:
    listed = [f"{name} ({role})" for name, role in dataset.sample_roles.items()]
    hidden = len(listed) - MAX_SAMPLES_LISTED
    text = ", ".join(listed[:MAX_SAMPLES_LISTED])
    return f"{text}, and {hidden} more" if hidden > 0 else text or "-"


def format_table(datasets: Sequence[Dataset]) -> str:
    rows: List[Sequence[str]] = [LIST_COLUMNS]
    for dataset in datasets:
        flavors = ", ".join(flavor for flavor in reversed(FLAVOR_PREFERENCE) if flavor in dataset.files)
        rows.append((dataset.base, dataset.title, flavors, dataset.preferred, dataset.build, dataset.analysis,
                     _format_samples(dataset)))
    widths = [max(len(cell) for cell in column) for column in zip(*rows)]
    lines = ["  ".join(f"{cell:<{width}}" for cell, width in zip(row, widths)).rstrip() for row in rows]
    return "\n".join(lines)


def list_command(settings: Settings, arguments: argparse.Namespace) -> int:
    datasets = discover_datasets(settings.vcf_dir)
    print(format_table(datasets) if datasets else f"No VCF files in {settings.vcf_dir}")
    return 0


def _print_result(name: str, result: BuildResult) -> None:
    if not result.is_built:
        print(f"{name}: unchanged")
        return
    skipped = ", ".join(f"{count} {kind}" for kind, count in result.skipped.items())
    print(f"{name}: {result.row_count} rows in {result.seconds:.2f} s, skipped: {skipped or 'none'}")
    for example in result.malformed:
        print(f"  malformed, {example}")
    hidden = result.skipped.get("malformed", 0) - len(result.malformed)
    if result.malformed and hidden > 0:
        print(f"  and {hidden} more malformed")


def index_command(settings: Settings, arguments: argparse.Namespace) -> int:
    """Index all datasets, or the chosen one. A file that fails does not stop the others."""
    datasets = discover_datasets(settings.vcf_dir)
    if arguments.only is not None:
        datasets = [dataset for dataset in datasets if dataset.base == arguments.only]
        if not datasets:
            message = f"there is no dataset '{arguments.only}' in {settings.vcf_dir}"
            raise ValueError(message)
    built = unchanged = failed = 0
    report = partial(print, flush=True)
    for dataset in datasets:
        for file in dataset.files.values():
            try:
                result = build_index(dataset, file, settings.index_dir, settings.max_variant_length, arguments.force,
                                     report)
            except IndexBuildError as error:
                failed += 1
                message = f"{file.path.name}: not indexed: {error}"
                logger.error(message)
                continue
            built += result.is_built
            unchanged += not result.is_built
            _print_result(file.path.name, result)
    print(f"{built} indexed, {unchanged} unchanged, {failed} failed")
    return 1 if failed else 0


def genes_command(settings: Settings, arguments: argparse.Namespace) -> int:
    result = build_gene_models(arguments.file, GenomeBuild(arguments.build), settings.index_dir)
    print(f"{result.path.name}: {result.gene_count} genes, {result.transcript_count} transcripts "
          f"in {result.seconds:.2f} s")
    return 0


def serve_command(settings: Settings, arguments: argparse.Namespace) -> int:
    # imported here, so that the other commands do not wait for the web framework to load
    import uvicorn
    from variant_ui.app import create_app
    datasets = discover_datasets(settings.vcf_dir)
    missing = [file.path.name for dataset in datasets for file in dataset.files.values()
               if not index_path(settings.index_dir, dataset.base, file.flavor).is_file()]
    print(f"{len(datasets)} datasets in {settings.vcf_dir}")
    if missing:
        print(f"not indexed yet, run 'variant-ui index': {', '.join(missing)}")
    uvicorn.run(create_app(settings), host=arguments.host, port=arguments.port, server_header=False)
    return 0


def _port(text: str) -> int:
    port = int(text)
    if not 0 < port < 65536:
        message = f"{port} is not between 1 and 65535"
        raise argparse.ArgumentTypeError(message)
    return port


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="variant-ui", description="Read-only teaching server for VCF files")
    commands = parser.add_subparsers(dest="command", required=True)
    list_help = "list the datasets in the VCF directory (VARIANT_UI_VCF_DIR)"
    list_parser = commands.add_parser("list", help=list_help, description=list_help)
    list_parser.set_defaults(run=list_command)
    index_help = "build the indexes that the server reads (in VARIANT_UI_INDEX_DIR)"
    index_parser = commands.add_parser("index", help=index_help, description=index_help)
    index_parser.add_argument("--force", action="store_true", help="also index files that have not changed")
    index_parser.add_argument("--only", metavar="BASE", help="index only the dataset with this base name")
    index_parser.set_defaults(run=index_command)
    genes_help = "build the gene models for the gene page, from an annotation file that you have downloaded"
    genes_parser = commands.add_parser("genes", help=genes_help, description=genes_help)
    known_builds = [str(build) for build in GenomeBuild if build != GenomeBuild.UNKNOWN]
    genes_parser.add_argument("--build", required=True, choices=known_builds, help="genome build of the file")
    genes_parser.add_argument("file", type=Path, help="GFF3 file from MANE or Ensembl, may be compressed (.gz)")
    genes_parser.set_defaults(run=genes_command)
    serve_help = "run the read-only server"
    serve_parser = commands.add_parser("serve", help=serve_help, description=serve_help)
    host_help = "address to listen on (default: %(default)s, reachable only from this computer)"
    serve_parser.add_argument("--host", default="127.0.0.1", help=host_help)
    serve_parser.add_argument("--port", type=_port, default=8000, help="port to listen on (default: %(default)s)")
    serve_parser.set_defaults(run=serve_command)
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", stream=sys.stderr)
    try:
        return arguments.run(load_settings(), arguments)
    except (CatalogError, GeneModelError, ValueError) as error:
        message = f"variant-ui: {error}"
        print(message, file=sys.stderr)
        return 1
