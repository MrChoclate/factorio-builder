"""The mall: every building the base needs, on little ground.
Makers stand side by side, 3 tiles each. Belts run between two rows of makers and serve both; the chests stand in the corridor behind the
makers, where an arm on the other side can take the stock on to the next maker (belts to splitters, inserters to fast inserters).
The shared parts are made at the entrance in the west. Rows from north to south:

    y 0, 1    iron | gears,  circuits | copper          y 13, 14  iron | gears,  circuits | steel
    y 3-5     row A                                      y 16-18   row C
    y 6-8     arms, chests, arms                         y 19, 20  arms, chests
    y 9-11    row B                                      y 21      bricks | pipes, flows west; its makers stand south of it
"""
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
# makers: (row, first column, product, columns that fill a chest, columns that take from the chest behind, more front arms)
MAKERS = [
    ("A", 0, "transport-belt", (0, 1), (), 1), ("B", 1, "underground-belt", (3,), (1,), 1), ("A", 3, "fast-underground-belt", (5,), (3,), 1),
    ("B", 4, "lab", (4,), (6,), 0), ("A", 6, "transport-belt", (6, 7), (), 1), ("B", 7, "splitter", (9,), (7,), 0), ("A", 9, "fast-splitter", (11,), (9,), 0),
    ("A", 12, "transport-belt", (12, 13, 14), (), 1), ("B", 10, "fast-transport-belt", (10,), (12,), 1), ("B", 13, "fast-transport-belt", (15,), (14,), 1),
    ("A", 17, "inserter", (17, 18, 19), (), 1), ("B", 16, "long-handed-inserter", (16,), (18,), 0), ("B", 19, "fast-inserter", (20,), (19,), 0), ("A", 21, A1, (21, 22, 23), (), 1),
    ("B", 22, "assembling-machine-2", (24,), (22,), 0), ("A", 24, "gun-turret", (25,), (), 0), ("B", 25, "storage-tank", (26,), (), 0), ("A", 27, "iron-chest", (27,), (), 0),
    ("B", 28, "steel-chest", (30,), (), 0), ("B", 31, "electric-mining-drill", (32,), (), 1), ("A", 33, "iron-stick", (34,), (), 0), ("A", 36, CABLE, (36, 37), (), 0),
    ("B", 34, "medium-electric-pole", (35,), (34, 36), 0), ("B", 37, "small-electric-pole", (39,), (37, 38), 0),
    ("C", 0, "boiler", (2,), (0,), 0), ("C", 3, "oil-refinery", (3,), (), 1), ("C", 6, "steel-furnace", (6,), (), 1), ("C", 9, "steel-furnace", (9,), (), 1),
    ("C", 12, "chemical-plant", (12,), (), 0), ("C", 15, "pumpjack", (15,), (), 0), ("C", 18, "pipe-to-ground", (18,), (), 1), ("C", 21, "steam-engine", (21,), (), 0), ("C", 24, "offshore-pump", (24,), (), 0)]
WIDE = 40                 # columns of rows A and B
MAKERS = [(r, WIDE - 3 - c, i, tuple(WIDE - 1 - q for q in o), tuple(WIDE - 1 - q for q in t), m) if r != "C" else (r, c, i, o, t, m) for r, c, i, o, t, m in MAKERS]      # belts are at the end: they take all the gears that they can get
QUICK = "fast-transport-belt", "electric-mining-drill", "inserter"      # one maker is enough when fast arms feed it
FEED = {"iron-stick": 50, CABLE: 50}      # only parts for the next maker


def mall(limit=None):
    limit = limit or limits({}); b = BP("Mall: every building", [A1, "transport-belt"], "Makes every building the blueprints use, into chests that stop by themselves. Put wood in the marked chest for small poles.")

    def store(x, y, ix, iy, src, item, kind="inserter", **kw):
        """Chest at x, y filled by an arm that stops when the chest holds enough."""
        c = b.tile.get((x, y)) or b.add("iron-chest", x, y)
        i = b.ins(ix, iy, src, kind, **kw, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": item}, "constant": FEED.get(item, limit.get(item, 10)), "comparator": "<"}})
        b.wires.append([c["entity_number"], 1, i["entity_number"], 1])

    def cell(row, c, item, out, take, more):
        y, front, side, back, chest, arms = ROWS[row]; x = X + c; b.machine(A1, x + 1, y, item); away = N if side == S else S
        for q in take: b.ins(X + q, back, away, "fast-inserter" if item in QUICK else "inserter")
        for q in out: store(X + q, chest, X + q, back, side, item, "fast-inserter" if item == "fast-transport-belt" else "inserter")
        need = (CABLE, "wood") if item == "small-electric-pole" else USES[item]; need = [i for i in need if i in arms or i in (PIPE, BRICK)]
        kinds = list(dict.fromkeys(arms[i] for i in need if i in arms)); kinds += ((["inserter"] if item == "electric-mining-drill" else kinds[-1:]) * more if row != "C" else [])
        assert len(kinds) <= 3, (item, kinds)
        for q, k in zip((x, x + 2, x + 1), kinds): b.ins(q, front, side, "fast-inserter" if item in QUICK and k != LONG else k)      # five gears for each fast belt
        if row == "C" and any(i in (PIPE, BRICK) for i in need):
            free = [q for q in range(c, c + 3) if q not in out and q not in take]
            for q in free[:1 + more]: b.ins(X + q, back, S, LONG)

    # belts between the rows
    end = X + WIDE
    b.belt((X - 4, 0), (end, 0)); b.belt((X - 4, 1), (end, 1)); b.belt((-3, 14), (end, 14)); b.belt((end - 1, BACK), (X, BACK))
    for m in MAKERS: cell(*m)
    b.add("iron-chest", X + 1, 7)                               # wood for the small poles, by hand

    # gears: iron comes on a belt of its own, gears go on the free lane of the iron belt
    G0 = -27
    b.belt((-42, 7), (G0 + 22, 7))
    for x in range(G0, G0 + 24, 3):
        b.machine(A1, x, 10, GEAR)
        for q in (x - 1, x): b.ins(q, 8, N); b.ins(q, 12, N)
    b.belt((-37, 13), (-5, 13)); b.splitter(-4, 12, E); b.belt((-3, 13), (end + 2, 13), (end + 2, 28), (X + WIDE - 10, 28))      # what is left feeds the pipe makers
    # circuits: two cable makers beside each circuit maker, all on one belt of iron and copper
    for m in (-38, -27, -16):
        for x in (m + 1, m + 9):
            b.machine(A1, x, 17, CABLE); b.ins(x, 19, S); b.ins(x + 1, 19, S)
        b.machine(A1, m + 5, 17, GC); b.ins(m + 5, 19, S); b.ins(m + 6, 19, S); b.ins(m + 5, 15, S); b.ins(m + 6, 15, S)
        for y in (16, 17): b.ins(m + 3, y, W); b.ins(m + 7, y, E)
    b.belt((-39, 20), (-6, 20)); b.belt((-36, 14), (-5, 14)); b.splitter(-4, 14, E)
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
    b.belt((-42, 10), (-42, 10), last=E); b.splitter(-41, 10, E); b.belt((-42, 22), (-42, 22), last=E); b.splitter(-41, 22, E)
    nets = [((-40, 10), E, (-36, 12), S), ((-40, 11), E, (-38, 19), S), ((-40, 23), E, (-38, 21), N), ((-40, 22), E, (X - 4, 2), N),
            ((-3, 12), E, (X - 5, 0), E), ((-3, 15), E, (X - 5, 1), E), ((-8, 26), E, (-1, 15), N), ((-8, 28), E, (-3, 27), E), ((-8, 30), E, (-3, 29), E)]
    assert b.run(nets, (-42, -2, end + 2, 31), tries=60), ("no way for", b.fail)
    b.ends = {"gear iron": (-43, 7), "iron": (-43, 10), "copper": (-43, 22), "steel": (-9, 26), "stone": (-9, 28), "brick": (-9, 30)}; b.end = end + 3
    b.power("small-electric-pole"); b.powered = True
    return b


if __name__ == "__main__":
    import json, sys
    from collections import Counter
    b = mall(); print(len(b.ents), Counter(e["name"] for e in b.ents))
    if len(sys.argv) > 1: json.dump({"blueprint": {"entities": b.ents, "wires": b.wires}}, open(sys.argv[1], "w"))
