# Isochrone

**A flood map tells you where the water is. It does not tell you who can no longer get out.**

Those are two different places, and this project is about the second one.

---

## The problem

Picture a city during a flood. Somebody in an emergency room is looking at a map with
blue patches on it, deciding where to send boats.

The blue patches show water. That feels like the right thing to look at, but it isn't
quite. A neighbourhood can be ankle-deep and completely fine, because the road out of it
runs along a ridge that stays dry. Another neighbourhood can be bone dry and already in
serious trouble, because the one bridge connecting it went under an hour ago.

The water map shows you the first place. It completely misses the second.

What actually matters for a rescue decision is simpler to say and harder to compute:

> **How long until this neighbourhood has no road out at all?**

That number is what Isochrone computes. I call it **time-to-isolation**, or TTI.

---

## Why it's harder than it looks

Here's where most people's intuition goes wrong, including mine when I started.

You might think: find the route from the neighbourhood to safety, add up how long each
road on it survives, done. That's a shortest-path problem, and shortest-path algorithms
are everywhere.

But that's not how a route dies.

Say you can get out by going through three roads, and they flood at hour 3, hour 9, and
hour 5. When does your escape route stop working?

Not at 3 + 9 + 5 = 17 hours. Not at the average, about 6 hours.

**At hour 3.** The moment the first road goes, the route is cut. It doesn't matter that
the other two last much longer. A chain breaks at its weakest link, and a route is a
chain.

So a single route lasts as long as its *worst* road:

```
route lifetime = the minimum failure time of any road on it
```

Now, a neighbourhood usually has more than one way out. It only needs **one** of them to
work. So it survives as long as its *best* route survives:

```
TTI = the maximum, over all possible routes, of ( the minimum failure time on that route )
```

A maximum of minimums. In graph theory this is called a **widest path** or
**maximum-bottleneck path**. It is genuinely a different problem from shortest path —
you're not adding things up along a route, you're asking which single link is the weak
one, and then which route has the strongest weak link.

---

## How it's solved

There's a neat trick for this, and it's my favourite part of the project.

Instead of simulating the flood forwards and watching roads disappear, **run time
backwards.**

Start with the whole city underwater. Nothing is connected to anything. Now add roads
back in, starting with the one that survives longest, then the next longest, and so on.

Every time you add a road, two chunks of the city join together. Keep track of which
chunks are joined using a structure called **union-find**, which is very fast at exactly
this.

At some point, you add a road and a neighbourhood suddenly finds itself connected to high
ground. **The road you just added is its bottleneck, and the hour it fails is that
neighbourhood's time-to-isolation.**

That's it. One pass through the roads, sorted by failure time. Fast enough to run 30
times over for the uncertainty analysis without anybody noticing.

The useful side effect: you don't just get a number, you get **the specific road segment
responsible**. "This neighbourhood is cut off at hour 7, and the thing that cuts it is
this 60-metre stretch." A water map can never tell you that, and it's the one output an
engineer could actually act on.

---

## Where the numbers come from

Everything sits on real geography:

- **The roads** — 122,140 junctions and 139,479 road segments for Chennai, from
  OpenStreetMap.
- **The ground height** — every junction gets an elevation from the AWS Terrain Tiles
  dataset, roughly 30 m resolution.
- **The places** — 387 settlements, plus hospitals and shelters, also from OpenStreetMap.

None of that required an account, a login, or an API key. You can re-download all of it
yourself.

---

## The part I had to make up, and I'm not hiding it

**The flood is a model, not a measurement.**

I could not get hold of a real record of how water spread through Chennai in December
2015, so I built a simple stand-in. Water starts at the rivers and the coastline, then
spreads across the terrain, always taking the easiest path — the one where it has the
lowest ridge to climb over. Each junction gets the water level at which it first gets wet.
Divide by an assumed rise rate and you get an hour.

Hydrologists call this a **bathtub model**. It has no rainfall in it, no volume, no
drainage, no pumps, no reservoir releases. It's geometry, not physics.

It is the weakest link in the whole project and I say so on the interface itself. Every
layer in the viewer is tagged:

| Tag | Meaning |
|---|---|
| **M** | Measured — roads, elevation, locations |
| **S** | Simulated — water level, failure times, TTI, triage score |
| **A** | Assumed — rise rate 0.5 m/h, safe ground 12 m, elevation error ±1.5 m, population bands |
| **X** | Unmeasured — agreement with real road closures |

---

## "But does the graph part actually help?"

Fair question, and the obvious one to ask. If ranking neighbourhoods by how much water is
on them gave the same answer, all this graph work would be pointless.

So I checked. I built the cheap version — rank every settlement by how flooded it is — and
compared the two rankings.

They're related but they are not the same list. Their top-20s overlap by about two
thirds, which means roughly a third of the most urgent places change depending on which
method you trust.

The more interesting result is what happens as you wait. Here is how well the flood map
predicts isolation, scored at four different moments:

| You decide at | Flood map accuracy (AUC) | Rank agreement |
|---|---|---|
| 3 hours  | 0.61 — barely better than guessing | 0.55 |
| 6 hours  | 0.63 | 0.59 |
| 12 hours | 0.72 | 0.67 |
| 24 hours | 0.93 — very good | 0.87 |

Read that table from the bottom up and it looks like the flood map works fine. Read it
from the top down — the direction a real decision runs — and it doesn't.

**The flood map becomes accurate exactly when it's too late to act on.** That is the most
interesting thing this project found, and it's the reason the graph step earns its place.

---

## How I know the code isn't lying to me

This is the part I'd want to see if I were reading someone else's project.

The TTI solver is written **four separate times**, by different methods:

1. The fast production version (union-find over numpy arrays)
2. A readable reference version (dictionaries, easy to check by eye)
3. A completely different algorithm (widest-path Dijkstra, working from safe ground backwards)
4. A brute-force checker (for each hour, just test connectivity directly)

Then they're all run against each other on **500 randomly generated graphs**, 10 cases
worked out by hand on paper, and 200 tests of properties that must hold mathematically.
They agree every time.

On the real Chennai graph, the two main solvers agree on **all 387 settlements**.

One more check worth knowing about. The rise rate is an assumed number, so what if it's
wrong? It turns out it mathematically *cannot* change the ranking — changing the rate just
rescales the clock, and rescaling can't reorder anything. The rank correlation comes out at
exactly **1.000**, as theory says it must. That's not a discovery, it's a sanity check that
the code behaves the way the maths says it should.

---

## What I have *not* proved

**Nobody has checked these answers against reality.**

Verification and validation are different things, and it matters:

- **Verification** asks: does the code compute what I claim it computes? → **Yes, tested
  heavily.**
- **Validation** asks: does that quantity match what actually happened? → **Unknown.**

To validate it I'd need a dated, mapped record of which Chennai roads were impassable
during December 2015. I searched for one and could not find it. Until that exists, this is
a method with its uncertainty measured, not a tool with its accuracy demonstrated.

I'd rather say that plainly than dress it up.

---

## Run it

```powershell
python run_all.py
```

No login, no API key, no GPU. About 50 seconds once the road graph is cached.

Then open `web/index.html` by double-clicking it. **No web server needed** — the data is
baked into the page as plain JavaScript, so it works straight off your hard drive, offline.

What you get: a map of the whole network coloured by failure time, a timeline you can
scrub through 48 hours, all 387 settlements sortable and searchable, and four more tabs
explaining the comparison, the algorithm, the testing, and the method.

---

## What's in here

```
flood_seg/            the pipeline — fetch data, model the flood, solve isolation
isolation_engine.py   the readable reference solver
research/             the baseline comparison, sensitivity sweeps, and the audit
web/                  the viewer (build_data.py packs the data, no server needed)
experimental/         parked work, imported by nothing
```

---

## What this is not

It is **not** a live monitoring system. It watches nothing in real time.

It is **not** a proven rescue tool. Nobody has shown it would help in an actual emergency.

It is **not** a validated model of the 2015 Chennai floods. It is a scenario over real
geography.

It **is** a careful measurement study of a question I think gets overlooked, with the
maths checked four ways and the gaps written down instead of papered over.
