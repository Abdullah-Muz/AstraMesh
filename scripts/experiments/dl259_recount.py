"""The marks of DL-259 once more, from the published table alone.

It imports nothing from ``together_always`` and uses only the standard library.

    python scripts/experiments/dl259_recount.py build
    python scripts/experiments/dl259_recount.py test
"""

from __future__ import annotations

import csv
import sys
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
T975 = {14: 2.160369, 28: 2.051831}  # Student's t by number of storms
RULE = "one_on, longest, short too"
DAY = 8640  # steps of 10 s


def main(kind: str) -> None:
    with (RESULTS / f"together_always_{kind}.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    storms = sorted({r["storm"] for r in rows})
    steps = {r["storm"]: int(r["team"]) for r in rows
             if (r["case"], r["belt"], r["warmup_s"]) == ("quiet", "none", "0")}  # fmt: skip
    met = dict.fromkeys("GKHBNR", True)
    for warmup in ("0", "900"):
        here = [r for r in rows if r["warmup_s"] == warmup and r["belt"] == "map and zone"]

        def pick(case: str, budget: str = "", loss: str = "", here: list[dict[str, str]] = here
                 ) -> list[dict[str, str]]:  # fmt: skip
            by = {r["storm"]: r for r in here
                  if (r["case"], r["budget_per_day"], r["report_loss"]) == (case, budget, loss)
                  }  # fmt: skip
            return [by[s] for s in storms]

        usual = pick("baseline")

        def gain(found: list[dict[str, str]], usual: list[dict[str, str]] = usual) -> list[float]:
            return [(int(x["team"]) - int(y["team"])) / steps[x["storm"]]
                    for x, y in zip(found, usual, strict=True)]  # fmt: skip

        full, half, poor = pick(RULE, "8", "0.01"), pick(RULE, "4", "0.01"), pick(RULE, "8", "0.3")
        g = gain(full)
        side = T975[len(g)] * stdev(g) / sqrt(len(g))
        most = fmean(gain(pick("per_pass")))
        kept, known = fmean(g) / most, fmean(gain(half)) / fmean(gain(pick("hindsight", "4")))
        rate = fmean(int(r["switch_ons"]) / 4 / (steps[r["storm"]] / DAY) for r in full)
        peak = max(int(r["most_a_day"]) for r in full)
        least, stressed = min(*g, *gain(half)), fmean(gain(poor)) / most
        print(f"{int(warmup) // 60:2} min: gain {fmean(g):+.4f} [{fmean(g) - side:+.4f}, "
              f"{fmean(g) + side:+.4f}], kept {kept:.4f}, of hindsight {known:.4f}, least "
              f"{least:+.4f}, {rate:.2f} a day, most {peak}, reports lost {stressed:.4f}"
              )  # fmt: skip
        for k, ok in {"G": fmean(g) - side > 0 and fmean(g) >= 0.02, "K": kept >= 0.95,
                      "H": known >= 0.9, "B": least >= 0, "N": rate <= 4 and peak <= 10,
                      "R": stressed >= 0.95}.items():  # fmt: skip
            met[k] &= ok
    print(f"marks: {met}")


if __name__ == "__main__":
    main(sys.argv[1])
