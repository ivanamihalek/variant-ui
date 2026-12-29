# Gene view

The gene view shows where a variant falls in its gene. Open it with "Show where it falls in the gene" in the
[details of a variant](variant_details.md#gene-and-transcript). "Back to the table" returns to the table as you left it.

The sentence above the picture says the same in words, for example "This variant lies in exon 2 of 4, in the part that codes for the
protein."

## Exons, introns and strand

- **Exons** are drawn as boxes. They stay in the finished RNA.
- **Introns** are drawn as the line between the boxes. They are cut out of the RNA.
- The **coding region** is the thick part of the boxes. It is translated into protein. The thin parts are the untranslated regions
  (UTR): they belong to the RNA, but not to the protein. The boxes of a noncoding gene are all thin.
- The **strand** is the direction in which the gene is read. Small arrows show it. The start of the gene is marked 5′, and its end 3′.

Positions always rise from left to right, as in the table. A gene on the reverse strand is therefore read from right to left, and its
exon 1 is on the right.

In `gene_demo`, compare FAKE51 on the forward strand with FAKE52 on the reverse strand. The variant chr1:1,108,050 T>C lies in exon 1
of FAKE52, although it has the highest position of all variants in this gene.

## Scale

Introns are often a hundred times longer than exons. In the picture they are shortened, all to the same width, so that the exons
can be seen. You can compare the lengths of the exons with each other, but not with those of the introns.

"True scale" draws everything at its real length. It shows how little of a gene is made up of exons.

## Which transcript is drawn

A gene can have several transcripts with different exons. The picture shows the one that the file names for the variant. Its name and
version are below the picture. **MANE Select** marks the transcript that is recommended for describing variants of this gene.

- If the server has only another version of the transcript, that one is drawn, and a note says so. Its exons may have other ends. This
  is the case for FAKE52 in `gene_demo`.
- If the server does not have the transcript at all, another one of the same gene is drawn, and a note says so. The consequence in the
  file may then not fit the picture.

## The variants in the picture

Your variant is marked by the line with the label "This variant". The dots are the other variants that the same file has between the
ends of the transcript. A stronger predicted impact is drawn higher and in a stronger color. Point at a dot for its name, or open
"List of the other variants". Dots of the same impact that would cover each other are joined.

These are all variants of the file, in any of its samples. The filters of the table do not apply here. Variants
[too large for the table](limitations.md#variants-that-are-not-shown) are missing here too.

A variant that is outside the transcript is drawn at the edge, and the sentence above the picture gives the distance. In `gene_demo`,
the variant chr1:1,026,800 C>G lies 1,000 bases after the end of FAKE51.

## Protein structure

This part appears only if the variant is predicted to change the protein. A view of the structure is planned. Until then,
the link leads to the protein in UniProt.

## When there is no picture

The places of the exons are not in the variant file. They come from an annotation that your instructor has to add for each
[genome build](choosing_a_dataset.md#genome-build). If it is missing, the page says how to add it. There is also no picture if the
file names no gene for the variant, if the genome build is unknown, or if the annotation does not have the gene.

## Common misreadings

- **"The variant is in an intron, so it does nothing."** Close to an exon it can disturb how the RNA is put together, and a few
  variants deep in an intron do so as well.
- **"The variant is in an exon, so it changes the protein."** It may lie in an untranslated region, or change the DNA but not the
  protein.
- **"There are no variants in this exon, so it is intact."** It may not have been sequenced well enough, or the variant may be too
  large to be shown.
- **"Introns are about as long as exons."** They are only drawn that way. Switch to true scale.
