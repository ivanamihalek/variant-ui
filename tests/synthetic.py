"""Generator of synthetic VCF files. All variants, genes and samples are made up.

As a script, it writes a directory of example datasets: python tests/synthetic.py <directory>
"""

import gzip
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

BASES = "ACGT"
SUFFIXES: Dict[str, str] = {"raw": ".vcf", "annotated": ".annotated.vcf", "prioritized": ".prioritized.vcf"}
CONTIG_LENGTHS: Dict[str, Dict[str, int]] = {
    "GRCh37": {"1": 249250621, "2": 243199373, "17": 81195210, "X": 155270560},
    "GRCh38": {"1": 248956422, "2": 242193529, "17": 83257441, "X": 156040895}}
UNKNOWN_BUILD_LENGTHS: Dict[str, int] = {"1": 1000000, "2": 900000, "17": 500000, "X": 700000}
CONSEQUENCES: Tuple[Tuple[str, str], ...] = (("missense_variant", "MODERATE"), ("synonymous_variant", "LOW"),
                                             ("stop_gained", "HIGH"), ("intron_variant", "MODIFIER"))

FIXED_COLUMNS = ("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO")
MUTECT_TUMOR_NORMAL = ("##source=Mutect2", "##tumor_sample=PT1_T", "##normal_sample=PT1_N")
MUTECT_TUMOR_ONLY = ("##source=Mutect2", "##tumor_sample=PT2_T")


@dataclass(frozen=True)
class Record:
    contig: str
    pos: int
    ref: str
    alts: Tuple[str, ...]
    qual: int
    info: str
    calls: Tuple[str, ...]


def make_header(build: str = "GRCh38", chr_prefix: str = "chr", samples: Sequence[str] = ("SAMPLE1",),
                extra_lines: Sequence[str] = (), flavor: str = "raw") -> str:
    """Header text. An unrecognized build gives contigs whose lengths match no real genome."""
    lines = ["##fileformat=VCFv4.2", *extra_lines]
    for name, length in CONTIG_LENGTHS.get(build, UNKNOWN_BUILD_LENGTHS).items():
        lines.append(f"##contig=<ID={chr_prefix}{name},length={length}>")
    lines += ['##FILTER=<ID=PASS,Description="All filters passed">',
              '##INFO=<ID=DP,Number=1,Type=Integer,Description="Total depth">',
              '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
              '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">',
              '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">',
              '##FORMAT=<ID=GQ,Number=1,Type=Integer,Description="Genotype quality">']
    if flavor != "raw":
        lines.append('##INFO=<ID=CSQ,Number=.,Type=String,Description="Consequence annotations from Ensembl VEP. '
                     'Format: Allele|Consequence|IMPACT|SYMBOL|Feature|gnomADe_AF">')
    if flavor == "prioritized":
        lines.append('##INFO=<ID=RANK,Number=1,Type=Integer,Description="Priority, 1 is the highest">')
    columns = [*FIXED_COLUMNS, "FORMAT", *samples] if samples else list(FIXED_COLUMNS)
    lines.append("\t".join(columns))
    return "\n".join(lines) + "\n"


def _other_base(rng: random.Random, base: str) -> str:
    return rng.choice([candidate for candidate in BASES if candidate != base])


def _make_alleles(rng: random.Random) -> Tuple[str, Tuple[str, ...]]:
    """Mostly SNVs, with short and long indels and sites with two ALT alleles."""
    ref = rng.choice(BASES)
    kind = rng.choices(["snv", "insertion", "deletion", "long_deletion", "two_alts"], [75, 9, 9, 2, 5])[0]
    if kind == "insertion":
        return ref, (ref + "".join(rng.choices(BASES, k=rng.randint(1, 10))),)
    if kind == "deletion":
        return ref + "".join(rng.choices(BASES, k=rng.randint(1, 10))), (ref,)
    if kind == "long_deletion":
        return ref + "".join(rng.choices(BASES, k=rng.randint(11, 40))), (ref,)
    if kind == "two_alts":
        return ref, tuple(rng.sample([base for base in BASES if base != ref], 2))
    return ref, (_other_base(rng, ref),)


def _make_call(rng: random.Random, alt_count: int) -> Tuple[str, int]:
    """One sample column, and its depth."""
    genotype = "1/2" if alt_count == 2 else rng.choice(["0/1", "0/1", "1/1"])
    depths = [rng.randint(5, 40) for _ in range(alt_count + 1)]
    if "0" not in genotype:
        depths[0] = 0
    call = f"{genotype}:{','.join(str(depth) for depth in depths)}:{sum(depths)}:{rng.randint(20, 99)}"
    return call, sum(depths)


def _make_csq(rng: random.Random, ref: str, alts: Sequence[str]) -> str:
    """VEP consequences, one entry per ALT. As in VEP, indel alleles lose their anchor base."""
    is_indel = any(len(alt) != len(ref) for alt in alts)
    gene = rng.randint(1, 50)
    entries = []
    for alt in alts:
        consequence, impact = rng.choice(CONSEQUENCES)
        allele = (alt[1:] or "-") if is_indel else alt
        frequency = f"{rng.uniform(0, 0.01):.2e}" if rng.random() < 0.7 else ""
        entries.append(f"{allele}|{consequence}|{impact}|FAKE{gene}|ENST{gene:011d}|{frequency}")
    return ",".join(entries)


def make_records(build: str = "GRCh38", chr_prefix: str = "chr", sample_count: int = 1, count: int = 50,
                 seed: int = 1) -> List[Record]:
    """Annotated records in genomic order. The same arguments always give the same records."""
    rng = random.Random(seed)
    lengths = CONTIG_LENGTHS.get(build, UNKNOWN_BUILD_LENGTHS)
    names = list(lengths)
    sites = [(rng.randrange(len(names)), rng.random()) for _ in range(count)]
    records = []
    for contig_index, fraction in sorted(sites):
        name = names[contig_index]
        ref, alts = _make_alleles(rng)
        calls = [_make_call(rng, len(alts)) for _ in range(sample_count)]
        depth = sum(call_depth for _, call_depth in calls)
        info = f"DP={depth};CSQ={_make_csq(rng, ref, alts)}"
        pos = 10000 + int(fraction * (lengths[name] - 20000))
        records.append(Record(f"{chr_prefix}{name}", pos, ref, alts, rng.randint(30, 999), info,
                              tuple(call for call, _ in calls)))
    return records


def _format_record(record: Record, info: str) -> str:
    columns = [record.contig, str(record.pos), ".", record.ref, ",".join(record.alts), str(record.qual), "PASS", info]
    if record.calls:
        columns += ["GT:AD:DP:GQ", *record.calls]
    return "\t".join(columns) + "\n"


def write_vcf(path: Path, flavor: str = "raw", build: str = "GRCh38", chr_prefix: str = "chr",
              samples: Sequence[str] = ("SAMPLE1",), extra_lines: Sequence[str] = (), count: int = 50,
              seed: int = 1) -> Path:
    """Write one VCF, compressed if the name ends in .gz. A prioritized file is ordered by rank, not position."""
    records = make_records(build, chr_prefix, len(samples), count, seed)
    if flavor == "prioritized":
        random.Random(seed).shuffle(records)
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "wt", encoding="utf-8") as handle:
        handle.write(make_header(build, chr_prefix, samples, extra_lines, flavor))
        for rank, record in enumerate(records, start=1):
            info = record.info.split(";CSQ=")[0] if flavor == "raw" else record.info
            info = f"{info};RANK={rank}" if flavor == "prioritized" else info
            handle.write(_format_record(record, info))
    return path


def write_dataset(directory: Path, base: str, flavors: Sequence[str] = tuple(SUFFIXES), build: str = "GRCh38",
                  chr_prefix: str = "chr", samples: Sequence[str] = ("SAMPLE1",), extra_lines: Sequence[str] = (),
                  count: int = 50, seed: int = 1) -> List[Path]:
    """Write the chosen flavors of one dataset, all with the same variants."""
    return [write_vcf(directory / f"{base}{SUFFIXES[flavor]}", flavor, build, chr_prefix, samples, extra_lines, count,
                      seed) for flavor in flavors]


def write_examples(directory: Path) -> None:
    """Example datasets covering both builds and all analysis types."""
    directory.mkdir(parents=True, exist_ok=True)
    write_dataset(directory, "germline.demo", samples=("CHILD", "MOTHER", "FATHER"), seed=1)
    write_dataset(directory, "germline_grch37", ("raw",), "GRCh37", "", seed=2)
    write_dataset(directory, "tumor_normal", ("raw", "annotated"), samples=("PT1_N", "PT1_T"),
                  extra_lines=MUTECT_TUMOR_NORMAL, seed=3)
    write_dataset(directory, "tumor_only", ("annotated", "prioritized"), "GRCh37", samples=("PT2_T",),
                  extra_lines=MUTECT_TUMOR_ONLY, seed=4)
    meta = 'title = "Tumor with matched normal"\ndescription = "Synthetic Mutect2-style calls"\n'
    (directory / "tumor_normal.meta.toml").write_text(meta, encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print("usage: python tests/synthetic.py <directory>", file=sys.stderr)
        return 2
    write_examples(Path(arguments[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
