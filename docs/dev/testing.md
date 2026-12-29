# Testing

Run the tests of the files you have changed. The full suite is for the end of a larger piece of work.

```bash
uv run pytest tests/test_catalog.py           # Python, one file

cd frontend
npm run check                                 # types
npm run test                                  # unit tests, all in about a second
npx playwright install firefox chromium       # once, the browsers for the next line
npx playwright test e2e/help.spec.ts          # browser tests, one file, in both browsers
```

All data are synthetic, written by `tests/synthetic.py`. Never commit real patient data.

## Python: `tests/`

| Test                    | Covers, in `src/variant_ui/`                                                         |
|-------------------------|--------------------------------------------------------------------------------------|
| `test_catalog.py`       | `catalog.py`, `config.py`, command `list`                                            |
| `test_detect.py`        | `detect.py`                                                                          |
| `test_normalize.py`     | `normalize.py`                                                                       |
| `test_annotations.py`   | `annotations.py`, `field_map.toml`                                                   |
| `test_index_builder.py` | `index_builder.py`, `vcf_reader.py`, `vcf_feed.py`, command `index`                  |
| `test_views.py`         | `views.py`, `sort_orders.py`                                                         |
| `test_gene_models.py`   | `gene_models.py`, its route, command `genes`                                         |
| `test_neighborhood.py`  | `neighborhood.py`, and that a source reaches the API                                 |
| `test_api.py`           | `api.py`, `app.py`, `store.py`, `query_pool.py`, command `serve`                     |

## Unit tests of the interface: next to the files, in `frontend/src/`

| Test                                | Covers                                                                   |
|-------------------------------------|--------------------------------------------------------------------------|
| `lib/api.test.ts`                   | building requests, waiting when the server is busy                       |
| `lib/router.test.ts`                | addresses of the pages                                                   |
| `lib/datasets.test.ts`, `lib/modes.test.ts`, `lib/format.test.ts` | the files of the same name                 |
| `lib/table/*.test.ts`               | the files of the same name: scrolling, fetching, sorting, columns        |
| `lib/filters/filters.test.ts`       | filters in fields, chips and addresses                                   |
| `lib/details/*.test.ts`             | summary, zygosity, links to databases                                    |
| `lib/gene/geneLayout.test.ts`       | place of a variant in a transcript, layout of the picture                |
| `lib/guidance/guidance.test.ts`     | every term used in the code is in the glossary; place of the tooltips   |
| `lib/help/help.test.ts`             | `helpPlugin.ts`, and the guide: topics, links, "Learn more", glossary, search |

A change in `docs/user/` needs `help.test.ts`, and one in `glossary.json` also `guidance.test.ts`.

## Browser tests: `frontend/e2e/`

| Test              | Covers                                                                                     |
|-------------------|--------------------------------------------------------------------------------------------|
| `table.spec.ts`   | list of datasets, scrolling, sorting, keyboard, shared links, five million rows, errors    |
| `details.spec.ts` | side panel, prioritization, filters, phasing, types of analysis, tooltips, tour            |
| `gene.spec.ts`    | gene page, the way there and back, missing gene models                                     |
| `help.spec.ts`    | drawer, keys, search, "Learn more", full page, printing                                    |

- Playwright builds the interface and starts the real server with `e2e/serve.py`, which writes its datasets to `build/e2e/<port>`.
- Every test fails on an error in the console, such as a violation of the Content-Security-Policy (`e2e/console.ts`).
- The port is 8123. For a second run at the same time, set `E2E_PORT` to another one.
- The five million rows are simulated by answering the requests in the test.

## Recorded sort orders

`lib/table/fixtures/orders.json` has the orders in which the server sorts, and `sorting.test.ts` checks that the browser
sorts in the same way. After a change of the sort order on the server, record them again:

```bash
uv run python frontend/scripts/record_orders.py
```

## Not covered

- A real file of whole-genome size, slow computers, and screen readers
- The notices for `stale` and `incompatible` indexes, and the reload after an index was rebuilt, have no browser test
