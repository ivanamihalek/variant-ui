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

# Step 8: whole-genome performance and deployment

## Goal

Measured evidence that the application stays smooth at whole-genome scale for a class of students, and a documented,
hardened way to run it on a teaching server.

## Files

Read:
@docs/dev/architecture.md (structure and performance design)
@docs/dev/setup.md (installation and settings)
@docs/dev/testing.md (test overview)
@tests/synthetic.py (VCF generator)
@src/variant_ui/index_builder.py (index creation)
@src/variant_ui/store.py (index access)
@src/variant_ui/views.py (filtered and sorted views)
@src/variant_ui/app.py (application and headers)
@frontend/src/lib/table/scroll.ts (scroll arithmetic)
@frontend/src/lib/table/blockCache.ts (fetching)
@frontend/src/lib/table/adaptive.ts (hardware adaptation)
@frontend/src/lib/table/VariantTable.svelte (table)

Create:
- `benchmarks/make_wgs.py`: streams a synthetic annotated VCF of 5 million variants to an ignored directory
- `benchmarks/bench_index.py`, `benchmarks/bench_api.py`, `frontend/e2e/performance.spec.ts`
- `deploy/Dockerfile`, `deploy/variant-ui.service`, `deploy/nginx.conf`
- `docs/dev/performance.md`, `docs/dev/deployment.md`

## Design

**Targets.** These are goals to test, not known results. Record the measured value and the machine for each one.

| Measure                                                            | Target                        |
|--------------------------------------------------------------------|-------------------------------|
| Indexing 5 million variants                                        | under 15 minutes, under 1 GB  |
| Unfiltered page, any position, 95th percentile                     | under 50 ms                   |
| First result of a common filter or sort                            | under 2 s                     |
| Following pages of the same view, 95th percentile                  | under 50 ms                   |
| 30 simulated students, page requests, 95th percentile              | under 200 ms                  |
| Scrolling with Chrome's CPU slowed 4 times, 95th percentile frame  | under 33 ms                   |
| Browser memory after ten minutes of scrolling                      | stable                        |

Where a target is missed, profile first and then fix the main cause: add or drop SQL indexes, adjust block size or prefetching,
or tune the cache. If a target remains out of reach, record that plainly.

**Deployment**
- systemd service or container, running without privileges, with the VCF and index directories mounted read-only
- nginx in front for TLS, compression and request rate limits; allow only GET and HEAD there too
- Indexing runs separately, under an account that can write to the index directory
- Several workers each hold their own view cache; document the memory needed
- Instructions for updating the application, adding datasets while running, and backup
- A security checklist: headers, no write methods, no outside requests by the server, dependency audit

## Tests

- Benchmarks are run by hand, not as part of the normal tests
- A smoke test on a small dataset checks the container: health route, dataset list, one page, UI, help page
- Playwright, both browsers, against the 5 million row dataset: jump to the end, fast drag, long scroll

Run: the three benchmarks, `npx playwright test e2e/performance.spec.ts`, and the container smoke test. Ask the user before
running the full test suite as a final check.

## Done when

- `performance.md` lists every target with its measured result
- The container or service runs from `deployment.md` alone, and the smoke test passes

## Departures from the plan

_To be filled in on completion._
