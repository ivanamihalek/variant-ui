# Index schema

Schema version: **2** (`SCHEMA_VERSION` in `src/variant_ui/index_builder.py`). Increase it whenever a table, or the
meaning of its contents, changes. Indexes of another version are then built again by `variant-ui index`.

There is one SQLite file per VCF file: `<index directory>/<base>.<flavor>.sqlite`, for example
`tumor_only.prioritized.sqlite`. Use `index_path()` for the name. The three flavors of a dataset are independent. The
gene models, `genes.<build>.sqlite` in the same directory, have a schema of their own in `gene_models.py`.

## Tables

**`meta(key, value)`**: all values are text, or NULL.

| Key                                              | Value                                                                |
|--------------------------------------------------|----------------------------------------------------------------------|
| `schema_version`                                 | version of this schema                                               |
| `base`, `flavor`                                 | dataset name; `raw`, `annotated` or `prioritized`                    |
| `build`                                          | build of this file: `GRCh37`, `GRCh38` or `unknown`                  |
| `analysis`                                       | `germline`, `somatic_tumor_normal` or `somatic_tumor_only`           |
| `max_variant_length`                             | size limit used                                                      |
| `source_name`, `source_size`, `source_mtime_ns`  | the VCF file: name, bytes, modification time in nanoseconds          |
| `row_count`                                      | number of rows in `variant`                                          |
| `annotation_source`                              | `VEP`, `SnpEff` or NULL                                              |
| `columns_with_data`                              | JSON list of the `variant` and `call` columns that are not all NULL  |
| `malformed_examples`                             | JSON list with the line numbers of the first five malformed records  |
| `created`                                        | time of indexing, UTC                                                |

**`contig(id, name, length, sort_order)`**: names as in the VCF, with or without `chr`. `sort_order` gives genomic order:
1 to 22, X, Y, MT, then all others in header order. It has gaps.

**`variant`**: one row per ALT allele. `id` runs from 1 to `row_count` without gaps, in display order: genomic for raw and
annotated files, file order for prioritized ones. An unfiltered page is thus a range of ids.

| Column                          | Meaning                                                                               |
|---------------------------------|---------------------------------------------------------------------------------------|
| `contig_id`, `pos`, `ref`, `alt`| as in the VCF, not trimmed; `alt` is this row's allele only                           |
| `type`                          | `snv`, `mnv`, `insertion`, `deletion` or `delins`                                     |
| `size`                          | longer of REF and ALT without their shared prefix and suffix                          |
| `qual`                          | QUAL                                                                                  |
| `filter`                        | `PASS`, or the failed filters joined by `;`; NULL if filters were not applied         |
| `gene`                          | symbol, else gene id                                                                  |
| `transcript`                    | with its version if the file has it                                                   |
| `cds_change`, `protein_change`  | HGVS without the accession, such as `c.15A>G`                                         |
| `consequence`                   | Sequence Ontology terms, joined by `&`                                                |
| `impact`                        | `HIGH`, `MODERATE`, `LOW` or `MODIFIER`                                               |
| `protein_accession`             | UniProt accession, without version (VEP only)                                         |
| `gnomad_af`, `gnomad_hom`       | allele frequency and number of homozygotes, by the names in `field_map.toml`          |
| `phenotypes`                    | at most three, joined by `; `                                                         |

**`sample(idx, name, role)`**: `idx` starts at 0, in VCF column order. `role` is `germline`, `tumor` or `normal`, or NULL if
the tumor cannot be told from the normal.

**`call`**: one row per variant and sample, primary key `(variant_id, sample_idx)`, without rowid.

| Column                   | Meaning                                                                                      |
|--------------------------|----------------------------------------------------------------------------------------------|
| `genotype`               | as in the VCF; at a multi-allelic site the numbers refer to all of its ALT alleles           |
| `depth`                  | FORMAT `DP`, else the sum of `AD`, else INFO `DP` if there is only one sample                |
| `ref_depth`, `alt_depth` | from `AD`, for this allele                                                                   |
| `vaf`                    | FORMAT `AF`, else `alt_depth` divided by the sum of `AD`                                     |
| `genotype_quality`       | `GQ`                                                                                         |
| `phase_set`              | `PS` of a phased genotype, else `PID` if `PGT` is phased                                     |
| `haplotype`              | `0\|1` or `1\|0`, where 1 stands for this row's allele; NULL unless it is on one of two copies |

- A phased genotype without a set identifier has a `haplotype` and no `phase_set`.
- `PS` values are often positions, so they are unique only within a contig.

**`skipped(type, count)`**: what is not in `variant`. `long_indel` (any change over the size limit), `symbolic`, `breakend`,
`spanning_deletion` (`*`) and `reference` count alleles. `malformed` counts records, and alleles with invalid letters.

**`stored_order(column_name, sample_idx, descending, block, ids)`**: the order of the whole table for each sort column of the
API, in both directions, so that sorting costs no more than reading a page. Written and read by `sort_orders.py`.

- `ids` are the ids of all rows in this order, as unsigned 4-byte little-endian integers. They are cut into blocks of 4096,
  numbered from 0; the last one may be shorter. A change of `BLOCK_SIZE` needs a new schema version.
- `sample_idx` is -1, except for the columns of `call`, which have an order for every sample. If the file has no samples,
  these have one order, also with -1.
- Missing values are last in both directions, and equal ones are in the order of ids. Descending is therefore not ascending
  reversed. `impact` is sorted by severity.
- An order that equals the order of ids has a single row, with block -1 and NULL for `ids`. This is the case for ascending
  position in raw and annotated files, and for columns with no data or with only one value. An order without any rows, or
  with a missing block, is an error.

## SQL indexes

`variant (contig_id, pos)`, `variant (gene)`, and `call (phase_set)` where it is not NULL. The filters by `qual` and
`gnomad_af` scan the table: with SQL indexes on these columns, SQLite did not use them, and the times were the same.

## How an index is built

- `vcf_feed.py` streams the file in a process of its own and replaces the lines that would crash cyvcf2.
- Rows are inserted in file order. If a raw or annotated file turns out not to be in genomic order, the rows are copied
  to a second file in sorted order. This needs disk space for both.
- The sort orders come last. Values are grouped in memory; a column with over a million different values, and the position
  in a prioritized file, are sorted by SQLite on disk instead.
- All this happens in a temporary directory inside the index directory. The result is renamed into place at the end.
- An index is built again if anything in the `schema_version` to `source_mtime_ns` rows of the `meta` table above has
  changed, or a sample role. A change of `field_map.toml` is not noticed: use `--force`.

## Measurements

**Schema version 2**, measured with one synthetic annotated file of 4.90 million records (692.36 MB) and two samples:

| Rows    | Index      | Stored orders | Time     | of which the orders | Peak memory |
|---------|------------|---------------|----------|---------------------|-------------|
| 5047681 | 1683.67 MB | 729.88 MB     | 709.86 s | 108.96 s            | 242 MB      |

An order takes 20.19 MB per column and direction. The orders of the `variant` columns take 302.86 MB, and those of each sample
201.91 MB. In this file all rows have the filter `PASS`, and there are no homozygote counts, so these two columns take no
space; with data they would add up to 80.76 MB. Real files with more different values may take longer to sort: five million
rows with a million different values took 10 to 15 s per column.

**Schema version 1**, without the stored orders and with two more SQL indexes. Synthetic annotated files with one sample
and one short CSQ entry per allele, on an Intel i7-2600K (2011). Time and memory were measured with the four runs going
at the same time. Memory is the peak of the indexing process, without the small process that feeds it.

| Records            | Rows   | VCF       | Index     | Time    | Peak memory |
|--------------------|--------|-----------|-----------|---------|-------------|
| 50,000             | 51480  | 6.28 MB   | 9.18 MB   | 7.17 s  | 54.05 MB    |
| 200,000            | 206064 | 25.12 MB  | 37.11 MB  | 24.52 s | 67.36 MB    |
| 200,000, shuffled  | 206064 | 25.12 MB  | 37.11 MB  | 26.14 s | 70.76 MB    |
| 800,000            | 823995 | 100.46 MB | 148.73 MB | 86.68 s | 77.17 MB    |

Reading alone stays at 36 MB; the rest is mostly SQLite's cache, limited to 16 MB, and its sorting. Real annotation, with many
transcripts per variant, will take longer; this has not been measured.
