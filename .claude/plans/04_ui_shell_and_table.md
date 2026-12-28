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

# Step 4: UI shell, dataset picker and variant table

## Goal

A student opens the site, picks a dataset, and scrolls or pages through millions of variants without stutter on modest
hardware, in Firefox and Chrome.

## Files

Prerequisite: Node.js 24 or 26 and npm. If missing, ask the user to install them.

Read:
@docs/dev/api.md (API contract)
@src/variant_ui/api.py (response models)
@src/variant_ui/app.py (static file serving, security headers)
@tests/synthetic.py (VCF generator)

Create in `frontend/`:
- `package.json`, `vite.config.ts` (proxies `/api` in development), `tsconfig.json`, `playwright.config.ts`
- `src/App.svelte`: shell with a header, main area, and an empty slot for a right-hand panel
- `src/lib/router.ts`: small URL router
- `src/lib/api.ts`: typed client with request cancellation
- `src/pages/Datasets.svelte`, `src/pages/Variants.svelte`
- `src/lib/table/scroll.ts`: scroll arithmetic, no DOM
- `src/lib/table/blockCache.ts`: fetching, prefetching, eviction
- `src/lib/table/adaptive.ts`: frame-time measurement
- `src/lib/table/VariantTable.svelte`, `src/lib/table/columns.ts`
- `src/styles.css`: colors and spacing as CSS variables, light and dark
- Unit tests beside the modules; `e2e/table.spec.ts`

## Design

**Rendering.** Only visible rows plus a small margin exist in the DOM. Row height is fixed and row elements are reused.
Move rows with `transform`, and handle at most one scroll update per animation frame.

**Scrolling past the browser's height limit.** Browsers cap element height (tens of millions of pixels, lower in Firefox),
while 5 million rows of 28 px need 140 million. Above a safe height, cap the scroll area and map it to rows:
wheel, trackpad and keyboard move by exact pixels, while dragging the scrollbar jumps proportionally. Keep this
arithmetic in `scroll.ts`, so it can be tested thoroughly without a browser. The first and last rows must be reachable.

**Data.** Fetch blocks of 200 rows, prefetch in the direction of travel, cancel requests for blocks already scrolled past,
and keep a limited number of blocks. During a fast drag, wait briefly before fetching. Rows not yet loaded show placeholders
of the same height, so the layout never shifts.

**Adapting to hardware.** Start with modest settings. Measure frame times while scrolling, then raise or lower the margin,
prefetch distance and animations. Do not rely on device memory, which Firefox does not report. Respect
`prefers-reduced-motion`.

**Paging.** Page Up/Down, Home/End, arrow keys, "go to row", and a readout such as "rows 1,200-1,240 of 4,812,334".

**Columns:** location, REF>ALT, gene, CDS change, protein change, depth, quality, gnomAD frequency, homozygotes, phase set with
haplotype, phenotypes. Columns without data in this file are hidden, with a note saying so. Floats have two
decimal places, with exponential notation for small values (`3.20e-05`). Truncate long alleles with the full text on hover.

**Dataset picker.** Cards with title, description, build, analysis type and available files. Datasets that are not indexed
are visible but disabled, with an explanation. Opening one uses its preferred flavor.

**State lives in the URL:** dataset, flavor, row position and selected variant, so an instructor can share a link.

**Accessibility:** use grid roles with correct row counts, visible focus, and no meaning carried by color alone.

## Tests

- Vitest: scroll mapping at 0, 1, 1,000, 5 million and 50 million rows, including both ends and small steps after a jump;
  block cache eviction, cancellation and out-of-order responses; number formatting
- Playwright, both browsers: pick a dataset, scroll, jump to the last row, use the keyboard, reload a shared URL; the
  row count in the DOM stays small; no console errors

Run in `frontend/`: `npm run check`, `npm run test`, `npx playwright test e2e/table.spec.ts`

## Done when

- The tests pass in both browsers, and the built UI works when served by `variant-ui serve`
- With a simulated table of 5 million rows, the first, middle and last rows are reachable and correct

## Departures from the plan

_To be filled in on completion._
