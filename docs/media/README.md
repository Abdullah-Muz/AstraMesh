# Demonstration video and animation

The [3D animation](#3d-storm-animation) and the [comparison of the two protections](#two-protections-side-by-side) are described below the video.

[`astramesh_demo_mar2024.mp4`](astramesh_demo_mar2024.mp4) (52 s, 1280 × 720, H.264) and a still of the frame with the highest flux, [`astramesh_demo_mar2024.png`](astramesh_demo_mar2024.png).

![Still from the demonstration video](astramesh_demo_mar2024.png)

**What it shows:** a *simulated* four-spacecraft formation (B4 planner, baseline protection, 20 km along-track spacing, seed 1) through the *measured* 23 Mar 2024 solar proton event (GOES ≥ 10 MeV flux and OMNI SYM-H, the series built in DL-099; data credits in the project [README](../../README.md#external-data)). It covers 52 h, from 6 h before the first record ≥ 100 pfu, with one frame per 2 min of simulated time.

- **Map:** the formation's ground track (geocentric coordinates, no coastlines). The shading shows the access region for the current cutoff, where invariant latitude is at least the SYM-H-dependent cutoff. The four spacecraft are within 60 km of each other, so one marker, coloured by sc00's mode, stands for the formation.
- **Flux:** the measured flux against each spacecraft's tolerance (50 / 100 / 200 pfu), with a time cursor.
- **Modes:** one strip per spacecraft (nominal, storm watch, protective, recovery). The ticks below each strip mark hazard steps, where the spacecraft is in access and the flux is at or above its tolerance. The triangles mark tasks the spacecraft took over from peers (233 in this window, all when the formation entered protection).

**Redrawn for the current code** *(2026-12-24, DL-165)*: the first version showed the run of Phase 6, recorded before the recovery rule of DL-158 ([`demo_trace.json`](../results/demo_trace.json)). The new trace differs from it in one thing: sc02 leaves protection 35 min later, at 372 000 s of simulated time. Utility (969), completed tasks, take-overs, positions and hazard are the same. The 3D animation reads the new trace too; it stops at 241 740 s, before the difference.

It is not a real mission or flight data. The planner and protection settings are those evaluated in Phase 5 (DL-100); this run's utility is 969 points, as recorded in DL-100 and checked in DL-127.

**Provenance:** rendered by `scripts/figures/make_demo.py` from [`docs/results/demo_trace_current.json`](../results/demo_trace_current.json) only. The trace was written by `scripts/experiments/demo_trace.py` from clean commit `087c234`. The script checked that the config hash (`30142d2b…`), utility, completions, duplicates, bytes and protection record equal those of the rerun (DL-159), and that its rebuilt hazard equals the run's (DL-125 – DL-127, DL-156).

**Regenerate:**

    uv run python scripts/experiments/demo_trace.py --out <dir>        # about 2 min
    uv run --group viz python scripts/figures/make_demo.py --trace <dir>/demo_trace.json --out <dir>/demo.mp4   # about 12 min

The `viz` group installs `imageio-ffmpeg`, whose bundled ffmpeg is a GPL v3+ build, used only as an external encoder. MP4 and PNG bytes depend on the encoder build, so they are not hashed.

## 3D storm animation

![Animation of the 23 March 2024 solar storm: a globe with four simulated spacecraft and a polar cap coloured by the measured proton flux, beside the flux and the mode of each spacecraft](astramesh_3d_storm.gif)

[`astramesh_3d_storm.gif`](astramesh_3d_storm.gif) (20 s loop, 303 frames, 800 × 450, 5.2 MB) shows the storm from its first hours to just after the highest flux, 23 Mar 2024 09:15 – 19:19 UTC. It is drawn from [`demo_trace_current.json`](../results/demo_trace_current.json); no simulation is run. In this window the first trace has the same values.

- **Simulated:** the four spacecraft, their orbit and their modes. **Measured:** the GOES-18 ≥ 10 MeV proton flux, and the SYM-H that moves the cap edge.
- **Spacing is not to scale:** neighbours are 20 km apart in the simulation and are drawn 50 times wider (1 000 km), all on sc00's track. Each spacecraft shows the mode it has at its simulated position, so a mode can change before or after the drawn one crosses the cap edge. The spacecraft symbols are far larger than life. Earth and the orbit altitude are to scale.
- **Caps:** the access region for the current cutoff at the orbit's altitude, drawn on the ground below it. The colour follows the flux and turns red at 50 pfu, the lowest of the four tolerances (sc02).
- **Charts:** the flux so far with the tolerances ("limits"), and the mode of each spacecraft so far, with its tolerance at the right. *Instruments allowed on* counts the spacecraft in nominal or storm-watch mode, where the supervisor lets the payload run.
- **Rings:** spacecraft behind Earth. The line is about one orbit of sc00's past track.
- **Earth:** Natural Earth 1:110m land (public domain), rounded to 0.01° in `scripts/figures/ne_110m_land.json`. The day side is computed to about 1°, for shading only.

**Regenerate** (about 2 min; `--still` writes four sample frames instead, and `--mp4` a 1600 × 900 video, which needs the `viz` group):

    uv run python scripts/figures/make_globe.py --out <dir>/globe.gif
    uv run --group viz python scripts/figures/make_globe.py --mp4 <dir>/storm.mp4

It uses NumPy, and Pillow and the fonts that come with Matplotlib. The bytes depend on the Pillow and ffmpeg versions, so the files are not hashed.

*(Redrawn 2026-12-28, DL-217: a fixed fine pattern hides the colour steps on the globe. What is shown is unchanged.)*

## Two protections side by side

![Animation of two globes with the same simulated spacecraft in the 23 March 2024 solar storm. Left, its track turns red and stays red. Right, it is red only near the poles. Instruments are on for 1.0 of 8 hours on the left and 4.9 on the right](astramesh_two_protections.gif)

[`astramesh_two_protections.gif`](astramesh_two_protections.gif) (about 19 s, 241 frames, 800 × 450, 5.1 MB) shows one simulated spacecraft, sc00 with a limit of 100 pfu, through the same 8 h of the storm twice, 23 Mar 2024 13:01 – 21:01 UTC (DL-217).

- **Left, the baseline protection:** instruments go off when the spacecraft is due to meet too much radiation within the hour. In this orbit that means for as long as the flux stays above the limit.
- **Right, per-pass protection** ([`PASS_PROTECTION.md`](../results/PASS_PROTECTION.md)): instruments go off only near the region that storm protons reach, from 5° before its edge (white line) and 2 min either side.
- **Colours:** blue where instruments are allowed on, red where they are off, for the spacecraft, about the last orbit of its track, and the bars. *On for* counts frames of 2 min.
- **To scale:** Earth, the orbit and the spacecraft's position. Its symbol is far larger than life.
- **Science kept:** the four spacecraft together over the whole simulation of 8 days, against the same planner without a storm (B3 + timeout: 969 and 1 037 of 1 136 points, [`pass_protection_runs.csv`](../results/pass_protection_runs.csv)).
- **What it leaves out:** the time instruments need to restart, which takes much of the gain from about 15 min ([`SWITCHING_COST.md`](../results/SWITCHING_COST.md)), and the South Atlantic radiation belt ([`WIDER_ZONE.md`](../results/WIDER_ZONE.md)). It illustrates one storm and is not evidence; that is in [`PAST_STORMS.md`](../results/PAST_STORMS.md).

**Provenance:** drawn from [`demo_trace_current.json`](../results/demo_trace_current.json) (orbit, measured flux, access region) and [`protection_trace.json`](../results/protection_trace.json) (modes), written from clean commit `92fc174` by a script that checked both runs against the recorded ones.

**Regenerate:**

    uv run python scripts/experiments/protection_trace.py --out <dir>    # about 15 min
    uv run python scripts/figures/make_protection_globe.py --modes <dir>/protection_trace.json --out <dir>/two.gif
