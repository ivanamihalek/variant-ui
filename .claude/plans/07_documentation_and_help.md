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

# Step 7: user and developer documentation

## Goal

Students can open the user guide from any page of the UI without losing their place. Developers and instructors have
documentation that lets them run and extend the project.

## Files

Read:
@README.md (short introduction)
@docs/user/glossary.json (term definitions, also used by tooltips)
@docs/dev/api.md (API contract)
@docs/dev/index_schema.md (index schema)
@.claude/plans/00_master_plan.md (decisions and to-do list)
@src/variant_ui/config.py (settings)
@src/variant_ui/cli.py (commands)
@frontend/src/App.svelte (shell)
@frontend/src/lib/router.ts (routes)
@frontend/src/lib/guidance/Term.svelte (tooltips)
@frontend/src/lib/modes.ts (germline and somatic modes)
@frontend/vite.config.ts (build)

Create:
- `docs/user/`: `index.md`, `choosing_a_dataset.md`, `variant_table.md`, `variant_details.md`, `germline.md`, `somatic.md`,
  `phasing.md`, `quality_and_depth.md`, `limitations.md`
- `docs/dev/`: `architecture.md`, `setup.md`, `adding_datasets.md`, `testing.md`, `todo.md`
- `frontend/src/lib/help/HelpDrawer.svelte`, `HelpContent.svelte`, `helpIndex.ts`
- `frontend/src/pages/Help.svelte`
- `frontend/src/lib/help/help.test.ts`, `frontend/e2e/help.spec.ts`

## Known from steps 3 and 4

- User guide, common misreadings: variants without a gnomAD frequency are kept by the frequency filter by default; the region
  filter leaves out a deletion that starts just before the region; the first use of a filter on a whole genome can take several
  seconds, and "server is busy" means waiting a moment, not clicking again.
- `adding_datasets.md`: explain the four index states (`ready`, `stale`, `missing`, `incompatible`) and what to do about each.
  The last one means another schema version or a damaged file, and the index has to be built again.
- `setup.md`: `variant-ui serve` has to be restarted after a UI build, but not after adding or rebuilding an index.
- `setup.md`: how to choose `VARIANT_UI_MAX_QUERIES`, `VARIANT_UI_MAX_WAITING` and `VARIANT_UI_CACHE_MB` on a weak server.
- `architecture.md`: on indexes over 50,000 rows, searches run in worker processes (`query_pool.py`); say why. Explain also the
  sort orders stored in the index (`sort_orders.py`), the limits on waiting searches, and why the browser sorts only small
  results.

## Design

**User documentation in the browser.** `docs/user/*.md` is the only source. The UI build turns it into HTML, so it works
offline, needs no extra server route, and loads only when first opened.
- A Help button in the shared header, and the `?` key outside text fields, open a drawer on every page
- The drawer opens at the topic for the current page and mode, and has a topic list and text search
- Closing it returns focus, scroll position and selection exactly as they were
- "Open as full page" leads to `/help/<topic>`, which can be linked and printed
- Tooltips get a "Learn more" link to the matching topic
- The glossary page is generated from `glossary.json`, so tooltips and guide cannot disagree

**Writing for students.** Assume basic genetics but no knowledge of the VCF format. Each topic starts with what the student sees on
the screen, uses examples from the synthetic data, and ends with common misreadings, such as: missing from gnomAD does not
mean disease-causing; the same phase set does not mean the same DNA copy; low depth makes VAF unreliable. State that the
tool is for teaching, not clinical use.

**Developer documentation**
- `architecture.md`: data flow, why pages are fast, where each responsibility lives
- `setup.md`: installation, development servers, settings
- `adding_datasets.md`: for instructors: file naming and preference, `.meta.toml`, indexing, checking the result
- `testing.md`: which tests cover which files
- `todo.md`: the to-do list, moved from the master plan; leave a pointer in the master plan. Neighboring depth and quality
  must be on it, noting that it needs BAM/CRAM or gVCF files

`README.md` becomes a short introduction with quick start and links.

## Tests

- Vitest: every page and mode maps to an existing topic; all internal links and "Learn more" targets resolve; every
  glossary entry is rendered; search finds known terms
- Playwright, both browsers: open help from every page by button and by key; close it and check that the table position
  and selection are unchanged; open a help URL directly; typing `?` in a filter does not open help

Run in `frontend/`: `npm run check`, `npm run test`, `npx playwright test e2e/help.spec.ts`

## Done when

- The tests pass
- Following `setup.md` and `adding_datasets.md` literally, in a fresh clone, gives a running server with a new dataset

## Departures from the plan

**Changes and additions**
- **New development dependency:** `marked`. `frontend/helpPlugin.ts` uses it to turn `docs/user/*.md` into HTML during the build; it is
  not sent to the browser. A malformed topic or link stops the build.
- More modules than listed: `helpPlugin.ts` and `lib/help/helpTexts.ts` (texts, glossary page, search), which is loaded only when help
  is first opened (17 kB compressed). `helpIndex.ts` has only the topics and what leads to them.
- The glossary is a topic without a file: `/help/glossary`, with an address for each term, as in `/help/glossary#vaf`.
- The drawer is modal: the page behind it cannot change while it is open, and the browser restores the focus.
- With the details open, help opens at "Variant details"; otherwise at the topic of the mode.
- `?` on a word with the keyboard focus opens the topic of this word, since the link in a tooltip cannot be reached with Tab.
- "Open as full page" opens a new tab, so that the table stays where it is.
- The help page itself has no Help button, and `?` does nothing there.
- `Variants.svelte` tells `App.svelte` the type of analysis (`onAnalysis`). The tour mentions the help.
- The table of settings moved from `README.md` to `setup.md`, and the links in `docs/admin/` with it. The existing notes in `docs/admin/`
  are linked, not repeated.

**Limitations**
- The synthetic example datasets have no phased variants, so the example in `phasing.md` is a small table in the text.
- The settings for a weak server in `setup.md` are derived from the design, not measured (step 9).
- Going back to an earlier help page shows its top or heading, not the exact place to which it had been scrolled.
- The texts have not been read by a student or a geneticist.

**Failures to reproduce or implement:** none. `setup.md` and `adding_datasets.md` were followed in a fresh clone with the changes of this
step, except for the installation of uv, Node.js and the browsers, which were there already.
