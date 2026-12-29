"""Record how the server sorts, for src/lib/table/sorting.test.ts: uv run python frontend/scripts/record_orders.py

Run it again when the sort columns or the order of the server change. The data is synthetic, with missing values, equal
positions, and names that UTF-16 would sort differently.
"""

import json
import random
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from synthetic import write_dataset  # noqa: E402
from variant_ui.app import create_app  # noqa: E402
from variant_ui.catalog import discover_datasets  # noqa: E402
from variant_ui.config import Settings  # noqa: E402
from variant_ui.index_builder import build_index  # noqa: E402
from variant_ui.sort_orders import SortColumn  # noqa: E402

OUTPUT = ROOT / "frontend" / "src" / "lib" / "table" / "fixtures" / "orders.json"
FLAVORS = ("annotated", "prioritized")
EXTRA_LINES = ('##FILTER=<ID=q10,Description="Low quality">',
               '##INFO=<ID=nhomalt,Number=A,Type=Integer,Description="Homozygotes">')
# lower case, a letter beyond ASCII, one from the end of the first Unicode plane, and one from beyond it
GENE_NAMES: Dict[str, str] = {"FAKE1|": "fake1|", "FAKE2|": "\u00c9FAKE|", "FAKE3|": "\uff21FAKE|",
                              "FAKE4|": "\U0001d504FAKE|"}
RECORDS = 90


def vary(path: Path) -> None:
    """Add missing values, failed filters, homozygotes, equal positions and unusual gene names to a VCF."""
    rng = random.Random(7)
    lines, last_contig, last_pos = [], "", ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            lines.append(line)
            continue
        fields = line.split("\t")
        if fields[0] == last_contig and rng.random() < 0.4:
            fields[1] = last_pos
        last_contig, last_pos = fields[0], fields[1]
        fields[5] = rng.choice([fields[5], fields[5], "50", "."])
        fields[6] = rng.choice(["PASS", "PASS", "q10", "."])
        for name, replacement in GENE_NAMES.items():
            fields[7] = fields[7].replace(name, replacement)
        if rng.random() < 0.5:
            fields[7] += f";nhomalt={','.join(str(rng.randint(0, 12)) for _ in fields[4].split(','))}"
        if rng.random() < 0.2:
            fields[7] = fields[7].split(";CSQ=")[0]
        if rng.random() < 0.2:
            # with a single sample, the depth would be taken from INFO instead
            fields[7], fields[9] = re.sub(r"\bDP=\d+", "DP=.", fields[7]), "./.:.:.:."
        lines.append("\t".join(fields))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def record(client: TestClient, flavor: str) -> Dict[str, Any]:
    def read(**parameters: Any) -> Dict[str, Any]:
        response = client.get(f"/api/datasets/x/{flavor}/rows", params={"limit": 500, **parameters})
        response.raise_for_status()
        return response.json()

    page = read()
    orders: List[Dict[str, Any]] = []
    for column in SortColumn:
        for descending in (False, True):
            ids = [row[0] for row in read(sort=column.value, descending=descending)["rows"]]
            orders.append({"sort": {"column": column.value, "descending": descending}, "ids": ids})
    return {"columns": page["columns"], "rows": page["rows"], "orders": orders}


def main() -> None:
    with TemporaryDirectory() as directory:
        settings = Settings(Path(directory) / "vcf", Path(directory) / "index", ui_dir=Path(directory) / "ui")
        settings.vcf_dir.mkdir()
        for path in write_dataset(settings.vcf_dir, "x", FLAVORS, extra_lines=EXTRA_LINES, count=RECORDS):
            vary(path)
        for dataset in discover_datasets(settings.vcf_dir):
            for file in dataset.files.values():
                build_index(dataset, file, settings.index_dir, settings.max_variant_length, False, lambda text: None)
        with TestClient(create_app(settings)) as client:
            result = {flavor: record(client, flavor) for flavor in FLAVORS}
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{OUTPUT}: {', '.join(f'{len(page["rows"])} {flavor} rows' for flavor, page in result.items())}")


if __name__ == "__main__":
    main()
