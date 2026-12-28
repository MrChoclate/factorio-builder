#!/usr/bin/env python3
"""Goal-down optimiser, step 5: try many layouts of the whole base. Bounded by the number of layouts, repeatable by seed.
Usage: goalsearch.py OUT_FOLDER [--first 0] [--n 64] [--steps 25000] [--jobs 4]
Writes OUT/<seed>.pkl for each base that works and OUT/log.jsonl: pieces, belt crossings, ground and the estimated time, whole and until robots. Needs networkx."""
import json, os, pickle, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, goalgame, goalsteps, score as S, steps, verify

ROBOTS = 5             # stage that ends with robots


def settings(seed, n):
    r = random.Random(seed)
    return dict(seed=seed, steps=n, cols=r.choice((3, 3, 3)), gap=r.choice((2, 3, 4)), corr=r.choice((8, 10)), late=4, mix=r.choice((9, 20, 41, 58)), walk=r.choice((.3, .5, 1)), cross=r.choice((15, 25, 40)), small=r.choice((.3, 1, 2)))


def crossings(b, top):
    """Spots where one belt runs under another one, among the pieces up to a stage."""
    level, upright = set(), set(); born = {t: e["_s"] for t, e in b.tile.items()}
    for flat, p, q in b.bsegs:
        if born.get(p, 99) <= top: (level if flat else upright).update((x, y) for x in range(p[0], q[0] + 1) for y in range(p[1], q[1] + 1))
    n = len(level & upright)
    for t in level ^ upright:
        e = b.tile.get(t)
        if e and "transport-belt" in e["name"] and e["_s"] <= top: n += (e.get("direction", 0) in (4, 12)) != (t in level)
    return n


def ground(b, top):
    """Tiles of the 8 x 8 squares with pieces up to a stage, without the power plant, the ammo ring and the belt that feeds it."""
    feed = lambda n: n in b.net_of and b.net_users[b.net_of[n]][1] == "ring"
    return 64 * len({(t[0] // 8, t[1] // 8) for t, e in b.tile.items() if e["_s"] <= top and b.part.get(e["entity_number"]) not in ("plant", "ring") and not feed(e["entity_number"])})


def run(s):
    row = dict(s); s = dict(s); t = time.time(); G.layout.WALK, G.layout.CROSS, G.layout.SMALL = s.pop("walk"), s.pop("cross"), s.pop("small")
    try:
        b = G.build_base(LIB, log=lambda *a: None, **s); row["why"] = str(b.bad)[:90] if b.bad else "pipes too long" if G.wide(b) else None
        if not row["why"]:
            stages = G.finish(b); row["faults"] = [q for q in verify.check(GAME, b, stages, len(G.STEPS))[0] if q[0] not in verify.NOTE] + goalgame.dark(b); r = steps.run(steps.Base(GAME, goalsteps.document(b)))
            row.update(sciences=round(r["base"] / 60), minutes=round(r["steps"][-1]["end"] / 60), robots=round(max(x["end"] for x in r["steps"] if "robots" in x["name"]) / 60))
            for name, top in (("", G.RING - 1), (" until robots", ROBOTS)): row.update({"pieces" + name: sum(e["_s"] <= top for e in b.ents), "crossings" + name: crossings(b, top), "ground" + name: ground(b, top)})
            pickle.dump(b, open(os.path.join(OUT, f"{s['seed']}.pkl"), "wb"))
    except Exception as e: row["why"] = repr(e)[:150]
    row["seconds"] = round(time.time() - t); return row


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d
    OUT = a[1]; os.makedirs(OUT, exist_ok=True); LIB = G.library(); GAME = S.Game(); first = opt("--first", 0)
    with Pool(opt("--jobs", 4)) as p, open(os.path.join(OUT, "log.jsonl"), "a") as f:
        for r in p.imap_unordered(run, [settings(k, opt("--steps", 25000)) for k in range(first, first + opt("--n", 64))]): f.write(json.dumps(r) + "\n"); f.flush(); print(r, flush=True)
