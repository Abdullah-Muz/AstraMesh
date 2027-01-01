"""The film of both videos: its order, and the numbers on its cards."""

from __future__ import annotations

import csv
import inspect
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_film as mf  # type: ignore[import-not-found,unused-ignore]

ROOT = Path(__file__).resolve().parents[2]


def paths(name: str, many: int) -> list[Path]:
    return [Path(f"{name}{n}") for n in range(many)]


def test_every_frame_of_both_videos_is_shown_once_and_in_order() -> None:
    intro, storm, model, cards = (paths(a, n) for a, n in zip("ismc", (9, 40, 30, 3), strict=True))
    film = mf.shots(intro, storm, model, cards)
    plain = [a for a, b, _ in film if b is None]
    assert [p for p in plain if p in storm] == storm
    assert [p for p in plain if p in model] == model
    assert list(dict.fromkeys(plain)) == [*intro, *storm, *cards[:2], *model, cards[2]]


def test_the_cards_stay_long_enough_to_read() -> None:
    storm, model, cards = paths("s", 2), paths("m", 2), paths("c", 3)
    film = mf.shots(paths("i", 2), storm, model, cards)
    assert all(sum(a == c and b is None for a, b, _ in film) >= 5 * mf.FPS for c in cards)


def test_fades_run_from_one_picture_to_the_next() -> None:
    film = mf.shots(paths("i", 2), paths("s", 2), paths("m", 2), paths("c", 3))
    steps = [u for _, b, u in film if b is not None]
    assert len(steps) == 5 * mf.FADE
    assert 0 < min(steps) < max(steps) < 1


def test_the_verdict_has_the_numbers_of_the_study() -> None:
    page = (ROOT / "docs/results/LEARNED_EDGE.md").read_text()
    said = inspect.getsource(mf.verdict)
    hours = re.search(r"0 s of (\d+) h \| met", page)
    assert hours is not None
    assert f"{hours[1]} hours of danger" in said
    gains = re.search(r"instant \+0\.009 .*?; 15 min \+0\.0024", page)
    assert gains is not None
    assert "0.9 percentage points" in said
    assert "0.2 with a 15-minute restart" in said


def test_the_test_storms_are_fourteen() -> None:
    with (ROOT / "docs/results/learned_edge_science_recent.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len({r["storm"] for r in rows}) == 14
