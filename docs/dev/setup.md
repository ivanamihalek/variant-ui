# Setup

## Requirements

- [uv](https://docs.astral.sh/uv/), which also installs Python 3.12 if it is missing
- [Node.js](https://nodejs.org/) 24 or 26, to build the user interface; `node --version` tells which one you have. With
  [nvm](https://github.com/nvm-sh/nvm): `nvm install 26`

## Installation

In the directory of the project:

```bash
uv sync
uv run python tests/synthetic.py data/vcf     # write synthetic example datasets
uv run variant-ui list                        # list the datasets
uv run variant-ui index                       # build the indexes that the server reads
uv run variant-ui genes --build GRCh38 data/vcf/gene_demo.gff3   # made-up genes for the gene page
(cd frontend && npm ci && npm run build)      # build the user interface
uv run variant-ui serve                       # run the server until Ctrl-C
```

Then open <http://127.0.0.1:8000>. To show your own files, see [adding_datasets.md](adding_datasets.md).

`serve` accepts connections only from the same computer, unless another address is given with `--host`. The port is set with
`--port`.

**When to restart the server**

| After                                   | Restart `variant-ui serve`?                                                  |
|-----------------------------------------|------------------------------------------------------------------------------|
| adding a dataset, or building its index | no, it is noticed by itself                                                  |
| building the user interface             | yes, as the files of the interface are listed only at the start              |
| a change of the settings or the Python code | yes                                                                      |

## Developing

Run the server in one terminal, and the development server of the interface in another. It shows changes at once, also those of the
user guide in `docs/user/`.

```bash
uv run variant-ui serve
```

```bash
cd frontend
npm run dev         # prints its address, normally http://localhost:5173
```

Requests for `/api` are passed on to port 8000, or to the address in `VARIANT_UI_API`. The development server does not send the
Content-Security-Policy, so check new kinds of content under the real server too. For the tests, see
[testing.md](testing.md).

## Settings

The settings are environment variables. Set them to the same values for `index` and `serve`.

| Variable                        | Default         | Meaning                                                     |
|---------------------------------|-----------------|-------------------------------------------------------------|
| `VARIANT_UI_VCF_DIR`            | `data/vcf`      | directory with the VCF files                                |
| `VARIANT_UI_INDEX_DIR`          | `data/index`    | directory for the indexes                                   |
| `VARIANT_UI_MAX_VARIANT_LENGTH` | `10`            | longest variant shown, in nucleotides; after a change, index again |
| `VARIANT_UI_UI_DIR`             | `frontend/dist` | directory with the built user interface                     |
| `VARIANT_UI_CACHE_MB`           | `500`           | memory for the results of searches, in MB                   |
| `VARIANT_UI_MAX_QUERIES`        | processor cores less one, 1 to 4 | searches running at the same time          |
| `VARIANT_UI_MAX_WAITING`        | `8`             | searches waiting for their turn; more are refused           |

Relative paths start from the directory in which the command is run.

## Settings for a weak server

- **`VARIANT_UI_MAX_QUERIES`**: the number of cores less one, so that one is left for ordinary pages. With one or two cores, use 1. In a
  container the number of cores found may be that of the whole machine, so set it yourself. Each running search is a
  process of about 60 MB.
- **`VARIANT_UI_MAX_WAITING`**: a search that has waited for 30 s is given up, so there is no use in a longer queue than can be
  worked off in that time. Estimate it as 30 s × `VARIANT_UI_MAX_QUERIES` / (time of a slow search). If a slow search takes
  10 s, and one runs at a time, use 2 or 3. Students then get "server is busy" at once, and the browser tries again by itself.
- **`VARIANT_UI_CACHE_MB`**: a result takes 4 bytes per matching variant, so at most 20 MB for 5 million. 100 MB hold at least five of
  the largest ones, and many more of the usual size. If there is too little, equal searches run again and again.

For example, for two cores and 2 GB of memory:

```bash
export VARIANT_UI_MAX_QUERIES=1 VARIANT_UI_MAX_WAITING=3 VARIANT_UI_CACHE_MB=200
uv run variant-ui serve
```

These are starting values, not measured ones. What to change when the server is slow or refuses too much is described in
[large_files_and_load.md](../admin/large_files_and_load.md#slow-or-busy-servers).
