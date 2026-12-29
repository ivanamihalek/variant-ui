# Variant UI: master plan

A read-only teaching server for browsing VCF files. Students pick a dataset stored on the server, scroll a variant
table, and click a variant for details. There is no upload.

## Implementation steps

Each step has its own self-contained file in this directory. Execute them in order, one per session, using only that
step's file. When a step is finished, set its status here to "done".

| #  | Step file                        | Outcome                                                                     | Status  |
|----|----------------------------------|-----------------------------------------------------------------------------|---------|
| 1  | `01_dataset_catalog.md`          | Project skeleton, synthetic VCFs, discovery of the up-to-three files per set | done    |
| 2  | `02_vcf_indexer.md`              | Command that turns each VCF into a read-only SQLite index                   | done    |
| 3  | `03_api_server.md`               | Read-only API: datasets, pages of rows, filters, sorting, variant details   | done    |
| 4  | `04_sort_orders_and_load_limits.md` | Sort orders stored while indexing; a flood of searches cannot block pages | done    |
| 5  | `05_ui_shell_and_table.md`       | Browser UI: dataset picker and smooth table of up to millions of rows       | done    |
| 6  | `06_details_modes_guidance.md`   | Side panel, germline/somatic modes, filters, prioritize button, tooltips    | done    |
| 7  | `07_documentation_and_help.md`   | User docs, viewable from any page in the UI; developer docs                 | pending |
| 8  | `08_extension_hooks.md`          | Gene page and documented hooks for larger variants, neighborhood, structure | pending |
| 9  | `09_scale_and_deployment.md`     | Performance at WGS scale, browser tests, deployment with access control     | pending |

## Stack

| Layer    | Choice                                                                  |
|----------|-------------------------------------------------------------------------|
| Parsing  | Python 3.12, cyvcf2 (htslib)                                            |
| Storage  | One SQLite index per VCF, built offline, opened read-only by the server |
| Server   | FastAPI + uvicorn; also serves the built UI                             |
| UI       | Svelte 5 + TypeScript + Vite, plain CSS                                 |
| Tests    | pytest, Vitest, Playwright (Firefox and Chromium)                       |
| Packages | uv for Python, npm for the UI                                           |

Prerequisite: Node.js 24 or 26 (installed with nvm on the development machine), needed from step 5 on.

## Decisions

1. **Files per dataset.** Up to three files share one directory: `<base>.vcf`, `<base>.annotated.vcf` and
   `<base>.prioritized.vcf`. Any non-empty subset is valid. Preference is prioritized, then annotated, then plain.
2. **Prioritize button.** A dataset opens with its most preferred file, so the button starts switched on when a
   prioritized file exists. Switching it off shows the annotated file, or the plain one if there is no annotated file.
   Without a prioritized file the button is disabled and its tooltip says why.
3. **Row order.** Plain and annotated files are shown in genomic order. A prioritized file keeps its own order, since
   that order may be the ranking.
4. **Scale.** Designed for whole genomes, about 5 million rows.
5. **Genome build.** GRCh37 and GRCh38 are both supported, detected from the header, and can be set by hand.
   If the build is unknown the UI says so and omits build-specific links rather than guessing.
6. **Somatic data.** Tumor-normal and tumor-only are both supported.
7. **Size limit.** Variants up to 10 nucleotides are shown. Everything skipped is counted by type and reported.
8. **Annotation is optional.** Missing annotation leaves a cell empty, never an error. VEP (`CSQ`) and SnpEff (`ANN`)
   are both read.
9. **Neighboring depth and quality** has been withdrawn from the first round, superseding item 7 under Capabilities in
   `getting_started.md`. It needs BAM/CRAM or gVCF files; it stays as a hook and a to-do entry.
10. **Security.** The server only answers GET and HEAD requests, never parses a VCF, and never builds a file path from
    request input. Indexing is a separate command run by the instructor.
11. **Weak server.** Work is done once, while indexing, wherever possible: the order of the table for every sort column is
    stored in the index. The browser sorts only small results, as sorting a whole genome there would mean downloading it.
12. **Overload.** The number of running and waiting searches is limited, and the rest are refused at once, so that ordinary
    pages always load. Access is restricted to the university network or by a course password, and nginx limits requests
    per address. This is meant for impatient students, pranksters and robots, not for a determined attacker.

## To-do after the first round

Step 7 moves this list to `docs/dev/todo.md`, which then becomes the maintained copy.

- Depth and quality in neighboring regions, from BAM/CRAM or gVCF
- Our own offline annotation, writing `<base>.annotated.vcf`
- Our own offline prioritization, writing `<base>.prioritized.vcf`
- Variants longer than 10 nucleotides, copy number variants and structural variants
- Protein structure view
- All transcripts per variant (the first round keeps one)
- Stopping a search when the browser that asked for it has gone away
