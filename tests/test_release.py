"""Regression checks for release-please version updates."""

from pathlib import Path
from shutil import copyfile

import pytest

from scripts.check_release import check_versions


ROOT = Path(__file__).resolve().parents[1]


def test_release_versions_agree() -> None:
    """The editable install and all tracked release metadata must agree."""
    check_versions(ROOT)


def test_release_rejects_another_tag() -> None:
    """A legitimate-looking tag for a different version cannot be published."""
    with pytest.raises(ValueError, match="tag"):
        check_versions(ROOT, "gdelt-py-v0.0.0")


def test_release_rejects_stale_lock(tmp_path: Path) -> None:
    """Simulate a release PR that bumped only pyproject and the manifest."""
    for name in ("pyproject.toml", ".release-please-manifest.json"):
        copyfile(ROOT / name, tmp_path / name)
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "gdelt-py"\nversion = "0.0.0"\nsource = { editable = "." }\n'
    )
    with pytest.raises(ValueError, match=r"uv\.lock reports 0\.0\.0"):
        check_versions(tmp_path)
