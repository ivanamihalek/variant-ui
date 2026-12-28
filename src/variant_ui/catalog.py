"""Discovery of the datasets in the VCF directory."""

import logging
import tomllib
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from variant_ui.detect import AnalysisInfo, VcfHeader, build_from_text, detect_analysis, detect_build, read_header
from variant_ui.models import FLAVOR_PREFERENCE, AnalysisType, Dataset, Flavor, GenomeBuild, VcfFile

logger = logging.getLogger(__name__)

# The longest suffix comes first, so x.annotated.vcf is not a raw file of x.annotated. For each flavor,
# .vcf comes before .vcf.gz, which is the order of preference if both exist.
SUFFIXES: Tuple[Tuple[str, Flavor], ...] = (
    (".prioritized.vcf", Flavor.PRIORITIZED), (".prioritized.vcf.gz", Flavor.PRIORITIZED),
    (".annotated.vcf", Flavor.ANNOTATED), (".annotated.vcf.gz", Flavor.ANNOTATED),
    (".vcf", Flavor.RAW), (".vcf.gz", Flavor.RAW))

META_SUFFIX = ".meta.toml"
META_KEYS = ("title", "description", "build", "analysis", "tumor_sample", "normal_sample")


class CatalogError(Exception):
    """The VCF directory cannot be read."""


@dataclass(frozen=True)
class MetaOverrides:
    """Values from <base>.meta.toml. None means that the file does not set the value."""
    title: Optional[str] = None
    description: Optional[str] = None
    build: Optional[GenomeBuild] = None
    analysis: Optional[AnalysisType] = None
    tumor_sample: Optional[str] = None
    normal_sample: Optional[str] = None


def split_name(name: str) -> Optional[Tuple[str, Flavor]]:
    """Split a file name into base name and flavor. Return None if it is not a VCF name."""
    for suffix, flavor in SUFFIXES:
        if name.endswith(suffix) and name != suffix:
            return name.removesuffix(suffix), flavor
    return None


def _is_eligible(path: Path, vcf_dir: Path) -> bool:
    """A visible regular file, or a symbolic link to one inside the VCF directory."""
    if path.name.startswith(".") or not path.is_file():
        return False
    if path.is_symlink() and not path.resolve().is_relative_to(vcf_dir.resolve()):
        message = f"{path.name}: ignored, the link leads outside {vcf_dir}"
        logger.warning(message)
        return False
    return True


def _find_files(vcf_dir: Path) -> Dict[str, Dict[Flavor, Path]]:
    try:
        paths = sorted(vcf_dir.iterdir())
    except OSError as error:
        message = f"cannot read the VCF directory {vcf_dir}: {error.strerror}"
        raise CatalogError(message) from error
    found: Dict[str, Dict[Flavor, Path]] = {}
    for path in paths:
        split = split_name(path.name)
        if split is None or not _is_eligible(path, vcf_dir):
            continue
        base, flavor = split
        files = found.setdefault(base, {})
        # x.vcf sorts before x.vcf.gz, so the file already present is the uncompressed one
        if flavor in files:
            message = f"{base}: both {files[flavor].name} and {path.name} exist, using {files[flavor].name}"
            logger.warning(message)
            continue
        files[flavor] = path
    return found


def _parse_build(text: str) -> Optional[GenomeBuild]:
    build = build_from_text(text)
    if build == GenomeBuild.UNKNOWN and text.strip().lower() != GenomeBuild.UNKNOWN:
        return None
    return build


def _parse_analysis(text: str) -> Optional[AnalysisType]:
    try:
        return AnalysisType(text.strip().lower())
    except ValueError:
        return None


def _read_meta(vcf_dir: Path, base: str) -> MetaOverrides:
    """Read <base>.meta.toml. Anything wrong with it is logged and ignored."""
    path = vcf_dir / f"{base}{META_SUFFIX}"
    if not _is_eligible(path, vcf_dir):
        return MetaOverrides()
    try:
        content = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        message = f"{path.name}: ignored, cannot be read: {error}"
        logger.warning(message)
        return MetaOverrides()
    values: Dict[str, Any] = {}
    for key, value in content.items():
        if key not in META_KEYS:
            message = f"{path.name}: unknown key '{key}' ignored"
            logger.warning(message)
            continue
        parsed = value if isinstance(value, str) else None
        if parsed is not None and key == "build":
            parsed = _parse_build(parsed)
        elif parsed is not None and key == "analysis":
            parsed = _parse_analysis(parsed)
        if parsed is None:
            message = f"{path.name}: invalid value for '{key}' ignored: {value!r}"
            logger.warning(message)
            continue
        values[key] = parsed
    return MetaOverrides(**values)


def _read_header_or_empty(path: Path) -> VcfHeader:
    try:
        return read_header(path)
    except (OSError, EOFError, ValueError, zlib.error) as error:
        message = f"{path.name}: cannot read the header: {error}"
        logger.warning(message)
        return VcfHeader()


def _dataset_build(base: str, files: List[VcfFile]) -> GenomeBuild:
    """The build of the most preferred file that has one. The files come in the order of preference."""
    known = [file for file in files if file.build != GenomeBuild.UNKNOWN]
    if len({file.build for file in known}) > 1:
        listing = ", ".join(f"{file.path.name} is {file.build}" for file in known)
        message = f"{base}: the files disagree on the genome build: {listing}"
        logger.warning(message)
    return known[0].build if known else GenomeBuild.UNKNOWN


def _dataset_analysis(base: str, headers: List[VcfHeader], meta: MetaOverrides) -> AnalysisInfo:
    """Tools may drop header lines, so evidence of somatic calling in any of the files counts."""
    samples = {sample for header in headers for sample in header.samples}
    for name in (meta.tumor_sample, meta.normal_sample):
        if name and name not in samples:
            message = f"{base}{META_SUFFIX}: there is no sample '{name}' in the VCF files"
            logger.warning(message)
    results = [detect_analysis(header, meta.analysis, meta.tumor_sample, meta.normal_sample) for header in headers]
    somatic = [result for result in results if result.analysis != AnalysisType.GERMLINE]
    candidates = somatic or results
    chosen = next((result for result in candidates if result.sample_roles), candidates[0])
    if samples and not chosen.sample_roles:
        message = (f"{base}: cannot tell the tumor sample from the normal one, "
                   f"set tumor_sample and normal_sample in {base}{META_SUFFIX}")
        logger.warning(message)
    return chosen


def _make_dataset(vcf_dir: Path, base: str, paths: Dict[Flavor, Path]) -> Dataset:
    meta = _read_meta(vcf_dir, base)
    flavors = [flavor for flavor in FLAVOR_PREFERENCE if flavor in paths]
    headers = [_read_header_or_empty(paths[flavor]) for flavor in flavors]
    files = [VcfFile(paths[flavor], flavor, meta.build or detect_build(header))
             for flavor, header in zip(flavors, headers)]
    info = _dataset_analysis(base, headers, meta)
    files_by_flavor = {file.flavor: file for file in files}
    return Dataset(base, meta.title or base, files_by_flavor, meta.description or "", _dataset_build(base, files),
                   info.analysis, info.sample_roles)


def discover_datasets(vcf_dir: Path) -> List[Dataset]:
    """List the datasets in the directory by name. Only VCF headers are read, never the records.

    Raise CatalogError if the directory is missing or cannot be read.
    """
    found = _find_files(vcf_dir)
    return [_make_dataset(vcf_dir, base, found[base]) for base in sorted(found, key=lambda b: (b.casefold(), b))]
