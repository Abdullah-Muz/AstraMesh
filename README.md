# AstraMesh

[![CI](https://github.com/Abdullah-Muz/AstraMesh/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Abdullah-Muz/AstraMesh/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Abdullah-Muz/AstraMesh)](https://github.com/Abdullah-Muz/AstraMesh/releases/latest)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue)](pyproject.toml)
[![Code: MIT](https://img.shields.io/badge/code-MIT-green)](LICENSE)
[![Docs: CC BY 4.0](https://img.shields.io/badge/docs-CC_BY_4.0-green)](LICENSE-DOCS)

**Decentralized science operations and storm protection for a simulated four-spacecraft formation.**

AstraMesh is a research simulator. Four spacecraft in low Earth orbit share out ionospheric observations over an imperfect radio network, detect faults in each other, and protect their instruments during solar storms. Each one acts only on its own sensors and the messages that reach it. The spacecraft are simulated; the storms are measured.

**[Technical report](docs/REPORT.md)** · [Results](docs/results/) · [Figures](docs/figures/README.md) · [Video](docs/media/README.md) · [Changelog](CHANGELOG.md)

[![Animation of a control-room screen. Two globes show the same four simulated satellites in the 23 March 2024 solar storm. On the left their instruments go off with the storm alarm and stay off. On the right they go off only near the red danger zone. After 5 hours 10 minutes the four have worked for 2:24 satellite-hours on the left and 12:22 on the right, and none was exposed](docs/media/astramesh_console.gif)](docs/media/astramesh_console.mp4)

*The same four simulated satellites in the measured storm of 23 March 2024, with two ways of protecting their instruments. **A** switches them off for the whole storm. **B** switches them off only near the danger zone. None was exposed above its limit with instruments on. Over the 8-day simulation the team kept 85% of its science with A and 91% with B, if instruments restart at once. This is one storm; across 49 past storms the averages are 85% and 91% too. [Full video](docs/media/astramesh_console.mp4) · [What it shows](docs/media/README.md#console-video)*

**[Video of the May 2024 storm](docs/media/astramesh_may_2024.mp4)** (51 s): everything at once in the strongest recent storm, with a satellite lost halfway. [What it shows](docs/media/README.md#may-2024-video)

**[Film: the storm and the machine learning model](docs/media/astramesh_film.mp4)** (111 s): NASA's images of the flare, the Earth's magnetic field, the same video, then a look inside the model that was tried for the danger zone, and why it was left out. [Short version](docs/media/astramesh_film_short.mp4) (60 s). [What it shows](docs/media/README.md#the-film-both-videos-in-one)

**[Live storm watch](https://abdullah-muz.github.io/AstraMesh/):** would the simulated satellites be protecting themselves right now? It applies the protection rules to live NOAA data.

## Research question

> Can a decentralized spacecraft constellation preserve useful scientific operations during uncertain spacecraft-health events, communication disruption, and hazardous space-weather conditions while keeping local protection and maneuver constraints satisfied?

## Key results

All values are simulated. *Science kept* is the summed priority of completed observations, relative to the same planner without the fault or storm. *Held-out* storms were not used to choose any method or setting.

| Topic | Finding |
|---|---|
| **Spacecraft loss** | With one or two of four spacecraft lost, a static schedule keeps 0.81 or 0.68 of the science. Consensus bidding with a health timeout and rule-based reassignment keep at least 0.998 on average. |
| **Storm protection** | On six held-out storms, protection costs those two planners about 12% of the science. Without it they keep all of it, but the instruments run through the storm. |
| **Twenty years of storms** | On 49 further storms (1997 – 2017), consensus bidding keeps 0.851 of the science, a cost of about 15%, and the static schedule 0.776. With the better protection below, both keep more and this lead shrinks from 0.075 to 0.040. Sharing helps here because the satellites have different radiation limits and so switch off at different times; with equal limits sharing gains almost nothing in a storm ([data](docs/results/fleet_size.csv)). |
| **Better protection** | Shutting down only around the dangerous passes raises 0.851 to 0.910 on those storms, with no added unprotected radiation in the model. **That covers protons only; it is not shown to be safe for heavy ions.** By arithmetic, about 3 to 14% of the solar iron that just gets through 10 mm of aluminium arrives where this protection has the instruments on, and the normal shutdown would have them off ([details](docs/results/HEAVY_IONS.md)). The rule keeps 5° of latitude and 2 minutes clear of the danger zone, and it needs both. The pass marks were fixed before the runs. The gain of 0.060 falls to 0.029 if the instruments need 15 minutes to restart, and to almost nothing at 30 ([details](docs/results/SWITCHING_COST.md)). An earlier test on seven storms was inconclusive, and two other methods did not improve on the baseline. |
| **Larger teams** | With 8 and 12 satellites in one line, too long for its ends to hear each other, sharing work still beats the static schedule by 0.075 with the normal shutdown. In 30 simulations on five storms the team came within 0.008 of the best possible sharing. More satellites added almost no science, because all of them pass the same targets ([details](docs/results/FLEET_SIZE.md)). |
| **What is left to gain** | With the same schedule, no safe shutdown rule could keep more than 0.963 on average on those storms. The planner is within 0.003 of the best possible sharing. Most of the rest is the price of the safety margin ([details](docs/results/SHUTDOWN_CEILING.md)). |
| **With the South Atlantic radiation belt** | The advantage of that protection remains, +0.055 instead of +0.062. Both values are for the best possible sharing of tasks, which is why they differ from the simulated 0.060 above. The safety mark failed at the lowest of the three limits (50 pfu): in three storm weeks, satellites measured trapped particles, most likely electrons, just outside the zone that the model closes ([details](docs/results/RADIATION_BELT.md)). |
| **Cost in a year** | In a typical active year storms cost the simulated team 6.4 working days of science, or 3.8 with that protection if instruments restart at once. The worst of 21 years, 2001, cost 13.3 and 8.1. Seven years had no storm of the size studied ([details](docs/results/YEARLY_STORM_COST.md)). |
| **Compared with a real satellite** | NASA's CALIPSO logged 27 solar storm shutdowns in 2006 – 2017, 165 days in all. By this model, with NASA's switch-off limit of 10 pfu, it was in danger for 13% of that time. Switching back on when the flux fell would have kept 83 days, and shutting down only around the dangerous passes a further 44, but only with instruments that restart within minutes. CALIPSO's took hours ([details](docs/results/CALIPSO_SHUTDOWNS.md)). |
| **With more sensitive instruments** | CALIPSO was typically switched off near 21 pfu, but the results above use limits of 50 to 200. With a fifth of those limits, storms cost 32% of the science instead of 15%. Shutting down only around the dangerous passes cuts that loss to 18%, and sharing work still beats the static schedule, by 0.088 with the normal shutdown and by 0.052 with the better one ([details](docs/results/LOWER_LIMITS.md)). That assumes instruments that restart at once. The gain of 0.133 from the better shutdown falls to 0.127 with a 5-minute restart, 0.069 with 15 minutes and 0.007 with 25 ([details](docs/results/RESTART_TIMES.md)). On seven of eight orbits tested, a restart of 15 minutes is still worth having; at the space station's inclination there is little to gain ([details](docs/results/OTHER_ORBITS.md)). Small X-ray satellites have restarted in under 4 minutes in orbit, while a small infrared camera needed about 20 ([details](docs/results/PUBLISHED_RESTART_TIMES.md)). With storms down to 10 pfu included, a typical active year loses 12 days of science at these limits, 7 with the better shutdown and instant restarts, and 9.5 with 15-minute ones ([details](docs/results/SMALL_STORMS.md)). |
| **Storms since 2023** | On the 14 storms of July 2023 to January 2026 the gain of the better shutdown holds, and it is smaller: 0.093 at a fifth of the limits and 0.048 with a 15-minute restart, where the older storms gave 0.133 and 0.069. These storms were shorter, and the gain follows how long a storm lasts, not how strong it is. At the original limits, with instant restarts, four of the 14 gain nothing ([details](docs/results/RECENT_GAIN.md)). With the South Atlantic radiation belt and the wider closed zone that the better shutdown needs there, the gain at a fifth of the limits is 0.081, and 0.036 with a 15-minute restart ([details](docs/results/RECENT_BELT.md)). Polar satellites measured that zone on the same storms: it leaves 80 seconds of 772 hours of danger open. Without it 2.1% would be open, and 11.9% in June 2024, most likely electrons from new belts that formed after the great storm of May 2024 ([details](docs/results/RECENT_ZONE.md)). |
| **Slow restarts** | If an instrument may warm up inside the danger zone, as long as it is not used there, the better shutdown gains 0.135 with a 15-minute restart instead of 0.069. It is then powered for 83% of its time in danger. If it must stay off until it has left the zone, starting early adds only 0.003 at 15 minutes and 0.023 at 10 or 20 ([details](docs/results/EARLY_WARMUP.md)). |
| **Fewer switch-ons** | At those limits the better shutdown switches each instrument on 99 times per storm instead of 1.5. In five simulations only 9% of these were followed by an observation. With the best choice, 4 a day keep all of the science and 1 a day keeps 60% of the gain. This holds for instruments with few targets ([details](docs/results/SWITCH_BUDGET.md)). |
| **Instruments that observe all the time** | A monitor or mapper gains more from the better shutdown than an instrument with a few targets: 82% of its observing time is kept instead of 59%, at those limits. **The "4 a day" result does not hold for it:** 4 switch-ons a day keep only 18% of the gain. Four satellites that take turns keep 99.8% with 8 a day each. Nearly all of the gain lies below 60° latitude, so polar science gains nothing ([details](docs/results/ALWAYS_ON.md)). |
| **When something breaks** | The combined protection was tried with nine faults on 13 older storms. **Five of six tests failed.** If an instrument dies and nobody is told, the others leave its targets to it, and the combination does worse than switching off for the whole storm. If the radiation feed fails before a storm, no alarm is raised: with the conventional shutdown an instrument is then on in danger for about 5 hours per storm, with the combination for about 1.2. Treating a missing feed as an alarm removes that, but costs 6% of the science. A lost satellite, lost contact or a wrong magnetic reading did little harm ([details](docs/results/TOGETHER_FAULTS.md)). |
| **When the radiation data stop** | A possible fix for that gap: a satellite that gets no new reading for 40 minutes acts as if a storm had begun. Tested on 35 other storms, **and all four tests passed.** If the data stop 2 hours before the alarm, each satellite is on in danger for about 5 hours per storm today, and for no extra time with the fix. A day without data in calm weather costs 10% of a week's observations. New storm configurations (`schema_version: 2`) have it on by default. In 24 full simulations of four storms with it, nothing was observed in danger ([details](docs/results/FEED_WATCH.md)). |
| **When an instrument dies unnoticed** | A possible fix for the other gap: each satellite checks its instrument after every restart and every 5 minutes, and after two failed checks reports it as off. Tested on 35 other storms, **and one of five tests failed:** with a poor check and two dead instruments, one storm was worse than switching off for the whole storm, because the check had called a healthy instrument dead. With a good check all five passed. With the best instrument dead the combination keeps 61% of a quiet week, against 52% without the check and 56% for the conventional shutdown ([details](docs/results/PAYLOAD_CHECK.md)). |
| **Everything built into the simulator** | The combination and both fixes now run inside the simulator as one option, off by default. It did exactly what the tested version does on 43 storms. **One of six tests failed:** on 3 of 35 storms it was on in danger 90 to 300 seconds longer than the conventional shutdown. That count leaves out restarts that the conventional shutdown broke off; with them both are equal. With two dead instruments and no radiation data for a day it still keeps 57% of a quiet week, against 54% ([details](docs/results/PAYLOAD_POWER.md)). |
| **Few switch-ons, chosen on board** | The two rows above choose the switch-ons with the whole storm known. Simple rules that a satellite could run itself keep 98 to 99.8% of that on 21 storms they had not seen. **One of four tests failed:** with half the switch-ons and a 15-minute restart they were not dependable. A repair, always switching on when the alarm is over even if that borrows a switch-on from the next day, passed on 76 other storms: with half the switch-ons it keeps 96 to 99% ([details](docs/results/SWITCH_REPAIR.md)). The rules need contact between the satellites: without it only 27 to 59% of the gain is left. Turns fixed in advance need none and keep 94 to 98%, but failed their test in one of four cases. Using switch-ons until the day's are gone is mostly worse than the normal shutdown ([details](docs/results/ONLINE_SWITCHING.md)). |
| **Everything at once** | The South Atlantic belt, the wider closed zone, 15-minute restarts and few switch-ons were put together in full simulations of the 14 storms since July 2023. The better shutdown keeps 72% of the science and the conventional one 68%, with less than a third of the switch-ons. **Two of five tests failed, narrowly:** on one weak storm it kept slightly less than the conventional shutdown, and it kept 88% of the gain possible without a limit on switching, where 90% was needed ([details](docs/results/ALL_TOGETHER.md)). |
| **Everything at once, observing all the time** | With the South Atlantic belt, the wider closed zone, a restart after every switch-off and switch-ons chosen on board all together, the better shutdown still pays for four satellites that see the same ground. On the 14 storms since July 2023, with a budget of 8 switch-ons a day, at least one instrument is on for 84% of the time instead of 74%, and with a 15-minute restart for 72% instead of 69%. **One of six tests failed:** 4 switch-ons a day are not dependable. On calm days three of the four instruments stay off, so this is not for instruments that each measure something of their own, and the satellites must be in contact ([details](docs/results/TOGETHER_ALWAYS.md)). |
| **A tighter danger zone** | Drawing the zone with the real magnetic field and halving the guard time gains 0.023 at those limits, but it failed its safety test: on storms it had not seen it left 0.11% of the measured danger open, where 0.05% was allowed and the present rule leaves 0.02%. The present margins stay ([details](docs/results/REAL_FIELD_MAP.md)). |
| **A learned danger zone** | A machine learning model that predicts where the danger begins is as safe as the present rule against protons: on 14 recent storms it had not seen, it left none of 369 hours of measured danger open. It lets instruments work 49.0% of the storm time instead of 44.5%. **It is still not worth having here:** the science gained is 0.009, where 0.02 was needed, and it lets in about 30 times as much of what looks like electrons. The present rule stays ([details](docs/results/LEARNED_EDGE.md)). |
| **Protons met while powered** | Switching off keeps no proton out, so what counts is how many arrive with the power on. On 18 large storms, polar satellites show that the better shutdown adds at most 0.13% of a storm's protons to that, less than the normal shutdown lets through itself. **This needs the wider closed zone below:** without a zone over the South Atlantic it would add 3.6 ordinary days of trapped protons per storm at a limit of 10 pfu. On small storms the added share above 70 MeV is too noisy to say more than "below about 6%". These are counts, not dose ([details](docs/results/POWERED_DOSE.md)). |
| **As radiation dose** | Those counts were turned into dose behind aluminium. **A check against a second satellite failed for thin shields (2 and 5 mm), so doses are given for 10 and 20 mm only.** There the better shutdown adds at most 0.11% of a large storm's dose to what arrives with the power on. Behind 10 mm a typical large storm brings 0.7 rad, less than one ordinary day in the radiation belt over the South Atlantic (1.7 rad) at the height of those satellites, about 840 km. At the 525 km of the simulated formation the belt has only a tenth to a third of that, so there the same storm brings as much as about 1 to 4 belt days ([details](docs/results/SHIELD_DOSE.md)). |
| **Upsets by single protons** | A single proton can flip a bit or crash a computer that is powered. **The study gives no answer on whether that is a reason to switch off:** checked against real memories in orbit, the method made storms 2.5 to 4 times too heavy beside the radiation belt, where a factor of 2 was allowed. What can be said is the number of upsets per storm for 15 of 16 cases. A Raspberry Pi behind 10 mm of aluminium would crash about once in 70 typical large storms; a 16-Mbit commercial memory would flip about 64 bits in one, a number that rests on slow protons and is very uncertain. Heavy ions are treated in the next row ([details](docs/results/PROTON_UPSETS.md)). |
| **Heavy ions from the Sun** | Heavy ions were NASA's reason to switch off CALIPSO. **Whether the better shutdown is safe for them is not settled.** Arithmetic shows that solar iron behind 10 mm of aluminium or more reaches places where it has the instruments on. In satellite counts from 26 storms no storm failed, but single storms had too few ions to decide, and in the strongest ones the deep detector probably counted protons as ions. The added iron is a rough estimate: at most some tens of ions per cm² in a large storm, beside about 190 from cosmic rays in 8 ordinary days. A payload that is switched off because of heavy ions should not rely on it ([details](docs/results/HEAVY_IONS.md)). |
| **More distance because of heavy ions** | What would it cost to keep three times the distance from the danger zone, so that by arithmetic almost none of this iron arrives with the instruments on, even when the zone moves suddenly? This tests the cost, not whether it is safe. **With a fifth of the radiation limits it is still worth it:** it gains 0.125 over the normal shutdown with an instant restart (0.133 today) and 0.031 with a 15-minute one (0.069 today). **With the limits used so far it failed its mark:** with a 15-minute restart it gains 0.015, where 0.02 was needed, so the setting with a reserve is not worth it there. With an instant restart it gains 0.059. A smaller margin passed with 0.022, but it has no reserve ([details](docs/results/LARGER_MARGIN.md)). |
| **Live trial** *(running, no result yet)* | Every test above looked back at past storms. Since 30 December 2026 a scheduled job saves what the better shutdown would do **before** a storm comes, from NOAA's live data. Real satellites will show afterwards whether it was right ([details](docs/results/LIVE_TRIAL.md)). |
| **A model that learns** *(running, no new storm yet)* | Since 2 January 2027 the machine learning model is trained again, by itself, after each new storm. Each storm first tests the model and is then learned from. Tried on 14 known storms it stayed safe, and **it did not get better:** its error fell on 5 of 13. Nothing uses this model ([details](docs/results/LEARNING_MODEL.md)). |
| **On recent storms** | Checked against polar satellites on 14 storms from July 2023 to January 2026, among them May 2024. **The test failed as it was set up:** up to 1.3% of the measured danger seemed to lie where the better shutdown lets instruments work, where 1% was allowed. The cause was in the archive, which had filed one satellite's data under another's name and place. Without those stretches 16 seconds of 369 hours are left, and all limits are met, but that correction was made after the failure was known ([details](docs/results/RECENT_STORMS.md)). |
| **Measured at the energy of the limits** | The checks above counted protons above 16 MeV, but the limits are for those above 10 MeV, of which there are 2 to 4 times more. Measured at 10 MeV on 100 storms (16 more had no usable comparison), at most 0.45% of the danger lies where the better shutdown lets instruments work, where 1% was allowed. With those 16 counted, one storm would break that mark too: 11 to 12% of its danger was open at 10 pfu, where 5% is allowed for a single storm. **The strict mark of 0.05% failed on small storms at a limit of 20 pfu,** and at 10 pfu these instruments cannot show it. From 50 pfu it is met. Most of what was open is not the storm: it is the radiation belt just west of the area that the project leaves out, and it is there on quiet days too ([details](docs/results/TEN_MEV_CHECK.md)). |
| **Near the simulated height** | The checks above were made at about 840 km, but the simulated satellites fly at 525 km. A satellite at 450 to 690 km measured 26 storms and 68 quiet days. **The strict mark of 0.05% failed there at limits of 10 and 200 pfu,** by one of two ways to read the instrument. The better shutdown leaves at most 0.06% of the danger open, where 1% was allowed. Near the South Atlantic the wider closed zone holds for the protons measured there: 0.01% is open, against 7 to 17% with the belt model alone. The 287 hours of the strongest storms, at 1000 pfu or more, do not count in these marks, because the instrument could not be tested at that level ([details](docs/results/LOW_HEIGHT_CHECK.md)). |
| **The belt at those limits** | With the South Atlantic radiation belt included, the better shutdown still gains 0.118 with an instant restart and 0.050 with a 15-minute one. Away from the South Atlantic, polar satellites found the region it opens safe down to 10 pfu, counting protons above 16 MeV. **Near the belt the safety mark failed at all three limits:** in three storm weeks 6 to 12% of the measured danger lay where the instruments may work. It is trapped radiation that the model lacks. The normal shutdown meets most of it as well, but the better one adds 27 to 30% ([details](docs/results/LOW_LIMIT_BELT.md)). |
| **A wider closed zone** | A zone drawn from the magnetic field closes that gap. On 58 storms not used to design it, it left 48 seconds of the measured danger open at 10 pfu, against 13 hours with the belt model alone. Used only during alarms, it means that the better shutdown adds no exposure near the South Atlantic and still gains 0.114, or 0.050 with a 15-minute restart. **It does not make the normal shutdown safe there;** that takes closing the zone always, which costs 6% of the science in quiet weeks. Fifteen full simulations on five storms agree with these gains ([details](docs/results/WIDER_ZONE.md)). |
| **Is it worth it for a mission?** | A small calculator takes an orbit, a radiation limit and a restart time and gives the share of a storm shutdown that could be saved. On 16 random orbits it was off by 2 percentage points on average and gave the same yes or no as the simulator in 141 of 144 cases. Near-polar orbits gain nothing if the instrument needs 30 minutes or more to restart. **A simpler one-line formula failed its accuracy mark** ([details](docs/results/WORTH_RULE.md)). |
| **If the magnetic data fails** | That protection stays better than the baseline when its magnetic reading is late, wrong or missing. Without a reading it adds no unprotected radiation in the model. The failure to guard against is an old reading taken for a current one ([details](docs/results/MAGNETIC_READING.md)). |
| **Known weakness** | If all spacecraft enter protection in the same step, the rule-based planner loses its remaining tasks. On the May 2024 storm, with one radiation limit for all four, it kept about a third of the science. An experimental repair failed one of its nine checks and is off by default. |
| **Orbit model** | Agrees with Basilisk, given the same models and constants, to 0.22 mm (J2) and 8 cm (J2 and drag) over 8 days. |

![Dot plot of the science kept under nine simulated faults. The static schedule falls to 0.81 with one spacecraft lost and 0.68 with two, while CBBA with a timeout and B4 stay at or close to 1.00. With a degraded payload the three keep 0.88, 0.95 and 0.88](docs/figures/f10_fault_retention.png)

*Science kept under each synthetic fault, with 95% intervals over 10 seeds. Reacting does not always help: no planner notices a degraded payload, and when a spacecraft is only out of contact, reacting repeats observations.*

![Scatter plot of 47 storms by peak proton flux. Each storm has two joined points: the science kept with the baseline protection, and with shutdowns only around the dangerous passes. The second is higher for most storms, by up to 0.18 in the severe ones](docs/figures/f12_past_storms.png)

*Science kept in 47 measured storms with the baseline protection and with shutdowns only around the dangerous passes. The gain is largest in severe storms ([details and limits](docs/results/PAST_STORMS.md)). NOAA and MetOp satellites flew through 42 of these storms and two others. Outside the South Atlantic, 176 s of the 1,150 h of danger that they measured above 16 MeV fell where that rule lets a payload work ([check](docs/results/POLAR_CHECK.md); [at 10 MeV](docs/results/TEN_MEV_CHECK.md)). The South Atlantic has [its own check](docs/results/RADIATION_BELT.md).*

The [report](docs/REPORT.md) gives every result with its interval, the negative results and the limitations.

## How it works

![Block diagram of one simulated spacecraft agent. The protection supervisor decides from the agent's own sensor packets and recovery checks, and can switch the payload off whatever the planner says. The planner exchanges status and bids with the three other agents and uses health beliefs built from the messages that arrive](docs/figures/d1_agent.png)

- **Planning.** Six planners are compared: a static schedule (B0), a centralized reference with privileged information (B1), an auction (B2), consensus bidding (CBBA) without and with a health timeout (B3), and rule-based reassignment (B4).
- **Protection.** A local supervisor with five modes can switch the payload off, and the planner cannot override it.
- **Faults.** Lost spacecraft, radio outages, degraded payloads and stale reports are injected deterministically. Agents see only their effects.
- **Dynamics.** Two-body motion, J2 and drag for a 20 km along-track formation at about 525 km and 97.5° inclination.

![State diagram of the five protection modes. NOMINAL and STORM_WATCH allow the payload; PROTECTIVE, RECOVERY and SAFE keep it off. Each arrow gives the condition for the change, and SAFE can be entered from any mode](docs/figures/d2_protection_modes.png)

*The five protection modes. Risk is a forecast or measured radiation level divided by the spacecraft's modeled tolerance ([details](docs/PROTECTION_MODES.md)).*

## Getting started

Requires [uv](https://docs.astral.sh/uv/), which installs Python 3.12 and the locked dependencies.

**Check a result yourself.** After the installation this takes about two minutes. It repeats six recorded 24 h runs, with and without the loss of a spacecraft, and compares every number with the published file. It downloads no measured data and installs only what the simulator uses (about 320 MB).

```bash
git clone https://github.com/Abdullah-Muz/AstraMesh.git
cd AstraMesh
uv run --locked --no-default-groups python scripts/experiments/quick_check.py
```

**Everything else.** The full environment also has the test tools and the machine-learning benchmark, and takes about 1.5 GB.

```bash
uv sync --locked

# Simulate 24 h of the formation and plot it
uv run astramesh run configs/experiments/formation_24h_j2.yaml --out results/formation
uv run astramesh plot results/formation

# Simulate 24 h of science operations with the consensus planner (B3)
uv run astramesh run configs/experiments/nominal_ops_b3_24h.yaml --out results/ops_b3

# Run the tests, and redraw the report figures from the committed results
uv run pytest
uv run python scripts/figures/make_figures.py

# Run the live storm watch on your own computer, at http://localhost:8765
uv run python scripts/live/storm_watch.py --serve
```

Every run writes its events, summary and resolved configuration, with a manifest of the commit, seeds and file hashes. Each [results page](docs/results/) names the script that reproduces it; see the [experiment protocol](docs/EXPERIMENT_PROTOCOL.md).

## Repository

| Path | Contents |
|---|---|
| [`src/astramesh/`](src/astramesh/) | Simulator: dynamics, agents, planners, network, faults and protection |
| [`configs/`](configs/) | Scenario files and the derived storm series |
| [`scripts/`](scripts/) | Experiments, data download, figures and the live storm watch |
| [`tests/`](tests/) | Unit, integration, regression and physics-validation tests |
| [`docs/`](docs/) | Report, results, [decision log](docs/DECISION_LOG.md), [roadmap](docs/ROADMAP.md) and [dataset registry](docs/DATASET_REGISTRY.md) |
| [`tools/basilisk/`](tools/basilisk/) | Separate environment for the Basilisk cross-check |
| [`ASTRAMESH_MASTER_SPEC.md`](ASTRAMESH_MASTER_SPEC.md) | Governing specification |

## Status and scope

All six development phases are complete, and v2.3.0 is the current release. What is still open is listed in the [roadmap](docs/ROADMAP.md#open-after-v230).

AstraMesh is an independent simulation project. It is not flight software, a flight-validated system or a NASA or ESA collaboration, and it claims no novel algorithm. Observations are scheduled, not retrieved: there is no ionospheric science product. Some studies are scored against or compared with real measurements instead of the simulation: the telemetry anomaly benchmark, the proton-forecast scores, the polar check of the danger zone, the radiation belt map with its SAMPEX comparison, and the logged shutdowns of CALIPSO. The literature review is incomplete, and part of it is still a draft awaiting verification.

## External data

No raw data are stored here. `scripts/data/fetch_data.py` downloads each file and checks its SHA-256 hash. Terms and access dates are in the [dataset registry](docs/DATASET_REGISTRY.md).

- **ESA OPS-SAT-AD** (telemetry): Ruszczak et al., The OPS-SAT benchmark for detecting anomalies in satellite telemetry, *Scientific Data* (2025), [doi:10.1038/s41597-025-05035-3](https://doi.org/10.1038/s41597-025-05035-3); dataset [doi:10.5281/zenodo.15108715](https://doi.org/10.5281/zenodo.15108715) (CC BY 4.0 and MIT).
- **NASA OMNI** (geomagnetic and solar indices): Papitashvili, N. E. and King, J. H. (2020), OMNI 1-min Data [Data set], NASA SPDF, [doi:10.48322/45bb-8792](https://doi.org/10.48322/45bb-8792), accessed 2026-11-04, 2026-11-05, 2026-11-13 and 2026-12-25; OMNI Hourly Data [Data set], NASA SPDF, [doi:10.48322/1shr-ht18](https://doi.org/10.48322/1shr-ht18), accessed 2026-11-10. We acknowledge NASA/GSFC's Space Physics Data Facility's OMNIWeb service, and OMNI data.
- **NOAA GOES** (proton flux): we acknowledge NOAA NCEI for the data of GOES-8 to GOES-15, and NOAA NCEI and the GOES-R SEISS instrument team for the SGPS data of GOES-18.
- **NOAA POES and MetOp** (protons in polar orbit): we acknowledge NOAA NCEI for the SEM-2 data.
- **NASA SAMPEX** (protons in the radiation belt and in storms, Proton-Electron Telescope): we acknowledge NASA SPDF, the SAMPEX Data Center at Caltech and the SAMPEX PET team.
- **NASA CALIPSO** (instrument status log): NASA Langley Research Center, read from the Internet Archive on 2026-12-26. NASA and the CALIPSO team are not involved in this project.

## Citing

To cite the software or its results, use "Cite this repository" on GitHub or [`CITATION.cff`](CITATION.cff). Name the version, because some storm results differ between releases ([changelog](CHANGELOG.md)). Please also cite the data sources above if you use the storm or telemetry results.

## License

Code is under the [MIT License](LICENSE). Documentation and figures are under [CC BY 4.0](LICENSE-DOCS); credit "AstraMesh documentation by Abdullah Muzher, https://github.com/Abdullah-Muz/AstraMesh" and indicate changes. External data and publications remain under their owners' terms.

The optional `atmosphere` dependency group installs the NRLMSIS 2.0 model through [`pymsis`](https://github.com/SWxTREC/pymsis). The U.S. Naval Research Laboratory licenses that model for **academic, non-commercial use only**. Everything except storm-time air density works without it.

Copyright © 2026 Abdullah Muzher.
