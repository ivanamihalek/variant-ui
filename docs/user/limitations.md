# Limitations

Below the table you may see a line such as "Not in this table, which shows only small variants: 1 larger variant (over 10 bases)".
This page explains what is missing, and what this program cannot tell you.

## Not for clinical use

This program is for teaching. It has not been tested for medical use, it leaves out whole classes of variants, and its data may be
out of date. Never use it to make or to exclude a diagnosis. Those who are worried about a variant of their own should ask a doctor
or a genetic counselor.

## Variants that are not shown

Only small variants are in the table, usually up to 10 bases. The rest are counted by type below the table:

| In the note                      | What it is                                                                     |
|----------------------------------|--------------------------------------------------------------------------------|
| larger variant                   | an insertion, deletion or replacement over the limit                           |
| structural variant               | a large change without its exact sequence, such as the loss of a whole gene    |
| breakend                         | a place where two distant pieces of DNA are joined                             |
| allele removed by another deletion | the position lies in a deletion that is listed elsewhere                     |
| record without a variant         | a position that is the same as the reference                                   |
| record that could not be read    | a damaged line in the file                                                     |

`germline.demo`, for example, has 52 variants in the table, and 1 larger one that is not shown. **The most important variant of a
sample may be among those not shown.**

## What the file does not say

- **Places without a variant.** That a position is not listed can mean that it is the same as the reference, or that it was not
  sequenced well enough. The file does not tell which.
- **Depth between the variants** is not known, for the same reason.
- **Other transcripts.** Only one transcript of each gene is shown. The variant may have another effect on others.

## Where the information comes from

Genes, consequences, frequencies and phenotypes were added to the file before it came to this program, which does not look
anything up. Databases change, so the pages behind the [links](variant_details.md#links) may say something else than the table.

Zygosity is worked out from the genotype alone.

## Common misreadings

- **"There is no variant in my gene, so the gene is intact."** A large deletion of the whole gene would not be in the table.
- **"The table has everything that differs from the reference."** Look at the note below the table for what was left out.
- **"The program says so, so it is true."** It shows what other programs predicted. Check the evidence, and the sources.
