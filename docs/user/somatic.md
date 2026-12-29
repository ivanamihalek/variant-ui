# Somatic variants

With a dataset marked "Somatic", the table shows the depth and the [VAF](quality_and_depth.md#vaf) of the tumor, and, if there is one,
of the normal sample. Somatic variants arose during life, in some of the cells of the body. A tumor grows from such cells.

The filter "PASS only" is [switched on at the start](#pass-only).

## Tumor with normal

Normal tissue of the same person, often blood, was sequenced as well. The table shows both side by side:

| Tumor VAF | Normal VAF          | Probably                                                                 |
|-----------|---------------------|--------------------------------------------------------------------------|
| clearly above 0 | near 0        | somatic: it arose in the tumor                                           |
| any       | about 0.50 or 1.00  | inherited, and therefore in all cells                                    |
| clearly above 0 | small, not 0  | somatic, with a few tumor cells in the normal sample, or an error        |

This works only if the normal sample has enough reads. With a low normal depth, an inherited variant can be missed in the normal
sample, and then looks somatic.

Two examples from "Tumor with matched normal", where the numbers are made up:

- chr1:8,943,489 T>G has a tumor VAF of 1.00 with 32 reads, and a normal VAF of 1.00 with 11 reads. It is in the normal tissue
  as well, so it looks inherited.
- chr1:26,924,833 G>A has a tumor VAF of 0.41 with 58 reads, and a normal VAF of 1.00, but with only 6 reads. It looks inherited too,
  but 6 reads are too few to be sure of the exact value.

## Tumor only

Only the tumor was sequenced. A yellow note above the table reminds you that inherited variants cannot be fully excluded. Without
normal tissue, a rare inherited variant looks the same as one that arose in the tumor.

These are hints that a variant was inherited, but no proof:

- a VAF near 0.50 or 1.00
- a known population frequency, above all if it is not very small

In `tumor_only`, the variant chr17:64,986,521 A>C has a VAF of 0.45 and a gnomAD frequency of 9.71e-03, which is about 1 in 100.
Both fit an inherited variant.

## Tumor VAF

A heterozygous somatic variant in all cells of a pure tumor sample has a VAF of about 0.50. Usually it is lower, because

- the sample also contains normal cells
- only some of the tumor cells have the variant
- the tumor has more copies of this region, without the variant.

It can also be higher, if the tumor has lost the other copy. For example, if 60% of the cells in the sample are tumor cells, and
all of them have the variant on one of two copies, expect a VAF of about 0.30.

## PASS only

Variant callers apply a series of checks, and mark a variant with PASS if it passed all of them. In somatic data most of the
variants that fail are errors, so only those with PASS are shown at first. Remove "PASS only" above the table to see the rest. The entry
[Filter](quality_and_depth.md#filter) in the details names the checks that failed.

## Common misreadings

- **"The dataset is somatic, so every variant in it is somatic."** Not without a normal sample, and not for certain with one.
- **"A low VAF means an error."** It can be a real variant in some of the tumor cells. Look at the number of reads.
- **"A VAF of 0.30 means that 30% of the cells have the variant."** Usually only one of two copies is changed, so the share of
  cells is about twice as high.
- **"A normal VAF of 0 excludes inheritance."** Only if the normal depth is high enough.
- **"The variant with the highest VAF drives the tumor."** It may be an early but harmless one, or inherited.
