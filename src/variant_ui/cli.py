"""Command line interface."""

import argparse
import logging
import sys
from typing import List, Optional, Sequence

from variant_ui.catalog import CatalogError, discover_datasets
from variant_ui.config import Settings, load_settings
from variant_ui.models import FLAVOR_PREFERENCE, Dataset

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


def list_command(settings: Settings) -> int:
    datasets = discover_datasets(settings.vcf_dir)
    print(format_table(datasets) if datasets else f"No VCF files in {settings.vcf_dir}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="variant-ui", description="Read-only teaching server for VCF files")
    commands = parser.add_subparsers(dest="command", required=True)
    list_help = "list the datasets in the VCF directory (VARIANT_UI_VCF_DIR)"
    list_parser = commands.add_parser("list", help=list_help, description=list_help)
    list_parser.set_defaults(run=list_command)
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", stream=sys.stderr)
    try:
        return arguments.run(load_settings())
    except (CatalogError, ValueError) as error:
        message = f"variant-ui: {error}"
        print(message, file=sys.stderr)
        return 1
