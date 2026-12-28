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

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python tests/synthetic.py data/vcf     # write synthetic example datasets
uv run variant-ui list                        # list the datasets
uv run variant-ui index                       # build the indexes that the server reads
```

`index` skips files that have not changed. `--force` indexes them anyway, and `--only <base>` indexes a single dataset.
Records that cannot be shown are counted by type, and malformed ones are listed with their line numbers.

## Settings

| Environment variable            | Default      | Meaning                                    |
|---------------------------------|--------------|--------------------------------------------|
| `VARIANT_UI_VCF_DIR`            | `data/vcf`   | directory with the VCF files               |
| `VARIANT_UI_INDEX_DIR`          | `data/index` | directory for the indexes                  |
| `VARIANT_UI_MAX_VARIANT_LENGTH` | `10`         | longest variant shown, in nucleotides      |
