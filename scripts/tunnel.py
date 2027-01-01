#!/usr/bin/env python3
"""Goal-down optimiser: long straight belts go underground. Two pieces do the work of six belts (eight for red ones), and robots carry one piece at a time.
Usage: tunnel.py in.pkl out.pkl [first stage]
Works on a finished base: only belts that nothing touches between the ends of a run are replaced, and each run keeps a belt at both ends, so the joints stay as they were."""
import os, pickle, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G
from automall import remove
from goalbase import VEC, FAST

SPAN = {"transport-belt": ("underground-belt", 5), "fast-transport-belt": ("fast-underground-belt", 7)}
LAST = 90


def tunnel(b, first=6, least=5):
    """Returns the number of pieces saved. least: shortest run of free belts that is worth two undergrounds."""
    touched = set(); wired = {q for a, _, z, _ in b.wires for q in (a, z)}
    for t, e in b.tile.items():
        n = e["name"]; d = e.get("direction", 0) or 0; v = VEC.get(d)
        if "inserter" in n:
            r = 2 if "long" in n else 1
            for s in (1, -1): touched.add((t[0] + s * r * v[0], t[1] + s * r * v[1]))
        elif ("belt" in n or "splitter" in n) and not (e.get("type") == "input"):
            q = (t[0] + v[0], t[1] + v[1]); o = b.tile.get(q)
            if o and (o.get("direction", 0) or 0) != d or "splitter" in n: touched.add(q)
        if n == "electric-mining-drill" or n == "burner-mining-drill": touched |= {(t[0] + i, t[1] + j) for i in range(-2, 3) for j in range(-2, 3)}
    for l in G.supplied(b): touched.add(l[:2])
    key = lambda e: (e["name"], e["_s"], e.get("_up"), e.get("direction", 0) or 0, G and b.part.get(e["entity_number"]), b.net_of.get(e["entity_number"]))
    plain = lambda t: t in b.tile and b.tile[t]["name"] in SPAN and first <= b.tile[t]["_s"] < LAST and t not in touched and b.tile[t]["entity_number"] not in wired and "control_behavior" not in b.tile[t] and t not in b.open_joints
    seen = set(); out = set(); runs = 0
    for t, e in list(b.tile.items()):
        if t in seen or not plain(t): continue
        k = key(e); v = VEC[k[3]]; run = [t]
        for s in (1, -1):
            q = t
            while True:
                q = (q[0] + s * v[0], q[1] + s * v[1])
                if not plain(q) or key(b.tile[q]) != k: break
                run.append(q) if s == 1 else run.insert(0, q)
        seen |= set(run); before, after = ((run[0][0] - v[0], run[0][1] - v[1]), (run[-1][0] + v[0], run[-1][1] + v[1])); run = run[1:-1]
        name, far = SPAN[k[0]]; i = 0
        while len(run) - i >= least:
            j = min(i + far, len(run) - 1)
            for q, kind in ((run[i], "input"), (run[j], "output")):
                x = b.tile[q]; x["name"] = name; x["type"] = kind
                if "_up" in x: x["_up"] = (x["_up"][0], FAST[name])
            out |= {b.tile[q]["entity_number"] for q in run[i + 1:j]}; i = j + 1; runs += 1
    remove(b, out); return len(out), runs


if __name__ == "__main__":
    b = pickle.load(open(sys.argv[1], "rb")); n = sum(e["_s"] < LAST for e in b.ents); s, r = tunnel(b, int(sys.argv[3]) if len(sys.argv) > 3 else 6)
    print(n, "pieces,", s, "fewer with", r, "pairs of undergrounds;", dict(Counter(e["name"] for e in b.ents if "underground" in e["name"]))); pickle.dump(b, open(sys.argv[2], "wb"))
