"""The things a release would get wrong quietly."""

import tomllib
from pathlib import Path

import ayzo

ROOT = Path(__file__).resolve().parents[3]


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((ROOT / "apps/api/pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == ayzo.__version__
    assert f"## {ayzo.__version__}\n" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_the_package_carries_the_same_licence():
    assert (ROOT / "LICENSE").read_text(encoding="utf-8") == (ROOT / "apps/api/LICENSE").read_text(encoding="utf-8")
