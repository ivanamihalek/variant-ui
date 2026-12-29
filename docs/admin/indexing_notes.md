# Indexing: what to know about your VCF files

Notes for whoever adds datasets and runs `variant-ui index`. For the basic usage see [adding_datasets.md](../dev/adding_datasets.md), and
for the database itself see [index_schema.md](../dev/index_schema.md).

## Allele depths or VAF are empty

Allele depths are read only from the `AD` FORMAT field, with one value for REF and one for each ALT allele. VAF is read
from the `AF` FORMAT field, with one value for each ALT allele. Without it, VAF is calculated from `AD`.

| The file has                 | Allele depths | VAF                |
|------------------------------|---------------|--------------------|
| `AD` and `AF`                | shown         | from `AF`          |
| `AD` only                    | shown         | calculated from `AD` |
| `AF` only                    | empty         | from `AF`          |
| neither, or `AD` in another form | empty     | empty              |

Strelka and VarScan do not write `AD` in this form, so their files are indexed without allele depths, and without VAF
unless `AF` is present. No error is reported. To see these values, add a standard `AD` field to the VCF before indexing.

To see which FORMAT fields a file declares:

```bash
zgrep '^##FORMAT' data/vcf/<base>.vcf.gz      # grep for uncompressed files
```

## gnomAD or phenotype columns are empty

These values have no standard field name. The indexer tries the names listed in `src/variant_ui/field_map.toml`, for
`gnomad_af` (allele frequency), `gnomad_hom` (number of homozygotes) and `phenotypes`. The first name with a value is used.

If a column is empty although the file has the values:

1. Find the name of the field. It is either an INFO field, or one of the annotation fields listed in the `CSQ` (VEP) or
   `ANN` (SnpEff) header line:

   ```bash
   zgrep '^##INFO' data/vcf/<base>.annotated.vcf.gz
   ```

2. If the name is not in the header, it is not looked up, even if the records have it. Add the declaration to the header.
3. If the name is not in `field_map.toml`, add it. Names are case-sensitive, and the preferred ones go first.
4. Rebuild the index. `--force` is needed after a change of `field_map.toml`, as it is not detected:

   ```bash
   uv run variant-ui index --force                  # all datasets
   uv run variant-ui index --force --only <base>    # a single dataset
   ```

`gnomad_hom` is usually empty, since VEP reports it only from a custom gnomAD annotation.
