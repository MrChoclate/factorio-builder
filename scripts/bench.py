#!/usr/bin/env python3
"""Goal-down optimiser: is a change of the generator better? Builds the same few layouts each time and prints the means, in under a minute.
Usage: bench.py [name of the change] [--first 135] [--n 8] [--seeds 150,143] [--keep FOLDER]
Every run adds one line to bench.log in the temp folder, so that runs before and after a change stand below each other."""
import os, pickle, statistics, sys, tempfile, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, goalsearch as Q, goalsteps, score as S, steps, verify

SHOW = ("robots", "sciences", "last", "pieces5", "belts5", "crossings5", "ground5", "pieces")


def run(s):
    s = dict(s); G.layout.WALK, G.layout.CROSS, G.layout.SMALL = s.pop("walk"), s.pop("cross"), s.pop("small")
    try: b = G.build_base(LIB, log=lambda *a: None, **s)
    except Exception as e: return s["seed"], repr(e)[:90]
    if b.bad: return s["seed"], str(b.bad)[:90]
    if G.wide(b): return s["seed"], "pipes too long"
    try: stages = G.finish(b)
    except AssertionError as e: return s["seed"], repr(e)[:90]
    bad = [q for q in verify.check(GAME, b, stages, len(G.STEPS))[0] if q[0] not in verify.NOTE]
    if bad: return s["seed"], str(bad[0])[:90]
    r = steps.run(steps.Base(GAME, goalsteps.document(b))); core = [e for e in b.ents if e["_s"] <= Q.ROBOTS]
    if OUT: pickle.dump(b, open(os.path.join(OUT, f"{s['seed']}.pkl"), "wb"))
    return s["seed"], dict(robots=max(x["end"] for x in r["steps"] if "robots" in x["name"]) / 60, sciences=r["base"] / 60, last=r["steps"][-1]["end"] / 60, pieces5=len(core), belts5=sum(e["entity_number"] in b.net_of for e in core),
                           crossings5=Q.crossings(b, Q.ROBOTS), ground5=Q.ground(b, Q.ROBOTS), pieces=len(b.ents))


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: a[a.index(n) + 1] if n in a else d; t = time.time()
    OUT = opt("--keep", None); LIB = G.library(); GAME = S.Game(); first = int(opt("--first", 135))
    if OUT: os.makedirs(OUT, exist_ok=True)
    with Pool(4) as p: rows = p.map(run, [Q.settings(k, 25000) for k in (map(int, opt("--seeds", "").split(",")) if "--seeds" in a else range(first, first + int(opt("--n", 8))))], 1)
    for k, r in sorted((q for q in rows if isinstance(q[1], dict)), key=lambda q: q[1]["sciences"] + q[1]["robots"] / 2)[:5]: print("  ", k, {a: round(v) for a, v in r.items()})
    good = [r for _, r in rows if isinstance(r, dict)]; line = f"{a[1] if len(a) > 1 and a[1][0] != '-' else 'now':28} {len(good)}/{len(rows)} "
    if good: line += "  ".join(f"{k} {statistics.mean(r[k] for r in good):.0f}" for k in SHOW) + f"   best {min(r['sciences'] for r in good):.0f}"
    for k, r in rows:
        if not isinstance(r, dict): print("  failed", k, r)
    print(line, f"  {time.time() - t:.0f} s"); open(os.path.join(tempfile.gettempdir(), "bench.log"), "a").write(line + "\n")
