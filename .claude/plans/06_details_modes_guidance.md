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

# Step 6: side panel, modes, filters and guidance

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
@frontend/src/lib/table/sorting.ts (sort state, sorting of small results in the browser)
@frontend/src/styles.css (style variables)

Create:
- `docs/user/glossary.json`: the single source of term definitions (id, term, short text, longer text)
- `frontend/src/lib/guidance/Tooltip.svelte`, `Term.svelte`, `Tour.svelte`
- `frontend/src/lib/details/DetailsPanel.svelte`, `links.ts`
- `frontend/src/lib/modes.ts`: columns and default filters per analysis type
- `frontend/src/lib/filters/FilterBar.svelte`, `filters.ts`
- `frontend/src/lib/PrioritizeButton.svelte`
- Unit tests beside the modules; `frontend/e2e/details.spec.ts`

## Known from steps 3 to 5

- **gnomAD filter.** Variants without a frequency are kept by default (`include_missing_af`), since they may be the rarest
  ones. Show this as a visible choice next to the filter, and explain it in the tooltip.
- **Region filter** goes by the VCF position, so a deletion that starts just before the region is left out. Say so in the
  tooltip.
- **Phase set** names are unique only within a contig: "show this phase set" has to send `region` together with `phase_set`.
- **Sample.** Without `sample`, the server uses the first tumor sample, or else the first sample. Sample-specific filters and
  sorting (depth, VAF, phase set) apply to that sample, so show which one it is.
- **Wrong values give 422**, with a text that starts with the name of the parameter. Show it at the filter concerned.
- **First filter on a whole genome** can take several seconds; `docs/dev/api.md` has the measured times. Show that the server is
  working.
- **Too many searches at once** give 503, or 429 from a proxy. The API client waits and retries; filters use the same path.
- **Small results**, up to 2,000 rows, are fetched as a whole and sorted in the browser.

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

Every new filter value costs the server a search, unlike sorting. Wait for a pause of about 500 ms in typing or moving a slider
before sending a request, do not send values that are incomplete or unchanged, and use steps for sliders, so that students
often ask for the same view and share its cached result.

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
  to URL and back; typing or dragging quickly sends one request; button state
  for all seven file combinations; every glossary id used in the code exists
- Playwright, both browsers: select variants by mouse and keyboard; toggle prioritization; filter to empty and clear;
  tooltips by keyboard; all three analysis types

Run in `frontend/`: `npm run check`, `npm run test`, `npx playwright test e2e/details.spec.ts`

## Done when

- The tests pass, and every column header, filter and panel label has a tooltip
- One link of each type and build has been opened by hand and shows the right variant or gene

## Departures from the plan

**Changes and additions**
- **Server change.** The rows of the API have two more columns, `normal_depth` and `normal_vaf`, as the table could not show tumor and
  normal side by side otherwise. `API_VERSION` is now 2. The index schema is the same, so nothing has to be indexed again.
- **Somatic datasets open with "PASS only" switched on**, shown as a chip that can be removed. On a whole genome, opening one
  therefore costs a search, which is cached and shared by the class. Change `defaultFilters` in `modes.ts` to turn this off.
- In the URL, no filter parameters means the defaults of the analysis type, and `filters=none` means no filters at all.
- `glossary.json` is an object keyed by id, and not a list, so that the type checker refuses unknown ids. Each entry also has its
  `id`, `term`, `short` and `long` text.
- There is one tooltip for the whole page. `{@attach tip('id')}` (`guidance/tip.svelte.ts`) puts it on any element, `Term.svelte` on a
  word. "Learn more" (step 7) belongs in `Tooltip.svelte`. The texts of the tour are in `Tour.svelte`, not in the glossary.
- More modules than listed: `prioritize.ts`, `details/describe.ts` (summary sentence, zygosity, skipped counts),
  `guidance/glossary.ts`, `guidance/placement.ts`, `e2e/console.ts`.
- The arrow keys move the selection once a variant is selected. Without a selection they move only the active row, and Enter selects.
- Filters whose column has no data in the file are not offered. In somatic data only tumor samples can be chosen.
- "Show this phase set" replaces all other filters, so that the set is complete.
- Links: changes of several neighboring bases lead to the gnomAD region, as gnomAD has no page for them. For GRCh37 there is no
  gnomAD link for mitochondrial variants (v2.1.1 has none), and no link by position for `chrM`, which is often another sequence.
- `table.spec.ts` was adapted: exact column names, and rows that reach behind the panel.

**Limitations**
- Zygosity is worked out from the genotype alone. At a site with several alternatives, it may be that of another allele.
- gnomAD links use the shortest form of the alleles. Without the reference sequence, indels cannot be shifted to the left, so a VCF
  file that is not normalized may give links to variants that gnomAD does not find.
- If the selected variant is not in the first rows of a large sorted or filtered file, it stays selected after switching
  prioritization, but the table does not scroll to it.
- The time that the two new columns take was not measured on an index of 5 million rows.

**Failures to reproduce or implement**
- **The ClinVar links have not been opened by hand.** gnomAD and UniProt pages were opened in an automated browser for both builds, and showed
  the right variant, gene or protein. ClinVar shows such browsers a reCAPTCHA. Its search terms were checked with the search service of
  NCBI instead, and found entries at the expected positions. Open one link by position for each build, and one by gene.
