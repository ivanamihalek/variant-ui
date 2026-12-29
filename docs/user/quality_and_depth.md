# Depth, quality and allele fraction

The table shows how many reads there are (depth), and how sure the variant caller was (quality). In the details, the
part "Evidence" adds the reads with each allele, the VAF and the filter. Together they tell you whether to believe that a
variant is real.

## Depth

A sequencing machine reads the DNA in short pieces, called reads. The depth is the number of reads that cover the position. The more
there are, the less chance matters.

"Reads REF / ALT" splits them: 5 / 22 means that 5 reads have the reference allele and 22 have the variant. The two can add up to
less than the depth, as some reads are uninformative or have another allele.

What counts as enough depends on the experiment. For inherited variants, 20 to 30 reads are often taken as a minimum, and more
for tumors. "Minimum depth" in the filters hides variants with fewer reads.

## VAF

VAF is the variant allele fraction: the share of the reads that have the variant. 5 / 22 gives 22 of 27, or 0.81.

| Expected VAF | For                                                              |
|--------------|------------------------------------------------------------------|
| about 0.50   | an inherited variant on one of two copies                        |
| about 1.00   | an inherited variant on both copies                              |
| often lower  | a variant of a [tumor](somatic.md#tumor-vaf)                      |

**At low depth, VAF is unreliable.** In `germline.demo`, FATHER has 5 reads at chr2:88,917,673, all of them with the insertion, so
the VAF is 1.00 and the genotype homozygous. But if only one of his two copies had the variant, 5 reads would still all show it with a
chance of 1 in 32, or 0.03. Among thousands of variants, this happens often. With 30 reads, it practically never happens.

## Quality

The quality (QUAL) says how sure the variant caller is that there is a variant at this position at all. It is on a logarithmic
scale:

| Quality | Chance of an error |
|---------|--------------------|
| 10      | 1 in 10            |
| 20      | 1 in 100           |
| 30      | 1 in 1000          |

It belongs to the position, not to one sample. Different programs calculate it in different ways, so do not compare it between
datasets. Some, above all those for tumors, leave it out.

## Genotype quality

The genotype quality (GQ) says how sure the caller is of the genotype of this sample, on the same scale. A variant can be
certain while its genotype is not: it is clear that something differs, but not whether one or both copies do.

## Filter

PASS means that the variant passed all checks of the variant caller. Otherwise the names of the failed checks are listed, and an error
is more likely. An empty value means that no checks were made. "PASS only" also hides those variants.

## Reading them together

Ask in this order:

1. Is the filter PASS?
2. Are there enough reads? If not, stop here: neither the VAF nor the genotype can be trusted.
3. Does the VAF fit the genotype, or what you expect in a tumor?
4. Is the quality high?

## Common misreadings

- **"The VAF is 1.00, so it is homozygous."** Not with 5 reads.
- **"High quality means that the variant is important."** It only means that it is probably real.
- **"Quality 40 is twice as good as 20."** The scale is logarithmic: the chance of an error is 100 times smaller.
- **"A higher depth is always better."** A depth far above that of other variants can mean that reads from several similar places in the
  genome were put in the same place by mistake.
- **"The depth of the variants tells how well the region was sequenced."** The file has only positions with a variant. It says
  nothing about the places in between.
