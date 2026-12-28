"""Settings, read from VARIANT_UI_* environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

ENV_PREFIX = "VARIANT_UI_"


@dataclass(frozen=True)
class Settings:
    vcf_dir: Path = Path("data/vcf")
    index_dir: Path = Path("data/index")
    max_variant_length: int = 10


def _positive_int(name: str, text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        message = f"{name} must be a positive whole number, not '{text}'"
        raise ValueError(message)
    return value


def load_settings(environ: Optional[Mapping[str, str]] = None) -> Settings:
    """Read the settings. Unset and empty variables take the default value."""
    environ = os.environ if environ is None else environ
    defaults = Settings()
    vcf_dir = environ.get(f"{ENV_PREFIX}VCF_DIR") or defaults.vcf_dir
    index_dir = environ.get(f"{ENV_PREFIX}INDEX_DIR") or defaults.index_dir
    length_name = f"{ENV_PREFIX}MAX_VARIANT_LENGTH"
    max_length = _positive_int(length_name, environ.get(length_name) or str(defaults.max_variant_length))
    return Settings(Path(vcf_dir).expanduser(), Path(index_dir).expanduser(), max_length)
