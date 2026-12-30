"""What happened on the storms that break mark L of DL-235 (after the result)

For the worst storm of ``due_best`` and the five worst of ``turns_keep``, with half the budget and
a restart of 15 min: when each spacecraft's alarm was up, when
the payload with the highest limit was powered, and when the team was off although the baseline had
a payload on. In hours from the start of the window; a day is 24 h from there.

    uv run python scripts/experiments/online_switching_worst.py --out <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lower_limits as ll
import online_switching as on
import past_storms_comparison as ps

WARMUP_MIN = 15
WORST = (("20150620", "due_best"), ("20050821", "turns_keep"), ("20031031", "turns_keep"),
         ("20010408", "turns_keep"), ("20011224", "turns_keep"), ("20010814", "turns_keep"))  # fmt: skip


def spans(x: np.ndarray, step_s: int) -> list[list[float]]:
    return [[round(a * step_s / 3600, 1), round(b * step_s / 3600, 1)]
            for _, a, b in on.sb.runs(x[:, None])]  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    git, cases = ps.git_state(ps.ROOT), []
    for storm, name in WORST:
        sc = on.scene(storm)
        may = {(a, w): on.sb.payload_on(storm, a, w, sc)[1]
               for a in ll.ARMS for w in on.WARMUPS_MIN}  # fmt: skip
        v = on.view(sc, may, WARMUP_MIN)
        b = on.MARKED[next(m for m, x in on.CHOSEN.items() if x == name)] // 2
        heard = on.silence(*v.allowed.shape, on.LOSS, int(storm))
        power, ready, _ = on.fly(v, on.RULES[name], b, 60 * WARMUP_MIN // sc.step_s, heard)
        lost = may["baseline", WARMUP_MIN].any(axis=1) & ~ready.any(axis=1)
        cases.append({
            "storm": storm, "rule": name, "budget_per_day": b, "warmup_min": WARMUP_MIN,
            "alarm_h": {f"sc{j:02d}": spans(v.alarm[:, j], sc.step_s)
                        for j in range(v.alarm.shape[1])},
            "highest_limit": f"sc{v.keeper:02d}",
            "highest_limit_powered_h": spans(power[:, v.keeper], sc.step_s),
            "team_off_where_baseline_on_h": spans(lost, sc.step_s),
        })  # fmt: skip
        print(json.dumps(cases[-1]), flush=True)
    out = {"experiment": "The worst storms with half the budget (after DL-235)",
           "git_commit": git["commit"], "git_dirty": git["dirty"], "cases": cases}  # fmt: skip
    (args.out / "online_switching_worst_meta.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
