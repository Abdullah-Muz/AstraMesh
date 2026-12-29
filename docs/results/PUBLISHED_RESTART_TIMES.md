# How fast real instruments restart, from published documents

> **Status:** literature search of 2026-12-27, DL-206. **Assistant draft; owner verification pending.** The quotes marked ✓ were checked twice in the original documents. **Restarts within 5 min have been done in orbit on small satellites. The one small infrared camera with a published figure needs about 20 min. NASA's own limit for switching off CALIPSO's laser was 10 pfu, the value that [`CALIPSO_SHUTDOWNS.md`](CALIPSO_SHUTDOWNS.md) had assumed.** This is a small, uneven sample. It cannot say what share of instruments is fast enough.

## Question

Per-pass protection is worth having for payloads that restart within 15 to 20 min ([`OTHER_ORBITS.md`](OTHER_ORBITS.md)). Can real instruments do that?

## Rule, fixed before any value was read

A figure counts if the instrument's own team, operator or agency published it, if it is a time from power-on or off to ready, and if the spacecraft flew or was near flight. First switch-on after launch does not count. Every figure found is listed, also the inconvenient ones.

## From off to working

| Instrument, spacecraft | Class | Time | What the source says | |
|---|---|---|---|---|
| HERMES, SpIRIT (6U CubeSat, polar orbit) | X and gamma rays, high voltage | **less than 3 min** | "reducing the reboot time after a PMS upset from 5 minutes to < 3 minutes" ([arXiv 2612.21507](https://arxiv.org/pdf/2612.21507)); in flight | ✓ |
| PolarLight (CubeSat, sun-synchronous) | X rays, high voltage | **3.8 min** | "The time needed from the spacecraft leaving the high flux region to data acquisition is 230 s, including the HV ramping up and stabilizing time, and some margin" ([arXiv 2009.00933](https://arxiv.org/pdf/2009.00933)); in flight, every orbit | ✓ |
| IceCube (3U CubeSat) | microwave radiometer | **several minutes** | "several minutes of data were discarded until the instrument stabilized" ([URSI 2022](https://www.ursi.org/proceedings/procAT22/ATAPRASC2022-papers/PK6ZP5YMKX.pdf)); in flight, after every eclipse | ✓ |
| GPS receiver, CanX-2 (nanosatellite) | GNSS, to a position fix only | **3.3 min** with aiding, about 20 min cold | "The time from receiver start up to a position fix is 3 minutes 20 seconds on average" ([Kahr 2011](https://www.ucalgary.ca/engo_webdocs/KOK/11.20329_erinkahr.pdf)); in flight | ✓ |
| GPS receiver, Hummingbird | GNSS, to a position fix only | **0.6 min** at most with aiding, up to 20 min cold | [Narayana et al. 2020](https://re.public.polimi.it/bitstream/11311/1158137/1/narayana20hummingbird.pdf); in flight | |
| BIRD, TET-1 and BIROS (small satellites) | cooled infrared camera | **about 20 min** | "the small Stirling coolers are switched on about 20 min before the start of each Earth observation data registration" ([Fischer et al. 2022](https://www.mdpi.com/2313-433X/8/2/49/pdf)); routine in flight | ✓ |
| FUSE (large) | far ultraviolet, high voltage | about 1 day | set by ground contacts ([arXiv astro-ph/0005531](https://arxiv.org/pdf/astro-ph/0005531)) | |
| OLI-2, Landsat 9 (large) | imager, cooled detectors | about 2 days | recovery from safe mode in October 2025 ([USGS 2026-1014](https://pubs.usgs.gov/of/2026/1014/ofr20261014.pdf)) | |
| ALADIN, Aeolus (large) | wind lidar | 6 to 10 days | recoveries after two faults; a planned switch-on in January 2019 took about a month ([DLR](https://elib.dlr.de/207938/1/Lux%20-%20ALADIN%20laser%20performance_2024.pdf)) | |
| CALIOP, CALIPSO | lidar | 5 to 74 h, median 28 h | restarts from storm shutdowns, from the public log ([`CALIPSO_SHUTDOWNS.md`](CALIPSO_SHUTDOWNS.md)) | |

The times of days are what operators took to recover carefully. They are not the shortest possible restart.

**One step only,** so the full restart is longer by an unknown amount: HYPSO-1 hyperspectral imager, computer boot 19 s, switched on "a few minutes" before a pass ([Remote Sensing 2023](https://www.mdpi.com/2072-4292/15/15/3756/pdf)); IXPE, computer boot about 1 min ([design paper](https://www.osti.gov/pages/servlets/purl/1846609)); MinXSS, detector cooling about 1 min; CXPD, high-voltage ramp about 1.2 min (computed from the ramp rates in [arXiv 2607.04844](https://arxiv.org/pdf/2607.04844)).

**No figure found** for radar, magnetometers and plasma instruments, nor for most commercial imagers.

## What this shows

1. **A restart well within 15 min is possible.** Two high-voltage detectors and a microwave radiometer on CubeSats did it in orbit, two of them as routine.
2. **Cooled infrared cameras are the open question.** The one figure, 20 min, lies where the gain has mostly gone. Keeping the cooler running through a pass would avoid it, if the cooler can stand the protons.
3. **The clock need not start at the end of the pass.** SpIRIT began its start-up "a few minutes before SpIRIT exited a region of high particle background" ✓, so that computers and checks were done in time. Only the parts that the protons can harm have to stay off. The simulations do not model this; they start every warm-up after the pass. *(Updated 2026-12-29:)* [`EARLY_WARMUP.md`](EARLY_WARMUP.md) does.

## What was done before

**Switching off around the poles on every orbit is established practice** for small high-voltage detectors, and AstraMesh does not claim it as new. PolarLight, SpIRIT/HERMES and NinjaSat ("auroral zones surrounding the North and South Poles", [arXiv 2412.03016](https://arxiv.org/pdf/2412.03016) ✓) do it against trapped particles, and a review gives a general recipe ([Arneodo et al. 2021](https://www.mdpi.com/2076-3417/11/6/2659/pdf) ✓).

**Not found:** switching per pass only during solar proton storms with the storm's moving boundary, a comparison of that with a shutdown for the whole storm, or a required restart time derived from it. That is a statement about one short search, not proof that none exists.

## CALIPSO's documented limits

The final report of the mission ([NASA/TP-2026000771](https://ntrs.nasa.gov/api/citations/20260000771/downloads/NASA_TP-20260000771.pdf), January 2026, section 4.4.3, Solar Flare Operational Procedure) ✓ says:

> "The threshold for depowering the laser was set at 10 MeV integrated proton flux levels above 10 particles cm-2 s-1 sr-1 (10 proton flux units), and the threshold for the depowering the PLC was set at 100 MeV integrated proton flux levels above 1 pfu. During the mission 32 solar events occurred that required a command"

- **The limit of 10 pfu is documented,** no longer an assumption. The PLC is the payload's computer; its second limit, for protons above 100 MeV, was not modelled here.
- **The 32 events agree with the log:** 27 in 2006 – 2017 and 5 later.
- **Commands went out at the next contact, and only when the flux stayed high.** That fits a typical flux of 21 pfu at the command.

## Limits

- One evening of searching, in English, without paywalled sources. Teams publish a restart time mostly when it was a problem or a success.
- For GNSS receivers the figure ends at a position fix. Science data may need longer.
- Wear from frequent switching is not covered ([`SWITCH_BUDGET.md`](SWITCH_BUDGET.md) counts how many switch-ons are needed). MinXSS avoided it for that reason ([arXiv 1508.05354](https://arxiv.org/pdf/1508.05354)).
