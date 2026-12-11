import tomllib
from pathlib import Path

import nextpay_engine

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_engine_exposes_version() -> None:
    assert nextpay_engine.ENGINE_VERSION == "0.3.0"


def test_package_version_matches_engine_version() -> None:
    """engine/pyproject.toml's version is ENGINE_VERSION: bump them together."""
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    assert project["version"] == nextpay_engine.ENGINE_VERSION
