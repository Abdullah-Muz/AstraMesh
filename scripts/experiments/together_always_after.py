"""Why mark H of DL-259 failed: where the rule falls behind hindsight with 4 switch-ons a day.

*Looked at after the result; no mark.* On the 14 test storms with 4 a day, for both restart times,
the time that hindsight has the team on and the rule does not, less the reverse, is split by
whether the payload with the highest limit is in an alarm, and by whether a payload began that day
with fewer than 4 because it had borrowed. The rule is also run once with the switch-ons made
without an alarm left out of the count (``free_calm``), which removes the borrowing.

    uv run python scripts/experiments/together_always_after.py --out <dir> --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import always_on as ao
import online_switching as on
import past_storms_comparison as ps
import recent_gain as rg
import recent_storms as rs
import restart_times as rt
import shutdown_ceiling as ceiling
import switch_budget as sb
import together_always as ta
import wider_zone as wz
from resumable import provenance, run_jobs


def day_starts(power: np.ndarray, budget: int, per_day: int) -> np.ndarray:
    """Switch-ons that each payload has at the start of each day, after what it borrowed."""
    days = -(-len(power) // per_day)
    used = np.zeros((days, power.shape[1]), dtype=int)
    for j, a, _ in sb.runs(power):
        if a > 0:
            used[a // per_day, j] += 1
    left = np.full_like(used, budget)
    for d in range(1, days):
        left[d] = budget + np.minimum(left[d - 1] - used[d - 1], 0)
    return left


def one(storm: str) -> list[ta.Row]:
    with rg.with_recent():
        sc = ceiling.scene(storm)
    may = wz.protections(sc, ta.WARMUPS_MIN)
    shut, rows = ta.closed(sc), []
    for m in ta.WARMUPS_MIN:
        x = ta.setting(sc, may, m, *shut)
        v, warmup = x.view, 60 * m // sc.step_s
        heard = on.silence(*v.use.shape, on.LOSS, int(storm))
        top = ao.mask(ao.turns_choice(sb.runs(v.use), ta.HALF, v.per_day), v.use.shape).any(axis=1)
        power, ready, _ = ta.fly(v, ta.PLANS[ta.NEW], ta.HALF, warmup, heard)
        free = ta.fly(v, ta.PLANS[ta.NEW], ta.HALF, warmup, heard, free_calm=True)[1]
        mine, alarm = ready.any(axis=1), v.alarm[:, v.keeper]
        behind = top.astype(int) - mine.astype(int)
        left = day_starts(power, ta.HALF, v.per_day)
        short = (left < ta.HALF).any(axis=1)[np.arange(len(behind)) // v.per_day]
        in_alarm = np.unique(np.flatnonzero(alarm) // v.per_day)
        calm = sum(a > 0 and not v.alarm[a, j] for j, a, _ in sb.runs(power))
        rows.append({
            "storm": storm, "warmup_s": 60 * m, "baseline": int(x.baseline.any(axis=1).sum()),
            "per_pass": int(v.use.any(axis=1).sum()), "hindsight": int(top.sum()),
            "rule": int(mine.sum()), "rule_free_calm": int(free.any(axis=1).sum()),
            "behind_in_alarm": int(behind[alarm].sum()),
            "behind_in_alarm_after_borrowing": int(behind[alarm & short].sum()),
            "behind_without_alarm": int(behind[~alarm].sum()),
            "switch_ons_without_alarm": calm,
            "days_with_alarm": len(in_alarm),
            "missing_on_those_days": int((ta.HALF - left[in_alarm]).sum()),
        })  # fmt: skip
    return rows


def problems(rows: list[ta.Row]) -> list[str]:
    known = {(r["storm"], r["warmup_s"], r["case"]): r["team"]
             for r in rt._table("together_always_test.csv")
             if r["belt"] != "none" and r["budget_per_day"] in ("", str(ta.HALF))
             and r["report_loss"] in ("", str(on.LOSS))}  # fmt: skip
    return [f"{r['storm']} {r['warmup_s']} {k}" for r in rows for k, c in (
        ("baseline", "baseline"), ("per_pass", "per_pass"), ("hindsight", "hindsight"),
        ("rule", ta.NEW)) if str(r[k]) != known[r["storm"], str(r["warmup_s"]), c]]  # fmt: skip


def summarize(rows: list[ta.Row]) -> dict[str, dict[str, float]]:
    out = {}
    for w in (0, 900):
        here = [r for r in rows if int(r["warmup_s"]) == w]
        t = {k: sum(int(r[k]) for r in here) for k in here[0] if k not in ("storm", "warmup_s")}
        most, behind = t["hindsight"] - t["baseline"], t["hindsight"] - t["rule"]
        out[str(w // 60)] = {
            "share_of_hindsight": round((t["rule"] - t["baseline"]) / most, 4),
            "share_of_hindsight_free_calm": round((t["rule_free_calm"] - t["baseline"]) / most, 4),
            "behind_hours_a_storm": round(behind / 360 / len(here), 3),
            "of_it_in_alarm": round(t["behind_in_alarm"] / behind, 3),
            "of_it_in_alarm_after_borrowing":
                round(t["behind_in_alarm_after_borrowing"] / behind, 3),
            "missing_a_day_with_alarm":
                round(t["missing_on_those_days"] / t["days_with_alarm"], 2),
            "switch_ons_without_alarm_a_storm":
                round(t["switch_ons_without_alarm"] / len(here), 1),
        }  # fmt: skip
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    git, prov = ps.git_state(ps.ROOT), provenance(ps.ROOT, Path(__file__))
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[ta.Row] = []
    for storm, got, _ in run_jobs(one, sorted(rs.storms()), args.out, args.workers, prov):
        if bad := problems(got):
            raise SystemExit(f"not as recorded: {bad}")
        rows += got
        print(storm, "agrees", flush=True)
    rows.sort(key=lambda r: (r["storm"], r["warmup_s"]))
    ps._write(args.out / "together_always_after.csv", rows)
    meta = {"experiment": "Why mark H of DL-259 failed (after the result)",
            "git_commit": git["commit"], "git_dirty": git["dirty"], "n_storms": len(rs.storms()),
            "cases": summarize(rows)}  # fmt: skip
    (args.out / "together_always_after_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
