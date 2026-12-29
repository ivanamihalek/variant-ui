# Choosing a dataset

The first page shows one card for each dataset. A card has the title, sometimes a description, the genome build, the type of
analysis, and the files of the dataset. Click a card to open it. "All datasets", above the table, leads back here.

## The files of a dataset

A dataset can have up to three files, which normally hold the same variants:

| File               | What it has                                                                         |
|--------------------|-------------------------------------------------------------------------------------|
| variants as called | what the variant caller wrote: positions, alleles, quality, reads                   |
| annotated          | the same, with genes, predicted consequences and population frequencies added       |
| prioritized        | the same, in an order chosen by whoever made the file, often the most interesting first |

The card says which one opens first. This is the prioritized file if there is one, then the annotated one, and otherwise the
variants as called. The "Prioritize" button above the table [switches between them](variant_table.md#prioritization).

For example, `germline.demo` has all three files, while `germline_grch37` has only the variants as called. Its table therefore has
no genes and no frequencies.

## Genome build

The build is the version of the human reference genome: GRCh37 (also called hg19) or GRCh38 (hg38). The same variant has
different positions in the two. Always give the build together with a position, and compare positions only within the same
build.

If a card says "Genome build unknown", the file does not tell. You can still browse it, but links that depend on the build
are left out, as they could lead to a different variant.

## Type of analysis

- **Germline**: inherited variants, present in all cells of the body. See [Germline variants](germline.md).
- **Somatic, tumor with normal**: a tumor compared with normal tissue of the same person. See
  [Somatic variants](somatic.md#tumor-with-normal).
- **Somatic, tumor only**: a tumor without such a comparison. See [Somatic variants](somatic.md#tumor-only).

The type of analysis decides which columns the table has.

## Datasets that cannot be opened

A gray card with "Cannot be opened" has no file that is ready for viewing. The text next to each file says why. Only your
instructor can change this.

A file may also be marked as changed since it was prepared. It can be opened, but the variants shown may be out of date.

## Common misreadings

- **"The prioritized file has the real variants, and the others are left out."** All three files usually have the same
  variants. Only the order and the added information differ.
- **"The position is the same in my other file, so it is the same variant."** Only if both files use the same build.
- **"A dataset without genes has no variants in genes."** It only means that nobody has added the annotation.
