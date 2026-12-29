# Variant UI

A read-only teaching server for browsing VCF files. An instructor puts VCF files into a directory and indexes them. Students choose a
dataset in the browser, scroll, sort and filter the table of variants, and click a variant for its details. Tooltips and a built-in
guide explain what they see.

**For teaching, not for clinical use.**

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) 24 or 26.

```bash
uv sync
uv run python tests/synthetic.py data/vcf     # write synthetic example datasets
uv run variant-ui index                       # build the indexes that the server reads
(cd frontend && npm ci && npm run build)      # build the user interface
uv run variant-ui serve                       # run the server on http://127.0.0.1:8000
```

## Documentation

**For students**: the [user guide](docs/user/index.md), also under "Help" on every page of the program.

**For instructors**
- [Adding datasets](docs/dev/adding_datasets.md): file names, descriptions, indexing, gene models
- [Indexing notes](docs/admin/indexing_notes.md): why columns can be empty
- [Large files and server load](docs/admin/large_files_and_load.md)

**For developers**
- [Setup](docs/dev/setup.md): installation, development servers, settings
- [Architecture](docs/dev/architecture.md): how it works, and where to find what
- [API](docs/dev/api.md) and [index schema](docs/dev/index_schema.md)
- [Testing](docs/dev/testing.md)
- [Extending](docs/dev/extending.md): where to attach planned features
- [To do](docs/dev/todo.md)
