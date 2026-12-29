# To do

Planned extensions, in no particular order. This is the maintained list. The links lead to where and how to
attach each of them.

- **[Depth and quality in neighboring regions](extending.md#neighborhood).** How well the surroundings of a variant were sequenced. A VCF file has only the positions
  with a variant, so this needs BAM/CRAM or gVCF files. Do not estimate it from the variants nearby.
- **[Our own offline annotation](extending.md#offline-annotation)**, writing `<base>.annotated.vcf`
- **[Our own offline prioritization](extending.md#offline-prioritization)**, writing `<base>.prioritized.vcf`
- **[Larger variants](extending.md#larger-variants)**: those longer than 10 nucleotides
- **[Copy number and structural variants](extending.md#copy-number-and-structural-variants)**
- **[Protein structure view](extending.md#protein-structure)**
- **[All transcripts per variant](extending.md#all-transcripts-per-variant).** At present the index keeps one.
- **[Stopping a search](extending.md#stopping-a-search) when the browser that asked for it has gone away.** At present it runs to its end, and keeps its turn until then.
