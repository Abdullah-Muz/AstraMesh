# The combined protection when something fails

> **Status:** recorded 2026-12-31 from clean commit `53133ab` (`git_dirty: false`; replay of 13 building storms, 11 full simulations). Design and marks DL-261, committed before the run but published only with the outcome; outcome DL-262. **Five of six marks failed, one is met. (1) A payload that dies without anyone noticing makes the combination worse than the conventional shutdown, on 9 of 13 storms. (2) If the radiation feed fails before the storm, every kind of protection works on in danger for hours, because a missing feed raises no alarm. The combination then has the power on in danger for a quarter of the time of the others, still about 5 h per storm for the four satellites. (3) The repair tried for this removes all the added danger, but costs 6 % of the science where 5 % was allowed. The other faults cost little: with one satellite lost, no contact, lost messages or a wrong magnetic reading the combination keeps at least 0.85 of its gain.** Owner review pending.

## Question

Per-pass protection, the belt map, the wider zone during alarms, few switch-ons chosen on board and a restart of 15 min were each tested, mostly alone and without faults. What happens to all of them together when something breaks? Is the combination then still better than the conventional shutdown with the same fault?

## Method

- **Combined:** today's per-pass rule with belt map and wider zone, a fifth of the radiation limits (20 / 20 / 10 / 40 pfu), 15 min restart after every switch-off, at most 4 switch-ons a day for few targets, chosen by the rule `due_best` with `owed`.
- **Compared with,** each with the same fault: the conventional shutdown with the belt map, and per pass with map and zone and as many switch-ons as it likes.
- **The rule decides inside the running simulation,** from the satellite's own alarm, the magnetic reading in its own risk input and the reports that arrived from the others. So a fault misleads it as it misleads the supervisor. `src/` is unchanged; the supervisor is wrapped from outside.
- **Faults,** one at a time. The satellite with the highest limit is lost, or its payload dies, at the first alarm. No contact from the first alarm on. No flux and no magnetic reading for 24 h, from 2 h before the first alarm or from 6 h after it. The whole feed 45 min late. The magnetic reading alone 1 h late, or stuck at its value of the first alarm.
- **Replay** of supervisor and rule on 13 building storms (every second large storm of even years up to 2014). **Full simulations** with B3 + timeout on July 2000 and March 2012 for what the replay cannot show: who takes over an observation.
- **A repair, tried with it:** no radiation input for 10 min counts as an alarm, with the edge of the danger zone where it is taken without a magnetic reading.
- **Marks,** set on November 2004 and January 2012, which are not judged:
  - **D:** with each fault, on no storm more than 60 s more power in danger than the conventional shutdown.
  - **A:** no fault adds more than 600 s of it per storm on the mean, four satellites together.
  - **G:** at least half of the gain over the conventional shutdown is left, and no storm is more than 0.01 of a quiet week below it.
  - **F:** no fault costs the combination a larger share of its science than the conventional shutdown, by more than 0.02.
  - **R:** with the repair no storm has more than 60 s more danger than without the fault, and 0.95 of the science is kept.
  - **C:** the simulations agree with the replay within 0.02, and nothing is observed with a payload that is off or in the closed map.

## Result

Science as a share of a quiet week without the belt, power in danger in seconds per storm for the four satellites together, restarts included. Means of 13 storms.

| Fault | Science kept: conventional | per pass | combined | Combined, of its own without a fault | Gain over conventional that is left | Power on in danger [s]: conventional | per pass | combined | Marks missed |
|---|---|---|---|---|---|---|---|---|---|
| No fault | 0.626 | 0.670 | 0.668 | 1.000 | 1.00 | 316 | 446 | 155 | – |
| One satellite lost | 0.539 | 0.598 | 0.597 | 0.894 | 1.40 | 216 | 346 | 147 | D |
| Its payload dead, nobody told | 0.539 | 0.598 | 0.519 | 0.777 | -0.47 | 316 | 446 | 155 | D, G, F |
| 30 % of messages lost | 0.626 | 0.670 | 0.668 | 1.000 | 1.00 | 316 | 446 | 155 | D |
| No contact | 0.626 | 0.670 | 0.662 | 0.991 | 0.85 | 316 | 446 | 317 | D |
| Feed gone from 2 h before the alarm | 0.693 | 0.725 | 0.724 | 1.085 | 0.76 | 72 598 | 72 815 | 17 663 | A |
| Feed gone from 6 h after it | 0.618 | 0.648 | 0.646 | 0.968 | 0.68 | 5 187 | 5 317 | 2 612 | D, A |
| Feed 45 min late | 0.623 | 0.667 | 0.666 | 0.997 | 1.02 | 3 106 | 3 221 | 958 | A |
| Magnetic reading 1 h late | 0.626 | 0.670 | 0.668 | 1.000 | 1.00 | 316 | 446 | 155 | D |
| Magnetic reading stuck | 0.626 | 0.670 | 0.668 | 1.000 | 1.00 | 316 | 576 | 163 | D |

*A share above 1 comes from working on in danger.*

| Mark | |
|---|---|
| **D** | **failed** for seven of nine faults, all on July 2004 and there without any fault too, by 600 s (1 200 s without contact); the stuck reading also on July 2000, by 110 s. See below: the first is a flaw of the count, the second is real |
| **A** | **failed** for both missing feeds (17 509 and 2 458 s added) and the late feed (803 s) |
| **G** | **failed** for the dead payload: −0.47 of the gain, worst storm 0.110 of a quiet week below the conventional shutdown. Met for the other eight |
| **F** | **failed** for the dead payload: 0.777 of the science is left, the conventional shutdown keeps 0.861 |
| **R** | **failed** on the science, 0.940 and 0.940 where 0.95 was needed. Its safety part is met: 0 s added on every storm |
| **C** | met in all 11 simulations that finished, largest gap 0.013 of a quiet week. The twelfth, the conventional shutdown with the dead payload in March 2012, was stopped for lack of time, so that part of the mark was judged on July 2000 only (412 against 353). In March 2012 the combination made 374; the replay allows the conventional shutdown at most 308 |

In the closed belt map no payload was ready to work, with any fault. In the wider zone during a true alarm only with a feed fault: with the feed gone before the storm 15 632 s per storm for the conventional shutdown and per pass, 3 681 s for the combination; gone in the alarm 1 162 and 606 s; late 521 and 170 s.

## Why

1. **A dead payload that says nothing.** A satellite with its payload on is counted on by the others: they leave its targets to it and save their own switch-ons. With many payloads on, as in per pass, another one passes over the same target anyway; with few on, nobody does. When the same satellite is lost altogether, its silence is noticed after a minute, the others take over and the combination keeps more than the conventional shutdown on every storm. So the loss is not the damage, it is the missing report. **A satellite must check after each restart that its payload works, and report it as off if not.** That repair was not run; the lost satellite shows what it can reach at best. *Done since: it keeps nearly all of that, unless the check gives false alarms ([`PAYLOAD_CHECK.md`](PAYLOAD_CHECK.md), DL-271).*
2. **A missing feed is not an alarm.** This is a property of the supervisor, not of the combination: after 10 min without input it goes to a watch mode in which the payload works on (DL-056). If the feed fails before the storm, the conventional shutdown fails as well, for 72 600 s per storm. The combination is less exposed only because its payloads are mostly off.
3. **A feed that fails during an alarm is safe only while the alarm holds.** On 11 of 13 storms nothing was added. In September 2002 and December 2006 the first alarm was over, or a stronger part of the storm followed, while the feed was away: 12 180 and 19 770 s.
4. **The repair costs science where the storm is weak.** It shuts down for a day whether protons come or not. It loses 2 to 15 % of the science of the combination without a fault, most in January 2014 with the feed gone in the alarm (553 of 649 points).
5. **Without contact the switch-ons are no longer few:** 35 instead of 13 per satellite and storm, at most 9 on one day. The satellites no longer share, and without an alarm the rule may borrow as often as it likes.
6. **The magnetic reading matters less than for per pass alone.** Stuck, it adds 130 s of power in danger per storm to per pass and 9 s to the combination. One hour late it adds nothing to either.

## Mark D, looked at after the result

*No mark; `together_faults_after.py`.* The 600 s are one restart. In July 2004 an alarm ended and came back during the 15 min of the restart. One satellite had the power on for 10 min at 23 pfu, above its limit of 20, and never became ready. Every kind of protection does this. But the committed script counts restarts that are broken off for per pass and the combination only, not for the conventional shutdown. That is a flaw of the count, made in the correction before the runs. Counted alike, the conventional shutdown has 1 670 s on that storm without a fault, and the combination is below it with every fault. **The mark would still fail for one fault:** with the stuck magnetic reading in July 2000 the combination has 110 s, the conventional shutdown none. So the count explains six of the seven failures, not this one. The mark stays failed as registered. What remains is that a restart at the end of an alarm can fall into danger.

## Full simulations

| Storm | Fault | Protection | Science simulated | Replay | Ready differs from the replay [h] | Made twice | Made with the dead payload | In danger [s] |
|---|---|---|---|---|---|---|---|---|
| 20000712 | none | together | 565 | 580 | 0.0 | 0 | 0 | 0 |
| 20000712 | lost | together | 455 | 455 | 0.0 | 0 | 0 | 0 |
| 20000712 | payload dead | baseline | 353 | 353 | 0.0 | 0 | 47 | 0 |
| 20000712 | payload dead | together | 412 | 412 | 0.0 | 0 | 45 | 0 |
| 20000712 | no contact | together | 568 | 568 | 0.0 | 87 | 0 | 0 |
| 20000712 | feed gone before | together | 661 | 676 | 0.0 | 0 | 0 | 710 |
| 20120305 | none | together | 443 | 456 | 0.0 | 0 | 0 | 0 |
| 20120305 | lost | together | 431 | 435 | 0.0 | 0 | 0 | 0 |
| 20120305 | payload dead | together | 374 | 378 | 0.0 | 0 | 20 | 0 |
| 20120305 | no contact | together | 424 | 428 | 0.0 | 87 | 0 | 0 |
| 20120305 | feed gone before | together | 529 | 542 | 0.0 | 0 | 0 | 650 |

- **The payloads are ready at the same steps as in the replay** in all of them, and no observation was made with a payload that was off.
- **Without contact 87 observations are made twice** on each of the two storms, as many as half of what counts. The science stays about the same.
- **A small loss that the replay does not see:** without a fault the simulations keep 13 to 15 points less than possible, about 1 % of a quiet week. Looked at for July 2000: five observations of the satellite with the highest limit begin at the very step on which its restart ends. It cannot bid for them before it is ready, so nobody makes them. The rule leaves no margin for the satellite that is last in the order of turns. Starting one or two steps (10 – 20 s) earlier should remove it; not tried here, and used in DL-257.
- **Few targets make danger with the power on much longer than danger while observing:** with the feed gone, about 21 000 s against about 700 s.

**Recount:** a script without shared code gives the same marks from the tables.

**Expected beforehand:** G close for the dead payload, A missed with the feed gone, F missed or close. **Expected wrongly:** D and R would be met, and G not missed by this much. On the two storms tried the dead payload had still left some gain.

## What this means for a user

- **Do not use few switch-ons with sharing unless every payload reports whether it works.**
- **Treat a missing radiation feed as an alarm,** in every kind of protection, also the conventional one. It costs up to a day of science for a false alarm. That is worth a study of its own on other storms, with the time after which it acts as the open question. *Done since: 40 min, and all marks met on 35 other storms ([`FEED_WATCH.md`](FEED_WATCH.md), DL-265).*
- **A satellite lost or bad contact is no reason against the combination.** A bad magnetic reading costs it less than per pass alone, but a stuck one can still put the power on in danger for a short time.
- **Without contact, limit the borrowed switch-ons** if a switch-on wears the payload.

## Limits

- **Building storms only.** This shows how the combination breaks, not that it holds.
- **The rule is the one of DL-257 without its head start.** There a payload is ready 20 s before an observation, which was added after this run had begun. It concerns the small loss under *Full simulations*, not the faults.
- One time, one length and one satellite for each fault, one fault at a time. The satellite chosen is the most valuable one.
- **A count on the replay** for most of it; 11 simulations on two storms.
- The magnetic reading was stuck at its value at the first alarm. A worse moment may exist.
- A payload that fails to restart was taken as dead for good. One that comes back at the second try was not run.
- **How it was run:** the simulations were started from a small driver while the last replays were still going, with the same commit and the script's own functions, and collected by its `main`.
- Tracks taken as exact, one formation, one seed, protons only, the modelled edge taken as true.

## Reproduce

    uv run python scripts/experiments/together_faults.py --out <dir> --full --workers 4
    uv run python scripts/experiments/together_faults_after.py --out <dir> --workers 4
    uv run python scripts/experiments/together_faults_recount.py

Files: [`together_faults.csv`](together_faults.csv) (replay), [`together_faults_full.csv`](together_faults_full.csv) (simulations), [`together_faults_meta.json`](together_faults_meta.json) (marks), [`together_faults_after.csv`](together_faults_after.csv) with its `_meta.json` (restarts broken off).
