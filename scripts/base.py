"""Mall, 60/min science and the combined base."""
from bplib import *

BELT_OF = {"iron-plate": "P1", "iron-gear-wheel": "P1", "electronic-circuit": "P2", "pipe": "P2",
           "steel-plate": "Q1", "copper-plate": "Q1", "stone": "Q2", "stone-brick": "Q2"}
IRON, GEAR, GC, PIPE, STEEL, COPPER, STONE, BRICK = BELT_OF
USES = {  # ingredients taken from the belts
    "transport-belt": (IRON, GEAR), "underground-belt": (IRON,), "splitter": (IRON, GC), "lab": (GC, GEAR),
    "inserter": (IRON, GEAR, GC), "long-handed-inserter": (IRON, GEAR), "fast-inserter": (IRON, GC),
    "assembling-machine-1": (IRON, GEAR, GC), "assembling-machine-2": (STEEL, GEAR, GC), "stone-furnace": (STONE,), "boiler": (PIPE,),
    "copper-cable": (COPPER,), "small-electric-pole": (), "medium-electric-pole": (STEEL,), "iron-stick": (IRON,),
    "pipe-to-ground": (PIPE, IRON), "chemical-plant": (STEEL, GEAR, GC, PIPE), "oil-refinery": (STEEL, GEAR, GC, PIPE, BRICK),
    "storage-tank": (STEEL, IRON), "steel-chest": (STEEL,), "iron-chest": (IRON,), "electric-mining-drill": (IRON, GEAR, GC),
    "offshore-pump": (PIPE, GEAR), "pumpjack": (STEEL, GEAR, GC, PIPE), "steam-engine": (IRON, GEAR, PIPE),
    "gun-turret": (IRON, GEAR, COPPER), "stone-wall": (BRICK,), "steel-furnace": (STEEL, BRICK),
    "fast-transport-belt": (GEAR,), "fast-underground-belt": (GEAR,), "fast-splitter": (GEAR, GC)}
A1 = "assembling-machine-1"
STACK = {"transport-belt": 100, "fast-transport-belt": 100, "stone-wall": 100, "pipe": 100, "assembling-machine-1": 50, "assembling-machine-2": 50, "electric-mining-drill": 50,
         "lab": 10, "steam-engine": 10, "chemical-plant": 10, "oil-refinery": 10, "offshore-pump": 20, "pumpjack": 20}
# stock the mall keeps of buildings that no blueprint contains: ore fields, power, outposts
OUTSIDE = {"electric-mining-drill": 60, "steam-engine": 48, "boiler": 24, "offshore-pump": 3, "pumpjack": 28, "gun-turret": 10, "stone-wall": 100,
           "iron-chest": 30, "steel-chest": 5, "transport-belt": 600, "medium-electric-pole": 60, "small-electric-pole": 40, "pipe-to-ground": 60, "pipe": 100}


def limits(count):
    """How many of each building to keep in stock: what the base uses plus what is needed around it, rounded up to 5."""
    out = {}
    for k in list(USES) + ["pipe"]:
        n = count.get(k, 0) + OUTSIDE.get(k, 0)
        if n: out[k] = min(-(-n // 5) * 5, 32 * STACK.get(k, 50))
    return out


BUSY = "transport-belt", "fast-transport-belt", "underground-belt"      # made by the hundred


def mall(limit, more=((), ()), makers=1):
    """makers: groups that make gears and circuits for all the others. more: extra machines and links (see line()) for the north and the south row."""
    b = BP("Mall: every building", ["assembling-machine-1", "transport-belt"],
           "Makes every building the blueprints use, into chests that stop by themselves. Put wood in the marked chest for small poles.")
    #      y of each belt; the outer pair wraps around the east end so both rows reach all eight lanes
    ROW = {4: {"P1": 0, "P2": 1, "Q1": 7, "Q2": 8}, 11: {"P1": 15, "P2": 14, "Q1": 7, "Q2": 8}}
    asm = lambda x, y, r: b.machine(A1, x, y, r)

    def cell(x, y, r):
        """An assembler at centre x with one inserter per belt it needs."""
        asm(x, y, r)
        slot = {-1: x - 1, 1: x - 1}
        for k in dict.fromkeys(BELT_OF[i] for i in USES[r]):
            d = ROW[y][k] - y
            side = 1 if d > 0 else -1
            b.ins(slot[side], y + 2 * side, S if side > 0 else N, "inserter" if abs(d) == 3 else "long-handed-inserter")
            slot[side] += 1
        # one arm brings about 70 pieces a minute, too few for these three; both of their items come on one belt
        if extra and r in BUSY:
            for q in range(slot[side], x + 2): b.ins(q, y + 2 * side, S if side > 0 else N, "long-handed-inserter")

    def store(x, y, ix, iy, src, item, cap=9999, **kw):
        """Chest at x, y filled by an inserter that stops when the chest holds enough."""
        c = b.add("iron-chest", x, y)
        i = b.ins(ix, iy, src, **kw, control_behavior={"circuit_enabled": True, "circuit_condition": {
            "first_signal": {"name": item}, "constant": min(cap, limit.get(item, 10)), "comparator": "<"}})
        b.wires.append([c["entity_number"], 1, i["entity_number"], 1])

    # makers of the shared parts
    asm(1, -3, GEAR); asm(5, -3, GEAR); asm(9, -3, PIPE)
    extra = [13 + 4 * i for i in range(2 * (makers - 1))]
    for x in extra: asm(x, -3, GEAR)
    for x in (1, 5, *extra):
        y, d = (-5, N) if extra else (-1, S)                    # many gears need an iron belt of their own
        b.ins(x - 1, y, d); b.ins(x, y, d); b.ins(x + 1, -1, N)
    b.ins(8, -1, S); b.ins(9, -1, N, "long-handed-inserter")
    if extra:                                                   # more pipes too: long pipes need many
        for x in (extra[-1] + 4, extra[-1] + 8): asm(x, -3, PIPE); b.ins(x - 1, -5, N); b.ins(x, -1, N, "long-handed-inserter")
    for m in range(0, 12 * makers, 12):
        asm(m + 1, 4, "copper-cable"); asm(m + 5, 4, GC); asm(m + 9, 4, "copper-cable")
        for x in (m + 1, m + 9):
            b.ins(x, 6, S); b.ins(x + 1, 6, S)
        b.ins(m + 4, 2, N, "long-handed-inserter"); b.ins(m + 5, 2, S); b.ins(m + 6, 2, N, "long-handed-inserter")
        for y in (3, 4):
            b.ins(m + 3, y, W); b.ins(m + 7, y, E)

    def line(x, y, spec):
        """spec: machines and links from west to east. '>' = inserter, chest, inserter to the east; '<' = the same to the west;
        '>|' and '|<' = inserter and chest at an end."""
        for k, t in enumerate(spec):  # ">" chests hold the stock, "<" chests only feed the next assembler
            if t == ">":
                store(x + 1, y, x, y, W, spec[k - 1]); b.ins(x + 2, y, W)
                if extra and spec[k - 1] == "transport-belt": store(x + 1, y + 1, x, y + 1, W, spec[k - 1])      # an arm takes out only 50 a minute
                x += 3
            elif t == "<":
                store(x + 1, y, x + 2, y, E, spec[k + 1], cap=50); b.ins(x, y, E); x += 3
            elif t == ">|":
                store(x + 1, y, x, y, W, spec[k - 1]); x += 2
            elif t == "|<":
                store(x, y, x + 1, y, E, spec[k + 1]); x += 2
            elif t == "gap":
                x += 1
            else:
                cell(x + 1, y, t); x += 3
        return x

    x = line(12 * makers, 4, [*(["assembling-machine-1", ">", "assembling-machine-2", ">|"] if extra else []), "|<", *(["fast-underground-belt", "<"] if extra else []), "underground-belt", "<", "transport-belt", ">", "splitter", *([">", "fast-splitter"] if extra else []), ">|",
                     "|<", "long-handed-inserter", "<", "inserter", ">", "fast-inserter", ">|"])
    x = line(x, 4, ["electric-mining-drill", ">|", "steam-engine", ">|", "offshore-pump", ">|", "pipe-to-ground", ">|", "gun-turret", ">|", "iron-chest", ">|", *more[0]])
    store(x, 3, x, 2, N, PIPE, use_filters=True, filters=[{"index": 1, "name": PIPE, "quality": "normal", "comparator": "="}])  # loose pipes
    y = 11
    # the west end is first on the steel belt and last on the gear and circuit belts; with the steel furnaces last on the steel belt the player waited an hour for them
    x2 = line(0, y, [*(["steel-furnace", ">|"] if extra else ["assembling-machine-1", ">", "assembling-machine-2", ">|"]), "|<", "lab", "<", "transport-belt",
                     "stone-furnace", ">", "boiler", ">|", "stone-wall", ">|", "steel-chest", ">|", "storage-tank", ">|",
                     "chemical-plant", ">|", "oil-refinery", ">|", "pumpjack", ">|", *more[1]])
    # poles: wood chest and small poles, cable, medium poles, sticks
    b.add("iron-chest", x2, y - 1); b.ins(x2 + 1, y - 1, W); store(x2, y + 1, x2 + 1, y + 1, E, "small-electric-pole")
    cell(x2 + 3, y, "small-electric-pole"); b.ins(x2 + 5, y, E); cell(x2 + 7, y, "copper-cable"); b.ins(x2 + 9, y, W)
    cell(x2 + 11, y, "medium-electric-pole"); b.ins(x2 + 13, y - 1, E, "long-handed-inserter"); cell(x2 + 16, y, "iron-stick")
    store(x2 + 14, y + 1, x2 + 13, y + 1, W, "medium-electric-pole")
    end = max(x + 1, x2 + 18)
    # belts; the five inputs all start on the west edge
    b.belt((-22, -1), (-3, -1), last=S); b.belt((-4, 0), (end + 1, 0), (end + 1, 15), (0, 15)); b.belt((0, 1), (end, 1), (end, 14), (0, 14))
    b.belt((-22, 6), (-17, 6), last=S); b.belt((-22, 8), (-17, 8), last=N); b.belt((-17, 7), (end - 2, 7))
    b.belt((-22, 10), (-22, 10), last=E); b.splitter(-21, 10, E); b.belt((-20, 10), (-20, 9), (-14, 9), last=N); b.belt((-15, 8), (end - 2, 8))
    # bricks: a belt with one lane of stone and one of coal feeds three furnaces, or six for a whole base, whose refineries and steel furnaces need many
    b.belt((-20, 11), (-20, 12), (-17, 12), last=S); b.belt((-22, 14), (-17, 14), last=N); b.belt((-17, 13), (-3 if extra else -5, 13))
    for fx in range(-14, -2, 2) if extra else (-12, -9, -6):
        b.add("stone-furnace", fx, 10); q = fx + bool(extra); b.ins(q, 12, S); b.ins(q, 9, S)
    b.ends = {"iron": (-23, -1), "copper": (-23, 6), "steel": (-23, 8), "stone": (-23, 10), "coal": (-23, 14), **({"gear iron": (-23, -6)} if extra else {})}
    if extra: b.belt((-22, -6), (end + 3, -6), (end + 3, 5), (end + 2, 5), last=W)      # what the gears leave refills the iron lane for the south row
    b.end = end + 1
    b.power("small-electric-pole"); b.powered = True
    return b


def split(b, x, y, d=E):
    """Splitter at x, y (top-left); returns the two tiles behind it."""
    b.splitter(x, y, d)
    v = VEC[d]
    return [(x + v[0], y), (x + v[0], y + 1)] if d in (E, W) else [(x, y + v[1]), (x + 1, y + v[1])]


def must(ok, b):
    if not ok:
        raise SystemExit(f"{b.label}: no route for {b.fail}")


def science_60(red_green):
    """Two 30/min red and green blocks on one pair of input belts."""
    b = BP("Red and green science: 60/min", ["automation-science-pack", "logistic-science-pack"],
           "West side, top to bottom: iron, copper. Red and green leave on one belt on the east side.")
    b.paste(red_green, 0, 0, "a"); b.paste(red_green, 0, 15, "b")
    nets = []
    for y, off in ((7, -1), (10, 1)):
        b.belt((-13, y), (-13, y), last=E)
        for t, dy in zip(split(b, -12, y), (0, 15)):
            nets.append((t, E, (-5, off + dy), E))
    b.splitter(42, 8, E); b.belt((43, 8), (44, 8))
    nets += [((39, 1), E, (41, 8), E), ((39, 16), E, (41, 9), E)]
    must(b.run(nets, (-12, -6, 44, 23), 60), b)
    b.link("small-electric-pole"); b.powered = True
    b.ends = {"iron": (-14, 7), "copper": (-14, 10), "science": (45, 8)}
    return b


def blue_60(blue):
    b = BP("Blue science: 60/min", ["chemical-science-pack"],
           "West side, top to bottom: iron, copper, science out, coal, steel, water, crude oil.")
    b.paste(blue, 0, 0, "a"); b.paste(blue, 0, 33, "b")
    nets, X = [], -36
    for y, off in ((-18, -31), (-13, -29), (0, -20), (6, -8)):
        b.belt((X - 1, y), (X - 1, y), last=E)
        for t, dy in zip(split(b, X, y), (0, 33)):
            nets.append((t, E, (-24, off + dy), E))
    b.splitter(X, -7, W); b.belt((X - 1, -7), (X - 1, -7), last=W)
    nets += [((-24, -17), W, (X + 1, -7), W), ((-24, 16), W, (X + 1, -6), W)]
    b.keepout = {(x, y + dy) for x in (-24, -25, -26) for y in (-5, -3) for dy in (0, 33)} | {(X + i, y) for i in (-1, 0, 1) for y in (18, 21)}
    must(b.run(nets, (X, -31, -24, 34), 300), b)
    for net, off, y in (("water", -5, 18), ("crude", -3, 21)):
        b.nets[net] = [((-24, off + dy), E) for dy in (0, 33)]
        b.ports = {t: [q for q in l if q[1] != net] for t, l in b.ports.items()}
        for t, i in b.nets[net]: b.ports[t] = [(i, net)]
        b.port((X - 1, y), W, net)
    if b.route(["water", "crude"], pad=(0, 0)) is None and b.route(["crude", "water"], pad=(0, 0)) is None:
        raise SystemExit(f"blue: pipes {b.fail}")
    b.link(); b.powered = True
    b.ends = {"iron": (X - 2, -18), "copper": (X - 2, -13), "coal": (X - 2, 0), "steel": (X - 2, 6), "science": (X - 2, -7), "water": (X - 2, 18), "crude": (X - 2, 21)}
    return b


def combined(smelter, steel, red_green, labs, blue, robots, the_mall):
    """Smelting, science, mall and robots joined by belts. Raw resources come in from the west and south."""
    b = BP("Complete base: 60 science/min, 10 robots/min, mall", ["chemical-science-pack", "construction-robot", "assembling-machine-1"],
           "West side: ore and coal. South side: stone, water and crude oil. Everything in between is connected.")
    nets = []
    # --- modules
    for k in range(3):
        b.paste(smelter, 0, 11 * k, f"s{k}")
    b.paste(steel, 0, 34, "steel")
    rg = red_green.mirror(); b.paste(rg, 60, 54, "rg")                 # x 15..72, science leaves at x=14
    lab = labs.mirror()
    for k in range(3):
        b.paste(lab, 5, 52 + 10 * k, f"l{k}")                          # belts enter heading west at x=4
    BX, BY = 124, 31                                                   # blue: west edge at x=86
    b.paste(blue, BX, BY, "blue")
    ml = the_mall.mirror(); MX, MY = 62, 86; b.paste(ml, MX, MY, "mall")   # inputs on its east edge
    RX, RY = 112, 90; b.paste(robots, RX, RY, "rf")
    mall_in = {k: ((MX - x - 1, MY + y), W) for k, (x, y) in the_mall.ends.items()}
    blue_at = lambda k: (BX + blue.ends[k][0], BY + blue.ends[k][1])
    rf = {"steel": (RX - 10, RY - 3), "iron": (RX - 10, RY - 1), "copper": (RX - 10, RY + 1), "coal": (RX - 10, RY + 10)}
    rg_at = lambda k: (60 - rg_ends[k][0] - 1, 54 + rg_ends[k][1])
    rg_ends = red_green.ends

    # --- west: ore straight in, coal down a line of splitters
    for y in (4, 15, 26):
        b.belt((-17, y), (-17, y), last=E); nets.append(((-16, y), E, (-8, y), E))
    b.belt((-14, -3), (-14, -2), last=S)
    west, line = [], (-14, -1)
    for y, sink in ((0, 6), (11, 17), (22, 28), (34, 40)):
        b.splitter(-14, y, S)
        if line[1] < y: b.belt(line, (-14, y - 1), last=S)
        west.append(((-13, y + 1), S, (-8, sink), E)); line = (-14, y + 1)
    # --- plates leave the smelters at x=60; splitters hand out the branches
    def fan(x, y, n):
        """n outputs in a row: n-1 splitters one behind the other."""
        out = []
        for i in range(n - 1):
            a, c = split(b, x + 2 * i, y)
            out.append(c)
            if i < n - 2: b.belt(a, a, last=E)
        return [a] + out
    def feed(y, n):
        nets.append(((60, y), E, (62, y), E)) if False else b.belt((60, y), (62, y))
        return fan(63, y, n)
    down = {}
    i1, i2 = feed(5, 2)
    nets += [(i1, E, blue_at("iron"), E), (i2, E, rg_at("iron"), W)]
    i1, i2 = feed(16, 2); down["iron"] = i1
    back = (i2, E, (-8, 38), E)
    c1, c2, c3 = feed(27, 3)
    nets += [(c1, E, blue_at("copper"), E), (c2, E, rg_at("copper"), W)]; down["copper"] = c3
    s1, s2 = feed(39, 2)
    nets.append((s1, E, blue_at("steel"), E)); down["steel"] = s2
    b.belt((62, 46), (62, 46), last=E); k1, k2 = fan(63, 46, 2)
    coal_east = (line, S, (61, 46), E)
    nets.append((k1, E, blue_at("coal"), E)); down["coal"] = k2
    # --- the mall and the robot factory share four belts, split just before them
    for i, k in enumerate(("steel", "iron", "copper", "coal")):
        x, y = 95, RY - 6 + 4 * i
        b.belt((x - 1, y), (x - 1, y), last=E); a, c = split(b, x, y)
        nets += [(down[k], E, (x - 2, y), E), (a, E, rf[k], E), (c, E, mall_in[k][0], W)]
    b.belt((90, 112), (90, 111), last=N); nets.append(((90, 110), N, mall_in["stone"][0], W))
    # --- science to the labs
    r0 = rg_at("science"); b.splitter(12, r0[1], W)
    nets.append((r0, W, (13, r0[1]), W))
    a, c = (11, r0[1]), (11, r0[1] + 1)
    b.splitter(9, 56, W); nets += [(a, W, (10, 56), W), (c, W, (5, 72), W), ((8, 56), W, (5, 52), W), ((8, 57), W, (5, 62), W)]
    b.splitter(12, 48, W); nets += [(blue_at("science"), W, (13, 48), W)]
    b.splitter(9, 50, W); nets += [((11, 48), W, (10, 50), W), ((11, 49), W, (5, 73), W), ((8, 50), W, (5, 53), W), ((8, 51), W, (5, 63), W)]
    X1, Y1 = max(t[0] for t in b.tile) + 2, max(t[1] for t in b.tile) + 2
    pipes = {n: [(blue_at(n), E), ((RX + dx, RY + 14), N)] for n, dx in (("water", 65), ("crude", 67))}
    b.keepout = {(x - i, y) for l in pipes.values() for (x, y), d in l if d == E for i in range(3)}
    b.keepout |= {(x, y + i) for l in pipes.values() for (x, y), d in l if d == N for i in range(3)}
    must(b.run(west + nets + [back, coal_east], (-18, -4, X1, Y1), 40), b)
    # --- one pipe each for water and crude oil, from the south edge to blue science and the robot factory
    b.nets = {}
    for (net, ts), x in zip(pipes.items(), (100, 102)):
        b.ports = {q: [z for z in l if z[1] != net] for q, l in b.ports.items()}
        for q, i in ts: b.port(q, i, net)
        b.port((x, Y1), S, net)
    if b.route(["water", "crude"], pad=(2, 2)) is None and b.route(["crude", "water"], pad=(2, 2)) is None:
        raise SystemExit(f"base: pipes {b.fail}")
    b.link(); b.powered = True
    return b
