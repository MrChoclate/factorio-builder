"""The whole Nauvis base in stages. Every piece carries the stage that adds it, and stage k is published as everything up to k,
so pasting a later stage over an earlier one only adds pieces or changes recipes."""
from bplib import *

FIRST, ROBOTS = 1, 2
# --- choices that are easy to change: where each block stands (offset of its own origin)
AT = {"brick": (0, 0), "iron3": (0, 21), "iron2": (0, 42), "steel": (0, 68), "iron1": (0, 89), "copper": (0, 110),
      "oil": (58, 2), "robots": (110, 0), "science-red-green": (67, 52), "science-blue": (67, 72), "mall": (75, 110), "labs": (142, 60), "ammo": (32, 126)}
STAGE = {"brick": 2, "iron3": 2, "iron2": 2, "oil": 2, "robots": 2, "science-blue": 2}   # the rest is stage 1
WEST, TRUNK, NORTH = -20, -14, -4           # where ore belts start, the coal line, where the pipes start
RING_AT = (56, 137)                         # tile where the ammo belt reaches the ring
RING = (-23, -7, 162, 138)                  # west, north, east and south line of the ammo belt that circles the base
TURRET_EVERY, WALL_LAYERS, DOOR = 8, 1, 4   # tiles between turrets, thickness of the wall, width of the way out in the middle of each side
WALLED = 9                                  # tag of the ring, a separate blueprint


def base(parts, tries=40):
    """parts: finished blocks by name; blocks laid out by realize.py come as Real objects."""
    b = BP("Nauvis base", ["automation-science-pack", "logistic-science-pack"], "")
    for k, (x, y) in AT.items():
        p = parts["smelter" if k in ("brick", "iron3", "iron2", "steel", "iron1", "copper") else k]
        b.tag = STAGE.get(k, FIRST); b.paste(getattr(p, "b", p), x, y, k)
    nets = []
    def net(a, da, z, dz, s): nets.append((a, da, z, dz, s))
    def into(k, item):
        """Tile just west of a block's input belt."""
        x, y = parts[k].inputs[item] if hasattr(parts[k], "inputs") else parts[k].ends[item]
        return AT[k][0] + x - (1 if hasattr(parts[k], "inputs") else 0), AT[k][1] + y
    def feed(start, d, k, item, s): net(start, d, into(k, item), E, s)
    def out(k, n):
        x, y = parts[k].exits[n]
        return AT[k][0] + x + 1, AT[k][1] + y
    def belt(x, y, d, s): b.tag = s; b.add("transport-belt", x, y, d)
    def split(x, y, d, s): b.tag = s; b.splitter(x, y, d)

    # --- ore and stone from the west
    for k, s in (("copper", 1), ("iron1", 1), ("iron2", 2), ("iron3", 2)):
        y = AT[k][1] + 9; belt(WEST, y, E, s); net((WEST + 1, y), E, (-8, y), E, s)
    belt(WEST, 136, E, 1); split(WEST + 1, 136, E, 1)
    feed((WEST + 2, 137), E, "mall", "stone", 1)
    net((WEST + 2, 136), E, (-8, AT["brick"][1] + 9), E, 2)
    # --- one coal line going north; every smelter takes a branch
    belt(WEST, 133, E, 1); net((WEST + 1, 133), E, (TRUNK, 132), N, 1)
    stops = [(131, "mall", 1)] + [(AT[k][1] + 14, k, s) for k, s in (("copper", 1), ("iron1", 1), ("steel", 1), ("iron2", 2), ("iron3", 2), ("brick", 2))]
    for i, (y, k, s) in enumerate(stops):
        split(TRUNK, y, N, s)
        if k == "mall": feed((TRUNK + 1, y - 1), N, "mall", "coal", 1)
        else: net((TRUNK + 1, y - 1), N, (-8, AT[k][1] + 11), E, s)
        if i + 1 < len(stops):
            for yy in range(y - 1, stops[i + 1][0], -1): belt(TRUNK, yy, N, stops[i + 1][2])
    y = stops[-1][0] - 1
    split(TRUNK, y - 1, N, 2); belt(TRUNK, y, N, 2)
    net((TRUNK, y - 2), N, (AT["oil"][0] - 4, AT["oil"][1]), E, 2); feed((TRUNK + 1, y - 2), N, "robots", "coal", 2)
    # --- plates leave the smelters at x = 26; splitters with free exits are the places where later stages connect
    def fan(k, n, s, x=27):
        """n branches going east; the last n - used stay empty until a later stage uses them."""
        y = AT[k][1] + 10; starts = []; belt(26, y, E, s)
        for i in range(n - 1):
            split(x, y, E, s); starts.append((x + 1, y + 1)); x += 1
            if i < n - 2:
                for _ in range(2):
                    belt(x, y, E, s); x += 1
        return starts + [(x, y)]
    c = fan("copper", 6, 1)
    feed(c[0], E, "mall", "copper", 1); feed(c[1], E, "science-red-green", "copper-plate", 1)
    feed(c[2], E, "science-blue", "copper-plate", 2); feed(c[3], E, "robots", "copper-plate", 2)
    i = fan("iron1", 4, 1)
    feed(i[0], E, "science-red-green", "iron-plate", 1); feed(i[1], E, "mall", "iron", 1)
    net(i[2], E, (AT["ammo"][0] - 1, AT["ammo"][1]), E, 1)
    sy = AT["steel"][1] + 9                                     # steel smelter: iron from iron1 now, from iron2 and iron3 later
    split(-10, sy - 1, E, 1); belt(-9, sy, E, 1); belt(-8, sy, E, 1)
    net(i[3], E, (-11, sy), E, 1)
    st = fan("steel", 4, 1)
    feed(st[0], E, "mall", "steel", 1); feed(st[1], E, "science-blue", "steel-plate", 2); feed(st[2], E, "robots", "steel-plate", 2)
    # iron2 and iron3 are joined, then shared by blue science, robots, the oil site and steel
    split(30, 41, E, 2)
    for k, y in (("iron3", 41), ("iron2", 42)): net((26, AT[k][1] + 10), E, (29, y), E, 2)
    belt(31, 41, E, 2); belt(31, 42, E, 2); split(32, 40, E, 2); b.ents[-1]["output_priority"] = "left"      # science and robots first, steel gets the rest
    split(32, 42, E, 2); b.ents[-1]["output_priority"] = "right"
    feed((33, 40), E, "science-blue", "iron-plate", 2)
    belt(33, 41, E, 2); belt(33, 42, E, 2); belt(33, 43, E, 2); split(34, 41, E, 2); split(34, 43, E, 2)
    net((35, 41), E, (-11, sy - 1), E, 2); feed((35, 43), E, "robots", "iron-plate", 2)
    ox, oy = AT["oil"]
    # iron and copper share one belt into the east side of the oil site: iron on the south lane, copper on the north lane
    belt(ox + 24, oy, W, 2); belt(ox + 23, oy, W, 2); belt(ox + 22, oy, W, 2)
    net((35, 44), E, (ox + 23, oy + 1), N, 2); net(c[4], E, (ox + 23, oy - 1), S, 2)
    feed((26, AT["brick"][1] + 10), E, "robots", "stone-brick", 2)
    # --- oil products: the west belt carries plastic and sulfur, a filter separates them
    b.tag = 2; x, y = ox - 4, oy + 1; belt(x, y, W, 2)
    b.splitter(x - 1, y, W); b.ents[-1].update(filter={"name": "sulfur", "quality": "normal", "comparator": "="}, output_priority="left")   # left of west = south
    feed((x - 2, y + 1), W, "science-blue", "sulfur", 2)
    belt(x - 2, y, W, 2); split(x - 3, y - 1, W, 2)
    feed((x - 4, y - 1), W, "robots", "plastic-bar", 2); feed((x - 4, y), W, "science-blue", "plastic-bar", 2)
    feed((ox + 22, oy + 1), E, "robots", "battery", 2)
    # --- science to the labs
    lx, ly = AT["labs"]
    net(out("science-red-green", 0), E, (lx - 1, ly), E, 1)
    for x in (lx - 5, lx - 4, lx - 3, lx - 2, lx - 1): belt(x, ly + 1, E, 2)
    net(out("science-blue", 0), E, (lx - 4, ly + 2), N, 2); net(out("robots", 0), E, (lx - 4, ly), S, 2)
    # --- ammo to the ring: yellow at first, red joins on the other side of the splitter
    rx, ry = RING_AT
    split(rx, ry - 2, S, 1); belt(rx, ry - 1, S, 1); belt(rx, ry, S, 1)
    net((AT["ammo"][0] + 10, AT["ammo"][1] + 6), E, (rx, ry - 3), S, 1); net(out("robots", 1), E, (rx + 1, ry - 3), S, 2)
    # --- pipes first, belts pass under them
    b.tag = 2; b.nets, b.ports = {}, {}
    b.pipes = {t: ("lubricant" if n in ("oil:lubricant", "robots:lubricant") else n, o) for t, (n, o) in b.pipes.items()}
    rp = parts["robots"].pipes["lubricant"]
    for n, ts in {"lubricant": [((ox + 24, oy + 7), W), ((AT["robots"][0] + rp[0] - 1, AT["robots"][1] + rp[1]), E)],
                  "crude": [((ox + 23, oy + 23), W)], "water": [((ox + 23, oy + 25), W)]}.items():
        for t, d in ts: b.port(t, d, n)
    b.port((ox + 27, NORTH), N, "crude"); b.port((ox + 30, NORTH), N, "water")
    assert b.route(["lubricant", "crude", "water"], pad=(0, 0, 0, 6)), ("pipes", b.fail)
    X = max(t[0] for t in b.tile) + 4
    assert b.run(nets, (WEST, NORTH - 1, X, RING_AT[1]), tries), ("belts", b.fail)
    b.tag = 1; b.link(only=lambda e: e["_s"] == 1); b.tag = 2; b.link(); b.tag = None
    b.powered = True
    b.inputs = {"iron-ore": [(WEST, AT[k][1] + 9) for k in ("iron1", "iron2", "iron3")], "copper-ore": [(WEST, AT["copper"][1] + 9)], "stone": [(WEST, 136)], "coal": [(WEST, 133)]}
    b.pipes_in = {"crude-oil": (ox + 27, NORTH - 1), "water": (ox + 30, NORTH - 1)}
    ring(b)
    return b


def ring(b):
    """Ammo belt, turrets and wall around the base; everything that enters the base passes underneath."""
    x0, y0, x1, y1 = RING; b.tag = WALLED
    rx = RING_AT[0]
    b.belt((rx, y1), (x0, y1), (x0, y0), (x1, y0), (x1, y1), (rx + 2, y1))       # clockwise, ends next to its start
    poles, w = [], WALL_LAYERS
    for side, (a, z) in {"n": (x0, x1), "s": (x0, x1), "w": (y0, y1), "e": (y0, y1)}.items():
        # u runs along the side, v is the distance out from the ammo belt
        at = {"n": lambda u, v: (u, y0 - v), "s": lambda u, v: (u, y1 + v), "w": lambda u, v: (x0 - v, u), "e": lambda u, v: (x1 + v, u)}[side]
        inward = {"n": S, "s": N, "w": E, "e": W}[side]
        n = round((z - a - 4) / TURRET_EVERY); mid = (a + z) // 2
        for i in range(n + 1):
            u = a + 2 + round(i * (z - a - 5) / n)
            c = [at(u, 2), at(u + 1, 3)]
            b.add("gun-turret", min(q[0] for q in c), min(q[1] for q in c)); b.ins(*at(u, 1), inward); poles.append(at(u + 2, 1))
        for v in range(6, 6 + w):
            for u in range(a - v, z + v + 1):
                if not mid <= u < mid + DOOR and at(u, v) not in b.tile: b.add("stone-wall", *at(u, v))
    for p in poles: b.add("small-electric-pole", *p)
    out = x0 - 6 - w                                                             # first tile outside the wall
    b.outer = {}
    for j, l in b.inputs.items():
        for (x, y) in l:
            b.add("transport-belt", out - 1, y, E); b.ug((out, y), (x0 - 5, y), E); b.ug((x0 - 4, y), (x0 + 1, y), E); b.belt((x0 + 2, y), (x - 1, y), last=E)
            b.outer.setdefault(j, []).append((out - 1, y))
    b.outer_pipes = {}
    for f, (x, y) in b.pipes_in.items():
        b.add("pipe-to-ground", x, y, S); b.add("pipe-to-ground", x, y - 10, N); b.outer_pipes[f] = (x, y - 11)
    b.link("small-electric-pole", only=lambda e: e["_s"] in (FIRST, WALLED)); b.tag = None


ORIGIN = (-64, -32)   # base tile that sits on a corner of the map's 32-tile grid; keep it, or stages no longer line up
IDS = {"base-1-first-hours": 1, "base-ring": WALLED, "base-2-robots": 2, "base-3-advanced-oil": 3}
LABEL = {"base-1-first-hours": "Base 1: first hours", "base-ring": "Base: defence ring", "base-2-robots": "Base 2: robots", "base-3-advanced-oil": "Base 3: advanced oil"}


def stages(b):
    """One blueprint per stage plus what the test needs to connect."""
    out, ports, walled = {}, [], False
    for id, k in IDS.items():
        s = b.stage(k, LABEL[id], only=k == WALLED)
        if k == 2:                             # the oil site starts on basic processing and switches recipe in the next stage
            for e in s.ents:
                if e.get("recipe") == "advanced-oil-processing": e["recipe"] = "basic-oil-processing"
        s.grid, s.origin, s.absolute = (32, 32), ORIGIN, True
        out[id] = s; walled = walled or k == WALLED
        have = [[j, *(q if walled else t)] for j, l in b.inputs.items() for t, q in zip(l, b.outer[j]) if walled or t in s.tile]
        fl = b.outer_pipes if walled else b.pipes_in
        ports.append({"id": id, "belts": have, "sinks": [], "fluids": [[f, *t] for f, t in fl.items()] if k > 1 else [], "packs": 4 if k in (2, 3) else 2})
    return out, {"stages": ports, "dx": -ORIGIN[0], "dy": -ORIGIN[1]}
