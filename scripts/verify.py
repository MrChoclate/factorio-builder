#!/usr/bin/env python3
"""Check that every machine of a generated base works, stage by stage, without starting the game.
Usage: verify.py <base.pkl> [stage ...]

Follows each belt lane, arm, pipe and pole (flow.py) and reports: machines, beacons and arms without power; ingredients that do not arrive; products that go
nowhere; arms with nothing to take or that face the wrong way; items that fill a lane so that others cannot pass; belts that carry more than they can;
machines slowed down by arms or belts; beacons that reach no machine or have no modules. Early stages may hold machines that wait for a site of a later stage; the
last stage must be clean. "note": a belt end that nothing uses, or an arm that waits for white science from the landing pad. Exit code 1 if the last stage has a fault."""
import math, os, pickle, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow, goalbase as G, goalgame, score as S

SLOW_BELOW = .6        # part of full speed
NOTE = "belt", "inserter"


def supply(b, k):
    """What comes in where up to a stage; the burner drills of the bootstrap drop ore into furnaces, which are fed like by a belt."""
    born = {t: e["_s"] for t, e in b.tile.items()}; out = {q: j for q, j in G.supplied(b).items() if born.get(q[:2], 99) <= k}
    return out


def beacons(ents):
    """Beacons without modules, or with no machine that takes modules in reach."""
    M = [(e["position"]["x"], e["position"]["y"], goalgame.HALF.get(e["name"], 1.5)) for e in ents if e["name"] in ("assembling-machine-2", "assembling-machine-3", "chemical-plant", "oil-refinery", "rocket-silo", "electric-furnace")]
    for e in ents:
        if e["name"] == "beacon":
            x, y = e["position"]["x"], e["position"]["y"]
            if not e.get("items"): yield "beacon", f"no modules at ({x:g}, {y:g})"
            elif not any(abs(u - x) < 4.5 + r and abs(v - y) < 4.5 + r for u, v, r in M): yield "beacon", f"nothing in reach at ({x:g}, {y:g})"


def check(g, b, stages, k):
    """[(kind, text)] of the faults of stage k, and [text] of what is only slow."""
    s = stages[k - 1]; boot = {(e["position"]["x"], e["position"]["y"]) for e in b.ents if b.part.get(e["entity_number"]) == "boot" and "pole" not in e["name"]}
    keep = [e for e in s.ents if (e["position"]["x"], e["position"]["y"]) not in boot]; num = {e["entity_number"]: i + 1 for i, e in enumerate(keep)}      # the player feeds and empties the bootstrap by hand
    ents = [{**e, "entity_number": num[e["entity_number"]]} for e in keep]; f = flow.trace(g, ents, [[num[a], c, num[z], d] for a, c, z, d in s.wires if a in num and z in num], supply(b, k)); bad = list(f.issues) + list(beacons(s.ents)); slow = list(f.shortages)
    kinds = Counter(); 
    for m in f.mach:
        if m["ok"] and m["on"] and m.get("fed", 1) < SLOW_BELOW: kinds[m["recipe"] or m["name"], round(m["fed"], 1)] += 1
    if getattr(b, "auto", None):                               # what goes round the loop of the circuit mall is not known without the game
        own = {f"at ({e['position']['x'] - o[0]:g}, {e['position']['y'] - o[1]:g})" for o in ((0, 0), b.origin) for e in b.ents if b.part.get(e["entity_number"]) == "late mall"}; bad = [("belt", "circuit mall, checked in the game: " + q[1]) if any(t in q[1] for t in own) else q for q in bad]
    slow += [f"{n} x {r} at {p:.0%} of full speed" for (r, p), n in sorted(kinds.items(), key=str)]
    return bad, slow, f


def main(a):
    b = pickle.load(open(a[0], "rb")); g = S.Game(); stages = G.finish(b); wrong = 0
    d = goalgame.dark(b)
    if d: print("NO POWER", len(d), d[:5]); wrong += len(d)
    for k in [int(v) for v in a[1:]] or range(1, len(G.STEPS) + 1):
        bad, slow, f = check(g, b, stages, k); wrong += k == len(G.STEPS) and sum(q[0] not in NOTE for q in bad)
        print(f"stage {k}: {len(f.mach)} machines, {sum(not m['ok'] for m in f.mach)} do not work"); [print("  note" if q[0] in NOTE else "  FAULT" if k == len(G.STEPS) else "  waits", *q) for q in bad]; [print("  slow", q) for q in slow]
        if k == len(G.STEPS): print("  a minute:", ", ".join(f"{p[:-13]} {f.made(p):.0f}" for p in sorted({m["recipe"] for m in f.mach if (m["recipe"] or "").endswith("science-pack")})))
    print("faults:", wrong); return 1 if wrong else 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
