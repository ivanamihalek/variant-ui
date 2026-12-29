"""Settings, read from VARIANT_UI_* environment variables."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

ENV_PREFIX = "VARIANT_UI_"
MAX_DEFAULT_QUERIES = 4


def default_max_queries() -> int:
    """One processor core is left free for ordinary pages."""
    return min(max((os.cpu_count() or 1) - 1, 1), MAX_DEFAULT_QUERIES)


@dataclass(frozen=True)
class Settings:
    vcf_dir: Path = Path("data/vcf")
    index_dir: Path = Path("data/index")
    max_variant_length: int = 10
    ui_dir: Path = Path("frontend/dist")
    cache_mb: int = 500
    max_queries: int = field(default_factory=default_max_queries)
    max_waiting: int = 8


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

    def read_path(name: str, default: Path) -> Path:
        return Path(environ.get(f"{ENV_PREFIX}{name}") or default).expanduser()

    def read_int(name: str, default: int) -> int:
        return _positive_int(f"{ENV_PREFIX}{name}", environ.get(f"{ENV_PREFIX}{name}") or str(default))

    return Settings(read_path("VCF_DIR", defaults.vcf_dir), read_path("INDEX_DIR", defaults.index_dir),
                    read_int("MAX_VARIANT_LENGTH", defaults.max_variant_length),
                    read_path("UI_DIR", defaults.ui_dir), read_int("CACHE_MB", defaults.cache_mb),
                    read_int("MAX_QUERIES", defaults.max_queries), read_int("MAX_WAITING", defaults.max_waiting))
