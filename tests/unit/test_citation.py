"""CITATION.cff names the current release: the version of pyproject.toml, and its date in the
changelog. A release that forgets one of them fails here."""

from __future__ import annotations

import datetime as dt
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_citation_names_the_current_release() -> None:
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.search(r"^## v(\S+) — (\d{4}-\d{2}-\d{2})$", changelog, re.M)
    assert released is not None
    assert cff["version"] == project["version"] == released[1]
    assert cff["date-released"] == dt.date.fromisoformat(released[2])
    assert cff["license"] == project["license"]
    assert cff["repository-code"] == project["urls"]["Repository"]
    names = [f"{a['given-names']} {a['family-names']}" for a in cff["authors"]]
    assert names == [a["name"] for a in project["authors"]]
