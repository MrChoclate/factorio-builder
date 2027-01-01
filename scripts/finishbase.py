#!/usr/bin/env python3
"""Goal-down optimiser: a raw layout becomes a whole base: building order and settings of a finished one, roboports, circuit mall, underground trunks, fast arms, splitter priorities.
Usage: finishbase.py RAW.pkl FINISHED.pkl OUT.pkl      (the plan comes from FINISHED.pkl)"""
import copy, pickle, sys
import goalbase as G, loopmall, robotnet, score, slowarms, tunnel
from automall import drop
D = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}


def prefer(b):
    """Blue science gets its steel, and yellow science its processing units, before the other users of that belt."""
    ents = [e for e in b.ents if e["_s"] <= 10]; pos, nxt, at, n = {}, {}, {}, []
    for e in ents:
        x, y, d = e["position"]["x"], e["position"]["y"], e.get("direction", 0) or 0
        if "belt" in e["name"] or "splitter" in e["name"]:
            for s in (-.5, .5) if "splitter" in e["name"] else (0,): pos[(x + s, y) if d in (0, 8) else (x, y + s)] = e
        if e.get("recipe"):
            for i in (-1, 0, 1):
                for j in (-1, 0, 1): at[x + i, y + j] = e["recipe"]
    for (x, y), e in pos.items():                              # where each tile of belt leads to
        dx, dy = D[e.get("direction", 0) or 0]; to = [(x + dx, y + dy)]
        if e.get("type") == "input": to = next(([q] for k in range(1, 9) for q in [(x + dx * k, y + dy * k)] if q in pos and pos[q].get("type") == "output" and pos[q].get("direction", 0) == e.get("direction", 0)), [])
        if "splitter" in e["name"]: cx, cy = e["position"]["x"], e["position"]["y"]; to += [(2 * cx - x + dx, 2 * cy - y + dy)]
        nxt[x, y] = [q for q in to if q in pos and D[pos[q].get("direction", 0) or 0] != (-dx, -dy)]
    arms = {}
    for e in ents:
        if "inserter" in e["name"]:
            dx, dy = D[e.get("direction", 0) or 0]; k = 2 if "long" in e["name"] else 1; x, y = e["position"]["x"], e["position"]["y"]
            arms.setdefault((x + dx * k, y + dy * k), set()).add(at.get((x - dx * k, y - dy * k)))
    def users(q):
        seen, todo, u = set(), [q], set()
        while todo:
            z = todo.pop()
            if z not in seen and z in pos: seen.add(z); todo += nxt[z]; u |= arms.get(z, set())
        return u - {None}
    for e in ents:
        if "splitter" not in e["name"] or "filter" in e or e.get("output_priority"): continue
        x, y, d = e["position"]["x"], e["position"]["y"], e.get("direction", 0) or 0; dx, dy = D[d]; side = (dy, -dx)      # to the left of its way
        l, r = (users((x + dx + s * side[0] / 2, y + dy + s * side[1] / 2)) for s in (1, -1))
        for mine in ({"engine-unit"}, {"utility-science-pack"}):
            for name, a, z in (("left", l, r), ("right", r, l)):
                if a == mine and z and not z & mine: e["output_priority"] = name; n.append((x, y, name, sorted(mine)[0], sorted(z)[:3]))
    return n


if __name__ == "__main__":
    b, old = (pickle.load(open(f, "rb")) for f in sys.argv[1:3]); b.plan = copy.deepcopy(old.plan); drop(b); robotnet.network(b); b = loopmall.install(b); t = tunnel.tunnel(b); g = score.Game()
    a = slowarms.quicken(b, g.R, g.fluids, 1.3, lambda q: q[3] < 2); p = prefer(b); pickle.dump(b, open(sys.argv[3], "wb")); print(sys.argv[3], len(b.ents), "pieces, underground", t, "fast arms", a, "priorities", p)
