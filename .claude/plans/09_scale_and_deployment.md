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

# Step 9: whole-genome performance and deployment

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
@src/variant_ui/sort_orders.py (stored sort orders)
@src/variant_ui/views.py (filtered and sorted views, limits on searches)
@src/variant_ui/query_pool.py (worker processes)
@src/variant_ui/config.py (settings)
@src/variant_ui/app.py (application and headers)
@frontend/src/lib/table/scroll.ts (scroll arithmetic)
@frontend/src/lib/table/blockCache.ts (fetching)
@frontend/src/lib/table/adaptive.ts (hardware adaptation)
@frontend/src/lib/table/VariantTable.svelte (table)

Create:
- `benchmarks/make_wgs.py`: streams a synthetic annotated VCF of 5 million variants to an ignored directory
- `benchmarks/bench_index.py`, `benchmarks/bench_api.py`, `benchmarks/bench_flood.py`,
  `frontend/e2e/performance.spec.ts`
- `deploy/Dockerfile`, `deploy/variant-ui.service`, `deploy/nginx.conf`
- `docs/dev/performance.md`, `docs/dev/deployment.md`

## Known from steps 3 and 4

Measured in step 3 with a synthetic index of 5.05 million rows, already in the disk cache. `docs/dev/api.md` has the current
numbers, with the sort orders that step 4 stores in the index:
- Unfiltered pages take 0.01 s, and following pages of a filtered view about 0.02 s.
- **The target of 2 s for a first result is not met** by some filters (up to 4.4 s), nor by filters that keep many rows
  together with sorting (5 to 8 s before the orders were stored).

Still to be measured:
- Real files, and an index that is not yet in the disk cache
- A prioritized file with millions of rows, sorted by position with a filter

For deployment: searches run in worker processes (`query_pool.py`), up to `VARIANT_UI_MAX_QUERIES` for each server process, about
60 MB each between queries. The default is the number of cores less one, between 1 and 4; in a container set it by hand. At
most `VARIANT_UI_MAX_WAITING` (8) searches wait, and further ones get 503 at once; this limit is per server process as well.
The view cache, `VARIANT_UI_CACHE_MB` (500), is also per server process. One server process may therefore be enough;
include both in the memory estimate.

## Design

**Targets.** These are goals to test, not known results. Record the measured value and the machine for each one.

| Measure                                                            | Target                        |
|--------------------------------------------------------------------|-------------------------------|
| Indexing 5 million variants, with stored sort orders               | under 15 minutes, under 1 GB of memory |
| Unfiltered page, any position, 95th percentile                     | under 50 ms                   |
| First result of a common filter, with or without sorting           | under 2 s                     |
| First page of any sort without filters                             | under 50 ms                   |
| Unfiltered pages during a flood of distinct filters, 95th perc.    | under 200 ms                  |
| Following pages of the same view, 95th percentile                  | under 50 ms                   |
| 30 simulated students, page requests, 95th percentile              | under 200 ms                  |
| Scrolling with Chrome's CPU slowed 4 times, 95th percentile frame  | under 33 ms                   |
| Browser memory after ten minutes of scrolling                      | stable                        |

Where a target is missed, profile first and then fix the main cause: add or drop SQL indexes, adjust block size or prefetching,
or tune the cache. If a target remains out of reach, record that plainly.
Repeat the server measurements limited to two processor cores (`taskset` or a container limit), as the real server is weak.

**Deployment**
- systemd service or container, running without privileges, with the VCF and index directories mounted read-only
- nginx in front for TLS and compression; allow only GET and HEAD there too
- **Access:** two ready variants in `nginx.conf`, one of which has to be chosen: only addresses of the university network or
  VPN, or a shared course password (over TLS only, with the password file outside the repository). The application
  itself listens only on 127.0.0.1 or the container network, so that nginx cannot be bypassed. Ask the user which one to use.
- **Limits per address**, with a short burst allowed, answering 429: a generous one for all requests, a stricter one for
  `/rows`, and one on simultaneous connections. A whole classroom may share one address, so derive the numbers from the
  benchmark with 30 students, and scrolling must not reach them. If there is another proxy in front, nginx needs the
  original address, taken only from that proxy.
- `deployment.md` says how to choose the settings for a given number of cores and amount of memory, how to recognize a
  flood in the nginx log, and how to block an address. It also says what is not covered: a determined attacker with many
  addresses.
- Indexing runs separately, under an account that can write to the index directory
- Several server processes each hold their own view cache; document the memory needed
- Instructions for updating the application, adding datasets while running, and backup
- A security checklist: headers, no write methods, no outside requests by the server, access
  restricted, limits active, dependency audit

## Tests

- Benchmarks are run by hand, not as part of the normal tests
- A smoke test on a small dataset checks the container: health route, dataset list, one page, UI, help page
- Through nginx: no access without the password or from another network, POST is refused, a flood of `/rows` requests from one
  address gets 429, and 30 simulated students behind one address scroll without any 429
- `bench_flood.py` runs only against a server started for the test on the same machine: 100 clients, each asking for new filter
  values, while others load ordinary pages; record page times, memory, and the time to recover
- Playwright, both browsers, against the 5 million row dataset: jump to the end, fast drag, long scroll

Run: the benchmarks, `npx playwright test e2e/performance.spec.ts`, and the container smoke test. Ask the user before
running the full test suite as a final check.

## Done when

- `performance.md` lists every target with its measured result
- The container or service runs from `deployment.md` alone, and the smoke test and the nginx checks pass

## Departures from the plan

_To be filled in on completion._
