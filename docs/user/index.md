# About this program

Variant UI shows lists of genetic variants: places where the DNA of a person, or of a tumor, differs from the human
reference genome. You choose a dataset, scroll through its table of variants, and click a variant to see its details.

**It is made for teaching, not for clinical use.** Do not use it to decide anything about a real person's health.
[Limitations](limitations.md) says why.

## First steps

1. [Choose a dataset](choosing_a_dataset.md) from the list on the first page.
2. Scroll, sort and filter the [table of variants](variant_table.md).
3. Click a row to open the [details of the variant](variant_details.md) on the right.
4. Follow the link in the details to see [where the variant falls in the gene](gene_view.md).
5. Depending on the dataset, read about [germline](germline.md) or [somatic](somatic.md) variants.

You cannot break or change anything: the program only shows files. Other people do not see what you click.

## Finding explanations

- Point at a column, a filter, or a word with a dotted line to see what it means. "Learn more" in the explanation leads to
  the matching page of this guide.
- "Help" at the top of the page, or the `?` key, opens this guide next to your work. It opens at the page that fits what you are
  doing. Press Escape to go back; everything is as you left it.
- "Open as full page" opens a separate tab, which you can print or share as a link.
- With the keyboard, use Tab to move to a word with a dotted line. `?` then opens the guide at this word.
- The [glossary](glossary.json) lists all terms.

## What is a variant file

The data come from files in the VCF format (Variant Call Format). A program called a *variant caller* compared the DNA
sequence of a sample with the reference genome and wrote one line for each difference. You do not need to know the
format to use this program, but it explains some of the names: REF is the sequence in the reference genome, and ALT is the
alternative that was found in the sample.

## The examples in this guide

The examples come from made-up datasets, with genes called FAKE1 to FAKE54. If your server has datasets called
`gene_demo`, `germline.demo`, `tumor_normal` ("Tumor with matched normal") and `tumor_only`, you can look the examples up. Their values
were drawn at random, so they show how to read the table, but not what real data look like.
