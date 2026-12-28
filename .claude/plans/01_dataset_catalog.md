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

# Step 1: project skeleton and dataset catalog

## Goal

A tested Python package that lists the datasets in a directory and, for each, says which of the three files exist, which
is preferred, the genome build, and the analysis type. It also provides the synthetic VCFs used for testing.

## Files

Read:
@getting_started.md (original specification)

Create:
- `pyproject.toml`, `uv.lock`, `.gitignore` (ignore `data/`, `.idea/`, build output), `README.md` (short)
- `src/variant_ui/config.py`: settings from `VARIANT_UI_*` environment variables: `vcf_dir`, `index_dir`,
  `max_variant_length` (10)
- `src/variant_ui/models.py`: shared enums and dataclasses
- `src/variant_ui/catalog.py`: discovery and preference
- `src/variant_ui/detect.py`: build and analysis type from header text
- `src/variant_ui/cli.py`: `variant-ui list`
- `tests/synthetic.py`: VCF generator; `tests/conftest.py`, `tests/test_catalog.py`, `tests/test_detect.py`

## Design

**Types.** `Flavor` (raw, annotated, prioritized), `GenomeBuild` (GRCh37, GRCh38, unknown), `AnalysisType` (germline,
somatic_tumor_normal, somatic_tumor_only). `Dataset` holds the base name, title, description, files by flavor, build,
analysis type and sample roles, plus two properties:
- `preferred`: prioritized, else annotated, else raw
- `unprioritized`: annotated, else raw, else `None`

**File names.** Also accept `.vcf.gz`. Match the longest suffix first, so `x.annotated.vcf` never becomes a raw dataset
called `x.annotated`. Base names may contain dots (`HG002.v4.2.vcf`). If both `.vcf` and `.vcf.gz` exist for one flavor,
use `.vcf` and log a warning. Ignore subdirectories, hidden files, and symbolic links that lead outside `vcf_dir`.

**Optional `<base>.meta.toml`**, whose values override detection: `title`, `description`, `build`, `analysis`,
`tumor_sample`, `normal_sample`. A malformed file produces a warning, not a crash.

**Build detection**, in order: contig lengths in the header (chr1 is 248956422 in GRCh38 and 249250621 in GRCh37), then
the `##reference` and `##assembly` text, else unknown. Contigs may be named `1` or `chr1`. If the flavors of one dataset
disagree on the build, warn and keep the build per file.

**Analysis detection**, in order: `##tumor_sample` / `##normal_sample` (Mutect2), sample columns named TUMOR / NORMAL,
known somatic callers in the header, else germline. Read only the header, never the variant records.

## Tests

- All seven non-empty combinations of the three files, checking `preferred` and `unprioritized` for each
- An empty directory, a missing directory, dotted base names, `.vcf.gz`, duplicate `.vcf` and `.vcf.gz`, an escaping symlink
- Both builds with both contig naming styles, an unknown build, and flavors that disagree
- Germline, tumor-normal, tumor-only, and overrides from `.meta.toml`

Run: `uv run pytest tests/test_catalog.py tests/test_detect.py`

## Done when

- The tests pass, and `uv run variant-ui list` prints a readable table for a generated example directory

## Departures from the plan

**Not available**
- `getting_started.md` is not in the repository, so the original specification was not consulted. This file and the
  master plan were used instead.

**Changes and additions**
- Build detection uses the lengths of chromosomes 1-22, X and Y, not only chr1, so single-chromosome files work.
- `SampleRole` (germline, tumor, normal) was added to `models.py`; each file is a `VcfFile` with its path and own build.
- `preferred` and `unprioritized` return a `Flavor`, the key into `Dataset.files`.
- The build of a dataset is that of the most preferred file with a known build. Somatic evidence in any of the files
  makes the dataset somatic, since tools may drop header lines.
- If a file is somatic but the tumor cannot be told from the normal, `sample_roles` is empty and a warning asks for
  `.meta.toml`. Step 2 has to handle this when it fills `sample.role`.
- A missing VCF directory raises `CatalogError`; `variant-ui list` prints it and exits with status 1.
- A VCF with an unreadable header is still listed, with an unknown build and a warning.
- `build` in `.meta.toml` also accepts names such as `hg19` and `hg38`, and applies to all files of the dataset.
- cyvcf2 is not a dependency yet, as this step reads headers as text. Step 2 should add it.
- `.idea/` is now ignored, but the files already committed there remain tracked.

**Failures to implement:** none.
