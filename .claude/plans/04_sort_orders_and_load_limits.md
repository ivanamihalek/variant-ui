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

# Step 4: stored sort orders and protection from overload

## Goal

The server may be a weak machine, used by a whole class and possibly found by robots. Sorting a whole table should cost
no more than reading a page, and a flood of slow searches must not stop ordinary pages from loading.

## Files

Read:
@docs/dev/index_schema.md (SQLite schema)
@docs/dev/api.md (API contract, how it works, measurements)
@src/variant_ui/index_builder.py (creates the indexes)
@src/variant_ui/store.py (index access)
@src/variant_ui/views.py (filtered and sorted views, cache, limit on queries)
@src/variant_ui/query_pool.py (worker processes)
@src/variant_ui/api.py (routes)
@src/variant_ui/app.py (application, error responses)
@src/variant_ui/config.py (settings)
@tests/synthetic.py (VCF generator)
@tests/conftest.py (fixtures)
@tests/test_views.py (tests of views and the cache)
@tests/test_api.py (tests of the routes)
@tests/test_index_builder.py (tests of the indexer)

Create:
- `src/variant_ui/sort_orders.py`: sort columns, computing an order, writing and reading stored orders

Change: `index_builder.py`, `store.py`, `views.py`, `query_pool.py`, `api.py`, `app.py`, `config.py`, `README.md`,
`docs/dev/index_schema.md`, `docs/dev/api.md`, and the three test files above

## Known from step 3

- On 5.05 million rows the first request of a sorted view takes 3 to 10 s, and of a filtered one 0.3 to 4.4 s. Four sorts
  at once keep four processor cores busy. Filters can have any value, so a robot can always ask for a view not in the cache.
- The routes are ordinary functions, so each request holds one of the server's threads (40 by default) until it is
  answered. This includes requests waiting for a turn, and those waiting for the result of an equal request, which have no
  time limit. About 40 of them block every other request, even `/api/health`. This follows from the code; it has not been
  reproduced.
- `store.py` imports `index_builder.py`, and `views.py` imports `store.py`. The indexer therefore cannot import `views.py`;
  the code shared by both belongs in `sort_orders.py`.

## Design

**Stored orders.** While indexing, compute the order of all ids for every sort column, in both directions, and for the
columns of `call` also for each sample. Store them in the index as unsigned 4-byte little-endian integers, in blocks of a
fixed number of ids: one table keyed by column, sample, direction and block number. A page then needs one or two blocks.
- Descending is not ascending reversed: missing values are last in both, and ties are in the order of ids.
- Store nothing for an order that equals the order of ids: ascending position in raw and annotated files, and columns
  without data. The reader has to know this case from a missing order, which is an error.
- Expected size for 5 million rows: 20 MB per column and direction, so about 0.6 GB for one sample and 0.2 GB for each further
  one, on top of about 0.9 GB. Report the measured size and indexing time.
- Memory while indexing must stay under 1 GB. Grouping by value in Python is fast for columns with few distinct values, but
  not suitable for those with millions; let SQLite sort these on disk.
- Increase `SCHEMA_VERSION`. Existing indexes are then `incompatible` until `variant-ui index` is run again.

**Using them**
- Sorted without filters: read the blocks of the page directly, with no search, worker process or cache entry.
- Sorted with filters: find the matching ids. If they are few, sort them by value in memory as now; if many, mark them and
  go through the stored order. This replaces the pass through an SQL index in `_sort_by_index`.
- SQL indexes that no filter needs any more can be dropped, but only after measuring the filters without them.
- Results must be exactly those of step 3.

**Waiting line.** Refuse a request at once with 503 and `Retry-After`, instead of letting it wait, in two cases:
- its search would have to wait and `VARIANT_UI_MAX_WAITING` (default 8) searches are waiting already
- 24 requests in total are held up, whether running, waiting for a turn, or waiting for an equal request. This keeps at
  least 16 of the 40 threads free for ordinary pages. Set the number of threads explicitly, so that the two numbers cannot
  drift apart.

Requests answered from the cache or from a stored order are never refused. Waiting for an equal request gets a time limit
too. The counts must be right again after an error, a refusal and a timeout.

**Number of searches.** The default of `VARIANT_UI_MAX_QUERIES` becomes the number of processor cores less one, at least 1 and
at most 4, so that one core stays free for pages. A value set by the instructor is used as it is. In a container the
detected number of cores may be that of the whole machine; say in `README.md` to set the value there.

**Not in this step:** a search whose browser has gone away still runs to its end. The waiting line limits the damage; list this
as a limitation in `api.md`.

## Tests

- Every stored order agrees with a direct sort in Python: all columns, both directions, every sample, missing values, ties,
  a column without data, a prioritized file, and a file with no rows or no samples
- Pages across the border of two blocks, at the end and past the end
- A sorted page without filters starts no search; filtered and sorted views agree with a direct computation, for few and
  for many matches
- An index with the old schema version is reported as `incompatible`
- Flood: with all searches blocked by a test function, send more distinct filters than are allowed to wait. The surplus gets
  503 at once, and unfiltered, sorted and cached pages still answer. Repeat with many equal requests. Release the searches,
  and new ones are accepted again
- Settings: the default number of searches for 1, 2, 4 and 16 cores, and a value set by hand

Run: `uv run pytest tests/test_views.py tests/test_api.py tests/test_index_builder.py`

By hand, on a synthetic index of about 5 million rows: size and time of indexing, the first page of each kind of sort, and
ordinary pages during a flood of 100 distinct filters. Record the results in `docs/dev/index_schema.md` and `docs/dev/api.md`.

## Done when

- The tests pass
- On about 5 million rows, the first page of any sort without filters takes under 0.05 s with the index in the disk cache;
  if not, the measured time and its cause are recorded
- `index_schema.md`, `api.md` and `README.md` describe the new table, settings, limits and measurements

## Departures from the plan

**Changes and additions**
- An order equal to the order of ids is marked by one row with block -1 and no ids. This is detected for every column, so one
  with a single value, such as `PASS` in all rows, takes no space either.
- Descending is derived from the groups of equal values found for ascending, so each column is sorted only once.
- Whether a column is grouped in Python or sorted by SQLite is decided while reading it: SQLite takes over at a million
  different values. A larger SQLite cache did not make its sorting faster.
- The SQL indexes on `qual` and `gnomad_af` were dropped. SQLite did not use them for any of 13 filters tried on 5 million
  rows, and the times were the same without them.
- Filtered views of more than 200,000 rows go through the stored order for every column, now also for position.
- A new search does not overtake waiting ones, even if a turn has just become free.
- An index without a complete order gives a `MissingOrderError`, which the server reports as status 500.
- `pyproject.toml` lists `anyio`, which was already installed with FastAPI, as `app.py` now uses it to set the threads.

**Measured** on 5.05 million rows and two samples: 709.86 s to index, of which 108.96 s for the orders; 1.68 GB, of which
0.73 GB for the orders; 242 MB peak memory. Sorted pages without filters took at most 0.01 s. Details are in
`index_schema.md` and `api.md`.

**Limitations**
- Filtered and sorted views that keep many rows still take 3 to 9 s the first time; most of it is finding the rows.
- In the flood, the last waiting search took 29.85 s, close to the limit of 30 s. On a slower machine such searches get 503;
  a smaller `VARIANT_UI_MAX_WAITING` refuses them at once instead.
- A search whose browser has gone away still runs to its end.
- That about 40 waiting requests blocked the old server was not reproduced; only the new behavior was tested.
- Speed was measured with synthetic data. A prioritized file of this size was not measured.

**Failures to implement:** none.
