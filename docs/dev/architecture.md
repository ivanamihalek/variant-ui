# Architecture

Variant UI has two programs that never run each other: the indexer, which the instructor runs, and the read-only server, which the
students use. Between them are the index files.

```
VCF files ──> variant-ui index ──> SQLite indexes ──> variant-ui serve ──> browser
(data/vcf)    slow, run once       (data/index)       read-only API        table, details, help
```

Contracts: [api.md](api.md) between server and browser, [index_schema.md](index_schema.md) between indexer and server.

## From a VCF file to the screen

1. `catalog.py` finds the datasets by their file names and reads only the headers. `detect.py` works out the genome build, the type
   of analysis and the role of each sample. `<base>.meta.toml` overrides it.
2. `variant-ui index` reads each VCF once and writes one SQLite file. Multi-allelic sites are split into one row per allele, long
   variants are only counted, and the order of the table for every sort column is stored.
3. `variant-ui serve` opens the indexes read-only and answers GET and HEAD requests. It reads the headers of the VCF files, never the
   records.
4. The browser asks for blocks of rows, and draws only those that are visible.

The gene page also needs the places of the exons. `variant-ui genes` reads them from an annotation file that the instructor has downloaded, and
writes one small SQLite file per genome build, which the server looks things up in.

## Why pages are fast

- **Work is done while indexing**, where it is done only once.
- **The id of a row is its position in the unsorted table.** A page without filters and sorting is a range of ids, at any depth.
- **Sort orders are stored** (`sort_orders.py`): for every sort column, sample and direction, the ids of the whole table, in blocks of
  4096. A sorted page reads one or two blocks. The price is disk space, about 20 MB for each order of 5 million rows.
- **A search with filters runs once.** `views.py` keeps the matching ids in memory, 4 bytes each, so all further pages are slices. The
  views are shared by all users, which suits a class doing the same exercise.
- **The browser** fetches blocks ahead in the direction of scrolling and keeps a limited number of them
  (`table/blockCache.ts`). It draws less on a slow computer (`table/adaptive.ts`).

**The browser sorts only small results** (`table/sorting.ts`, `table/tableView.ts`), which it has completely anyway, and then needs no
request. To sort a whole genome it would first have to download it. Both sides must sort in the same way, which a
[recorded order](testing.md#recorded-sort-orders) checks.

## Searches cannot block the server

- **Worker processes** (`query_pool.py`). On indexes over 50,000 rows, searches run in processes of their own. Python runs only one
  thread at a time, and a search hands over millions of rows one by one. In threads, searches would take turns at every row,
  and all other requests would wait for them. Smaller indexes take a fraction of a second, less than the detour is worth.
- **Limits.** At most `VARIANT_UI_MAX_QUERIES` searches run, and `VARIANT_UI_MAX_WAITING` wait. Any more are refused at once with 503,
  and the browser tries again later. A request holds one of the server's 40 threads until it is answered, so without a limit
  a flood of searches would take all of them. 16 threads always stay free for ordinary pages, which are never refused.
- Equal searches that arrive together share one query.

## Where to find what

| File in `src/variant_ui/`             | Responsibility                                                               |
|---------------------------------------|------------------------------------------------------------------------------|
| `cli.py`, `config.py`                 | commands; settings from the environment                                      |
| `models.py`                           | types shared by all                                                          |
| `catalog.py`, `detect.py`             | finding datasets; build, analysis type and sample roles                     |
| `vcf_feed.py`, `vcf_reader.py`        | streaming a VCF; turning records into rows                                   |
| `normalize.py`                        | type and size of a variant, and what is skipped                              |
| `annotations.py`, `field_map.toml`    | VEP and SnpEff; names of the gnomAD and phenotype fields                     |
| `index_builder.py`                    | writing an index, and deciding whether that is necessary                     |
| `sort_orders.py`                      | sort columns, and the stored orders; used by indexer and server              |
| `store.py`                            | opening indexes, noticing new ones, reading rows                             |
| `views.py`, `query_pool.py`           | filters and sorting, cache, limits; worker processes                         |
| `gene_models.py`                      | building gene models from GFF3, and looking up a gene                        |
| `neighborhood.py`                     | hook for depth and quality around a variant, empty for now                   |
| `api.py`, `app.py`                    | routes and responses; errors, security headers, files of the interface      |

| In `frontend/src/`                    | Responsibility                                                               |
|---------------------------------------|------------------------------------------------------------------------------|
| `App.svelte`, `lib/router.ts`         | header, panel, help drawer; the state of the page as a URL                   |
| `pages/`                              | datasets, variants, gene, help                                               |
| `lib/api.ts`                          | client of the API, which waits when the server is busy                       |
| `lib/modes.ts`                        | columns and first filters for each type of analysis                          |
| `lib/table/`                          | scrolling, fetching, columns, sorting                                        |
| `lib/filters/`, `lib/details/`        | filter fields; side panel and links to databases                             |
| `lib/gene/`                           | place of a variant in a transcript; picture of the gene                      |
| `lib/guidance/`                       | tooltips and tour                                                            |
| `lib/help/`                           | user guide: drawer, search, and which topic explains what                    |

How to add to the program is described in [extending.md](extending.md).

## The user guide

`docs/user/*.md` and `docs/user/glossary.json` are the only source. `frontend/helpPlugin.ts` turns the Markdown into HTML during the
build, so the guide works offline and needs no route on the server. The browser loads it when help is first opened.

- **A new topic** is a file in `docs/user/`, and its name in `TOPICS` in `lib/help/helpIndex.ts`.
- **Links** between topics are written as in `[text](variant_table.md#sorting)`, and to the glossary as in
  `[text](glossary.json#vaf)`. No other links are allowed, and a link of another form stops the build. The tests find links to
  missing topics and headings.
- **"Learn more"** in the tooltips goes by `TERM_PLACES` in `helpIndex.ts`. The compiler demands an entry for each term of the glossary.
- **Changing a heading** changes its address. The tests tell where it was used.

## Security

- Only GET and HEAD are answered. Nothing is uploaded, and the server writes no files.
- The records of VCF files are parsed only by the indexer, and GFF3 files only by `variant-ui genes`.
- Paths are never made from a request: names are looked up among the files found in the directory.
- Values in SQL are always bound. Unknown parameters are refused.
- The Content-Security-Policy allows only files of the server itself, and no inline scripts or styles.
