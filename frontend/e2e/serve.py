"""Server for the browser tests: python e2e/serve.py <port>. Writes synthetic datasets to build/e2e/<port>."""

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))

from synthetic import write_dataset, write_examples  # noqa: E402
from variant_ui import cli  # noqa: E402

DATA_DIR = ROOT / "build" / "e2e"
MANY_RECORDS = 20000


def main(port: str) -> int:
    # a directory for each port, so that two servers can run at the same time
    directory = DATA_DIR / port
    shutil.rmtree(directory, ignore_errors=True)
    vcf_dir, index_dir = directory / "vcf", directory / "index"
    write_examples(vcf_dir)
    write_dataset(vcf_dir, "many", ("annotated",), count=MANY_RECORDS)
    os.environ["VARIANT_UI_VCF_DIR"] = str(vcf_dir)
    os.environ["VARIANT_UI_INDEX_DIR"] = str(index_dir)
    os.environ.setdefault("VARIANT_UI_UI_DIR", str(ROOT / "frontend" / "dist"))
    if cli.main(["index"]) != 0:
        return 1
    # written after indexing, so it stays without an index
    write_dataset(vcf_dir, "not_indexed", ("raw",))
    return cli.main(["serve", "--port", port])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
