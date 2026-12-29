"""Red and green science with the makers of belts and inserters. Science stands first on every belt; what it does not take flows on to the makers behind it
and into the chests at the end, from which the base is built. Every chest stops at its limit, then the belts back up and nothing is wasted.
Parts are made at the entrance in the west. From north to south:

    y -1, 0  iron | gears,  circuits | copper         y 7      science packs, further east chests
    y 2-4    row A                                    y 9-11   row B
    y 6      inserters | belts                        y 13     iron | gears
"""
from bplib import *
from base import limits

A1, LONG, INS, FAST = "assembling-machine-1", "long-handed-inserter", "inserter", "fast-inserter"
IRON, GEAR, GC, COPPER, CABLE, BELT = "iron-plate", "iron-gear-wheel", "electronic-circuit", "copper-plate", "copper-cable", "transport-belt"
RED, GREEN = "automation-science-pack", "logistic-science-pack"
X, GEARS, CIRCUITS, BELTS, ARMS, REDS, GREENS = 5, 8, 3, 4, 2, 10, 12
RATE = {"gear iron": ("iron-plate#gears", 840), "iron": (IRON, 620), "copper": (COPPER, 420)}
FULL = 3              # stage of the makers of the fast versions
LIMIT = {"splitter#feed": 4}


def hub(limit=None):
    limit = limit or limits({}); b = BP("Red and green science, belts and inserters", [RED, GREEN, BELT, INS], "Science first; what it leaves over fills the chests with belts and inserters.")
    b.when = {}; mark = [None]
    def tag(n0):
        if mark[0]:
            for e in b.ents[n0:]: b.when[e["entity_number"]] = mark[0]

    def store(x, y, ix, iy, src, item, kind=INS, most=None, **kw):
        c = b.tile.get((x, y)) or b.add("iron-chest", x, y)
        i = b.ins(ix, iy, src, kind, **kw, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": item}, "constant": most or limit.get(item, 10), "comparator": "<"}})
        b.wires.append([c["entity_number"], 1, i["entity_number"], 1])

    def cell(row, c, item, front=(), mid=(), out=(), stage=None):
        """Maker at column c. front, mid: arms from the outer belts and from the belt in the middle; out: arms that fill a chest, or the belt if there is none."""
        n0 = len(b.ents); mark[0] = stage; x = X + c; b.machine(A1, x + 1, 3 if row == "A" else 10, item)
        fy, my, fs, ms = (1, 5, N, S) if row == "A" else (12, 8, S, N)
        for q, k in front: b.ins(x + q, fy, fs, k)
        for q, k in mid: b.ins(x + q, my, ms, k)
        for q, k, chest in out:
            if chest: store(x + q, 7, x + q, my, fs, item, k)
            else: b.ins(x + q, my, fs, k)
        tag(n0); mark[0] = None

    S0 = 3 * BELTS; END = S0 + 3 * GREENS; D = END + 1; Z = D + 12        # columns: belt makers, science, the way out of the packs, other makers, chests
    for i in range(BELTS): cell("B", 3 * i, BELT, [(0, FAST), (1, FAST)], [], [(0, LONG, 0), (1, LONG, 0)], 2 if i > 2 else None)
    for i in range(ARMS): cell("A", 6 + 4 * i, INS, [(0, LONG), (1, LONG), (2, INS)], [], [(1, FAST, 0)])
    for i in range(GREENS): cell("B", S0 + 3 * i, GREEN, [], [(0, LONG)], [(1, INS, 0)], 2)
    for i in range(REDS): cell("A", S0 + 2 + 3 * i, RED, [(0, LONG), (1, INS)], [], [(1, LONG, 0)], 2)
    n0 = len(b.ents); mark[0] = 2; b.belt((X + S0, 7), (X + END, 7), (X + END, 11), last=S); b.ug((X + END, 12), (X + END, 14), S); b.belt((X + END, 15), (X + Z + 4, 15)); tag(n0); mark[0] = None
    # what is left over: the other belts and inserters; the red belts stand last, because they take five gears each
    cell("A", 0, "splitter", [(0, LONG), (1, INS)], [(1, INS)], [(2, LONG, 1)])      # first on the circuits: few are needed, but the base waited 40 minutes for them behind the inserters
    n0 = len(b.ents); mark[0] = FULL; store(X + 4, 7, X + 3, 7, W, "splitter", INS, 5); tag(n0)
    cell("A", 3, "fast-splitter", [(0, LONG), (1, INS)], [(1, LONG)], [(2, LONG, 1)], FULL)
    cell("B", D + 6, "fast-transport-belt", [(0, FAST), (1, FAST)], [(0, LONG)], [(1, INS, 1)], FULL)
    cell("B", D, "underground-belt", [(0, FAST), (1, FAST)], [(0, LONG), (1, LONG)], [(2, INS, 1)])
    cell("A", D, "fast-underground-belt", [(1, LONG), (2, LONG)], [(2, LONG)], [(0, LONG, 1)], FULL)
    cell("B", D + 3, LONG, [(0, INS), (1, INS)], [(0, LONG)], [(1, INS, 1)])
    cell("A", D + 3, FAST, [(0, LONG), (1, INS)], [(0, INS)], [(2, LONG, 1)])
    cell("B", D + 9, "fast-transport-belt", [(0, FAST), (1, FAST)], [(0, LONG)], [(1, INS, 1)], FULL)
    cell("A", D + 6, "lab", [(0, LONG), (1, INS)], [(0, INS)], [(2, LONG, 1)])
    one = lambda i: dict(use_filters=True, filters=[{"index": 1, "name": i, "quality": "normal", "comparator": "="}])
    for q in range(3): store(X + Z + q, 4, X + Z + q, 5, S, BELT, FAST if q < 2 else INS, **one(BELT))
    for q in range(2): store(X + Z + q, 8, X + Z + q, 7, N, INS, **one(INS))
    b.belt((X, 6), (X + Z + 2, 6)); b.belt((X - 4, -1), (X + Z - 1, -1)); b.belt((X - 4, 0), (X + Z - 1, 0))

    # gears: iron comes on a belt of its own, gears go on the free lane of the iron belt
    b.belt((-15 - 11 * CIRCUITS, 7), (-5, 7))
    for x in range(-27, -27 + 3 * GEARS, 3):
        n0 = len(b.ents); mark[0] = 2 if x < -27 + 3 * (GEARS - 5) else None; b.machine(A1, x, 10, GEAR)
        for q in (x - 1, x): b.ins(q, 8, N); b.ins(q, 12, N)
        tag(n0)
    mark[0] = None; b.belt((-32, 13), (-5, 13)); b.splitter(-4, 12, E); b.belt((-3, 13), (X + Z - 1, 13))
    for m in range(-5 - 11 * CIRCUITS, -10, 11):
        n0 = len(b.ents); mark[0] = 2 if m < -27 else None      # the first hour gets by with fewer makers
        for x in (m + 1, m + 9):
            b.machine(A1, x, 17, CABLE); b.ins(x, 19, S); b.ins(x + 1, 19, S)
        b.machine(A1, m + 5, 17, GC); b.ins(m + 5, 19, S); b.ins(m + 6, 19, S); b.ins(m + 5, 15, S); b.ins(m + 6, 15, S)
        for y in (16, 17): b.ins(m + 3, y, W); b.ins(m + 7, y, E)
        tag(n0)
    mark[0] = None; W0 = -15 - 11 * CIRCUITS; b.belt((W0 + 3, 20), (-6, 20)); b.belt((W0 + 12, 14), (-5, 14))
    b.belt((W0, 10), (W0, 10), last=E); b.splitter(W0 + 1, 10, E); b.belt((W0, 22), (W0, 22), last=E); b.splitter(W0 + 1, 22, E)
    nets = [((W0 + 2, 10), E, (-31, 12), S), ((W0 + 2, 11), E, (W0 + 4, 19), S), ((W0 + 2, 23), E, (W0 + 4, 21), N), ((W0 + 2, 22), E, (X - 4, 1), N), ((-3, 12), E, (X - 5, -1), E), ((-4, 14), E, (X - 5, 0), E)]
    assert b.run(nets, (W0, -3, X + 2, 26), tries=60), ("no way for", b.fail)
    b.ends = {"gear iron": (W0 - 1, 7), "iron": (W0 - 1, 10), "copper": (W0 - 1, 22)}; b.end = X + Z + 5
    b.power("small-electric-pole"); b.powered = True
    return b


if __name__ == "__main__":
    from collections import Counter
    import flow, score
    b = hub(); g = score.Game(); print(len(b.ents), Counter(e["name"] for e in b.ents)); xs = [t[0] for t in b.tile]; ys = [t[1] for t in b.tile]; print(min(xs), max(xs), min(ys), max(ys))
    f = flow.trace(g, b.ents, b.wires, {(x + 1, y, i): RATE[k][0].split("#")[0] for k, (x, y) in b.ends.items() for i in (0, 1)})
    print("not fed", [m["recipe"] for m in f.mach if not m["ok"]], [t for _, t in f.issues][:5])
    print({(m["recipe"], round(m.get("speedlimit", 1), 2), round(m.get("fed", 1), 2)) for m in f.mach})
    lines = {}
    for (x, y), e in b.tile.items(): lines[x, y] = {"assembling-machine-1": "#", "transport-belt": "=", "inserter": "i", "long-handed-inserter": "l", "fast-inserter": "f", "iron-chest": "c", "small-electric-pole": "o"}.get(e["name"], "u")
    for y in range(min(ys), max(ys) + 1): print("".join(lines.get((x, y), " ") for x in range(min(xs), max(xs) + 1)))
