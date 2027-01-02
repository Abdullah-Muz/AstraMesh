"""The May 2024 video (DL-263): its numbers are the recorded ones, and its captions tell of
events that are in the trace."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "figures"))
import make_storm_video as sv  # type: ignore[import-not-found,unused-ignore]

ROOT = Path(__file__).resolve().parents[2]
TEAMS = ("baseline", "together")


@pytest.fixture(scope="module")
def story() -> sv.Story:
    return sv.Story(json.loads(sv.TRACE.read_text()))


def test_without_the_fault_the_science_is_that_of_the_published_test(story: sv.Story) -> None:
    with (ROOT / "docs/results/all_together_test_full.csv").open(newline="") as f:
        rows = {r["arm"]: r for r in csv.DictReader(f)
                if r["storm"] == story.trace["storm"] and r["warmup_s"] == "900"}  # fmt: skip
    for team in TEAMS:
        run = story.trace["arms"][team]
        assert (run["utility"], run["quiet"]) == (
            int(rows[team]["utility"]),
            int(rows[team]["quiet"]),
        )
    assert not story.trace["git_dirty"]
    shares = [round(100 * story.share(a)) for a in (*TEAMS, "baseline_lost", "together_lost")]
    assert shares == [59, 64, 43, 49]


def test_every_observation_is_made_by_a_satellite_that_is_on_and_not_in_danger(
    story: sv.Story,
) -> None:
    for team in TEAMS:
        for g in story.made[team]:
            j, x = g["spacecraft"], g["start_s"]
            assert sv.within(story.runs[team]["ready_s"][j], x)
            assert not any(a <= x < b for a, b in story.exposed(team, j))
            assert j != story.lost["spacecraft"] or x < story.lost["t_s"]


def test_only_satellite_3_of_team_a_is_exposed_and_the_caption_does_not_outlast_it(
    story: sv.Story,
) -> None:
    exposed = {(team, j + 1): story.exposed(team, j) for team in TEAMS for j in range(story.n)}
    shown = {k: [e for e in v if sv.START_S <= e[0] < sv.STOP_S] for k, v in exposed.items()}
    assert [k for k, v in shown.items() if v] == [("baseline", 3)]
    ((start, stop),) = shown["baseline", 3]
    assert stop - start == 300
    assert "exposed" in story.caption(start)
    assert "exposed" not in story.caption(start + sv.READ_S)


def test_the_captions_are_in_order_and_long_enough_to_read(story: sv.Story) -> None:
    times = [at for at, _ in story.captions]
    assert times == sorted(times)
    seen = [story.caption(sv.simulated(n / sv.FPS)) for n in range(sv.total())]
    for _, text in story.captions:
        assert seen.count(text) >= 1.5 * sv.FPS, text


def test_the_takeover_is_work_of_the_lost_satellite(story: sv.Story) -> None:
    gone = story.lost["spacecraft"]
    whole = story.trace["arms"]["together"]["observations"]
    its = {g["task"] for g in whole if g["spacecraft"] == gone}
    after = [g for g in story.made["together"] if g["start_s"] > story.lost["t_s"]]
    assert any(g["task"] in its for g in after)
    assert f"takes over work from satellite {gone + 1}" in story.captions[-1][1]


def test_the_large_boxes_say_the_same_as_the_small_ones() -> None:
    assert sv.SAYS.keys() == sv.STATES.keys()
    for state, (word, why) in sv.SAYS.items():
        small = sv.STATES[state][1].replace("South Atlantic", "radiation belt")
        assert small in (word, f"{word}: {why}")
        assert (word == "OFF") is small.startswith("OFF")


def test_no_large_box_changes_for_a_single_frame(story: sv.Story) -> None:
    import make_film as mf  # type: ignore[import-not-found,unused-ignore]

    for first, last in mf.SCENES:
        times = [sv.simulated(n / sv.FPS) for n in range(first, last + 1)]
        for team in ("baseline", "together"):
            for j in range(story.n):
                s = [story.state(team, j, x, sv.LARGE_FLASH_S) for x in times]
                assert not any(a != b and b != c for a, b, c in zip(s, s[1:], s[2:], strict=False))


def test_the_short_films_strip_shows_a_team_off_only_while_all_of_it_is_off(
    story: sv.Story,
) -> None:
    off = {team: story.off_times(team) for team in TEAMS}
    for team in TEAMS:
        assert all(a < b < c for (a, b), (c, _) in zip(off[team], off[team][1:], strict=False))
        for a, b in off[team]:
            assert not any(a <= g["start_s"] < b for g in story.made[team])
            assert not any(a < stop and start < b - 60 for own in story.runs[team]["ready_s"]
                           for start, stop in own)  # fmt: skip
    longest = {team: max(b - a for a, b in off[team]) for team in TEAMS}
    assert longest["baseline"] > 3 * 3600 > 3600 > longest["together"]
