# research/ — Isochrone scientific study

A small, defensible research layer added on top of the existing Isochrone prototype. It does not
modify the original pipeline; it audits it, verifies the core algorithm, compares it against
conventional baselines, tests its sensitivity, and writes up what is and isn't established.

## Read in this order
1. [`technical_brief.md`](technical_brief.md) — one page: question, method, key result, limits.
2. [`scientific_audit.md`](scientific_audit.md) — what the system really computes; claims table (risks A–I).
3. [`math_formulation.md`](math_formulation.md) — TTI definition, proof, assumptions.
4. [`research_report.md`](research_report.md) — full report; separates algorithm / scenario / history / untested.
5. [`historical_evidence.md`](historical_evidence.md) — Dec 2015 sources, schema, why validation is open.
6. [`failure_register.md`](failure_register.md) — 12 concrete failure modes with instances.
7. [`learning_guide.md`](learning_guide.md) — own the core; oral-defence questions; your exercise.

## Executable artifacts (each prints a report; writes to results/)
| script | what it establishes | runtime |
|---|---|---|
| `python research/verify_solver.py` | solver == 2 independent oracles, 10 edge cases, 3 monotonicity props | ~20 s |
| `python research/baseline.py` | STUDY 1: TTI vs inundation extent (+ decision-time sweep, 2 figures) | ~30 s |
| `python research/sensitivity.py` | parameter sweeps; rank stability (+ figure) | ~115 s |
| `python research/sanity_checks.py` | plain-language: teaching solver == engine (300 graphs); rate-invariance; extent-improves-with-time | ~15 s |
| `python widest_path_exercise.py` | the simple, readable teaching version of the core algorithm | <1 s |

## results/
`baseline.json`, `sensitivity.json` (machine-readable; config + seeds + metrics inside),
`fig_tti_vs_inundation.png`, `fig_rank_agreement.png`, `fig_rank_stability.png`.

Also written next to the pipeline for reference: `chennai_real/triage.terrain.json`
(pure terrain scenario, `observed=None`) and `chennai_real/triage.observed.json` (stand-in SAR).

## One-line status
Algorithm: **verified**. Scenario behaviour vs baseline: **measured**. Historical skill: **open**
(data named in `historical_evidence.md §6`). Headline **ranking** is robust; the **GO/VERIFY count
is not** — quote the ordering, not the count.
