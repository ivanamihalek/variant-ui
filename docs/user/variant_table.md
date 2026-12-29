# The variant table

Every row is one variant. Above the table are the name of the dataset, its type of analysis and genome build, the buttons, and
the numbers of the rows you are looking at, such as "rows 1-20 of 52". Click a row to open its
[details](variant_details.md).

If one position has two different alternatives, each has its own row. In `germline.demo`, the position chr1:119,555,984 has two
rows: C>T and C>G.

## Columns

| Column                        | What it shows                                                                            |
|-------------------------------|------------------------------------------------------------------------------------------|
| Location                      | chromosome and position, counted from 1                                                  |
| REF>ALT                       | the bases in the reference genome, and what was found instead                            |
| Gene                          | the gene that the annotation names for this place                                        |
| CDS change, Protein change    | what changes in the coding sequence and in the protein                                   |
| Depth, Quality                | how much [evidence](quality_and_depth.md) there is                                       |
| Genotype, Zygosity, Genotype quality | what the sample has on its two copies; only for [germline](germline.md) data      |
| Tumor and normal depth, VAF   | the reads of each sample; only for [somatic](somatic.md) data                            |
| gnomAD frequency, Homozygotes | how common the variant is in the [general population](variant_details.md#population-frequency) |
| Phase set                     | which variants are [known to be on the same or on opposite DNA copies](phasing.md)       |
| Phenotypes                    | traits or diseases connected with the gene or variant                                    |

Columns for which the file has no data at all are left out, and listed below the table. An empty cell means that the file
has no value for this variant. It does not mean zero.

Very small numbers are written with an exponent: 9.71e-03 is 0.00971, or about 1 in 100.

## Types of variants

| Type      | What happens                                       | Example of REF>ALT |
|-----------|----------------------------------------------------|--------------------|
| SNV       | one base is replaced by another                    | A>G                |
| MNV       | neighboring bases are replaced by as many others   | AC>GT              |
| insertion | bases are added                                    | C>CAAAC            |
| deletion  | bases are missing                                  | GCCTAG>G           |
| delins    | bases are replaced by a different number of bases  | AC>TGG             |

Insertions and deletions are written with one unchanged base in front. C>CAAAC is thus an insertion of AAAC, and GCCTAG>G a
deletion of CCTAG.

## Moving around

- Scroll with the mouse, or type a number into "Go to row".
- Once you have clicked into the table, the arrow keys, Page Up, Page Down, Home and End work too. If details are open, the arrow
  keys lead from one variant to the next.
- Gray bars instead of text are rows that are still on their way.
- The address in the browser contains the dataset, the filters, the sorting, the row and the selected variant. Copy it to show
  someone else exactly what you see, or to come back later.

## Sorting

Click the name of a column to sort by it, click again to turn the order around, and once more to return to the order of the
file. An arrow marks the sorted column. Empty cells always come last. Columns that cannot be sorted do not react.

## Choosing a sample

If the file has several samples, choose one above the table. Genotype, depth, VAF and phase are those of the chosen sample, and
also filtering and sorting by them. In `germline.demo` you can choose between CHILD, MOTHER and FATHER. The
[details](variant_details.md#evidence) always show all samples side by side.

## Filters

"Filters" opens a row of fields. The table then shows only the variants that match **all** of them. The filters in use are listed above
the table. Remove one with ×, or all of them with "Clear all filters".

- **Gene** needs the whole symbol. `FAKE1` does not find FAKE17.
- **Region** takes a chromosome (`chr7`), one position (`chr7:55000000`), or a range (`chr7:55,000,000-55,200,000`).
- **Impact** and **Type**: with nothing chosen, all are shown. With several chosen, a variant needs only one of them.
- **PASS only** is switched on at the start for [somatic data](somatic.md#pass-only).
- **Minimum depth**, **quality** and **VAF** also remove variants for which the file has no value.

The region filter goes by the position written in the file. A deletion that starts just before the region is therefore left
out, even if it reaches into it. If you are looking for deletions, start the region a few bases earlier.

## Filtering by frequency

"Maximum gnomAD frequency" hides variants that are common in the general population. Variants **without** a frequency stay in
the table, as they may be the rarest ones of all. Take the tick away from "keep variants without a frequency" to see only
variants that are known to be rare.

## When a search takes long

The first use of a filter on a whole genome can take several seconds, because millions of variants are checked. The same filter
is fast afterwards, for everybody.

If many people search at once, you may read that the server is busy. The program tries again by itself. Wait a moment, and
do not click again or reload the page: that only adds to the queue.

## Prioritization

If the dataset has a prioritized file, "Prioritize: on" shows it, in the order of the file. This may be a ranking, with the most
interesting variants first. Click the button to see the file without prioritization, in the order of the positions. The
selected variant stays selected if the other file has it.

The program did not make the ranking. Ask your instructor how it was done.

## Common misreadings

- **"The frequency filter leaves only rare variants."** It also keeps those without a gnomAD frequency, unless you choose otherwise.
- **"The region filter found nothing, so nothing is changed there."** A deletion may start just before the region, and
  [larger variants](limitations.md#variants-that-are-not-shown) are not shown at all.
- **"The program hangs."** The first search in a large file needs several seconds.
- **"An empty cell means zero."** It means that the file does not say.
- **"The first variant in the list is the cause of the disease."** Prioritization is only a suggestion of where to look first.
