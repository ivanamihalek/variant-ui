# Germline variants

With a dataset marked "Germline", the table shows the depth, quality, genotype, zygosity and genotype quality of one sample.
Germline variants were inherited, or arose in the egg or sperm cell. They are therefore in all cells of the body, and a
blood sample is enough to find them.

If the file has several samples, choose one [above the table](variant_table.md#choosing-a-sample).

## Genotype and zygosity

People have two copies of each chromosome, except for X and Y in males. The genotype says what is on the two copies: 0 stands for the
reference allele, 1 for the first alternative, and 2 for the second one.

| Genotype | Zygosity     | Meaning                                                       |
|----------|--------------|---------------------------------------------------------------|
| 0/0      | reference    | neither copy has the variant                                  |
| 0/1      | heterozygous | one copy has it                                               |
| 1/1      | homozygous   | both copies have it                                           |
| 1/2      | heterozygous | the copies have two different variants                        |
| 1        | one copy     | there is only one copy, as for X in males                     |
| ./.      | not called   | the data were not enough to tell                              |

With `|` instead of `/`, it is also known which copy has which allele. See [Phasing](phasing.md).

An example of 1/2 is chr1:119,555,984 in `germline.demo`. One copy has C>T and the other C>G. Each has a row of its own in the
table, and both rows have the genotype 1/2.

## What to expect from the reads

A heterozygous variant should be in about half of the reads, and a homozygous one in nearly all of them. The share of the reads
is called [VAF](quality_and_depth.md#vaf), and is shown in the details. A VAF far from 0.50 and 1.00 in germline data is a
reason to doubt the genotype, above all if the depth is low.

## Dominant and recessive diseases

- For a **dominant** disease, one changed copy of the gene can be enough, so look at heterozygous variants too.
- For a **recessive** disease, both copies have to be changed. Either the same variant is homozygous, or there are two different ones
  in the same gene, one on each copy. This is called *compound heterozygous*, and needs [phasing](phasing.md) or the genotypes of
  the parents to prove.

## Comparing a family

The details show all samples side by side. Three questions help:

- Does the child have the variant from the mother, the father, or both?
- Does the child have a variant that neither parent has? It may be new (*de novo*), but more often it is an error, or was
  missed in a parent because of low depth.
- Is the child homozygous, and is each parent heterozygous? This is the typical picture of a recessive disease.

In `germline.demo` the genotypes of CHILD, MOTHER and FATHER were drawn at random, so they often contradict the rules of
inheritance. In real data, such a contradiction is a sign of an error.

## Common misreadings

- **"Homozygous means harmful."** It only means that both copies are the same. Everybody has a great many harmless homozygous
  variants.
- **"Two heterozygous variants in one gene mean that both copies are damaged."** They may be on the same copy, which leaves the
  other one intact.
- **"0/1 and 1/0 are different."** Without `|` the order has no meaning.
- **"The parents are not in the table, so they do not have the variant."** Look at the details, where all samples are listed.
  "Not called" is not the same as "reference".
