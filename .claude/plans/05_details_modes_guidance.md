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

# Step 5: side panel, modes, filters and guidance

## Goal

Clicking a variant explains it and links to outside resources. Germline and somatic data each get a suitable view, and
every term on the screen has a plain-language tooltip.

## Files

Read:
@docs/dev/api.md (API contract)
@frontend/src/App.svelte (shell and panel slot)
@frontend/src/lib/api.ts (API client)
@frontend/src/lib/router.ts (URL state)
@frontend/src/pages/Variants.svelte (table page)
@frontend/src/lib/table/VariantTable.svelte (table)
@frontend/src/lib/table/columns.ts (column definitions)
@frontend/src/styles.css (style variables)

Create:
- `docs/user/glossary.json`: the single source of term definitions (id, term, short text, longer text)
- `frontend/src/lib/guidance/Tooltip.svelte`, `Term.svelte`, `Tour.svelte`
- `frontend/src/lib/details/DetailsPanel.svelte`, `links.ts`
- `frontend/src/lib/modes.ts`: columns and default filters per analysis type
- `frontend/src/lib/filters/FilterBar.svelte`, `filters.ts`
- `frontend/src/lib/PrioritizeButton.svelte`
- Unit tests beside the modules; `frontend/e2e/details.spec.ts`

## Design

**Side panel.** Summary in one sentence, then gene and transcript, consequence, evidence (depth, quality, VAF, filter), population
frequency, phasing, phenotypes, calls per sample, and links. The table stays usable while the panel loads, and arrow
keys move the selection and update the panel. The panel can be resized and closed.

**Links** are built by pure functions in `links.ts`:
- gnomAD: variant page, with the dataset matching the build (v4 for GRCh38, v2.1.1 for GRCh37); gene page
- ClinVar: search by position in the matching build, and by gene
- UniProt: the entry if the accession is known, otherwise a search by gene limited to human

Check the current URL formats against each site when implementing. Use the REF and ALT forms gnomAD expects for indels and
mitochondrial variants. Without a known build, omit build-specific links and say why. Open links in a new tab with
`rel="noopener noreferrer"`. The application itself never contacts these sites.

**Modes** follow the dataset's analysis type; students do not choose it by mistake. The header shows the mode, with a tooltip.
- Germline: genotype, zygosity and genotype quality; a sample selector for multi-sample files
- Somatic tumor-normal: VAF and depth for tumor and normal side by side
- Somatic tumor-only: tumor VAF and depth, with a notice that germline variants cannot be fully excluded

**Filters** cover what the API offers, stay in the URL, appear as removable chips, and show the number of matching variants.
An empty result says which filters are active and offers to clear them.

**Prioritize button.** On when the prioritized file is shown, which is the default when it exists. Off shows the annotated
file, or the raw one if there is no annotated file. Disabled, with an explanation, when there is no prioritized file, and
fixed on, with an explanation, when it is the only file. Keep the selected variant across the switch if it is present in both.

**Phasing.** Explain that a shared phase set means the relative arrangement is known, not that variants are on the same DNA
copy: `0|1` with `0|1` is the same copy (*cis*), `0|1` with `1|0` is opposite copies (*trans*). Offer "show this
phase set".

**Tooltips** open on hover and keyboard focus, close with Escape, never cover their own trigger, and take their text only from
the glossary. A short optional tour runs on the first visit and can be replayed. Report skipped larger variants in a
visible note with counts.

## Tests

- Vitest: links for both builds, unknown build, SNVs, indels, `chr` prefixes and mitochondrial variants; mode columns; filters
  to URL and back; button state for all seven file combinations; every glossary id used in the code exists
- Playwright, both browsers: select variants by mouse and keyboard; toggle prioritization; filter to empty and clear;
  tooltips by keyboard; all three analysis types

Run in `frontend/`: `npm run check`, `npm run test`, `npx playwright test e2e/details.spec.ts`

## Done when

- The tests pass, and every column header, filter and panel label has a tooltip
- One link of each type and build has been opened by hand and shows the right variant or gene

## Departures from the plan

_To be filled in on completion._
