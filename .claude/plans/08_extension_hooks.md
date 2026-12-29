## Project background

@.claude/CLAUDE.md (coding and testing rules, mandatory)

Variant UI is a read-only teaching server for browsing VCF files. An instructor puts VCFs in a server directory and
runs an indexing command. Students choose a dataset in a desktop browser (Firefox or Chrome), scroll a variant table,
and click a variant for details. There is no upload. The interface is minimal, with many tooltips and much guidance.

- Stack: Python 3.12, cyvcf2, SQLite, FastAPI; Svelte 5, TypeScript, Vite, plain CSS. Packages: `uv` and `npm`.
- Layout: `src/variant_ui/` (Python), `tests/` (pytest), `frontend/` (UI), `docs/user/`, `docs/dev/`.
- A dataset is a base name with up to three files in one directory. Each file is a "flavor":
  `<base>.vcf` = `raw`, `<base>.annotated.vcf` = `annotated`, `<base>.prioritized.vcf` = `prioritized`.
  Any non-empty subset is valid. Preference: prioritized, then annotated, then raw.
- Scale target: whole genomes, about 5 million rows. Builds: GRCh37, GRCh38. Analyses: germline, somatic tumor-normal,
  somatic tumor-only.
- Only variants up to 10 nucleotides are shown. Skipped records are counted by type.
- Missing annotation is normal: show an empty value, never fail.
- Security: GET and HEAD only; the server never parses VCFs and never builds a file path from request input.
- Test data must be synthetic. Never commit real patient data.

When finished: fill in "Departures from the plan" at the end of this file (changes, failures to reproduce, failures to
implement), and set this step's status to "done" in `.claude/plans/00_master_plan.md`.

# Step 8: gene page and extension hooks

## Goal

A first gene page showing where a variant falls, and clear, documented places to attach later work. Hooks are real, tested
seams with a small default, not speculative frameworks.

## Files

Read:
@docs/dev/architecture.md (structure)
@docs/dev/todo.md (planned extensions)
@docs/dev/index_schema.md (index schema)
@docs/dev/api.md (API contract)
@src/variant_ui/models.py (shared types)
@src/variant_ui/normalize.py (size limit and variant types)
@src/variant_ui/index_builder.py (index creation)
@src/variant_ui/store.py (index access)
@src/variant_ui/api.py (routes)
@src/variant_ui/cli.py (commands)
@frontend/src/lib/router.ts (routes)
@frontend/src/lib/details/DetailsPanel.svelte (side panel)
@frontend/src/lib/help/helpIndex.ts (help topics)

Create:
- `src/variant_ui/gene_models.py`: gene and transcript lookup
- `src/variant_ui/neighborhood.py`: interface for regional depth and quality
- `frontend/src/pages/Gene.svelte`, `frontend/src/lib/gene/GeneTrack.svelte`, `geneLayout.ts`
- `docs/user/gene_view.md`, `docs/dev/extending.md`
- `tests/test_gene_models.py`, `tests/test_neighborhood.py`, `frontend/e2e/gene.spec.ts`

## Known from steps 3 and 4

- **Schema changes.** An index with another schema version is reported as `incompatible` and refused with 409 until it is built
  again. `extending.md` should say this wherever it proposes a schema change.
- **Variants of a gene.** The `gene` filter takes 0.3 to 0.4 s on 5 million rows the first time. A page has at most 500 rows,
  so a gene may need several requests. The `region` filter goes by the VCF position, and leaves out a deletion that starts
  just before the region.
- **New query parameters** have to be added to `ViewRequest` in `views.py`; unknown ones give 422.
- **New sort columns** need a stored order (`sort_orders.py`), hence a schema change and about 20 MB for each direction per 5
  million rows. `extending.md` should say this.
- **Slow work** on the server belongs in the worker processes (`query_pool.py`): in threads it delays all other requests.
  It must also count towards the limits on running and waiting searches, or a robot can use it to block the server.
- **Content-Security-Policy** forbids inline styles and scripts, so style the SVG with classes or attributes.

## Design

**Gene models.** `variant-ui genes --build GRCh38 <file.gff3.gz>` turns an instructor-downloaded annotation file (MANE or
Ensembl GFF3) into a small SQLite file per build: genes, transcripts, exons, coding regions. The server downloads nothing.
Match transcripts by accession, ignoring the version only when needed, and tell the user when versions differ.

**Gene page**, linked from the side panel. An SVG shows exons, coding regions, strand, the selected variant, and the dataset's
other variants in that gene. Introns are compressed, with a switch to true scale. Without gene models for the build, the
page explains what is missing and how the instructor can add it. A reserved section for protein structure appears only when
the variant changes the protein; it says the view is planned and links to the UniProt entry.

**Neighborhood hook.** `NeighborhoodSource` is a small protocol: given a dataset, sample and region, return depth and quality
summaries, or `None`. The default returns `None`, the API field is null, and the UI shows nothing. Do not estimate
regional depth from nearby called variants.

**`docs/dev/extending.md`** gives, for each item, the files to change, the contract, and the tests to add:
- Larger variants: the size classifier, schema changes, and how the UI should show end position and length
- Copy number and structural variants: separate tables (end, length, copy number, mate) rather than widening `variant`
- Offline annotation: write `<base>.annotated.vcf`, with the CSQ fields the indexer reads
- Offline prioritization: write `<base>.prioritized.vcf` in rank order; score and reason would be new INFO fields
- Neighborhood: a BAM/CRAM or gVCF source; compute during indexing, so the server stays free of file parsing
- Protein structure: Mol* loaded only on that page, with locally stored structure files

Annotation and prioritization need no plug-in code: the file name is the interface.

## Tests

- Gene lookup on both strands, noncoding genes, version mismatch, missing build
- A fake `NeighborhoodSource` reaches the API response; the default gives null
- Vitest: layout for single-exon, many-exon and reverse-strand genes; variants in introns and outside the gene
- Playwright, both browsers: from the side panel to the gene page and back with the table position kept; missing gene
  models; help opens at the gene topic

Run: `uv run pytest tests/test_gene_models.py tests/test_neighborhood.py tests/test_api.py`, and in `frontend/`:
`npm run check`, `npm run test`, `npx playwright test e2e/gene.spec.ts`

## Done when

- The tests pass, and every entry in `todo.md` points to its section in `extending.md`

## Departures from the plan

**Changes and additions**
- New route `/api/datasets/{base}/{flavor}/variants/{id}/gene`. It goes by the variant and not by a gene name, so nothing but the id comes from
  the request. Its ETag includes the gene models, so new ones are noticed at once. `API_VERSION` is 3.
- The gene models are `genes.<build>.sqlite` in the index directory, with a schema version of their own. The index schema is unchanged.
- `variant-ui genes` refuses a file whose header shows another build.
- If the VCF file's transcript is not in the gene models, another one of the same gene is drawn, with a note.
- "The dataset's other variants in that gene" are those between the ends of the drawn transcript, found by `region` and not by `gene`. The
  region starts a little earlier, so that no deletion is missed. They are shown without the filters of the table, up to 5000.
- `neighborhood` is a field of each call, as it is for one sample. The interface has no code for it yet.
- New example dataset `gene_demo` with a GFF3 file in `tests/synthetic.py`, since the genes of the other examples are scattered at random.
- The page has a list of the other variants as a table, for the keyboard and screen readers.
- `Router` notes in the browser history from where a link was followed, so that "Back to the table" restores the table.
- `extending.md` also has sections for the two other entries of `todo.md`, and for gene models. "Larger variants" in `todo.md` was split in two.
- Renamed or moved for use in other modules: `file_identity` (`store.py`), `plain_contig` (now in `normalize.py`).

**Checked with real annotation files** (not in the repository): MANE 1.5, Ensembl and RefSeq versions, and Ensembl GRCh37 release 87. The picture was
looked at for TP53 and TTN (363 exons), with made-up variants.

**Limitations**
- RefSeq transcripts in a VCF file are not matched to their Ensembl partners in MANE.
- In genes with hundreds of exons, most exon numbers do not fit into the picture. There is no zoom.
- The full Ensembl file for GRCh38 was not tried, only its beginning. It has more transcripts than the one for GRCh37.
- The sections of `extending.md` are designs; none of the extensions was tried out.

**Failures to reproduce or implement:** none.
