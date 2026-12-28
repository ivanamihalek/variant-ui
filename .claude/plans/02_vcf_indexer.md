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

# Step 2: VCF indexer

## Goal

`variant-ui index` turns each VCF into a SQLite file that supports fast paging, filtering and sorting. Records are
streamed, so memory use stays flat for whole genomes.

## Files

Read:
@src/variant_ui/config.py (settings)
@src/variant_ui/models.py (shared types)
@src/variant_ui/catalog.py (dataset discovery)
@src/variant_ui/detect.py (build and analysis type)
@src/variant_ui/cli.py (command line)
@tests/synthetic.py (VCF generator)
@tests/conftest.py (fixtures)

Create:
- `src/variant_ui/normalize.py`: allele trimming, size, variant type
- `src/variant_ui/annotations.py`: VEP and SnpEff readers behind one interface
- `src/variant_ui/field_map.toml`: candidate field names for gnomAD and phenotype values
- `src/variant_ui/vcf_reader.py`: cyvcf2 records to rows
- `src/variant_ui/index_builder.py`: rows to SQLite
- `docs/dev/index_schema.md`: the schema and its version
- `tests/test_normalize.py`, `tests/test_annotations.py`, `tests/test_index_builder.py`

## Design

**One row per ALT allele.** Split multi-allelic records and take per-allele values (`AD`, `AF`) for the right allele.
Skip `*` and reference-only alleles. Keep the original POS, REF and ALT for display.

**Size.** Trim the shared prefix and suffix; size is the longer of the remaining REF and ALT. This way a 10-base
insertion with its anchor base counts as 10. Keep sizes 1 to 10. Classify and count the rest: `long_indel`, `symbolic`
(`<DEL>`, `<CNV>` and so on), `breakend`. This classifier is the single place where the size limit applies.

**Tables**
- `meta(key, value)`: schema version, base, flavor, build, analysis, row count, source size and modification time,
  annotation source, columns that have data
- `contig(id, name, length, sort_order)`
- `variant(id, contig_id, pos, ref, alt, type, size, qual, filter, gene, transcript, cds_change, protein_change,
  consequence, impact, protein_accession, gnomad_af, gnomad_hom, phenotypes)`
- `sample(idx, name, role)` with role `germline`, `tumor` or `normal`
- `call(variant_id, sample_idx, genotype, depth, ref_depth, alt_depth, vaf, genotype_quality, phase_set, haplotype)`,
  primary key `(variant_id, sample_idx)`, `WITHOUT ROWID`
- `skipped(type, count)`

**Row ids are dense, 1 to N, in display order.** Unfiltered paging is then a primary key range, equally fast at any
position. Display order is genomic for raw and annotated files, and file order for prioritized ones. An unsorted raw or
annotated file must still come out in genomic order.

**Annotation.** Read the field layout from the header for `CSQ` (VEP) and `ANN` (SnpEff); do not assume column positions.
Match each entry to its ALT allele, using `ALLELE_NUM` when present and VEP's trimmed-allele convention otherwise.
Keep one transcript per variant: MANE Select, then canonical, then VEP's `PICK`, then the most severe consequence.
Decode percent-escapes in HGVS strings.

**gnomAD and phenotypes.** `field_map.toml` lists candidate names in order (for example `gnomADg_AF`, `gnomADe_AF`; `nhomalt`;
`CLNDN`), looked up in both INFO and CSQ. Homozygote counts are often absent, as they usually need a custom VEP
annotation. Keep at most three distinct phenotypes and drop placeholders such as `not_provided`.

**Depth and phasing.** Depth is FORMAT `DP`, else the sum of `AD`, else INFO `DP` for single-sample files only. Compute
VAF from `AD` if `AF` is absent. Phase set is `PS`, else Mutect2's `PID` with `PGT`. Haplotype keeps `0|1` or `1|0`. A
phased genotype without a set identifier is recorded as phased, with an empty set.

**Building.** Insert in batches, create the SQL indexes afterwards, write to a temporary file, then rename it into place,
so a failed run never damages a good index. Skip files whose size and modification time are unchanged. Options:
`--force`, `--only <base>`. Print progress and a summary. A malformed record is counted and reported, with its position.

## Tests

- Trimming and size limits: exactly 10 and 11 bases, multi-nucleotide changes, multi-allelic sites
- VEP, SnpEff and unannotated files; allele matching for insertions, deletions and multi-allelic sites; transcript choice
- Per-allele depth, missing `DP`, tumor-normal and tumor-only roles, `PS`, `PID`/`PGT`, unphased
- All three flavors of one dataset, giving three independent indexes; a prioritized file keeps its order
- Ids are dense; skipped counts are right; an unchanged file is skipped; a failed build leaves the old index intact

Run: `uv run pytest tests/test_normalize.py tests/test_annotations.py tests/test_index_builder.py`

## Done when

- The tests pass
- Indexing a synthetic file of 200,000 records shows flat memory use; record time and index size in
  `docs/dev/index_schema.md`

## Departures from the plan

**Changes and additions**
- `src/variant_ui/vcf_feed.py` is new. cyvcf2 0.35.1 crashes the whole process on an empty line, or any record line without
  a tab, and silently wraps positions over 32 bits. A separate process streams the file and replaces such lines, so they
  are counted as malformed. Empty lines at the end are ignored. A truncated `.gz` file gives a clear error.
- Malformed records are reported by line number, since cyvcf2 does not give the position of a record it cannot parse.
  Only the first five are listed. They are counted in `skipped` as `malformed`.
- `skipped` also counts `*` alleles (`spanning_deletion`) and reference-only ones (`reference`).
- Genomic order is 1 to 22, X, Y, MT, then other contigs in header order, so files in the order 1, 10, 11 are sorted too.
- An index is also rebuilt if the schema version, build, analysis, sample roles or size limit changed, not only the file.
  A change of `field_map.toml` needs `--force`.
- `sample.role` is NULL if the tumor cannot be told from the normal (see step 1).
- `protein_accession` is the UniProt accession (`SWISSPROT`, else `TREMBL`), as step 5 links to UniProt. SnpEff has none.
- `haplotype` refers to the allele of the row: `1|2` gives `1|0` and `0|1`. It is NULL for homozygous genotypes.
- `ALLELE_NUM` is ignored if it exceeds the number of ALT alleles, which happens when records are split after annotation.
- `meta` also has the size limit, source name, creation time and examples of malformed records.
- `cli.py`, `README.md` and `pyproject.toml` (cyvcf2) were changed as well.

**Limitations**
- Allele depths need `AD` with one value per allele. Callers without it (Strelka, VarScan) give empty allele depths, and an
  empty VAF unless `AF` is present.
- gnomAD and phenotype fields missing from the header are not looked up.
- htslib prints its own warnings for undeclared fields and malformed lines, in addition to our report.
- Speed was measured on synthetic data with one annotation entry per allele only.

**Failures to implement:** none.
