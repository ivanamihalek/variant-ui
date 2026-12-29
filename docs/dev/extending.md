# Extending Variant UI

Where to attach the extensions planned in [todo.md](todo.md): for each, the files to change, the contract to keep, and the tests to
add. For the structure of the program see [architecture.md](architecture.md).

## Rules for all extensions

- **Schema changes.** After any change of the tables, or of what they mean, increase `SCHEMA_VERSION` in `index_builder.py` and update
  [index_schema.md](index_schema.md). Every index made before is then reported as `incompatible` and refused with 409 until
  `variant-ui index` has built it again. Tell the instructors, as whole genomes take minutes each.
- **A new column of `variant` or `call`** goes into `VariantRow` or `CallRow` in `vcf_reader.py` and into `TABLES` in `index_builder.py`.
  The API passes it on by itself.
- **A new sort column** goes into `SortColumn` and `SORT_SQL` in `sort_orders.py`, and into `lib/table/sorting.ts`. It needs a stored order,
  hence a schema change, and about 20 MB for each direction per 5 million rows. Columns of `call` need this for each sample. Then
  [record the orders](testing.md#recorded-sort-orders) again.
- **A new filter** goes into `ViewRequest`, `View`, `make_view` and `build_sql` in `views.py`, and into `RowsQuery` and `lib/filters/`.
  Unknown parameters are refused with 422.
- **Changed responses.** Increase `API_VERSION` in `api.py`, or browsers go on using the answers that they have stored. If an answer
  depends on another file than the index, that file has to be part of the ETag, as in `read_gene`.
- **Slow work** belongs into indexing. If it has to be done by the server, run it in the worker processes (`query_pool.py`), as in threads
  it delays all other requests, and through `ViewCache`, so that it counts towards the limits on running and waiting searches. Otherwise
  a robot can use it to block the server.
- **The server** parses no VCF, BAM or similar files, and never makes a path from a request.
- **The Content-Security-Policy** forbids inline scripts and styles, and files from other servers. Style SVG with classes and attributes.
- **Texts.** New terms go into `docs/user/glossary.json`, and a new page into `placeFor` in `lib/help/helpIndex.ts`.

## Larger variants

Insertions, deletions and replacements with a known sequence, of more than 10 nucleotides.

- **Change:** the limit is applied only by `classify` in `normalize.py`, and comes from `VARIANT_UI_MAX_VARIANT_LENGTH`. Raising it shows longer
  variants without any change of the program; the indexes have to be built again. For variants with long alleles, add a column `end` to
  `variant`, and store the alleles cut short, with the full ones in a table of their own that only the details read.
- **Contract:** what is not shown is still counted in `skipped`. `size` stays the longer allele without the shared bases.
- **Region filter:** it goes by `pos`, and leaves out a deletion that starts before the region. With long deletions this matters: the
  condition in `build_sql` then has to be `pos <= end of region AND end >= start of region`. An SQL index on `pos` does not help with the
  second part, so limit `pos` by the longest variant of the file as well, stored in `meta`.
- **Interface:** show the end position and the length instead of the letters, as in `chr7:55,000,000-55,000,120, deletion of 120 bases`, in
  `lib/table/columns.ts`, `summarize` in `lib/details/describe.ts`, and the gene page, where `affectedBases` in `lib/gene/geneLayout.ts` gives the
  range. Draw a range there instead of a line. Links by position in `lib/details/links.ts` need a range too.
- **Tests:** `test_normalize.py` for sizes around the limit, `test_views.py` for deletions reaching into a region, `test_index_builder.py` for the
  counts, `geneLayout.test.ts` for variants over several exons.

## Copy number and structural variants

- **Change:** separate tables, rather than more columns in `variant`. These variants have an end, a length, a copy number, or a mate on
  another chromosome, and no sequence, so most columns of `variant` would be empty, and the stored orders would grow for nothing.
  - `copy_number(id, contig_id, start, end, copy_number, quality, filter, genes)`
  - `structural(id, contig_id, pos, end, type, length, mate_contig_id, mate_pos, quality, filter, genes)`

  `vcf_reader.py` skips them now, as `symbolic` and `breakend`. Let it yield them as rows of their own types, for `_load_rows` to insert.
- **Contract:** new routes next to `/rows`, for example `/api/datasets/{base}/{flavor}/copy_numbers`, with pages of the same form. There are
  thousands of rows at most, so they need no stored orders. Kinds that are still not shown stay in `skipped`. Zygosity, VAF and gnomAD
  frequencies do not apply, and must not be shown as if they were missing.
- **Interface:** tables of their own, with a switch above the table, a page in `lib/router.ts` and a topic in the guide.
- **Tests:** `test_index_builder.py` with `<DEL>`, `<DUP>` and a pair of breakends; `test_api.py` for the routes; a browser test for the switch.

## Offline annotation

No plug-in is needed: **the file name is the interface**. Write `<base>.annotated.vcf` next to `<base>.vcf`, and run `variant-ui index`.

- **Contract:** the records of the raw file, with an INFO field `CSQ` as written by VEP. The header line gives the order of the fields:
  `##INFO=<ID=CSQ,Number=.,Type=String,Description="... Format: Allele|Consequence|IMPACT|...">`. Entries are separated by commas and
  their values by `|`. These fields are read by `VepReader` in `annotations.py`; all but `Allele` may be missing:

  | Fields                                           | Used for                                                             |
  |--------------------------------------------------|----------------------------------------------------------------------|
  | `Allele`, `ALLELE_NUM`                           | which ALT allele the entry is for; the number is preferred           |
  | `SYMBOL`, else `Gene`                            | gene                                                                 |
  | `Feature`, `Feature_type`                        | transcript                                                           |
  | `HGVSc`, `HGVSp`                                 | changes in the coding sequence and the protein; version of the transcript |
  | `Consequence`, `IMPACT`                          | consequence and impact                                               |
  | `SWISSPROT`, else `TREMBL`                       | UniProt accession                                                    |
  | `MANE_SELECT` or `MANE`, `CANONICAL`, `PICK`     | which transcript to keep, in this order, then by severity            |
  | names in `field_map.toml`                        | gnomAD frequency, homozygotes, phenotypes; also as INFO fields       |

- **Transcripts** should be named with their version, from the same source as the gene models, so that the gene page draws the right one.
- **Tests:** in the annotation program. Here, one file of its output in `test_annotations.py`, made from synthetic variants.

## Offline prioritization

The file name is the interface here too. Write `<base>.prioritized.vcf`, and run `variant-ui index`.

- **Contract:** the annotated records **in the order of their rank**, the most important first. This order is kept, and is what is shown
  without sorting. Records may be left out. Keep position and alleles as they were, since the "Prioritize" button finds the selected
  variant in the other file by them.
- **Score and reason** are not read at present. They would be new INFO fields, for example `PRIORITY_SCORE` and `PRIORITY_REASON`, and new columns
  of `variant`, so a schema change. Show the reason in the details, and the score as a column only if the file has it
  (`columns_with_data` tells). Sorting by score is not needed, as it is the order of the file.
- **Tests:** `test_index_builder.py` for the order and the new columns; `details.spec.ts` for the reason.

## Neighborhood

Depth and quality of the bases around a variant. The hook is `NeighborhoodSource` in `neighborhood.py`.

- **Contract:** `summarize(dataset, sample, region)` returns a `NeighborhoodSummary`, or `None` if nothing is known. It is called for each
  sample when a variant is opened, by several threads at once, so it must be fast. `region_around` gives the region: 100 bases on
  each side. The result is the field `neighborhood` of each call in `/variants/{id}`. The default, `NoNeighborhood`, always gives `null`, and
  the interface shows nothing.
- **Do not estimate it** from the variants nearby. A VCF file does not tell whether a place without a variant was sequenced.
- **Change:** a BAM/CRAM or gVCF file is the source. Read it **while indexing**, so that the server stays free of file parsing, and store the
  summaries for each variant and sample, best as a table in the index. The source given to `create_app` then only reads this table. If
  the summaries are stored in another file, make that file part of the ETag of `read_variant`.
- **Finding the file:** look for `<base>.<sample>.bam` or similar in `catalog.py`, and add it to `describe_source`, so that a changed file is
  noticed.
- **Interface:** a row in the table of samples in `DetailsPanel.svelte`, only if one of the calls has a value.
- **Tests:** `test_neighborhood.py` has a fake source that reaches the response. Add a small synthetic BAM file for the reader, and a sample
  without one.

## Protein structure

The gene page has a section for it, which appears if `changesProtein` in `lib/details/describe.ts` says that the protein is changed.

- **Change:** replace the text in `Gene.svelte` by a component with [Mol*](https://molstar.org), loaded with `import()`, as the help is, so that
  no other page has to load it. Structure files, for example from AlphaFold DB, are downloaded by the instructor and stored in a
  directory of their own. The server lists it once and looks names up in the list, as `_add_ui` does.
- **Contract:** the UniProt accession (`protein_accession`) finds the structure, and the number in `protein_change` the amino acid. Check that
  the amino acid at this place is the expected one; if not, the transcript is of another isoform, and nothing must be marked. Without
  an accession or a structure, keep the link to UniProt.
- **Content-Security-Policy:** Mol* may need `blob:` workers or WebAssembly. Try it under the real server, and widen the policy in `app.py`
  as little as possible, best only for this page.
- **Tests:** a browser test that no other page loads Mol*, one for a missing structure, and one for an amino acid that does not fit.

## All transcripts per variant

- **Change:** `AnnotationReader.annotate` in `annotations.py` keeps the best entry of each allele. Return all of them, and store the others in a
  table `variant_transcript(variant_id, transcript, cds_change, protein_change, consequence, impact)`. The table of variants keeps showing the
  best one. This is a schema change, and the index may grow a lot: whole genomes have several entries per variant.
- **Contract:** a new list `transcripts` in `/variants/{id}`. The gene page can then let the user choose; `find_gene` in `gene_models.py` already
  finds any transcript by its accession.
- **Tests:** `test_annotations.py` for several entries per allele, `test_api.py` for the list.

## Stopping a search

- **Change:** the browser already ends requests that it no longer needs, but the server does not notice. The routes in `api.py` run in
  threads, so watch `request.is_disconnected()` from an async route, and tell the worker to stop. In the worker, SQLite stops with
  `connection.interrupt()`, called from a second thread.
- **Contract:** equal searches share one query (`ViewCache`), so it may be stopped only if nobody waits for it any more. A stopped search
  gives its turn back, and is not kept in the cache.
- **Tests:** `test_views.py` for a search shared by two requests of which one goes away; `test_api.py` for the free turn.

## Gene models

What the gene page is built on. `variant-ui genes` writes `genes.<build>.sqlite` into the index directory (`gene_models.py`), with a schema version
of its own, `GENE_SCHEMA_VERSION`.

- **Other sources:** the reader takes GFF3 files of Ensembl and MANE, with Ensembl or RefSeq names. Transcripts are found by accession, so RefSeq
  names in a VCF file need gene models with RefSeq names. MANE lists the partner of each transcript in `Dbxref`, which is not used yet.
- **Tests:** `test_gene_models.py`, with a few lines of the new kind of file.
