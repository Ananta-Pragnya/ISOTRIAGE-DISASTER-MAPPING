# Historical evidence table — Chennai, December 2015

**Status: historical validation is NOT complete.** This file collects independently
sourced observations of the December 2015 Chennai floods, a fixed annotation schema, a
*qualitative* comparison against the model's output, and an explicit statement of the data
that would be required to turn this into a quantitative validation. It deliberately does
**not** claim that the research question ("does temporal connectivity identify at-risk
settlements earlier/better than inundation extent?") has been answered on real data.

*Compiled 2026-12-25 from public reporting and official documents. Every record carries a
source URL. No timestamps have been invented; vague reports are marked as such.*

---

## 1. Why this is hard (the three different observations)

A record that a place was **flooded** is not a record that its **roads closed**, which is
not a record that it became **isolated** (lost *every* route to safe ground). Isochrone
predicts the third. Almost all public 2015 reporting documents the first (water in homes,
rooftop rescues); a little documents the second (a named bridge/road cut off); essentially
none gives the third with timestamps. The model's target quantity is therefore the least
observed one. This asymmetry is the central reason validation is blocked, not a detail.

Also: **unreported ≠ dry.** Absence of a report for a settlement is not evidence it stayed
connected. Negative labels cannot be manufactured from silence.

**Coverage mismatch.** The model bounding box is `lat 12.95–13.18, lon 80.18–80.30` (Chennai
city core + the Adyar/Cooum corridor + coast). Several of the *worst-hit* 2015 localities —
**Tambaram, Mudichur, Urapakkam/Oorapakkam** — lie **south of this box** and are absent from
the graph entirely. Any validation is therefore over the city core only, a biased sub-sample
of the event.

---

## 2. Annotation schema (fixed before comparison)

Each evidence record uses these fields:

| field | meaning |
|---|---|
| `place` | settlement / road / landmark name as reported |
| `in_bbox` | whether it falls inside the model's study area |
| `obs_type` | `flooded` \| `road_closed` \| `isolated` \| `rescued` (distinct observations) |
| `date` / `date_precision` | event date and how precise (`day`, `week`, `vague`) |
| `pub_date` | publication date of the source (for recency/credibility) |
| `source` / `publisher` | URL + outlet |
| `excerpt` | short supporting quote |
| `geo_specificity` | `point` \| `neighbourhood` \| `district` |
| `confidence` | annotator confidence the observation is real and 2015-dated |
| `ambiguity` | known problems (date typo, later-flood contamination, etc.) |
| `source_dependence` | whether multiple records trace to one origin (double-counting risk) |

**Blind-annotation note:** the records below were gathered from flood reporting. The model's
rankings were consulted **only after** listing which places had evidence, to reduce the risk
of cherry-picking corroborating cases. This is weaker than true blind annotation (a second
annotator who has never seen the model) and is logged as a limitation.

---

## 3. Evidence records (independently sourced)

| place | in_bbox | obs_type | date (prec.) | geo | conf | source (publisher) | ambiguity |
|---|---|---|---|---|---|---|---|
| Saidapet bridge | yes | **road_closed / isolated** | ~Dec 1–2 (day) | point | med-high | [The News Minute](https://www.thenewsminute.com/article/broken-promises-and-value-documents-what-2015-floods-taught-residents-adyars-banks-53754) | arterial-road cutoff clearly stated; exact hours not given |
| Kotturpuram | yes | flooded / rescued | midnight Dec 1 (day) | nbhd | high | [India Water Portal](https://www.indiawaterportal.org/governance-and-policy/governance/braving-deluge-chennais-worst-december) | Adyar breach; "worst affected" |
| Jafferkhanpet | yes | flooded | ~Dec 1–2 (day) | nbhd | med | [The News Minute](https://www.thenewsminute.com/article/broken-promises-and-value-documents-what-2015-floods-taught-residents-adyars-banks-53754) | low-lying, Adyar breach |
| Nandanam | yes | flooded | ~Dec 1–2 (day) | nbhd | med | [The News Minute](https://www.thenewsminute.com/article/broken-promises-and-value-documents-what-2015-floods-taught-residents-adyars-banks-53754) | flooded, not stated isolated |
| Velachery | yes | flooded / rescued | Dec 1–5 (week) | nbhd | high | [The News Minute](https://www.thenewsminute.com/tamil-nadu/chennai-floods-velachery-residents-forced-to-evacuate-say-little-has-changed-since-2015) | built on lake bed; some Velachery coverage is 2023 |
| T Nagar | yes | rescued (boat) | Dec (week) | nbhd | med | [India Water Portal](https://www.indiawaterportal.org/governance-and-policy/governance/braving-deluge-chennais-worst-december) | from a retrospective review |
| Vyasarpadi | yes | rescued (boat) | Dec (week) | nbhd | med | [India Water Portal](https://www.indiawaterportal.org/governance-and-policy/governance/braving-deluge-chennais-worst-december) | retrospective |
| Anna Nagar | yes | flooded | Dec (week) | nbhd | med | [Environment & Society](https://www.environmentandsociety.org/arcadia/rains-floods-case-chennai-2015) | "even market areas … flooded" |
| Pallikaranai marsh fringe | partial | flooded (worst) | Dec (week) | district | med-high | [Environment & Society](https://www.environmentandsociety.org/arcadia/rains-floods-case-chennai-2015) | former wetland; southern edge of box |
| Tambaram | **no (S of box)** | flooded / rescued (worst) | Dec 1 (day) | district | high | [Business Standard/PTI](https://www.business-standard.com/article/pti-stories/life-comes-to-grinding-halt-in-chennai-suburbs-115120200542_1.html) | 490 mm/24h; outside study area |
| Mudichur | **no (S of box)** | flooded / rescued (worst) | Dec (week) | district | high | [Business Standard/PTI](https://www.business-standard.com/article/pti-stories/rain-fury-leaves-chennai-marooned-115120200336_1.html) | outside study area |
| Mylapore | yes | — | — | — | **low/reject** | (only later-flood reports found) | do NOT use for 2015 |
| Velachery "Kuberan Nagar / Ram Nagar" | yes | flooded (4 ft) | "Tue Dec 5" | nbhd | **low** | [The News Minute](https://www.thenewsminute.com/tamil-nadu/chennai-floods-velachery-residents-forced-to-evacuate-say-little-has-changed-since-2015) | date inconsistent (Dec 1 2015 was a Tuesday); likely conflates a later event |

### Official / satellite sources (primary, for provenance and a possible real flood extent)

- **CAG of India — Performance Audit of Flood Management, Report No. 4 of 2017, Ch. 5 (Chennai drainage).** Government audit of the drainage failures behind the flooding. [cag.gov.in PDF](https://www.cag.gov.in/uploads/download_audit_report/2016/Chapter_5_Drainage_System_in_Chennai_Metropolitan_Area_of_Report_No_4_of_2017_-_Performance_Audit_of_Floo.pdf)
- **Central Water Commission — daily flood bulletin, 03-12-2015** (Adyar/Cooum river levels). [cwc.gov.in PDF](https://cwc.gov.in/sites/default/files/bhagengpub-dt-03-12-2015.pdf)
- **NRSC / Bhuvan — Adyar & Cooum Rivers flood product** (ISRO satellite inundation). [bhuvan nrsc.gov.in PDF](https://bhuvan-app1.nrsc.gov.in/disaster/usrtasks/flood/doc/Adayar%20&Cooum%20Rivers.pdf)
- **IWMI / Sentinel Asia flood-extent maps** — the best candidate for an *observed* flood raster to replace the terrain scenario:
  - ALOS-2 PALSAR-2, **9 Dec 2015** (~25 km² residual flood): [IWMI PDF](https://www.iwmi.cgiar.org/tools/maps/floods/Chennai_Floods_Dec09-2015_5.pdf)
  - **3 Dec 2015**: [IWMI PDF](https://www.iwmi.cgiar.org/tools/maps/floods/Chennai_Floods_Dec03-2015_1.pdf) (note: source text carries a "2014" date typo)
  - Sentinel-1, 24 Nov 2015 (~567 km² across districts): [IWMI PDF](https://www.iwmi.cgiar.org/tools/maps/floods/Flood_Chennai_Nov2015_11_24B.pdf)
  - IWMI disclaimer: maps are "neither error-free nor official IWMI positions."
- **World Weather Attribution — Chennai floods Dec 2015** (rainfall attribution, 494 mm on 1 Dec). [worldweatherattribution.org](https://www.worldweatherattribution.org/chennai-floods-december-2015/)
- **Wikipedia — 2015 South India floods** (overview; cross-check only). [en.wikipedia.org](https://en.wikipedia.org/wiki/2015_Chennai_floods)

---

## 4. Qualitative comparison with the model (NOT a validation metric)

Model values are from the **pure terrain scenario** (`observed=None`, rate 0.5 m/h, seed 0;
`chennai_real/triage.terrain.json`). This is corroboration on real geography only: because
both the scenario and reality flood low ground, agreement is expected even with no predictive
skill. It cannot speak to *timing*.

| attested place | obs_type | model TTI (h) | p_isolated | model action | reading |
|---|---|---|---|---|---|
| Velachery | flooded/rescued | 16.6 | 1.00 | **GO** | agrees (flagged, high confidence) |
| Royapettah | flooded | 21.1 | 1.00 | **GO** | agrees |
| Kotturpuram | flooded/rescued | 22.0 | 0.73 | verify | agrees (moderate) |
| Saidapet | **road cut off** | 21.6 | 0.43 | verify | agrees direction, low confidence |
| T Nagar | rescued | 27.7 | 0.67 | verify | agrees (weak) |
| Nandanam | flooded | 27.0 | 0.23 | **n/a (missed)** | **under-call** — see below |
| Jafferkhanpet | flooded | 25.3 | 0.13 | **n/a (missed)** | **under-call** |
| Adyar | — | 20.1 | 0.23 | n/a | — |
| Tambaram / Mudichur | worst-hit | — | — | **absent** | outside study area |

**The honest tension:** the Adyar-breach neighbourhoods **Nandanam** and **Jafferkhanpet**
were flooded in 2015 but the model does *not* flag them, because their snapped node sits at
~13 m — just above the `safe_elev = 12 m` threshold — so the model treats them as near safe
high ground. This is a concrete miss and it is sensitive to one hand-set parameter (see
`research/sensitivity.py`, `safe_elev` sweep, and the Failure Register "boundary / threshold"
cases). It is exactly the kind of result to report rather than hide.

---

## 5. What metrics the labels can and cannot support

- **Retrieval summary (supported, weak):** "of N independently attested in-box flood/rescue
  localities, the model flags M as GO/verify." Documented positives only; no precision/recall.
- **Recall (NOT supported):** needs a *complete* observed-positive set; we have a convenience
  sample of reported places, and reporting is biased toward dramatic rescues.
- **Precision (NOT supported):** needs verification of the model's *selected* cases against
  ground truth we do not have.
- **Timing error (NOT supported):** needs observed isolation *times/intervals*; no source
  gives hour-level road-severance times. Do not fit timestamps to vague reports.
- **Rank agreement (NOT supported):** needs an observed severity/urgency ordering; none exists.

Therefore the only defensible quantitative validation available today is the **satellite
flood-extent overlay** (IWMI/NRSC): run the trained U-Net or a simple threshold on the real
Dec 2015 SAR, compare the observed wet-road set to the scenario's, and re-rank. That tests the
*flood input*, not the isolation *timing*.

---

## 6. Precise missing information to unblock validation

1. **A georeferenced observed flood raster for Chennai, early Dec 2015** (Sentinel-1 GRD via
   Earth Engine, or the IWMI/NRSC products as geo-rasters, not PDFs). Unblocks a real
   `observed=` run and a flood-extent baseline comparison on true data.
2. **Dated road/bridge closure records** (Greater Chennai Corporation / Highways Dept / Chennai
   Traffic Police logs, Dec 1–7 2015), ideally with locations and times. Unblocks road-level
   recall and any timing comparison.
3. **The 2015-era OSM road network** (OSM history extract for the bbox at 2015-12), to remove
   the present-day-roads anachronism.
4. **An independent annotator** who scores reported isolation without seeing model output, for
   a genuine blind evidence set.

Until at least (1) and (2) exist, **the historical research question remains open.** What this
project can honestly claim today is: algorithm correctness (verified), scenario behaviour vs an
inundation baseline (measured), and qualitative geographic plausibility (shown) — not historical
predictive superiority.
