"""Server for the browser tests: python e2e/serve.py <port>. Writes synthetic datasets to build/e2e/<port>."""

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))

from synthetic import make_header, write_dataset, write_examples  # noqa: E402
from variant_ui import cli  # noqa: E402

DATA_DIR = ROOT / "build" / "e2e"
MANY_RECORDS = 20000


# position, REF, ALT and genotypes of two samples; the phase set has the same name on both chromosomes
PHASED = (("chr1", 1000, "A", "G", "0|1", "0/1"), ("chr1", 1100, "C", "T", "0|1", "0/0"),
          ("chr1", 1200, "GTA", "G", "1|0", "0/1"), ("chr2", 5000, "T", "C", "0|1", "1/1"))


def write_phased(directory: Path) -> None:
    """Phased variants, and one that is too long. The prioritized file is in reverse order, without the first one."""
    extra_lines = ['##FORMAT=<ID=PS,Number=1,Type=Integer,Description="Phase set">']
    lines = [f"{contig}\t{pos}\t.\t{ref}\t{alt}\t50\tPASS\tDP=60\tGT:DP:PS\t{first}:30:1000\t{second}:30:.\n"
             for contig, pos, ref, alt, first, second in PHASED]
    too_long = f"chr2\t6000\t.\tA{'C' * 30}\tA\t50\tPASS\tDP=60\tGT:DP:PS\t0/1:30:.\t0/1:30:.\n"
    header = make_header(samples=("CHILD", "MOTHER"), extra_lines=extra_lines)
    (directory / "phased.vcf").write_text(header + "".join(lines) + too_long, encoding="utf-8")
    (directory / "phased.prioritized.vcf").write_text(header + "".join(reversed(lines[1:])), encoding="utf-8")


def main(port: str) -> int:
    # a directory for each port, so that two servers can run at the same time
    directory = DATA_DIR / port
    shutil.rmtree(directory, ignore_errors=True)
    vcf_dir, index_dir = directory / "vcf", directory / "index"
    write_examples(vcf_dir)
    write_dataset(vcf_dir, "many", ("annotated",), count=MANY_RECORDS)
    write_phased(vcf_dir)
    os.environ["VARIANT_UI_VCF_DIR"] = str(vcf_dir)
    os.environ["VARIANT_UI_INDEX_DIR"] = str(index_dir)
    os.environ.setdefault("VARIANT_UI_UI_DIR", str(ROOT / "frontend" / "dist"))
    if cli.main(["index"]) != 0:
        return 1
    if cli.main(["genes", "--build", "GRCh38", str(vcf_dir / "gene_demo.gff3")]) != 0:
        return 1
    # written after indexing, so it stays without an index
    write_dataset(vcf_dir, "not_indexed", ("raw",))
    return cli.main(["serve", "--port", port])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
