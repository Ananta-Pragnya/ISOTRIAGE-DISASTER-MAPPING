# Student learning guide — own the core, defend it cold

*This is the part no one can do for you. The code can be AI-assisted; the understanding cannot.
Work through each section until you can reproduce it on a whiteboard with no notes. The final
exercise (`widest_path_exercise.py`) has one line left blank on purpose — it is yours to write.*

---

## 1. Max-min reasoning, through a worked graph

Draw this (it is the example baked into `isolation_engine.py`):

```
        WardA --4-- Hospital            numbers = hour the road drowns
          |                             Hospital, Shelter = safe ground
          1                             WardA..WardD = settlements
          |
          J1 --9-- Shelter
          |
          2
          |
        WardB

   WardC --0-- Shelter            WardD --∞-- Hospital
```

For each ward, find **every** route to safe ground, take the **minimum** edge on each route
(its weakest link), then take the **maximum** of those minima (your best route):

- **WardA.** Route 1: `A–Hospital` (min = 4). Route 2: `A–J1–Shelter` (min of 1,9 = 1).
  Best = max(4, 1) = **4**. *(The direct road is the best bottleneck even though the J1 route
  exists — the J1 route dies at hour 1.)*
- **WardB.** Only route: `B–J1–Shelter` (min of 2,9 = 2). TTI = **2**.
- **WardC.** Only road drowns at 0 → already cut off. TTI = **0**.
- **WardD.** `D–Hospital` never drowns (∞). TTI = **∞** (never isolated).

**The trap to verbalise:** shortest-path (Dijkstra on distance/hops) would send WardA down the
1-hop `A–Hospital` or pick fewest hops; neither optimises survival. You are maximising a
*bottleneck*, not minimising a *sum*. Say this sentence out loud until it is automatic:
*"TTI is max-over-routes of the min-edge — a widest path — not a shortest path."*

## 2. Disjoint-set union (union-find), step by step

A DSU answers "are these two nodes in the same group?" fast, while you keep **merging** groups.

- `parent[x]`: each node points at a parent; follow pointers to the **root** = the group's id.
- `find(x)`: walk to the root. **Path-halving** (`parent[x] = parent[parent[x]]`) flattens the
  tree as you go, so repeated finds are ~O(1).
- `union(a,b)`: find both roots; if different, point one root at the other → one group.
- Our twist: each root also stores `safe` = "does this group touch safe ground?" When you merge,
  the new group is safe if **either** side was.

**Why reverse time?** Deleting edges and re-checking connectivity after every failure is slow
(`O(F·E)`). Instead replay failures **backwards**: start from the fully-drowned city and *add*
roads in order of latest-drowning first. DSU only ever merges — never splits — which is exactly
what union-find is good at. The hour a ward *first* joins the safe group (reading backwards) is
the hour it is *last* connected (reading forwards) = its TTI. (Proof: `math_formulation.md` §3.)

## 3. The physical closure assumptions (know their edges)

You must be able to name where the physics is a *choice*:

1. **A road drowns at `τ = arrival_level / rate`.** Water rises at one constant rate everywhere.
   → Consequence you can state: the *ranking is invariant to rate* (it only rescales time); only
   the terrain spill-fill *order* matters.
2. **Bare-earth DEM = road height.** Bridges read as river-bed → false early drowning (F1).
3. **"Safe" = elevation ≥ 12 m.** A hand-set line; move it 2 m and the isolation count doubles
   (141→284). Hospitals aren't used. (F4/F5.)
4. **Roads never reopen** (monotone). Valid for the rising hours, wrong for the recession (A1).
5. **Undirected roads.** One-way streets (16 %) are two-way → optimistic connectivity (A5/F10).

If a professor asks "what's the weakest assumption?", a strong answer is: *"the flood input is a
scenario, and the safe-ground threshold — because the isolation count is very sensitive to it,
while, reassuringly, the ranking is not."*

## 4. What the baseline comparison can and cannot establish

- **Can:** show that connectivity ranking *differs* from inundation ranking on the scenario, and
  *where* (the early-warning window; the network-only vs extent-only sets). This is a
  methodological finding.
- **Cannot:** prove the method is better in the real world. The isolation label is produced by the
  same model as TTI, so it is an *internal* comparison. Only real observed closures (which we
  don't have) could test historical skill. Memorise: **"Study 1 is behaviour, not validation."**
- **Can:** quantify robustness (rank stability under DEM error, parameter sweeps).

## 5. Oral-defense questions (practise answering without notes)

1. Define TTI in one sentence, then as a formula. Why is it max-min, not a sum?
2. Give a 4-node graph where shortest-path and TTI disagree. Which is right for triage, and why?
3. Walk the reverse-time union-find on that graph, narrating the `safe` flag merges.
4. What is the time complexity? What did we *measure* dominates it on the real graph, and why?
5. Your flood is a scenario. What exactly would it take to validate against 2015? Why can't you
   report recall today?
6. Your headline says "176 wards GO." Defend or retract that number.
7. Name two settlements the model gets wrong and explain the mechanism.
8. Why doesn't adding the "observed" SAR layer change the answer much? What would real SAR change?
9. Where in the code is directionality lost, and does it make you optimistic or pessimistic?
10. What part of this did *you* build, and what was AI-assisted? (Answer honestly and specifically.)

## 6. Your exercise — the one line that is yours

Open [`../widest_path_exercise.py`](../widest_path_exercise.py). Everything is written except the
**`union` merge** in the `DSU` class (marked `TODO(human)`). That single step is the heart of the
algorithm: attach one root under the other, and make the merged group `safe` if *either* side was.
Implement it, then run:

```
python widest_path_exercise.py
```

It checks your solver against the worked graph in §1 (expected: WardA 4, WardB 2, WardC 0,
WardD ∞). When it prints "All match," you have personally built a widest-path solver — and you
can say so truthfully. Do not paste an AI answer here; the point is that you can derive it.
See the **Learn by Doing** prompt in the session for guidance.
