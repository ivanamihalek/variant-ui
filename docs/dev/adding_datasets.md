# Adding datasets

For instructors. The program has to be installed first, see [setup.md](setup.md). All commands are run in the directory of the project.

**Use only data that your students may see.** Everybody who can reach the server can read every dataset. Names of samples and files
are shown too, so they must not identify a person.

## In short

```bash
cp /path/to/lung.vcf.gz data/vcf/             # 1. put the file into the VCF directory
uv run variant-ui list                        # 2. check what was recognized
uv run variant-ui index --only lung           # 3. build the index
```

The dataset then appears in the browser, after a reload of the page. The server need not be restarted.

If you have no file at hand, try it with a copy of a synthetic one: `cp data/vcf/germline_grch37.vcf data/vcf/lung.vcf`.

## 1. Name the files

A dataset is a base name with up to three files in one directory:

| File                     | Content                                                                              |
|--------------------------|--------------------------------------------------------------------------------------|
| `<base>.vcf`             | the variants as called                                                               |
| `<base>.annotated.vcf`   | the same variants, annotated with VEP or SnpEff                                      |
| `<base>.prioritized.vcf` | the same variants, annotated, in the order in which they are to be shown             |

- Any of the three is enough. Each can also be compressed, as in `lung.annotated.vcf.gz`.
- Students first see the prioritized file, else the annotated one, else the variants as called. With the "Prioritize" button they switch
  between the prioritized file and the best of the others.
- A prioritized file keeps the order of its lines. The others are shown in genomic order.
- The base name may contain dots. Files that begin with a dot, and links that lead out of the directory, are ignored.
- If both `lung.vcf` and `lung.vcf.gz` exist, the uncompressed one is used.

The names needed for genes, frequencies and phenotypes are described in
[indexing_notes.md](../admin/indexing_notes.md).

## 2. Describe the dataset

`uv run variant-ui list` shows the genome build, the type of analysis and the samples, as found in the headers of the files. If something
is wrong, or to add a title, write a file `<base>.meta.toml` next to the VCF files. All lines are optional:

```toml
title = "Lung tumor, exome"
description = "Tumor with matched normal"
build = "GRCh38"                    # GRCh37, GRCh38 or unknown
analysis = "somatic_tumor_normal"   # germline, somatic_tumor_normal or somatic_tumor_only
tumor_sample = "PT1_T"              # as named in the VCF file
normal_sample = "PT1_N"
```

Run `list` again to check it. Mistakes in this file are reported there, and the wrong lines ignored. After a change of the build, the
analysis or the samples, index the dataset again.

## 3. Build the index

```bash
uv run variant-ui index                       # everything that is new or has changed
uv run variant-ui index --only lung           # one dataset
uv run variant-ui index --only lung --force   # also if nothing has changed
```

Small files take seconds, and a whole genome with 5 million variants took 12 minutes. For such files see
[large_files_and_load.md](../admin/large_files_and_load.md#indexing-in-the-background).

The output has one line per file, such as `germline_grch37.vcf: 48 rows in 0.05 s, skipped: 3 long_indel`. Skipped are variants over
10 nucleotides and records that are not small variants. Malformed records are listed with their line numbers. The kinds are explained in
[index_schema.md](index_schema.md#tables). The last line must end with `0 failed`.

## 4. Check the result

Open the dataset in the browser:

- Are the title, the build and the type of analysis right?
- Is the number of rows what you expect? The note below the table counts the variants that are not shown.
- Which columns are listed as "Not shown, as this file has no data for them"? If the file has these data, see
  [indexing_notes.md](../admin/indexing_notes.md).
- In somatic data, are tumor and normal the right way round?

## Gene models for the gene page

"Show where it falls in the gene" in the details of a variant leads to a picture of the exons. Their places are not in the VCF file. Add them
once for each genome build. The program downloads nothing, so get the file yourself:

| Build  | File                                                                                                            |
|--------|-----------------------------------------------------------------------------------------------------------------|
| GRCh38 | [MANE](https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/current/), `MANE.GRCh38.v*.ensembl_genomic.gff.gz`: one transcript for each protein-coding gene |
| GRCh38 | [Ensembl](https://ftp.ensembl.org/pub/current_gff3/homo_sapiens/), `Homo_sapiens.GRCh38.*.chr.gff3.gz`: all genes and transcripts |
| GRCh37 | [Ensembl](https://ftp.ensembl.org/pub/grch37/release-87/gff3/homo_sapiens/), `Homo_sapiens.GRCh37.87.chr.gff3.gz` |

```bash
uv run variant-ui genes --build GRCh38 MANE.GRCh38.v1.5.ensembl_genomic.gff.gz
uv run variant-ui genes --build GRCh38 data/vcf/gene_demo.gff3      # or: only the made-up genes of the example gene_demo
```

- The result is `genes.<build>.sqlite` in the index directory. A second file for the same build replaces the first one. The server need not be
  restarted, and the downloaded file is no longer needed.
- Best is the source with which the VCF files were annotated. Files annotated with RefSeq transcripts (`NM_...`) need
  `MANE.GRCh38.v*.refseq_genomic.gff.gz`.
- MANE took 7.19 s and 11.30 MB, and Ensembl for GRCh37, with 192117 transcripts, 31.16 s and 62.20 MB.

## The states of an index

The list of datasets shows a note for each file that is not `ready`. The names are those of the [API](api.md#apidatasets).

| State          | Meaning                                                                      | What to do                       |
|----------------|------------------------------------------------------------------------------|----------------------------------|
| `ready`        | the index fits the file                                                      | nothing                          |
| `stale`        | the VCF file, the size limit, or the build, analysis or samples in `.meta.toml` have changed since indexing; students can still open it, with a warning | run `variant-ui index` |
| `missing`      | there is no index yet, and the file cannot be opened                         | run `variant-ui index`           |
| `incompatible` | made for another schema version, for example before an upgrade, or damaged; the file cannot be opened | run `variant-ui index`; if that says `unchanged`, add `--force` |

If a dataset with a fresh index is still `missing`, the server and the indexer probably use different directories. Compare
`VARIANT_UI_VCF_DIR` and `VARIANT_UI_INDEX_DIR`.

## Removing a dataset

Delete its files from the VCF directory, and its indexes, `<base>.<flavor>.sqlite`, from the index directory. It disappears from the
list by itself.
