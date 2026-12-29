# Variant details

Click a row of the table to open a panel on the right. It starts with the position and a sentence that sums up the variant, for
example "The base A is replaced by C at chr17:64,986,521, in or near the gene FAKE16. It is predicted that it changes one
amino acid of the protein." Below are the details, in groups.

Drag the left edge of the panel to make it wider. The arrow keys lead to the next and the previous variant. Escape closes
the panel. "Not in this file" means that the file has no such value, which is common.

## Gene and transcript

A **transcript** is one version of the RNA made from a gene. Many genes have several, and a variant can have a different effect on
each. This program shows only one of them.

The changes are written in HGVS notation:

- `c.15A>G`: base 15 of the coding sequence changes from A to G.
- `p.Arg175His`: amino acid 175 of the protein changes from arginine to histidine.
- `p.Arg175Ter` or `p.Arg175*`: the protein stops at this place.
- `p.Arg175=`: the protein stays the same.

The numbers in this notation depend on the transcript, so name the transcript together with the change.

"Show where it falls in the gene" opens a [picture of the gene](gene_view.md) with its exons and introns.

## Consequence and impact

The **consequence** is what a program predicts from the position of the variant in the gene. The **impact** is a rough grading:

| Impact   | Meaning                                        | Example                                |
|----------|------------------------------------------------|----------------------------------------|
| HIGH     | the protein is probably cut short or lost      | stop gained, frameshift                |
| MODERATE | the protein is changed but probably still made | missense: one amino acid is replaced   |
| LOW      | probably harmless for the protein              | synonymous: the protein stays the same |
| MODIFIER | outside the coding sequence, or hard to predict | intron                                |

## Evidence

This part shows how well the sequencing data support the variant. The table has a column for each sample of the file, with
genotype, depth, reads and VAF. [Depth, quality and allele fraction](quality_and_depth.md) explains these numbers and how to
judge them together.

## Population frequency

gnomAD is a database of variants found in a very large number of people. The **frequency** is the share of all copies of the
chromosome, in these people, that have the variant. The **homozygotes** are the people who have it on both copies.

- A variant that is common in the population seldom causes a severe inherited disease.
- If healthy people have a variant on both copies, it is unlikely to cause a severe recessive disease of childhood.

In `germline.demo`, the variant chr1:5,566,786 G>A has no frequency. It changes an amino acid of FAKE17. It would be wrong to
call it disease-causing for that reason: we only know that the file has no frequency for it.

## Phasing

This part appears empty for most files. See [Phasing](phasing.md) for what a phase set and a haplotype are.

## Phenotypes

Traits or diseases that the annotation connects with the gene or the variant. At most three are shown. The connection may be with
the gene in general, and not with this particular change.

## Links

The links lead to gnomAD, ClinVar and UniProt, and open in a new tab. This program sends nothing to these sites until you click.
A link that goes by position finds everything at this position, so check that the alleles are the same as in your variant.
Genes with made-up names, such as FAKE16, will not be found.

## Common misreadings

- **"It is missing from gnomAD, so it causes the disease."** Missing means very rare, or not looked up, or in a region that is
  hard to sequence. Most rare variants are harmless.
- **"HIGH impact means disease."** It means that the protein is probably damaged. Many genes can lose one copy without any
  effect on health.
- **"The consequence is a result of an experiment."** It is a prediction from the position alone.
- **"The gene is listed with a disease, so this variant causes it."** Other changes in the same gene may cause it, and this
  one may not.
