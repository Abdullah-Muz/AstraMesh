# Log of the live trial

This branch holds data only. A scheduled job adds to it (`.github/workflows/live-trial.yml` on `main`), and nothing in it is edited by hand.

- `log/protons-<month>.csv`: protons above 10 MeV from NOAA SWPC's live GOES feed, and when this log first saw each value
- `log/dst-<month>.csv`: the storm index Dst of NOAA SWPC's Geospace model, in the same way
- `log/rule-<month>.csv`: what the per-pass rule predicts from them

What it is for, and how it will be judged: [`docs/results/LIVE_TRIAL.md`](https://github.com/Abdullah-Muz/AstraMesh/blob/main/docs/results/LIVE_TRIAL.md) on `main`.

The satellites of this project are simulated. This is not an official NOAA product and not a warning service. Do not use it to protect anything real.
