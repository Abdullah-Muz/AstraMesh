# Demonstration video and animation

The [3D animation](#3d-storm-animation) is described at the end of this page.

[`astramesh_demo_mar2024.mp4`](astramesh_demo_mar2024.mp4) (52 s, 1280 × 720, H.264) and a still of the frame with the highest flux, [`astramesh_demo_mar2024.png`](astramesh_demo_mar2024.png). The still was redrawn later with a new type and layout; the data are the same, and the video keeps the older look.

![Still from the demonstration video](astramesh_demo_mar2024.png)

**What it shows:** a *simulated* four-spacecraft formation (B4 planner, baseline protection, 20 km along-track spacing, seed 1) through the *measured* 23 Mar 2024 solar proton event (GOES ≥ 10 MeV flux and OMNI SYM-H, the series built in DL-099; data credits in the project [README](../../README.md#external-data)). It covers 52 h, from 6 h before the first record ≥ 100 pfu, with one frame per 2 min of simulated time.

- **Map:** the formation's ground track (geocentric coordinates, no coastlines). The shading shows the access region for the current cutoff, where invariant latitude is at least the SYM-H-dependent cutoff. The four spacecraft are within 60 km of each other, so one marker, coloured by sc00's mode, stands for the formation.
- **Flux:** the measured flux against each spacecraft's tolerance (50 / 100 / 200 pfu), with a time cursor.
- **Modes:** one strip per spacecraft (nominal, storm watch, protective, recovery). The ticks below each strip mark hazard steps, where the spacecraft is in access and the flux is at or above its tolerance. The triangles mark tasks the spacecraft took over from peers (233 in this window, all when the formation entered protection).

**At the current code** *(note, 2026-12-24, DL-163)*: this run was recorded before the recovery rule of DL-158. The rerun of the same configuration gives the same utility (969), completed tasks and take-overs. sc02 leaves protection 35 min later, near 372 000 s of simulated time; the protected spans of the other three have the same number and length. So the end of sc02's mode strip differs from the current code, in the video and in the still. The 3D animation stops at 227 400 s, long before that. The files are kept as recorded; drawing them for the current code needs a new trace run.

It is not a real mission or flight data. The planner and protection settings are those evaluated in Phase 5 (DL-100); this run's utility is 969 points, as recorded in DL-100 and checked in DL-127.

**Provenance:** rendered by `scripts/figures/make_demo.py` from [`docs/results/demo_trace.json`](../results/demo_trace.json) only. The trace was written by `scripts/experiments/demo_trace.py` from clean commit `74273a0`. At that commit the script checked that the config hash (`30142d2b…`) and the utility equal the recorded run, and that its rebuilt hazard equals the run's (DL-125 – DL-127). It now also compares completions, duplicates, bytes and the protection record (DL-156).

**Regenerate:**

    uv run python scripts/experiments/demo_trace.py --out <dir>        # about 2 min
    uv run --group viz python scripts/figures/make_demo.py --trace <dir>/demo_trace.json --out <dir>/demo.mp4   # about 12 min

The `viz` group installs `imageio-ffmpeg`, whose bundled ffmpeg is a GPL v3+ build, used only as an external encoder. MP4 and PNG bytes depend on the encoder build, so they are not hashed.

## 3D storm animation

![Animated globe with four simulated spacecraft crossing the polar cap during the 23 March 2024 solar storm](astramesh_3d_storm.gif)

[`astramesh_3d_storm.gif`](astramesh_3d_storm.gif) (15 s loop, 183 frames, 480 × 590, 2.6 MB) shows the storm onset, 23 Mar 2024 09:15 – 15:20 UTC, from the same recorded trace as the video. No simulation is run to draw it.

- **Simulated:** the four spacecraft, their orbit and their modes. **Measured:** the GOES-18 ≥ 10 MeV proton flux, and the SYM-H that moves the cap edge.
- **Spacing is not to scale:** neighbours are 20 km apart in the simulation and are drawn 50 times wider (1 000 km), all on sc00's track. Each marker shows the mode the spacecraft has at its real position, so a mode can change before or after the drawn marker crosses the cap edge. Earth and the orbit altitude are to scale.
- **Caps:** the access region for the current cutoff at the orbit's altitude, drawn on the ground below it. They turn red while the flux is at or above 50 pfu, the lowest of the four tolerances (sc02).
- **Rings:** spacecraft behind Earth. The line is about one orbit of sc00's past track.

**Regenerate** (about 1 min; `--still` writes four sample frames instead):

    uv run python scripts/figures/make_globe.py --out <dir>/globe.gif

It uses NumPy, and Pillow and the fonts that come with Matplotlib. The GIF's bytes depend on the Pillow version, so it is not hashed.
