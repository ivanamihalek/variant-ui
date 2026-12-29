# Large files and server load

Notes for whoever runs the server. For the settings see [setup.md](../dev/setup.md#settings), for problems with the contents of VCF
files see [indexing_notes.md](indexing_notes.md), and for all measurements see [api.md](../dev/api.md#measurements).

## Indexing in the background

A file of 5 million rows and two samples took about 12 minutes to index. To keep the indexing running after the terminal
is closed, start it from the project directory with:

```bash
PYTHONUNBUFFERED=1 nohup uv run variant-ui index > data/index.log 2>&1 &
tail -f data/index.log              # follow the progress; Ctrl-C stops only tail
pgrep -af "variant-ui index"        # is it still running?
```

The log is in `data/`, which git ignores, as it contains the names of the files. `PYTHONUNBUFFERED=1` makes all messages
appear in it at once. The run is over when the last line of the log is, for
example, `6 indexed, 0 unchanged, 0 failed`. Files that failed are listed above it, with the reason.

- Set the `VARIANT_UI_*` variables to the same values as for the server, or the indexes are written elsewhere.
- The server can stay on. Each new index replaces the old one only when it is complete, and is noticed without a restart.
- Start only one indexing at a time. Two would do the same work twice.
- If it is interrupted, run the same command again: files that are already done are skipped. The interrupted file starts from
  the beginning.
- A killed run can leave a directory `.building-...` in the index directory. Delete it when no indexing is running.
- Leave enough free disk space. The index of the file above takes 1.68 GB, and an existing index is kept until the new one
  is complete. A file that is not in genomic order needs room for a second copy while it is sorted.

## After an upgrade: `incompatible` indexes

When a new version of the program changes the index format, the old indexes are listed as `incompatible`, and their data
is not shown until they are rebuilt. Run `variant-ui index`; `--force` is not needed. This applies to all indexes made before
schema version 2, which added the stored sort orders.

## Slow or busy servers

Searches (requests with filters) run a few at a time, and a few more wait for their turn. Any others are refused at once,
with a message to try again. Pages without filters are never refused.

With the default settings, on a computer with eight processor cores, 100 different searches of 5 million rows were sent at
once: 12 were answered and 88 were refused. The slowest answer took 29.85 s, just under the limit of 30 s after which a
waiting search is given up. On a slower computer, some would exceed it.

| What you see                                            | What to do                                                    |
|---------------------------------------------------------|---------------------------------------------------------------|
| searches fail after waiting for 30 s                    | lower `VARIANT_UI_MAX_WAITING`, for example to 4, so that they are refused at once instead |
| searches are refused, although the processor is not busy | raise `VARIANT_UI_MAX_QUERIES`, up to the number of cores less one |
| ordinary pages are slow during searches                 | lower `VARIANT_UI_MAX_QUERIES`                                |

Restart the server after changing a setting.

## No SQL indexes on quality and gnomAD frequency

Schema version 2 has no SQL indexes on the columns `qual` and `gnomad_af`. SQLite did not use them for any of the 13 filters
tried on 5 million rows, and the filters took about the same time without them. Sorting by these columns uses the stored
sort orders instead.

## Not measured yet

- **A prioritized file with millions of rows.** Its rows keep the order of the file, so sorting by position is done
  differently from the other files.
- **Real annotated data.** All times and sizes come from synthetic files. Real annotations can be much longer, which makes
  indexing slower and the index larger.
