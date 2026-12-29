# Variant UI

A read-only teaching server for browsing VCF files. For teaching, not for clinical use.

## Datasets

A dataset is a base name with up to three files in one directory, each optionally compressed (`.vcf.gz`):

| File                    | Content                         |
|-------------------------|---------------------------------|
| `<base>.vcf`            | variants as called              |
| `<base>.annotated.vcf`  | the same variants, annotated    |
| `<base>.prioritized.vcf`| the same variants, prioritized  |

The genome build and the analysis type are detected from the VCF header. An optional `<base>.meta.toml` overrides them:

```toml
title = "Lung tumor, exome"
description = "Tumor with matched normal"
build = "GRCh38"                    # GRCh37, GRCh38 or unknown
analysis = "somatic_tumor_normal"   # germline, somatic_tumor_normal or somatic_tumor_only
tumor_sample = "PT1_T"
normal_sample = "PT1_N"
```

## Usage

Requires [uv](https://docs.astral.sh/uv/), and [Node.js](https://nodejs.org/) 24 or 26 to build the user interface.

```bash
uv sync
uv run python tests/synthetic.py data/vcf     # write synthetic example datasets
uv run variant-ui list                        # list the datasets
uv run variant-ui index                       # build the indexes that the server reads
(cd frontend && npm ci && npm run build)      # build the user interface
uv run variant-ui serve                       # run the server on http://127.0.0.1:8000
```

`index` skips files that have not changed. `--force` indexes them anyway, and `--only <base>` indexes a single dataset.
Records that cannot be shown are counted by type, and malformed ones are listed with their line numbers.

`serve` accepts connections only from the same computer, unless another address is given with `--host`. The port is set with
`--port`. New datasets and rebuilt indexes are noticed without a restart. The API is described in
[docs/dev/api.md](docs/dev/api.md).

## Developing the user interface

Run `uv run variant-ui serve`, and in `frontend/` `npm run dev`, which passes requests for `/api` on to port 8000, or to the
address in `VARIANT_UI_API`. The server lists the files of the built interface when it starts, so restart it after each build.

```bash
cd frontend
npm run check                                 # types
npm run test                                  # unit tests
npx playwright install firefox chromium       # once, the browsers for the next line
npx playwright test                           # builds the interface, and tests it under the real server
```

After a change of the sort order on the server, run `uv run python frontend/scripts/record_orders.py`. It records the
orders with which sorting in the browser is compared.

## Settings

| Environment variable            | Default      | Meaning                                    |
|---------------------------------|--------------|--------------------------------------------|
| `VARIANT_UI_VCF_DIR`            | `data/vcf`   | directory with the VCF files               |
| `VARIANT_UI_INDEX_DIR`          | `data/index` | directory for the indexes                  |
| `VARIANT_UI_MAX_VARIANT_LENGTH` | `10`         | longest variant shown, in nucleotides      |
| `VARIANT_UI_UI_DIR`             | `frontend/dist` | directory with the built user interface |
| `VARIANT_UI_CACHE_MB`           | `500`        | memory for filtered and sorted views, in MB |
| `VARIANT_UI_MAX_QUERIES`        | processor cores less one, 1 to 4 | searches running at the same time |
| `VARIANT_UI_MAX_WAITING`        | `8`          | searches waiting for their turn; more are refused |

In a container, the number of cores found may be that of the whole machine. Set `VARIANT_UI_MAX_QUERIES` there yourself, to
the number of cores the container may use, less one.

Indexing in the background, and advice for large files and busy servers, are described in
[docs/admin/large_files_and_load.md](docs/admin/large_files_and_load.md).
