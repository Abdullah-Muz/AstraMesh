"""Full simulations with the wider closed zone (DL-215): cases and marks."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import wider_zone_full as wf  # type: ignore[import-not-found,unused-ignore]


def test_the_runs_add_only_the_zone() -> None:
    assert len(wf.jobs()) == 16 == len(set(wf.jobs()))
    old = wf.config("20031024", "map", "per_pass")
    new = wf.config("20031024", "alarm", "per_pass")
    assert old == wf.st.full_config("20031024", "per_pass")
    assert new["environment"].pop("radiation_belt") == {"wider_zone": "alarm"}
    assert old["environment"].pop("radiation_belt") == {}
    assert new.pop("scenario_id") == old.pop("scenario_id") + "_alarm"
    assert new == old


def test_the_map_alone_keeps_its_recorded_hash() -> None:
    from astramesh.core.config import parse_scenario

    row = next(r for r in wf.rt._table("low_limit_belt_full.csv")
               if (r["storm"], r["arm"]) == ("20120121", "per_pass"))  # fmt: skip
    cfg = parse_scenario(wf.config(*wf.CHECKED))
    assert cfg.config_hash() == row["config_hash"]
    assert wf.problem({**row}) is None
    assert wf.problem({**row, "utility": 1}) is not None


def _rows() -> list[dict[str, Any]]:
    """Runs that equal the replay."""
    at = {(r["storm"], r["zone"], r["arm"]): r for r in wf.rt._table("wider_zone.csv")
          if r["warmup_s"] == "0"}  # fmt: skip
    return [{"storm": s, "zone": z, "arm": a, "utility": int(at[s, z, a]["best"]),
             "closed_h": at[s, "map" if z == "alarm" else z, a]["closed_h"],
             "observed_closed_s": 0.0, "observed_in_alarm_zone_s": 0.0}
            for s, z, a in wf.jobs()[1:]]  # fmt: skip


def test_each_mark_can_fail() -> None:
    assert wf.judged(_rows())[1] == dict.fromkeys("ZTBP", True)
    for key, value, marks in (("observed_closed_s", 10.0, "Z"), ("closed_h", 1.0, "T"),
                              ("observed_in_alarm_zone_s", 10.0, "Z"), ("utility", 9999, "B"),
                              ("utility", 100, "BP")):  # fmt: skip
        rows = _rows()
        rows[-1][key] = value
        got = wf.judged(rows)[1]
        assert "".join(k for k, ok in got.items() if not ok) == marks
