# Videos and animations

- [Console video](#console-video): both protections in one storm, with the readings behind each decision
- [May 2024 video](#may-2024-video): the combined protection in the strongest recent storm, and a satellite lost in it
- [The machine learning model](#the-machine-learning-model): the chance of danger it sees over the pole in the same storm
- [Demonstration video](#demonstration-video): 52 h of the same storm, with the flux and the modes of all four spacecraft
- [3D storm animation](#3d-storm-animation)
- [Two protections side by side](#two-protections-side-by-side): a simpler view of the same comparison

## Console video

[![Animation of a control-room screen: two globes with the same four simulated satellites in the 23 March 2024 solar storm, their systems, orbit and storm readings, the shutdown rule and a timeline](astramesh_console.gif)](astramesh_console.mp4)

[`astramesh_console.mp4`](astramesh_console.mp4) (37 s, 1920 × 1080, H.264, 9.0 MB) and a shorter loop of it, [`astramesh_console.gif`](astramesh_console.gif) (960 × 540, 118 frames, 5.3 MB). Four simulated spacecraft with limits of 100, 100, 50 and 200 pfu fly through the same 5 h 10 min of the storm twice, 23 Mar 2024 13:31 – 18:41 UTC (DL-218, DL-219). It is a replay of recorded runs, not a tool that can be operated.

- **A, the baseline protection:** a spacecraft's instruments are off for as long as its storm alarm is on. **B, per-pass protection:** they are off only if it is also within 5° or 2 min of the danger zone ([`PASS_PROTECTION.md`](../results/PASS_PROTECTION.md)). A test checks this rule against the recorded states. It gives all 624 states of A and 620 of 624 of B; the other four lie at a switch, because each spacecraft acts on its own estimate of the danger zone. The states shown are the recorded ones.
- **Globes:** seen from 35° north, the angle of an isometric view, by a camera that moves 43° round the Earth. Earth and the orbit are to scale. The spacecraft are 20 km apart in the simulation and are drawn 24 times wider, centred on the position of the first; their symbols are far larger than life. A test checks that none is drawn inside the danger zone above its limit with instruments on. The track is blue where all four worked, amber where some did and red where none did. What lies behind the Earth is dimmed. Red is the region that storm protons reach (invariant latitude above the cutoff), at the orbit's altitude and drawn on the ground below it. The amber line is B's margin of 5°.
- **Measured:** the GOES-18 ≥ 10 MeV proton flux and SYM-H, which moves the edge of the danger zone. **Computed:** magnetic latitude (dipole), inclination from the track, and speed for a circular orbit at the mean altitude. Positions are interpolated between frames of 2 min; everything else changes with those frames.
- **Exposed over limit while on:** time in the danger zone with the flux at or above the limit and instruments allowed on. It is 0 for all four spacecraft with both protections, in the whole recorded window of 52 h.
- **Satellite systems:** what each protection switches on each spacecraft (A1 to A4, B1 to B4). In the simulation that is the science instrument and the taking of new tasks; the flight computer, navigation, power and radio run in every mode ([`PROTECTION_MODES.md`](../PROTECTION_MODES.md)). A white outline marks a change in the last 9 min of simulated time. The model of the satellite is a generic one, not a real design; the simulation has no such geometry. It shows the first spacecraft.
- **Radiation at the satellite:** the measured flux while the first spacecraft is in the danger zone and none outside it, as the simulation models it. It colours the glow round the satellites and the strip on the timeline, from purple through red to yellow at about 1 000 pfu.
- **All four satellites:** whether each may use its instruments, labelled with its limit in pfu.
- **Science kept:** the four spacecraft together over the whole simulation of 8 days, against the same planner without a storm (969 and 1 037 of 1 136 points, [`pass_protection_runs.csv`](../results/pass_protection_runs.csv)).
- **Illustrative:** the particles. They follow dipole field lines into the danger zone, and their number grows with the measured flux; they are not tracked protons.
- **What it leaves out:** the time instruments need to restart, which takes much of the gain from about 15 min ([`SWITCHING_COST.md`](../results/SWITCHING_COST.md)), and the South Atlantic radiation belt ([`WIDER_ZONE.md`](../results/WIDER_ZONE.md)). It illustrates one storm and is not evidence; that is in [`PAST_STORMS.md`](../results/PAST_STORMS.md).

**Provenance:** drawn from [`demo_trace_current.json`](../results/demo_trace_current.json), [`protection_trace.json`](../results/protection_trace.json) and the storm series `configs/data/fold_mar23_2024_series.json`; no simulation is run. **Images:** NASA Blue Marble Next Generation (March 2004) and NASA Black Marble 2016 (VIIRS, from NASA GIBS); NASA does not endorse this project. **Font:** IBM Plex, SIL Open Font License 1.1. The script downloads these files and checks their hashes.

**Regenerate** (about 20 min with 3 workers of 0.8 GB each; `--still` writes four sample frames instead):

    uv run python scripts/figures/make_console.py --fetch
    uv run --group viz python scripts/figures/make_console.py --frames <dir> --workers 3 --mp4 <dir>/console.mp4 --gif <dir>/console.gif

## May 2024 video

[![Animation of the May 2024 storm. Two globes show the same four simulated satellites. Team A switches its instruments off until the storm is over, team B only near the danger zones. One satellite falls silent in both teams. At the end bars show the science kept over 8 days: 59 and 64 percent with four satellites, 43 and 49 percent with one lost](astramesh_may_2024.gif)](astramesh_may_2024.mp4)

[`astramesh_may_2024.mp4`](astramesh_may_2024.mp4) (51 s, 1920 × 1080, H.264, 8.7 MB) and [`astramesh_may_2024.gif`](astramesh_may_2024.gif) (800 × 450, 177 frames, 9.2 MB). Four simulated spacecraft with a fifth of the original limits (20, 20, 10 and 40 pfu) fly through 11 h 45 min of the measured storm twice, from 10 May 2024 12:52 UTC (DL-263).

- **Team A** switches off for the whole storm. **Team B** has everything of [`ALL_TOGETHER.md`](../results/ALL_TOGETHER.md): off only near the danger zones, the wider closed zone over the South Atlantic, and at most 4 switch-ons a day on average, chosen on board. Both need 15 min to restart after every switch-off.
- **The fault is made up.** Satellite 4 of both teams falls silent on 10 May at 21:40 UTC. On team B satellite 1 then makes observations that satellite 4 makes without the fault. On team A it makes them in both cases, so the caption speaks of team B only.
- **Science kept,** over the whole simulation of 8 days against the same days without a storm: 675 and 729 of 1 136 points with four satellites, as in the published test, and 483 and 559 with satellite 4 lost.
- **One exposure is shown.** Satellite 3 of team A, with the lowest limit, is on in the danger zone for 5 min at 13:35, before its alarm comes. Team B has none in these hours, partly because its instruments are mostly on standby.
- **Standby:** nothing to observe, so the instrument stays off to save switch-ons.
- **Timeline:** one bar for each team has a green dot for each observation of the ionosphere and is red while protection keeps off every satellite that still answers; the curve above them is the measured proton flux on a logarithmic scale. In blue time at least one satellite is free to observe or is restarting, which does not mean that it observes. The observations are scheduled in the simulation; no ionospheric data comes out of it.
- **Satellite systems:** each of the eight satellites is drawn with its instrument in the colour of its state, and with what is on in it. In the simulation protection switches the instrument only; computer, navigation, power and radio run in every mode ([`PROTECTION_MODES.md`](../PROTECTION_MODES.md)). For the silent satellite nobody knows, hence the question marks. The model is a generic one, not a real design.
- **Drawn, not simulated:** the particles, the aurora and the blue rim of air. The stars are real ones at their places ([sources](#the-film-both-videos-in-one)). The satellites are 20 km apart in the simulation and are drawn wider apart and far larger than life.
- **It is one storm and no evidence.** Over 14 storms the gain is +0.031, and two of the five marks of that test failed. Protons only; the rule is not shown to be safe for heavy ions.

**Provenance:** drawn from [`video_trace.json`](../results/video_trace.json), four full simulations from clean commit `c3a4e92` (`scripts/experiments/video_trace.py`). Images and font as for the [console video](#console-video). `tests/unit/test_storm_video.py` compares the numbers, the exposure and the captions with the trace and the published table.

**Regenerate** (about 25 min with 4 workers; needs the images of `make_console.py --fetch` and `make_sun_intro.py --fetch`):

    uv run --group viz python scripts/figures/make_storm_video.py --frames <dir> --workers 4

## The film: both videos in one

[`astramesh_film.mp4`](astramesh_film.mp4) (111 s, 1920 × 1080, H.264, 18.9 MB) opens with the Sun and then joins the [May 2024 video](#may-2024-video) and the video of [how the model decides](#how-the-model-decides).

1. **The Sun:** 25 images by NASA's Solar Dynamics Observatory (AIA, 131 Å) from 10 May 2024, 04:05 to 08:06 UTC, blended into each other and slowed down around the X3.9 flare that peaked at 06:54. The colour is false: orange here, teal at NASA.
2. **The way to the Earth:** drawn. The Sun is 109 times as wide as the Earth in every frame. The distance is shortened: 2.6 radii of the Sun, really about 215. The particles are for show. The first fast protons were measured at the Earth at 13:35 UTC.
3. **The magnetic field of the Earth:** computed by `scripts/figures/make_field.py`. Blue: field lines of the dipole with the model of Tsyganenko (1989), from its level for Kp 2 to its highest, Kp 6 and more; the real storm reached Kp 9. Lines that open, leap between levels or come towards the camera are left out. Streaks: paths of single 10 MeV protons through this field, for a beam from the Sun, orange if they leave again and yellow if they reach the ground. They are a selection: the yellow ones were looked for, so their share means nothing, and orange ones that pass in front of or behind the Earth are not shown. Real protons come from all sides. Red: the danger zone of the simulation at its smallest and its widest in the hours shown, beyond 65.2° and 50.2° magnetic latitude; the edge comes from the project's own rule and not from these paths.
4. **The storm:** the May 2024 video, with its result card.
5. **A question:** where does the danger zone begin? Team B used a simple rule with a wide margin. The model was an attempt to find the edge more precisely.
6. **The model:** readings of MetOp-B from 07:11 UTC on 11 May, six and a half hours after the simulated part ends. It runs a quarter faster than in its own video.
7. **What it was worth:** as safe against protons on 14 recent storms, 0.9 percentage points more science at best (0.2 with a restart of 15 min), and more electrons let in. So the simulator keeps the simple rule ([`LEARNED_EDGE.md`](../results/LEARNED_EDGE.md)).

**Short version:** [`astramesh_film_short.mp4`](astramesh_film_short.mp4) (60 s, 14.4 MB). The opening runs 1.1 to 1.45 times faster. Its Sun is made of 241 other images by the same observatory (AIA, 304 Å, helium at about 50 000 °C), at most 72 s apart, from 10 May 2024, 06:20 to 10:20 UTC. Half an hour passes in each second, so the gas that moves is the real gas; each frame is a mean of the nearest images, and only the colour is changed. Its **magnetic field is another one than in the long film**: nearly eight hours of 10 May 2024, 14:30 to 22:15 UTC, computed every 5 min with the storm model of Tsyganenko and Sitnov (2005, TS05) from the solar wind and SYM-H measured at the time (NASA OMNI, DS-06, means over 15 min, gaps bridged). The Earth and its magnetic axis turn with the clock, and the red zone is that of the simulation at the same minute. So all movement of the lines comes from measurements; nothing is drawn into it. At about 17:15 UTC the solar wind presses more than ten times harder, and the edge of the field towards the Sun moves from about 10 to 6.5 radii of the Earth in the model. What is not real: a line between two of the moments is interpolated, and one that opens, closes or joins another fades into its new shape. The protons fly through the field of the minute they arrive in, but far slower than the clock runs: really they need a few seconds. TS05 was made from storms weaker than this one, so here it is used beyond its data, and a field computed from averages is smoother than the real one. Left out are lines in front of the Earth and a few that the model winds into a knot at its edge. A ring marks the flare. Of the storm it shows four scenes, between which hours pass, with larger words in the boxes of the satellites: the state of the instrument, the reason, and the four other systems in one word, because they are always in the same state. Of the model it shows the 8 s in which its answer turns from *keep working* to *switch off*. This view of the model names its 18 inputs by group and leaves out their values and the surfaces, so that it can be read on a phone; the flow and the numbers are the same. Its last card says the same in fewer words.

The four satellites of the simulated part do not use the model. MetOp-B is a real satellite; it did not use the model either, which was applied to its readings afterwards. What each video leaves out is in its own section. `tests/unit/test_film.py` checks the order and the numbers of the last card, `tests/unit/test_sun_intro.py` the times, the sizes and the light of the opening.

**Images:** courtesy of NASA/SDO and the AIA science team; those of 304 Å come from the archive of the [Helioviewer Project](https://helioviewer.org), and `scripts/figures/sun_gas_sources.json` lists their hashes (`--fetch` downloads 260 MB). **Sky:** stars of the Yale Bright Star Catalogue (5th edition) at their places for the time shown, and the Milky Way of NASA's Scientific Visualization Studio (Deep Star Maps 2020). `scripts/figures/space_sources.json` lists the files with their hashes. NASA does not endorse this project.

**Regenerate** (about 10 min for the opening with 6 workers, then a few minutes; `make_field.py` needs 5 min and only runs if the field is to change; needs the single frames of both videos):

    uv run --group viz --with geopack python scripts/figures/make_field.py
    uv run --group viz python scripts/figures/make_sun_intro.py --fetch
    uv run --group viz python scripts/figures/make_sun_intro.py --frames <dir> --workers 6
    uv run --group viz python scripts/figures/make_film.py --intro <dir> --storm <dir> --model <dir> --frames <dir>

For the short version give `--short` to the last two and `--large` to `make_storm_video.py` and `make_model_explained.py`, with other folders for their frames. It needs its own field first (about 6 min with 12 workers):

    uv run --group viz --with geopack --with numba python scripts/figures/make_storm_field.py

## The machine learning model

[![Animation of a map seen from above the North Pole during the May 2024 storm. A red ring, the chance of dangerous radiation given by the model, spreads towards Europe and North America as the magnetic storm deepens. Dots show what polar satellites measured](learned_edge_may_2024.gif)](learned_edge_may_2024.mp4)

[`learned_edge_may_2024.mp4`](learned_edge_may_2024.mp4) (18 s, 1920 × 1080, H.264, 4.2 MB), [`learned_edge_may_2024.gif`](learned_edge_may_2024.gif) (960 × 540, 92 frames, 3.3 MB) and a [still](learned_edge_may_2024.png). What the learned edge of [`LEARNED_EDGE.md`](../results/LEARNED_EDGE.md) gives in the storm of May 2024, every 5 min from 10 May 13:30 to 11 May 20:00 UTC. **The model was left out of the simulator:** it gained too little science.

- **Red:** the chance that the frozen model gives of meeting 10 pfu or more of protons, at the height of the polar satellites, from readings that are 10 min old. The scale is even in the square root of the chance, so that small chances can be seen.
- **Grey:** from 8° beyond the modelled edge the learned rule is closed without asking the model, so no chance is drawn.
- **Blue line:** where the learned rule stops work, at a chance of 1 % or 3° below the modelled edge, whichever comes first. **Amber line:** today's rule, 5° below the edge in a simpler magnetic field. Both also have a guard time, which is not drawn.
- **Dots:** measured by MetOp-B, MetOp-C, NOAA-18 and NOAA-19 in the last 50 min. Purple dots are counts that look like electrons; the study left them out.
- **Tree:** the top of the first of the 250 trees as it is in the file. The white way through it belongs to the satellite that is nearest to the edge among those on the map; none is shown when no satellite is on the map or the model is not asked. The chance beside it is that of all 250 trees.
- **The result on the right** is that of the study over 14 storms, not of this one: 0 s of 369 h of proton danger left open, by today's rule too. NOAA-18 in its last days was left out beforehand; it has one corrupted sample of 16 s.
- **It is one storm and no evidence.** It is one of the 14 storms on which the model was tested once. Nothing was chosen with this picture.

**Provenance:** drawn from [`learned_edge.json`](../../configs/data/learned_edge.json), the storm series and the satellite files of [`LEARNED_EDGE.md`](../results/LEARNED_EDGE.md); no simulation is run. `tests/unit/test_model_view.py` checks the two lines against the rules and the numbers against the published test. Coastlines and font as for the other animations.

**Regenerate** (about 9 min with 4 workers; `--still` writes one picture):

    uv run --group viz python scripts/figures/make_model_view.py --frames <dir> --workers 4

### How the model decides

[![One page in four steps. Left, the 18 inputs of one satellite reading. Then bars for how much each counts, long for three of them. Then 250 dots, the trees, joined to the inputs by glowing threads. Right, a ring with the chance of danger, 60 percent, and the words switch off. Below it two surfaces show the chance by latitude and protons for a calm and a stormy magnetic field](learned_edge_explained.png)](learned_edge_explained.mp4)

[`learned_edge_explained.mp4`](learned_edge_explained.mp4) (32 s, 7.3 MB) and a [still](learned_edge_explained.png). The video follows MetOp-B for 4 min 16 s as it flies north over the Pacific to Alaska (43° N to 58° N) on 11 May 2024, from 07:11:11 UTC. The still is its reading at 07:14:55.

1. **Inputs:** the 18 numbers the model gets for this reading. The storm readings are 10 min old. Night or day and dawn or dusk are the two halves of the magnetic local time, which the model gets as a cosine and a sine.
2. **What counts:** a tree model has no weights like a neural network. The bars show how much the log loss rises if that input is shuffled among 18 697 readings of the 102 storms it was trained on ([`learned_edge_inputs.json`](../results/learned_edge_inputs.json)). It describes the model and is no test of it. Inputs that say much the same stand in for each other, so a short bar does not mean that an input is useless.
3. **Trees:** each of the 250 trees asks a few questions and votes. Bright threads are the inputs it asked for this reading, dim ones those it uses in other cases. Orange votes for danger, blue for safe.
4. **Output:** the strengths of the votes are added to a starting value of −1.6, because danger is rare. For the still, 4.2 − 2.2 − 1.6 = 0.4, which is a chance of 60 %. More trees say safe, but those that say danger are surer. The rule switches off at a chance of 1 % or 3° before the usual edge, whichever comes first. The guard time of 60 s is not shown.

- **What it has learned:** the chance for made-up readings that hold steady, by magnetic latitude and protons, with SYM-H at 0 and at −300 nT, as a mean over local time. In a magnetic storm danger reaches lower latitudes. Small dips of up to 0.06 are the model's own.
- **Each pulse in the video is one new reading,** 16 s after the last. The inputs change first. Light then runs along the threads that the trees ask for, one group of inputs after another. The trees flash and change their votes as it reaches them, and last the chance changes. The order is that of the model. The timing and the small sparks are for show: the trees really work all at once, in far less than a second.
- **The model is not used in the simulator,** because it gained too little ([`LEARNED_EDGE.md`](../results/LEARNED_EDGE.md)).

`tests/unit/test_model_explained.py` checks the votes, the chance and the bars against the model. **Regenerate** (about 20 min with 3 workers; `<npz>` as below):

    uv run --group viz python scripts/figures/make_model_explained.py --samples <npz> --frames <dir> --workers 7

### The model as light

[![Glowing threads in blue, pink, gold and orange run from four sources to rows of dots, and a field of ones and zeros streams away from them](learned_edge_art.png)](learned_edge_art.mp4)

[`learned_edge_art.mp4`](learned_edge_art.mp4) (20 s, 1920 × 1080, H.264, 7.8 MB) and a [still](learned_edge_art.png). An artistic view of the same model in the same storm, 11 May 2024. It is for looking at; the map above is the one to read values from.

- **From the model:** a thread for each of the inputs that each of the 250 trees uses, brighter the more often the tree asked for it in the newest 40 readings that the model was asked about; a dot for each tree, in the colour of the inputs it asks most and brighter the more it adds.
- **From the storm:** the digits are the learned rule's decisions for one reading after another of four polar satellites, 1 for switch off and 0 for keep working. Far past the edge the rule switches off without asking the model. The small digits on the left are the readings in binary, without their sign; the leading digit goes in first, so they read from right to left.
- **Free:** the curves, colours, blur, pulses, the height and the brightness of single digits.
- **The model is not used in the simulator,** because it gained too little ([`LEARNED_EDGE.md`](../results/LEARNED_EDGE.md)).

`tests/unit/test_model_art.py` checks the threads, the votes and the digits against the model. **Regenerate** (about 19 min with 7 workers of 0.8 GB each; `<npz>` keeps the satellite readings and is written on the first use):

    uv run --group viz python scripts/figures/make_model_art.py --samples <npz> --frames <dir> --workers 7

## Demonstration video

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
