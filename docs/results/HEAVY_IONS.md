# Heavy ions and the per-pass rule

> **Status:** recorded 2026-12-30 from clean commits `75654a6` (marks), `18b8496` (recount) and `03d4cb4` (closer look; `git_dirty: false`). Design and marks DL-242, outcome DL-243. **The per-pass rule is not shown to be safe for heavy ions.** Two things are known. *By arithmetic,* solar iron that gets through 10 mm of aluminium or more reaches latitudes where the rule has a payload on. *By measurement,* the test on 26 storms stays **open** for both groups of ions: no storm failed, but in single storms the counts are too few to decide. **One mark that was met cannot be relied on:** beside another satellite, most of what the deep channel counts near the poles in the strongest storms is probably not ions. The amount of iron is small beside cosmic rays, as far as it can be estimated. Owner review pending.
>
> **Correction (DL-245):** the guard in the arithmetic of this page reaches one sample of 10 s too far, 130 s instead of the simulator's 120 s. With 120 s the rule opens up to 54.3°, not 53.8°, and 3.0 – 14 % of the iron that just gets through 10 mm arrives in open time, not 1.4 – 12 %. All shares for iron behind each wall are in [`larger_margin_step.csv`](larger_margin_step.csv). The margins that keep iron out become 0.5° larger. The tables below are left as recorded. The verdicts of the test with SAMPEX do not change. The amounts of iron were not computed again.

## Question

NASA gave heavy ions as the reason for CALIPSO's shutdowns ([`PROTON_UPSETS.md`](PROTON_UPSETS.md)). The per-pass rule was fitted to and tested on protons above 10 to 16 MeV. Heavy ions behind a shield are faster and carry less charge for their mass, so the Earth's field turns them back nearer to the equator. Do they arrive where the rule lets a payload work? The usual shutdown is off everywhere, so every such ion is *added* by per-pass protection.

## Part 1: what follows from arithmetic

This part was known when the design was published. It is not a test.

- **Energy:** NIST's range of protons at the same speed times A/Z². It agrees with NIST's table for helium within 1 % and with the code CATIMA for oxygen and iron within 5 %.
- **Charge:** measured with SAMPEX in seven solar events, 6.6 to 7.9 for oxygen and 13.7 to 20.7 for iron ([`charge_states.csv`](../../configs/data/ions/charge_states.csv)).
- **Latitude:** the cutoff that Ogliore et al. (2001) measured on SAMPEX, for a quiet field.
- **Orbit:** 525 km, sun-synchronous. With 5° of margin and 120 s of guard the rule opens up to 53.8°.

| Ion, wall of aluminium | Energy needed (MeV per nucleon) | Reaches (invariant latitude) | In open time: just through | In open time: all faster ones too |
|---|---|---|---|---|
| Helium, 10 mm | 48 | 59.8° | none | less than 0.3 % |
| Oxygen, 2 mm | 42 | 59.1 – 60.0° | none | less than 0.4 % |
| Oxygen, 10 mm | 104 | 56.1 – 57.3° | none | 0.07 – 2.2 % |
| Iron, 2 mm | 78 | 53.1 – 56.4° | 0 – 0.4 % | 0.2 – 7 % |
| Iron, 5 mm | 132 | 50.5 – 54.3° | 0 – 6.5 % | 1.3 – 15 % |
| **Iron, 10 mm** | **197** | **48.2 – 52.4°** | **1.4 – 12 %** | **5 – 20 %** |
| **Iron, 20 mm** | **298** | **45.5 – 50.2°** | **7 – 18 %** | **11 – 27 %** |

The ranges come from the lowest and highest measured charge. The last column also assumes a spectrum between E⁻³ and E⁻⁵. All rows are in [`ion_access_derived.csv`](ion_access_derived.csv). DL-180 allowed 1 % for protons.

**So the margin of 5° alone keeps out none of these ions. The guard of 120 s keeps out helium and oxygen that just get through, but not iron behind 10 mm or more.**

## Part 2: the test on 26 storms

- **Data:** 6-second counts of the telescope MAST on SAMPEX (450 to 680 km, 82°) in the 26 test storms from November 1997 to October 2003, while GOES was at 10 pfu or more. *Thin* are ions that stop in about 3 mm (oxygen of 19 to 52 MeV per nucleon), *thick* those that stop in about 6 to 20 mm (oxygen of 76 to 156).
- **The rule** is flown on SAMPEX's own track with its delayed magnetic reading. The South Atlantic is left out.
- **Quiet days** near each storm give the level of cosmic rays, which is taken off.
- MAST's flag for a saturated converter is ignored, because from 2001 it is set on whole quiet days. DL-242 does not say so; the dataset registry does (DS-22).

### Marks, as published in DL-242

| Mark | Allowed | Result | Verdict |
|---|---|---|---|
| **E** edge of helium of 8 – 15 MeV per nucleon, in a quiet field | 64.2° ± 1.5° | 64.4° (3 220 crossings) | **met** |
| **K** helium in open time | 1 % | 0.003 % | **met** |
| **Thin**, all storms | 1 % | 0.003 % (−0.008 to 0.014) | met |
| **Thin**, single storms | 5 % | 22 judged: 21 met, 1 open | open |
| **Thick**, all storms | 1 % | −0.006 % (−0.10 to 0.11) | met, **but see below** |
| **Thick**, single storms | 5 % | 10 judged: 6 met, 4 open | open |

A mark is *open* if the 95 % interval reaches past the limit. The method finds what is known (E and K), so there is a verdict: **thin: open. Thick: open.** No storm failed. The storms left open are 30 April 1998 for *thin* (up to 6.0 %), and November 1997, 21 November 2001, April 2002 and 31 October 2003 for *thick* (up to 6.7 to 9.0 %). Negative shares mean that fewer ions came than on quiet days, since storms push cosmic rays away. With nothing taken off for cosmic rays the all-storms shares are 0.02 % and 0.33 %.

**Expected wrongly:** *thin* was expected to be met.

**Counted twice.** A second program reads the files itself, without the first one's functions, and gets the same totals and shares (*thick* −0.0058 %, *thin* 0.0027 %) and the same three strongest storms ([`ion_access_recount.csv`](ion_access_recount.csv)). Its intervals leave out the error of the quiet level, so they are narrower. With them 31 October 2003 would be met.

## Part 3: a closer look, after the marks were known

Nothing here changes a mark.

**1. In the strongest storms the deep channel probably counts protons, not ions.** SIS on the satellite ACE, outside the Earth's field, measured the same elements at the same time. MAST above 70° divided by SIS:

| Protons of 19 – 27 MeV near the poles (per cm² s sr MeV) | about 21 MeV per nucleon | about 27 | about 40 | **about 93 (*thick*)** |
|---|---|---|---|---|
| 0.1 – 1 | 1.3 | 1.1 | 1.9 | 4.8 |
| 1 – 10 | 1.3 | 1.2 | 1.4 | 2.6 |
| 10 – 50 | 1.3 | 1.3 | 2.5 | **23** |
| above 50 | 2.2 | 2.6 | 8.2 | **124** |

Real ions would give about 1 in every row. The ratio of the deep channel climbs with the protons, as it would if several protons at once looked like one ion. MAST alone says the same: in hours with more than 10 of these protons, the deep channel grows as their number to the power 1.9, the channel at 27 MeV per nucleon as 1.25, and in 9 of 10 storms the deep one is the steeper. Pairs of protons would give 2. SIS itself may read low at the height of the largest events, by its own notes, but its shallow channels agree with MAST within 2.6. The four strongest storms hold 98 % of all *thick* counts, so **the share of *thick* ions in open time was divided by a total that is probably mostly false.** With only as many ions near the poles as SIS saw, the interval for all storms becomes −8 to 8 %. That decides nothing. For *thin* it becomes −0.05 to 0.09 %, still well inside 1 %.

**2. Where they were.** Of the *thin* ions, 0.5 % came between 51 and 54° in closed time and 0.004 % in open time. The rule opens where they have almost died out ([`ion_access_profile.csv`](ion_access_profile.csv)).

**3. Open time without data.** MAST measured during 23 % of the open time. 8 % of the open time lies in cells of latitude without any data in that storm. If those held what their open neighbours did, the shares stay below 0.002 %. If they held what the nearest closed cell did, *thick* becomes 0.07 %.

**4. One gap for protons.** On 29 October 2003 at 07:05 UTC, protons and helium came in open time in three samples of 6 s. The field had just been hit: SYM-H was −54 nT, and the rule still used −19 nT from 10 minutes before. This is 0.01 % of that storm.

**5. The rule in the real field.** With latitude from the real field instead of the dipole all verdicts are the same.

## How much iron is that?

A share says nothing about an amount. SIS measured solar iron up to 168 MeV per nucleon. Iron needs 197 to pass 10 mm, so its spectrum is carried on, once as fitted and once steeper by two powers. Numbers are ions per cm² behind 10 mm on the 525 km orbit, for a whole storm ([`ion_access_iron.csv`](ion_access_iron.csv)).

| | In open time |
|---|---|
| November 1997, the best measured (28 ions counted above 118 MeV per nucleon) | 2 – 30 |
| April 2001 (from the 8th) | 1 – 16 |
| July 2000 | 0.3 – 3 |
| October 2003, uncertain (2 ions counted above 118) | 4 – 76 |
| *Cosmic-ray iron in 8 ordinary days of 2001 – 2003, in the same open time* | *63* |
| *the same, over the whole orbit* | *191* |

**In a large storm per-pass protection adds from under one to some tens of iron ions per cm². In 8 ordinary days of 2001 – 2003 cosmic rays brought about 190,** and more when the Sun is quiet. This is an order of magnitude and no more:

- Only 11 of the 26 storms have enough iron counts for a spectrum, and SIS may read low in the largest.
- Slow iron upsets electronics more easily than fast iron, and solar iron is slower. The comparison counts ions, not upsets.
- Cosmic-ray iron is from CRIS (Lave et al. 2013, table 5) up to 456 MeV per nucleon. Above that it is the model of Matthiä et al. (2013), fitted to CRIS within 5 %. The model was read in the code of a published package, not in the paper.
- Nuclear reactions in the wall are left out for both.
- Storms larger than these, like October 1989, are not covered.

## What would keep the iron out

Arithmetic only, for the same orbit in a quiet field. **No new rule is proposed or tested here.** Today 58.1 % of the orbit is open ([`ion_access_keep_out.csv`](ion_access_keep_out.csv)).

| Wanted, for iron behind 10 mm | Charge | Margin instead of 5° | or guard instead of 120 s | Open time left |
|---|---|---|---|---|
| None that just gets through | 20.7 | 6.5° | 150 s | 56 % |
| None that just gets through | 13.7 | 10.5° | 230 s | 50 – 51 % |
| At most 1 % of all, spectrum E⁻⁵ | 13.7 | 12.5° | 260 s | 48 – 49 % |
| At most 1 % of all, spectrum E⁻³ | 13.7 | 24° | 460 s | 34 % |

**What such a margin costs** was tested afterwards on the 49 past storms ([`LARGER_MARGIN.md`](LARGER_MARGIN.md), DL-245). With a fifth of the limits it is still worth having. With the limits used so far and a 15-minute restart, the setting with a reserve is not.

## What this means for a user

- **"No added unprotected radiation" holds for protons in the model, not for heavy ions.**
- For a payload that must be off because of the heavy ions of a storm, as CALIPSO's was, per-pass protection is **not shown to be safe**. Behind 10 mm or more some iron will arrive while it works.
- Such a payload also meets cosmic-ray iron every day. If it may work on ordinary days, the iron that per pass adds is probably small beside that. If its limit is set by heavy ions, it needs a wider margin and a test with data that can tell iron apart.

## Limits

- Iron is not measured apart in low orbit. The open and met results are about carbon, nitrogen and oxygen.
- The cutoff is not measured above 1.7 GV, where most iron behind 10 mm lies.
- The derived part uses one latitude for the dipole and the real field; they differ by up to about 4° either way.
- MAST gave data for about a quarter of the open time.
- The comparison with SIS carries SIS on from 75 to 93 MeV per nucleon. The factor of 124 is therefore rough. That the ratio climbs with the protons does not depend on it.
- The papers with fits of iron spectra that were opened (Desai et al. 2016) give slopes but no amounts. The full text of Mewaldt et al. (2007) was not available. Hence the use of SIS's own data.

## Reproduce

```bash
export PYTHONPATH=$PWD/src
R="uv run --no-project --with cdflib==1.3.17 --with numpy --with scipy --with pydantic --with pyyaml python scripts/experiments"
$R/ion_access.py --fetch --data /tmp/sampex                 # 1.6 GB
$R/ion_access.py --derive --out docs/results
$R/ion_access.py --measure --data /tmp/sampex --out docs/results
$R/ion_access_recount.py --data /tmp/sampex --out docs/results
$R/ion_access_after.py --fetch --sis /tmp/sis
$R/ion_access_after.py --data /tmp/sampex --sis /tmp/sis --out docs/results
```

The GOES files of DS-13 are needed to choose the quiet days, and NIST's tables of DS-19 for the ranges. The last command takes about two minutes, the others seconds. `tests/unit/test_ion_access_results.py` decides the marks again from the recorded tables.

**Data credits:** NASA SPDF and the SAMPEX team (MAST, PET, orbit); the ACE SIS team and NASA SPDF; NOAA (GOES); OMNI; NIST; A. Labrador (charge states).

**Sources:** Ogliore et al. (2001), *Proc. 27th Int. Cosmic Ray Conf.*, 4112, quiet cutoff from SAMPEX; Leske et al. (2001), *J. Geophys. Res.* 106, edge of helium; Lave et al. (2013), *Astrophys. J.* 770, 117; Matthiä et al. (2013), *Adv. Space Res.* 51, 329 (seen through a package that implements it); Desai et al. (2016), *Astrophys. J.* 816, 68 and arXiv:1605.03922.
