# To do

Planned extensions, in no particular order. This is the maintained list.

- **Depth and quality in neighboring regions.** How well the surroundings of a variant were sequenced. A VCF file has only the positions
  with a variant, so this needs BAM/CRAM or gVCF files. Do not estimate it from the variants nearby.
- **Our own offline annotation**, writing `<base>.annotated.vcf`
- **Our own offline prioritization**, writing `<base>.prioritized.vcf`
- **Larger variants**: those longer than 10 nucleotides, copy number variants and structural variants
- **Protein structure view**
- **All transcripts per variant.** At present the index keeps one.
- **Stopping a search when the browser that asked for it has gone away.** At present it runs to its end, and keeps its turn until then.
