# Isochrone — one-page defense cheat-sheet

*Print this. Everything below is traceable to a run in `research/`. Rehearse until the 4-node
example and the honest headline are automatic.*

---

## The one formula
**TTI(a)** = the last hour settlement `a` can still reach safe high ground
= `max over escape routes ( min road-failure-time along that route )` — a **widest / max-min** value.
Solved for all settlements at once by **reverse-time union-find**: add roads back in order of
latest-drowning-first; the level a ward first rejoins the "safe" group = its TTI.
*Max-min (a bottleneck), NOT a sum → ordinary shortest-path Dijkstra optimises the wrong thing.*

## The 4-node example (draw this from memory)
```
 WardA --4-- Hospital(safe)      WardA: route A-Hospital min=4 ; route A-J1-Shelter min(1,9)=1 → max(4,1)=4
   |                             WardB: only B-J1-Shelter min(2,9)=2 → 2
   1                             WardC: C-Shelter drowns at 0 → 0 (already cut off)
   |                             WardD: D-Hospital never drowns → ∞ (never isolated)
  J1 --9-- Shelter(safe)
   |          Reverse-time run: add edges high→low τ. WardD safe immediately (∞).
   2          At 4: A joins Hospital's safe group → TTI(A)=4. At 2: B joins via J1 → 2.
   |          At 0: C's only road appears but is already dead → 0.
 WardB    WardC --0-- Shelter    "safe flag" merges: a group is safe if EITHER side reached dry ground.
```

## Key numbers (verified, with the file that proves each)
- Graph: **122,140 nodes / 139,479 edges**, real OSM + AWS DEM. Cohort 386 places; **208 isolated ≤48h, 178 never**.
- Solver **correct**: agrees with 2 independent oracles on **500** graphs + 10 edge cases + 3 monotonicity laws (`verify_solver.py`); teaching copy matches engine on **300** graphs (`sanity_checks.py`).
- Baseline (12h decision): TTI vs flood-extent **Spearman 0.67, top-20 Jaccard 0.67** (`baseline.py`).
- Extent predicts isolation **AUC 0.61→0.63→0.73→0.93** at t=3/6/12/24h → weak early, strong only when flood nearly complete.
- Ranking is **rate-invariant**; isolation **count swings 141–284** across safe_elev 10–14m (`sensitivity.py`).

## The honest headline (say exactly this)
> "A **verified** connectivity model that, in a physical flood **scenario** on real Chennai roads,
> prioritises settlements **differently from flood-extent — the gap concentrated in the early-warning
> window** — and whose **historical accuracy I have not yet tested**."

---

## The 10 questions — crisp answers

1. **What is TTI?** Hours until a settlement loses its *last* road to safe ground; formally the max-min (widest-path) value above. Max-min because a ward survives on its *best* route, and a route dies at its *weakest* road — that's a bottleneck, not a sum.
2. **Shortest-path vs TTI disagreement?** The 4-node graph: shortest-path prefers the 1-hop `A–Hospital` or fewest hops; if that road failed at t=1 and a 3-hop detour survived to t=5, TTI correctly says 5. For triage, surviving-route (TTI) is right; distance is irrelevant if the short road is underwater.
3. **Walk the union-find.** Add roads latest-first; keep groups in a union-find where a root flags "touches dry ground." When a ward's group first merges with a safe group, record that level as its TTI. (Narrate the 4-node run above.)
4. **Complexity?** Sort edges `O(E log E)`; unions near-linear. Measured: one solve ≈ **2.4s** on 122k nodes, dominated by re-scanning pending wards across **22,964** distinct failure levels — not by the unions (sort 0.013s, flood field 0.29s). Fine for 30 Monte-Carlo solves.
5. **Scenario vs validation?** The flood is a rising-water *model*, not the 2015 hydrograph. To validate I'd need (a) a georeferenced 2015 SAR flood raster and (b) dated road-closure records. I can't report recall because no complete set of *observed* isolations exists — and unreported ≠ dry, so I can't invent negatives.
6. **"176 wards GO" — defend it?** I retract the *count*. It swings 141–284 with one hand-set threshold (safe_elev). I quote the **ranking**, which is robust (Spearman ≥ 0.87 across those settings), not the headline number.
7. **Two it gets wrong?** **Nandanam / Jafferkhanpet** — flooded in 2015 but the model doesn't flag them because their node sits at ~13m, just above the 12m "safe" line (threshold sensitivity). **Perungudi** — ranked high but its place-point snaps to a road node 200m away (mis-snap). Mechanisms, not excuses.
8. **Why does observed SAR barely change it?** The shipped "observed" layer is a DEM-painted *stand-in*, so it's near-redundant with the terrain scenario (176/69 either way). **Real** Sentinel-1 would give an independent flood field — different wet roads, different early TTIs — and is the step that turns the scenario comparison into partial real validation.
9. **Where is directionality lost?** `chennai_pipeline.adjacency` builds an **undirected** graph and ignores the stored `oneway` flag (16% of edges). The reverse-time union-find is undirected by nature. This makes connectivity **optimistic** (one-way streets treated as two-way).
10. **You vs AI?** Honest answer: the **ideas and findings are mine** — the reframe (isolation as a bottleneck), the proof, the baseline design and its cautious reading, the failure modes — and I completed the core `DSU.union` merge myself and can derive it at a whiteboard. The surrounding pipeline and analysis harness were AI-assisted; I don't present that code as proof of my understanding — the exercise and this sheet are.

*Full detail: `research/research_report.md`. Core algorithm: `widest_path_exercise.py`.*
