"""Traceability checks (Gate P6, DL-128): every recorded result names a clean commit, the
report cites every results page, and every relative link and heading anchor in the tracked
Markdown files resolves to a tracked file."""

from __future__ import annotations

import json
import re
import subprocess
from functools import cache
from pathlib import Path, PurePosixPath
from posixpath import normpath
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs/results"
# The specification is the owner's document and is not edited here, so it is not checked.
EXEMPT = ("ASTRAMESH_MASTER_SPEC.md",)
# [text](target), ![alt](target) and [text](target "title"); "](" also finds the outer link
# of a linked image
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)", re.M)
FENCE = re.compile(r"^ {0,3}(```|~~~).*?^ {0,3}\1[`~]*[ \t]*$", re.M | re.S)
CODE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)


def _recorded() -> list[Path]:
    extra = ("storm_diagnostics.json", "demo_trace.json", "demo_trace_current.json",
             "b4_repair_trace.json", "protection_trace.json")  # fmt: skip
    return [*sorted(RESULTS.glob("*_meta.json")), *(RESULTS / n for n in extra)]


@pytest.mark.parametrize("path", _recorded(), ids=lambda p: p.name)
def test_recorded_result_names_a_clean_commit(path: Path) -> None:
    meta = json.loads(path.read_text())
    assert re.fullmatch(r"[0-9a-f]{40}", meta["git_commit"])
    assert meta["git_dirty"] is False


@cache
def _tracked() -> frozenset[str]:
    """Files in the git index and their folders, relative to the root ("." is the root). A
    link to an untracked file works only on the machine that has it."""
    ls = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    files = ls.stdout.decode().rstrip("\0").split("\0")
    return frozenset(files) | {str(d) for f in files for d in PurePosixPath(f).parents}


def _documents() -> list[str]:
    return sorted(f for f in _tracked() if f.endswith(".md") and f not in EXEMPT)


@cache
def _text(rel: str) -> str:
    """A document without its fenced code blocks."""
    return FENCE.sub("", (ROOT / rel).read_text(encoding="utf-8"))


def _links(rel: str) -> list[tuple[str, str]]:
    """(path, anchor) of every link that is not an external URL; an empty path is the
    document itself."""
    text = CODE.sub("", _text(rel))
    out = []
    for target in (*LINK.findall(text), *REFERENCE.findall(text)):
        if not re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target):
            path, _, anchor = target.partition("#")
            out.append((unquote(path), unquote(anchor)))
    return out


def _slugs(text: str) -> set[str]:
    """The anchors GitHub gives the headings of ``text``."""
    out: set[str] = set()
    for h in HEADING.findall(text):
        h = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", h)  # a link counts as its text
        base = re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
        slug, n = base, 0
        while slug in out:
            n += 1
            slug = f"{base}-{n}"
        out.add(slug)
    return out


def _problem(rel: str, path: str, anchor: str) -> str | None:
    target = normpath(PurePosixPath(rel).parent / path) if path else rel
    if target not in _tracked():
        return f"{path}: not a tracked file or folder"
    if anchor and target.endswith(".md") and anchor not in _slugs(_text(target)):
        return f"{path}#{anchor}: no such heading"
    return None


@pytest.mark.parametrize("rel", _documents())
def test_relative_links_resolve(rel: str) -> None:
    problems = [p for path, anchor in _links(rel) if (p := _problem(rel, path, anchor))]
    assert not problems, f"{rel}: {problems}"


def test_link_check_finds_links_and_reports_broken_ones() -> None:
    assert {"README.md", "docs/REPORT.md", "docs/results/GATE_P6.md"} <= set(_documents())
    assert ("docs/REPORT.md", "") in _links("README.md")
    assert _problem("docs/REPORT.md", "../README.md", "getting-started") is None
    assert _problem("docs/REPORT.md", "results/", "") is None
    assert _problem("docs/REPORT.md", "../README.md", "no-such-heading")
    assert _problem("docs/REPORT.md", "results/NO_SUCH_PAGE.md", "")
    assert _slugs("# A `b_c` (d, e)\n## [Same](x.md)\n## Same\n### 5.8 A - b #\n") == {
        "a-b_c-d-e",
        "same",
        "same-1",
        "58-a---b",
    }


def test_report_cites_every_results_page() -> None:
    cited = {normpath(f"docs/{path}") for path, _ in _links("docs/REPORT.md") if path}
    pages = {f"docs/results/{p.name}" for p in RESULTS.glob("*.md")}
    missing = sorted(pages - cited)
    assert not missing, f"REPORT.md does not cite {missing}"
