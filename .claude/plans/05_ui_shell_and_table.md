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

# Step 5: UI shell, dataset picker and variant table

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
- `src/lib/table/sorting.ts`: sort state, and sorting of small results in the browser
- `src/lib/table/adaptive.ts`: frame-time measurement
- `src/lib/table/VariantTable.svelte`, `src/lib/table/columns.ts`
- `src/styles.css`: colors and spacing as CSS variables, light and dark
- Unit tests beside the modules; `e2e/table.spec.ts`

## Known from steps 3 and 4

- **Sorting a whole table is fast**, as the orders are stored in the index. The first request of a filtered view of 5 million
  rows can take several seconds, with or without sorting; `docs/dev/api.md` has the measured times. Show that the server is
  working, and do not treat it as an error or time out.
- **Index states.** There are four: `ready`, `stale`, `missing` and `incompatible` (another schema version, or damaged).
  The first two can be opened, `stale` with a warning. The other two are the disabled cards, each with its own explanation.
- **Errors** are `{"detail": "text"}`, written to be shown to the user. 503 with `Retry-After` means too many searches at once.
  A proxy in front of the server may also answer 429 or 503 without a JSON body.
- **Unknown query parameters give 422**, so the client must send only the parameters listed in `docs/dev/api.md`.
- **Content-Security-Policy** forbids inline scripts and styles, `data:` images and external fonts. Check the built UI under
  `variant-ui serve`, not only in the development server.
- **Restart `variant-ui serve` after each UI build**, because it lists the built files at the start.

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

**Sorting.** Clicking a column header sorts ascending, then descending, then returns to the file's own order. Offer the sort
columns of the API that are shown in the table, and mark the current one with an arrow and `aria-sort`.
- The server sorts by default. If the whole result has at most 2,000 rows, fetch all of it once (four requests of 500 rows)
  and sort in the browser from then on, without further requests.
- Both ways must give the same order: missing values last in both directions, ties by id, impact by severity, text compared
  by character code. Position goes by id in raw and annotated files; in prioritized files leave it to the server, as the
  rows do not have the order of the contigs.

**Being gentle with the server.** The server is weak and shared by a class.
- After a click on a header, wait about 250 ms before sending the request, so that quick clicks send only the last choice. Show
  the new arrow at once.
- Have only one request for a new view under way at a time. Cancel it when the view changes, but note that the server
  finishes a search it has started.
- After 429 or 503 wait as long as `Retry-After` says, else 5 s, plus a random part so that a class does not retry in step.
  Double the wait each time, stop after five attempts, and then offer a "Try again" button.

**Adapting to hardware.** Start with modest settings. Measure frame times while scrolling, then raise or lower the margin,
prefetch distance and animations. Do not rely on device memory, which Firefox does not report. Respect
`prefers-reduced-motion`.

**Paging.** Page Up/Down, Home/End, arrow keys, "go to row", and a readout such as "rows 1,200-1,240 of 4,812,334".

**Columns:** location, REF>ALT, gene, CDS change, protein change, depth, quality, gnomAD frequency, homozygotes, phase set with
haplotype, phenotypes. Columns without data in this file are hidden, with a note saying so. Floats have two
decimal places, with exponential notation for small values (`3.20e-05`). Truncate long alleles with the full text on hover.

**Dataset picker.** Cards with title, description, build, analysis type and available files. Datasets that are not indexed
are visible but disabled, with an explanation. Opening one uses its preferred flavor.

**State lives in the URL:** dataset, flavor, sorting, row position and selected variant, so an instructor can share a link.

**Accessibility:** use grid roles with correct row counts, visible focus, and no meaning carried by color alone.

## Tests

- Vitest: scroll mapping at 0, 1, 1,000, 5 million and 50 million rows, including both ends and small steps after a jump;
  block cache eviction, cancellation and out-of-order responses; number formatting
- Vitest: browser sorting gives the order of the server for every column and direction, compared with recorded responses for
  synthetic data; ten quick clicks send one request; retries after 429 and 503, with and without a JSON body, then give up
- Playwright, both browsers: pick a dataset, sort by a column, scroll, jump to the last row, use the keyboard, reload a
  shared URL; the row count in the DOM stays small; no console errors

Run in `frontend/`: `npm run check`, `npm run test`, `npx playwright test e2e/table.spec.ts`

## Done when

- The tests pass in both browsers, and the built UI works when served by `variant-ui serve`
- With a simulated table of 5 million rows, the first, middle and last rows are reachable and correct

## Departures from the plan

**Changes and additions**
- More modules than listed: `lib/table/tableView.ts` (decides between the block cache and sorting in the browser, waits after
  clicks, notices a rebuilt index), `lib/format.ts`, `lib/datasets.ts` (labels, and which file to open), `src/main.ts`.
- `e2e/serve.py` writes synthetic datasets to `build/e2e/<port>` and starts the real server for the browser tests.
  `scripts/record_orders.py` records the order of the server in `lib/table/fixtures/orders.json`; run it again if that changes.
- URLs are `/` and `/variants?dataset=...&flavor=...&sort=...&descending=true&row=...&variant=...`. Rows count from 1.
  Scrolling, sorting and selecting replace the current history entry, so "back" returns to the datasets.
- If the preferred file is not indexed but another one is, the card opens that one. It is disabled only if none can be opened.
- Sorted in the browser, a result needs four requests if its size is known beforehand, as it is without filters. Once there
  are filters (step 6), one more request of 200 rows comes first, to learn the size.
- After a 429 or 503 the client holds back all of its requests for the wait, not only the refused one, so that scrolling
  does not get around it.
- Position in a small prioritized file is sorted by the server, with one more request for each change of direction.
- In a scaled table the wheel is handled by the page, as one pixel of the scrollbar's range stands for many rows.
- TypeScript 6 instead of 7, as `svelte-check` calls its support of 7 experimental.
- The sortable columns are location, gene, depth, quality, gnomAD frequency and homozygotes. `sorting.ts` handles all 15 of the
  API, so step 6 can show more.
- The slot for the panel is the variable `panel` in `App.svelte`. Without content it takes no space.

**Measured** in headless Chromium, scrolling 20,000 rows by 60 px per frame for 300 frames. No frame showed a placeholder.

| Processor slowed | Median frame | 95th percentile | Longest   |
|------------------|--------------|-----------------|-----------|
| not              | 16.70 ms     | 16.70 ms        | 33.30 ms  |
| 4 times          | 16.70 ms     | 16.80 ms        | 100.10 ms |
| 6 times          | 16.70 ms     | 33.30 ms        | 150.00 ms |

**Limitations**
- The five million rows were simulated by answering the requests in the test. The UI has not been run on a real index of that
  size, nor on a slow computer; frame times were not measured in Firefox.
- Row elements are reused, so their order in the DOM is not that on the screen. Screen readers get the right numbers from
  `aria-rowindex`, but text selected across rows may be copied in another order. No screen reader was tried.
- The URL has the id of the selected variant but not the fingerprint of the index, so an old link may select another variant
  if the VCF file has been changed and indexed again.
- The notices for `stale` and `incompatible` indexes, and the reload after an index was rebuilt, have no browser test.

**Failures to implement:** none.
