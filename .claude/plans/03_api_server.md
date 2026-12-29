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

# Step 3: read-only API server

## Goal

A FastAPI server that lists datasets and returns any page of a table quickly, including filtered and sorted views of
5 million rows, for a class of students at the same time.

## Files

Read:
@docs/dev/index_schema.md (SQLite schema)
@src/variant_ui/config.py (settings)
@src/variant_ui/models.py (shared types)
@src/variant_ui/catalog.py (dataset discovery)
@src/variant_ui/index_builder.py (creates the indexes)
@src/variant_ui/cli.py (command line)
@tests/synthetic.py (VCF generator)
@tests/conftest.py (fixtures)

Create:
- `src/variant_ui/store.py`: read-only access to the indexes
- `src/variant_ui/views.py`: filtered and sorted views, with a cache
- `src/variant_ui/api.py`: routes and response models
- `src/variant_ui/app.py`: application, security headers, static files
- `docs/dev/api.md`: the API contract
- `tests/test_views.py`, `tests/test_api.py`

Change: `cli.py` gains `variant-ui serve` (default host 127.0.0.1)

## Design

**Routes**, all GET:
- `/api/health`
- `/api/datasets`: title, description, build, analysis, available flavors, preferred and unprioritized flavor, and whether
  each index is ready, missing or stale
- `/api/datasets/{base}/{flavor}`: row count, samples, columns with data, skipped counts, fingerprint
- `/api/datasets/{base}/{flavor}/rows`: `offset`, `limit` (at most 500), `sort`, `descending`, `sample`, and filters;
  returns the total and the rows as compact arrays with one header list
- `/api/datasets/{base}/{flavor}/variants/{id}`: all fields and the calls of every sample

**Filters:** gene, region (`chr7:55000000-55200000`), impact, variant type, PASS only, minimum depth, minimum quality,
maximum gnomAD frequency (with a choice to include variants without a frequency), minimum VAF, phase set. Sort columns
come from a fixed list. All values are bound as SQL parameters.

**Views.** Without filters or sorting, a page is an id range. Otherwise run the query once for the matching ids, keep them
as a compact integer array (about 20 MB for 5 million), and serve every page as a slice. Cache by dataset fingerprint
and normalized query, evicting the least recently used at a set memory limit. Identical simultaneous requests share one
query, and a small limit applies to queries running at once. The client always sends the full query, so eviction is
invisible to it. Break sorting ties by id and put missing values last in both directions.

**Read-only access.** Open indexes with SQLite's `mode=ro`, one connection per thread. Resolve `base` and `flavor` by lookup in
the catalog only. Return 404 for unknown names, 409 with a helpful message for a missing index, and serve a stale index
with a warning flag. Refuse an index with a different schema version. Notice new or rebuilt indexes without a restart.

**HTTP.** Responses carry an `ETag` based on the fingerprint and are compressed. Set a Content-Security-Policy that allows only
the server's own content, plus `X-Content-Type-Options` and `Referrer-Policy`. Do not enable CORS. If the built UI exists,
serve it, returning its index page for unknown paths outside `/api`.

## Tests

- Pages at the start, middle, end and past the end; every filter; every sort in both directions; stable ties
- Filtered pages agree with a direct computation over the synthetic data, and joining all pages gives each row once
- Preferred flavor for all seven file combinations, as reported by the API
- Missing, stale and wrong-version indexes; an index rebuilt while the server is running
- POST, PUT and DELETE are refused; path traversal and SQL injection attempts fail; bad parameters give a clear 422
- Cache eviction, and two identical requests at the same time running one query

Run: `uv run pytest tests/test_views.py tests/test_api.py`

## Done when

- The tests pass, and `variant-ui serve` answers all routes for the synthetic datasets
- `docs/dev/api.md` matches the routes, with one example response each

## Departures from the plan

**Changes and additions**
- `src/variant_ui/query_pool.py` is new. On indexes over 50,000 rows, queries run in worker processes instead of threads.
  Threads take turns at every row: four sorts of 1.26 million rows took 48.13 s in threads and 3.45 s in processes.
- SQLite sorts only by position, and by the columns with an SQL index. For the others, ids are grouped by value in Python:
  5 to 10 s for 5 million rows, instead of over 20 s.
- There is a fourth index state, `incompatible`, for an index with another schema version or a damaged one. Its data
  requests give 409, as for a missing index.
- Any method other than GET and HEAD gives 405 on all paths, including unknown ones.
- Unknown query parameters give 422, so that a misspelled filter is not silently ignored.
- All errors have the form `{"detail": "text"}`. 503 is returned if a query waits over 30 s for its turn.
- `sample` takes a sample name. Without it, the first tumor sample is used, else the first sample.
- `include_missing_af` is the choice for variants without a gnomAD frequency. It is on by default.
- Phase set names are unique only within a contig, so the UI should send `region` together with `phase_set`.
- `region` selects by `pos` only; a deletion that starts before the region is not included.
- The files of the built UI are listed at the start, so the server has to be restarted after a new build.
- FastAPI's interactive documentation is switched off, as it loads scripts from another server.
- `config.py` has three new settings: UI directory, cache size and number of simultaneous queries.
- In `index_builder.py`, the check for an up-to-date index was split into public functions, so the server uses the same one.
- `README.md` and `pyproject.toml` (fastapi, uvicorn, and httpx2 for the tests) were changed as well.

**Limitations**
- The first request of a sorted view of 5 million rows takes several seconds, so the UI should show that it is working.
- Speed was measured with synthetic data, with the index in the disk cache. Step 9 should repeat it with real files.
- Sorting a prioritized file of millions of rows by position, with a filter, was not measured.

**Failures to implement:** none.
