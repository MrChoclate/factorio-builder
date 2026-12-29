"""The mall: every building the base needs, on little ground.
Makers stand side by side, 3 tiles each. Belts run between two rows of makers and serve both; the chests stand in the corridor behind the
makers, where an arm on the other side can take the stock on to the next maker (belts to splitters, inserters to fast inserters).
The shared parts are made at the entrance in the west. Rows from north to south:

    y 0, 1    iron | gears,  circuits | copper          y 13, 14  iron | gears,  circuits | steel
    y 3-5     row A                                      y 16-18   row C
    y 6-8     arms, chests, arms                         y 19, 20  arms, chests
    y 9-11    row B                                      y 21      bricks | pipes, flows west; its makers stand south of it
"""
import json, os
from bplib import *
from base import USES, limits

A1, LONG = "assembling-machine-1", "long-handed-inserter"
IRON, GEAR, GC, PIPE, STEEL, COPPER, BRICK, STONE, CABLE = "iron-plate", "iron-gear-wheel", "electronic-circuit", "pipe", "steel-plate", "copper-plate", "stone-brick", "stone", "copper-cable"
X = 5                  # the first maker of each row starts here, but for one that makes belts from the first minute
BACK = 21              # row C reaches this belt over its chests
# row -> (y of the makers, y of the front arms, side of the belts, y of the arms and chests behind, {item: kind of arm})
ROWS = {"A": (4, 2, N, 6, 7, {IRON: LONG, GEAR: LONG, GC: "inserter", COPPER: "inserter"}),
        "B": (10, 12, S, 8, 7, {IRON: "inserter", GEAR: "inserter", GC: LONG, STEEL: LONG}),
        "C": (17, 15, N, 19, 20, {GC: "inserter", STEEL: "inserter", IRON: LONG, GEAR: LONG})}
# makers: (row, first column, product, columns that fill a chest, columns that take from the chest behind, {column: kind of front arm}); mallsearch.py finds this table
PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan-mall.json")
QUICK = "fast-transport-belt", "electric-mining-drill", "inserter"      # one maker is enough when fast arms feed it
GEARS, CIRCUITS = 6, 4  # makers of the shared parts
FEED = {"iron-stick": 50, CABLE: 50}      # only parts for the next maker


def mall(limit=None, plan=None):
    plan = plan or json.load(open(PLAN)); WIDE = plan["wide"]
    limit = limit or limits({}); b = BP("Mall: every building", [A1, "transport-belt"], "Makes every building the blueprints use, into chests that stop by themselves. Put wood in the marked chest for small poles.")

    def store(x, y, ix, iy, src, item, kind="inserter", **kw):
        """Chest at x, y filled by an arm that stops when the chest holds enough."""
        c = b.tile.get((x, y)) or b.add("iron-chest", x, y)
        i = b.ins(ix, iy, src, kind, **kw, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": item}, "constant": FEED.get(item, limit.get(item, 10)), "comparator": "<"}})
        b.wires.append([c["entity_number"], 1, i["entity_number"], 1])

    def cell(row, c, item, out, take, front_arms):
        y, front, side, back, chest, arms = ROWS[row]; x = X + c; b.machine(A1, x + 1, y, item); away = N if side == S else S
        for q in take: b.ins(X + q, back, away, "fast-inserter" if item in QUICK else "inserter")
        for q in out: store(X + q, chest, X + q, back, side, item, "fast-inserter" if item == "fast-transport-belt" else "inserter")
        for q, k in front_arms.items(): b.ins(X + int(q), front, side, k)
        need = USES.get(item, ())
        if row == "C" and any(i in (PIPE, BRICK) for i in need):
            free = [q for q in range(c, c + 3) if q not in out and q not in take]
            for q in free[:1 + (item in ("oil-refinery", "steel-furnace", "pipe-to-ground"))]: b.ins(X + q, back, S, LONG)

    # belts between the rows
    end = X + WIDE
    b.belt((X - 4, 0), (end, 0)); b.belt((X - 4, 1), (end, 1)); b.belt((-3, 14), (end, 14)); b.belt((end - 1, BACK), (X, BACK))
    for m in plan["makers"]: cell(*m)
    b.add("iron-chest", X + plan["wood"], 7)                    # wood for the small poles and wooden chests, by hand

    b.when = {}; tag = lambda n0, late: b.when.update({e["entity_number"]: 2 for e in b.ents[n0:]} if late else {})      # the first hour gets by with fewer makers of parts
    # gears: iron comes on a belt of its own, gears go on the free lane of the iron belt
    G0 = -27
    b.belt((-9 - 11 * CIRCUITS, 7), (G0 + 22, 7))
    for x in range(G0 + 24 - 3 * GEARS, G0 + 24, 3):
        n0 = len(b.ents); b.machine(A1, x, 10, GEAR)
        for q in (x - 1, x): b.ins(q, 8, N); b.ins(q, 12, N)
        tag(n0, x < G0 + 24 - 3 * 4)
    b.belt((-37, 13), (-5, 13)); b.splitter(-4, 12, E); b.belt((-3, 13), (end + 2, 13), (end + 2, 28), (X + WIDE - 10, 28))      # what is left feeds the pipe makers
    # circuits: two cable makers beside each circuit maker, all on one belt of iron and copper
    for m in range(-5 - 11 * CIRCUITS, -10, 11):
        n0 = len(b.ents)
        for x in (m + 1, m + 9):
            b.machine(A1, x, 17, CABLE); b.ins(x, 19, S); b.ins(x + 1, 19, S)
        b.machine(A1, m + 5, 17, GC); b.ins(m + 5, 19, S); b.ins(m + 6, 19, S); b.ins(m + 5, 15, S); b.ins(m + 6, 15, S)
        for y in (16, 17): b.ins(m + 3, y, W); b.ins(m + 7, y, E)
        tag(n0, m < -27)
    W0 = -9 - 11 * CIRCUITS; b.belt((W0 + 3, 20), (-6, 20)); b.belt((W0 + 6, 14), (-5, 14)); b.splitter(-4, 14, E)
    # belt behind row C: pipes on one lane and bricks from the smelters on the other
    P0 = X + WIDE - 10
    for x in (P0 + 2, P0 + 5, P0 + 8):
        b.machine(A1, x, 24, PIPE); b.ins(x - 1, 26, S, LONG); b.ins(x, 26, N)
    b.belt((P0 - 1, 27), (end, 27), (end, BACK), last=W)
    b.belt((-2, 29), (X + 5, 29), (X + 5, 25), (P0, 25), (P0, 26), last=S)
    b.belt((-2, 27), (X + 3, 27))
    b.machine(A1, X + 1, 24, "stone-furnace")
    for q in range(3): b.ins(X + q, 26, S)
    for q in (0, 1): store(X + q, 20, X + q, 22, S, "stone-furnace", LONG)
    one = lambda i: dict(use_filters=True, filters=[{"index": 1, "name": i, "quality": "normal", "comparator": "="}])
    store(X + 28, 23, X + 28, 22, N, PIPE, **one(PIPE))          # loose pipes
    # inputs from the west: iron and copper split between their users; each lane is filled from its own side
    b.belt((W0, 10), (W0, 10), last=E); b.splitter(W0 + 1, 10, E); b.belt((W0, 22), (W0, 22), last=E); b.splitter(W0 + 1, 22, E)
    nets = [((W0 + 2, 10), E, (-36, 12), S), ((W0 + 2, 11), E, (W0 + 4, 19), S), ((W0 + 2, 23), E, (W0 + 4, 21), N), ((W0 + 2, 22), E, (X - 4, 2), N),
            ((-3, 12), E, (X - 5, 0), E), ((-3, 15), E, (X - 5, 1), E), ((-8, 26), E, (-1, 15), N), ((-8, 28), E, (-3, 27), E), ((-8, 30), E, (-3, 29), E)]
    assert b.run(nets, (W0, -2, end + 2, 31), tries=60), ("no way for", b.fail)
    b.ends = {"gear iron": (W0 - 1, 7), "iron": (W0 - 1, 10), "copper": (W0 - 1, 22), "steel": (-9, 26), "stone": (-9, 28), "brick": (-9, 30)}; b.end = end + 3
    b.power("small-electric-pole"); b.powered = True
    return b


if __name__ == "__main__":
    import json, sys
    from collections import Counter
    b = mall(); print(len(b.ents), Counter(e["name"] for e in b.ents))
    if len(sys.argv) > 1: json.dump({"blueprint": {"entities": b.ents, "wires": b.wires}}, open(sys.argv[1], "w"))
