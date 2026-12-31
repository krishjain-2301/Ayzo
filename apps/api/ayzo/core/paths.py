"""
Where AYZO keeps its own files.

- run from a clone of the repository: apps/api, as always
- installed as a package (pipx, uvx, the GitHub Action): ~/.ayzo
- AYZO_HOME overrides both

Never the current folder: the command line is run from inside other people's
projects, whose .env must not end up configuring AYZO.
"""

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def home() -> Path:
    if os.environ.get("AYZO_HOME"):
        return Path(os.environ["AYZO_HOME"]).expanduser().resolve()
    return PACKAGE_ROOT if (PACKAGE_ROOT / "pyproject.toml").is_file() else Path.home() / ".ayzo"


def is_checkout() -> bool:
    return home() == PACKAGE_ROOT


def env_file() -> Path:
    return home() / ".env"


def data_dir() -> Path:
    return home() / "data"


def default_database_url() -> str:
    return f"sqlite+aiosqlite:///{(home() / 'ayzo.db').as_posix()}"


def custom_payloads() -> Path:
    """Payloads added in the dashboard: next to the library in a clone, otherwise in AYZO's home."""
    return PACKAGE_ROOT / "ayzo" / "attack_library" / "payloads" / "custom.yaml" if is_checkout() else home() / "custom.yaml"
