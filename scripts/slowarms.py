"""Machines that their own inserters hold back: python3 slowarms.py LAYOUT.pkl [STAGE]

Compares what a machine needs and makes a second with what the inserters beside it can carry (one item per swing, plain speeds)."""
import collections, pickle, sys
import goalbase as G
SPEED = {"inserter": .83, "long-handed-inserter": 1.2, "fast-inserter": 2.31, "bulk-inserter": 2.31}
CRAFT = {"assembling-machine-1": .5, "assembling-machine-2": .75, "assembling-machine-3": 1.25, "stone-furnace": 1, "steel-furnace": 2, "chemical-plant": 1, "electric-furnace": 2}
VEC = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}


def slow(b, stage=9, R=None, fluids=()):
    ents = [e for e in (b.ents if isinstance(b.ents, list) else b.ents.values()) if e.get("_s", 0) <= stage]
    at = {}
    for e in ents:
        if e["name"] in CRAFT and e.get("recipe"):
            x, y = e["position"]["x"], e["position"]["y"]
            for i in (-1, 0, 1):
                for j in (-1, 0, 1): at[x + i, y + j] = e
    arms = collections.defaultdict(lambda: [0, 0]); mine = collections.defaultdict(lambda: ([], []))
    for e in ents:
        if e["name"] in SPEED:
            x, y = e["position"]["x"], e["position"]["y"]; dx, dy = VEC[e.get("direction", 0)]; far = 2 if "long" in e["name"] else 1
            for side, k in ((0, far), (1, -far)):                                       # an inserter's direction points at what it takes from
                m = at.get((x + dx * k, y + dy * k))
                if m: arms[id(m)][1 - side] += SPEED[e["name"]]; mine[id(m)][1 - side].append(e)
    out = []
    for m in {id(e): e for e in at.values()}.values():
        r = R[m["recipe"]]; n = CRAFT[m["name"]] / r["t"]; into = sum(q for i, q in r["i"].items() if i not in fluids) * n; made = sum(q for i, q in r["o"].items() if i not in fluids) * n if isinstance(r["o"], dict) else r["o"] * n
        for what, need, have in (("in", into, arms[id(m)][0]), ("out", made, arms[id(m)][1])):
            if have and need > have * 1.05: out.append((need / have, m["recipe"], m["name"], m["_s"], m["position"]["x"], m["position"]["y"], what, round(need, 2), round(have, 2), mine[id(m)][what == "out"]))
    return sorted(out, key=lambda q: -q[0])


def quicken(b, R, fluids, least=1.3, skip=lambda m: False):
    """Fast inserters in place of plain ones at the machines that their inserters hold back."""
    n = 0
    for q in slow(b, 9, R, fluids):
        if q[0] < least or skip(q): continue
        for e in q[9]:
            if e["name"] == "inserter": e["name"] = "fast-inserter"; n += 1
    return n


if __name__ == "__main__":
    import score
    g = score.Game(); b = pickle.load(open(sys.argv[1], "rb")); G.finish(b); n = collections.Counter(); first = {}
    for q in slow(b, float(sys.argv[2]) if len(sys.argv) > 2 else 9, g.R, g.fluids): k = (q[1], q[2], q[6], q[3], q[7], q[8]); n[k] += 1; first.setdefault(k, q)
    for k, c in n.items(): print(f"{first[k][0]:5.1f}x  {c:3d} {k[0]} ({k[1]}, step {k[3]}) {k[2]}: {k[4]}/s, arms {k[5]}/s, at {first[k][4]},{first[k][5]}")
