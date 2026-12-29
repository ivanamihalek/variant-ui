# API

Read-only JSON API of `variant-ui serve`. The routes are in `src/variant_ui/api.py`. The examples come from the synthetic
datasets written by `tests/synthetic.py`; long ones are shortened with `...`.

| Route                                           | Returns                                                       |
|-------------------------------------------------|---------------------------------------------------------------|
| `/api/health`                                   | that the server is running                                    |
| `/api/datasets`                                 | all datasets, with the state of their indexes                 |
| `/api/datasets/{base}/{flavor}`                 | one file: row count, samples, columns with data, skipped counts |
| `/api/datasets/{base}/{flavor}/rows`            | one page of the table, filtered and sorted                    |
| `/api/datasets/{base}/{flavor}/variants/{id}`   | one variant with the calls of all samples                     |
| `/api/datasets/{base}/{flavor}/variants/{id}/gene` | the transcript of a variant, with its exons                |

`{flavor}` is `raw`, `annotated` or `prioritized`. Encode `{base}` for use in a URL, as it can be any file name.

## Common rules

- Only GET and HEAD are answered; everything else gives 405.
- Missing values are `null`. Numbers are not rounded; that is up to the client.
- `fingerprint` identifies one build of an index. If it changes between two pages, the table was rebuilt: discard the old
  pages, as ids and row count may be different.
- `is_stale` is true if the VCF file, its `.meta.toml` or the size limit has changed since indexing, or the VCF is gone.
  The data can still be used, but the user should be told.
- Except for `/api/health`, successful responses have an `ETag`. Browsers send it back by themselves, and get 304 without
  content if nothing has changed. Responses are compressed with gzip.
- New datasets are noticed within 2 seconds, and rebuilt indexes at once.

**Errors** all have the form `{"detail": "text that can be shown to the user"}`.

| Status | Meaning                                                                                              |
|--------|------------------------------------------------------------------------------------------------------|
| 404    | no such dataset, flavor, variant or route                                                            |
| 405    | not GET or HEAD                                                                                      |
| 409    | the index is missing, unreadable, or of another schema version; the text gives the command to run    |
| 422    | a parameter is wrong or unknown; the text starts with its name                                       |
| 503    | too many searches at once, or the dataset directory cannot be read; the first has `Retry-After`      |

```json
{"detail": "limit: Input should be less than or equal to 500"}
```

## `/api/health`

```json
{"status": "ok"}
```

## `/api/datasets`

`flavors` lists the available files, the most preferred one first. `unprioritized` is what to show when prioritization is
switched off, or `null` if there is only a prioritized file. `index` is one of:

- `ready`
- `stale`: usable, see `is_stale` above
- `missing`: not indexed yet
- `incompatible`: made for another schema version, or damaged; it has to be built again

`fingerprint` is `null` for the last two.

```json
{"datasets": [
  {"base": "tumor_normal", "title": "Tumor with matched normal", "description": "Synthetic Mutect2-style calls",
   "build": "GRCh38", "analysis": "somatic_tumor_normal",
   "flavors": [
     {"flavor": "annotated", "build": "GRCh38", "index": "ready", "fingerprint": "5dff58e71bb860eb"},
     {"flavor": "raw", "build": "GRCh38", "index": "ready", "fingerprint": "2f4b5681f16950f7"}],
   "preferred": "annotated", "unprioritized": "annotated"},
  ...]}
```

## `/api/datasets/{base}/{flavor}`

`columns_with_data` are the columns that are not empty throughout. `default_sample` is the first tumor sample, else the
first sample, and `null` if there are none. The kinds of skipped records are explained in [index_schema.md](index_schema.md).

`/api/datasets/tumor_only/prioritized`

```json
{"base": "tumor_only", "flavor": "prioritized", "build": "GRCh37", "analysis": "somatic_tumor_only",
 "fingerprint": "0fe2994ee6c2078e", "is_stale": false, "row_count": 52,
 "samples": [{"name": "PT2_T", "role": "tumor"}], "default_sample": "PT2_T",
 "columns_with_data": ["pos", "ref", "alt", "type", "size", "qual", "filter", "gene", ...],
 "annotation_source": "VEP", "max_variant_length": 10, "skipped": {}, "created": "2026-12-28T20:47:03+00:00"}
```

## `/api/datasets/{base}/{flavor}/rows`

Always send the complete query. The server keeps nothing between requests that the client has to know about.

| Parameter            | Default | Meaning                                                                             |
|----------------------|---------|-------------------------------------------------------------------------------------|
| `offset`             | 0       | rows to skip; past the end gives no rows, but still the `total`                     |
| `limit`              | 100     | 1 to 500                                                                            |
| `sort`               |         | see below; without it, the order of the file (see [index_schema.md](index_schema.md)) |
| `descending`         | false   |                                                                                     |
| `sample`             | `default_sample` | the sample whose calls are shown, filtered and sorted                      |
| `gene`               |         | the whole symbol, in upper or lower case                                            |
| `region`             |         | `chr7`, `chr7:55000000` or `chr7:55,000,000-55,200,000`; `chr` is optional          |
| `impact`             |         | `HIGH`, `MODERATE`, `LOW` or `MODIFIER`; repeat it for several                      |
| `type`               |         | `snv`, `mnv`, `insertion`, `deletion` or `delins`; repeat it for several            |
| `pass_only`          | false   | only rows with the filter `PASS`                                                    |
| `min_depth`          |         | depth of the sample                                                                 |
| `min_quality`        |         | QUAL                                                                                |
| `min_vaf`            |         | VAF of the sample, 0 to 1                                                           |
| `max_gnomad_af`      |         | 0 to 1                                                                              |
| `include_missing_af` | true    | with `max_gnomad_af`: keep variants without a frequency, which may be the rarest    |
| `phase_set`          |         | phase set of the sample; add `region`, as the same name may occur on several contigs |

- Sort columns: `position`, `type`, `size`, `qual`, `filter`, `gene`, `consequence`, `impact`, `gnomad_af`, `gnomad_hom`,
  `genotype`, `depth`, `alt_depth`, `vaf`, `genotype_quality`.
- `impact` is sorted by severity, so descending starts with `HIGH`. Equal values are in the order of `id`, and missing ones
  come last, both ascending and descending.
- A region selects by the position in the VCF, `pos`. A deletion that starts before the region is not included.
- A minimum, even of 0, leaves out rows without a value.
- `normal_depth` and `normal_vaf` are those of the first normal sample, whichever `sample` is chosen. They are `null` if
  there is no sample with the role `normal`. They cannot be sorted or filtered.
- `total` is the number of matching rows. The order of `columns` is the same for all rows, but look the names up rather
  than relying on it.

`/api/datasets/tumor_only/prioritized/rows?limit=2&sort=vaf&descending=true&impact=HIGH`

```json
{"fingerprint": "0fe2994ee6c2078e", "is_stale": false, "total": 9, "offset": 0, "sample": "PT2_T",
 "columns": ["id", "contig", "pos", "ref", "alt", "type", "size", "qual", "filter", "gene", "transcript", "cds_change",
             "protein_change", "consequence", "impact", "protein_accession", "gnomad_af", "gnomad_hom", "phenotypes",
             "genotype", "depth", "ref_depth", "alt_depth", "vaf", "genotype_quality", "phase_set", "haplotype",
             "normal_depth", "normal_vaf"],
 "rows": [
   [27, "chr2", 217432707, "GTACACGG", "G", "deletion", 7, 43.0, "PASS", "FAKE26", "ENST00000000026", null, null,
    "stop_gained", "HIGH", null, 0.00412, null, null, "1/1", 30, 0, 30, 1.0, 84.0, null, null, null, null],
   ...]}
```

## `/api/datasets/{base}/{flavor}/variants/{id}`

`id` is the one from the rows. It is valid only for the same `fingerprint`. The columns are explained in
[index_schema.md](index_schema.md).

`/api/datasets/tumor_only/prioritized/variants/1`

```json
{"fingerprint": "0fe2994ee6c2078e", "is_stale": false,
 "variant": {"id": 1, "contig": "chr17", "pos": 64986521, "ref": "A", "alt": "C", "type": "snv", "size": 1,
             "qual": 333.0, "filter": "PASS", "gene": "FAKE16", "transcript": "ENST00000000016", "cds_change": null,
             "protein_change": null, "consequence": "missense_variant", "impact": "MODERATE",
             "protein_accession": null, "gnomad_af": 0.00971, "gnomad_hom": null, "phenotypes": null},
 "calls": [{"sample": "PT2_T", "role": "tumor", "genotype": "0/1", "depth": 33, "ref_depth": 18, "alt_depth": 15,
            "vaf": 0.454545, "genotype_quality": 31.0, "phase_set": null, "haplotype": null, "neighborhood": null}]}
```

`neighborhood` is for depth and quality around the variant, with `start`, `end`, `mean_depth`, `min_depth` and `mean_mapping_quality`. It is always
`null` as long as nothing is attached there, see [extending.md](extending.md#neighborhood).

## `/api/datasets/{base}/{flavor}/variants/{id}/gene`

The gene of the variant, from the gene models that the instructor has added for the build of the file. `gene` is `null` unless the `state` is
`ready`:

| `state`          | Meaning                                                                                       |
|------------------|-----------------------------------------------------------------------------------------------|
| `ready`          | found                                                                                         |
| `no_gene`        | the VCF file names neither a gene nor a transcript                                            |
| `unknown_build`  | the build of the file is not known                                                            |
| `other_sequence` | `chrM` in a GRCh37 file, which is often an older sequence with other positions                |
| `missing`        | there are no gene models for this build                                                       |
| `unusable`       | they are damaged, or were made by another version of the program                              |
| `not_found`      | they have neither the transcript nor the gene on this chromosome                              |

`match` tells how the transcript was found: `same_version`, `other_version`, `unknown_version` (one of the versions is not known), or `gene_only`, if
the transcript of the VCF file is not there. Then it is the MANE Select transcript of the gene, else the Ensembl canonical one, else the one
with the longest coding region. Of several genes with the same name on the chromosome, it is the nearest.

`exons` and `coding` have the first and last position of each part. They ascend on both strands. `coding` is empty for noncoding transcripts.

`/api/datasets/gene_demo/annotated/variants/8/gene`

```json
{"fingerprint": "8c1f0a6b2f0e4d11", "is_stale": false, "build": "GRCh38", "state": "ready", "source": "gene_demo.gff3",
 "gene": {"symbol": "FAKE52", "accession": "ENSG00000000052", "biotype": "protein_coding", "transcript": "ENST00000000052",
          "transcript_version": 3, "transcript_biotype": "protein_coding", "is_mane_select": true, "match": "other_version",
          "strand": "-", "start": 1100001, "end": 1108200, "exons": [[1100001, 1100500], [1103001, 1103100], [1108001, 1108200]],
          "coding": [[1100301, 1100500], [1103001, 1103100], [1108001, 1108090]]}}
```

## User interface

If `frontend/dist/index.html` exists when the server starts, its files are served too. Unknown paths outside `/api` return
the index page. Restart the server after a new build. The Content-Security-Policy allows only files from the server itself:
no inline scripts or styles, no `data:` images, and no external fonts.

## How it works

- **Pages without filters** need no search. Without sorting they are a range of ids. Sorted ones are read from the orders
  stored in the index (`sort_orders.py`), one or two blocks per page.
- **Views** (`views.py`). For a request with filters the matching ids are found once and kept in memory, 4 bytes each, so all
  further pages are slices. To sort them, up to 200,000 matches are sorted by value; more are marked, and picked from the
  stored order of the whole table. The least recently used views are dropped at the memory limit. Equal requests arriving
  together share one query.
- **Worker processes** (`query_pool.py`). For indexes over 50,000 rows, queries run in up to `VARIANT_UI_MAX_QUERIES`
  processes. In threads they would block each other, and all other requests.
- **Waiting line** (`ViewCache` in `views.py`). Each request holds one of the server's 40 threads until it is answered. A
  request with filters that is not in the cache gets 503 at once if its search would have to wait while
  `VARIANT_UI_MAX_WAITING` searches are waiting already, or if 24 requests are held up, whether running, waiting for a turn,
  or waiting for an equal request. At least 16 threads thus stay free for ordinary pages (`SERVER_THREADS` and `FREE_THREADS`
  in `app.py`). A request that waits over 30 seconds, for its turn or for an equal request, gets 503 too. Pages without
  filters, and those from the cache, are never refused.
- **Limitation**: a search whose browser has gone away still runs to its end, and keeps its turn until then.
- **Index files** (`store.py`). They are opened read-only, and recognized by inode, size and modification time, so a rebuilt
  index is noticed at the next request. Paths are made only from names found in the VCF directory.

## Measurements

Synthetic annotated index of 5.05 million rows and two samples (1.68 GB), eight processor cores, with the file in the disk
cache. Times are for the first request; the same filtered view afterwards comes from the cache.

| Request                                                     | Time             |
|-------------------------------------------------------------|------------------|
| any page without filters or sorting                         | 0.005 s          |
| sorted page without filters, any column, start or middle    | 0.004 s (median), 0.01 s (maximum) |
| filter by gene or region                                    | 0.21 to 0.74 s   |
| other filters                                               | 1.41 to 4.17 s   |
| filter that keeps few rows, sorted                          | 0.65 to 0.68 s   |
| filter that keeps many rows, sorted                         | 3.15 to 8.99 s   |

Flood of 100 different filtered and sorted requests at once, with the default settings (four searches running, eight
waiting): 12 were answered, after 9.28 to 29.85 s, and 88 were refused within 0.33 s. Ordinary pages requested meanwhile
(unsorted, sorted, and from the cache) were all answered, with a median of 0.004 s and a maximum of 0.22 s. The last of the
waiting searches came close to the limit of 30 s, so on a slower machine some would get 503.
