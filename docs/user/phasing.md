# Phasing

You see this in the column "Phase set" of the table, and in the part "Phasing" of the details. Many files have no phasing. The column is
then left out, and the details say "Not phased".

You have two copies of each chromosome, one from each parent. If a gene has two heterozygous variants, it matters whether they are
on the same copy. Phasing is the information about that. It comes from single reads that cover both variants, or from the
genotypes of the parents.

## Phase set and haplotype

- The **phase set** is a group of variants whose arrangement relative to each other is known. Its name is often a number, the
  position of its first variant.
- The **haplotype** says on which of the two copies this variant is: `1|0` or `0|1`. The 1 stands for the variant. Which copy
  is written first is arbitrary, so the haplotype has a meaning only in comparison with others in the same phase set.

## Same copy or opposite copies

Four made-up variants of one child:

| Variant         | Phase set | Haplotype |
|-----------------|-----------|-----------|
| chr1:1,000 A>G  | 1000      | `0\|1`    |
| chr1:1,100 C>T  | 1000      | `0\|1`    |
| chr1:1,200 GTA>G | 1000     | `1\|0`    |
| chr1:9,000 T>C  | 9000      | `0\|1`    |

- The first two have the same phase set and the same haplotype. They are on the same copy (*cis*), and the other copy has neither.
- The first and the third have the same phase set, but opposite haplotypes. They are on opposite copies (*trans*). If both
  damage the same gene, no intact copy is left.
- The first and the fourth have different phase sets. Nothing is known about them, although both are `0|1`.

## Showing a phase set

"Show this phase set" in the details lists all variants of the set. It replaces all other filters, so that none is missing. Remove
the filter above the table to return to all variants.

The names of phase sets are unique only on one chromosome and in one sample. The button therefore also sets the chromosome.

## Common misreadings

- **"The same phase set means the same DNA copy."** It only means that the arrangement is known. Compare the haplotypes.
- **"0|1 is the copy from the father."** The order is arbitrary, unless whoever made the file says otherwise.
- **"0|1 in two different phase sets is the same copy."** Between sets nothing is known.
- **"Not phased means that the variants are on different copies."** It means that nobody knows.
