"""Goal-down optimiser, step 3: the library of block designs, each with its connections and rates.

Published blocks come from build.py; the small blocks for military, purple and yellow science are laid out by planner.py
and realize.py. The library takes about two minutes to build and is kept in goal-blocks.pkl next to the temporary files.
"""
import copy, functools, os, zlib, pickle, sys, tempfile
import base, build, planner as P, realize as Z
from bplib import *
from compose import Block
import math, random
from oil import *

A1, A2, A3 = "assembling-machine-1", "assembling-machine-2", "assembling-machine-3"
FLUID = {"acid": "acid", "lubricant": "lubricant", "water": "water", "crude": "crude"}
# assembler, targets a minute, items brought in from other blocks, rows to try, goal lanes, fluids
SMALL = {
    "military": (A2, {"military-science-pack": 60}, (), (2, 3, 4), [({"N": "military-science-pack"}, 8)], []),
    "lds": (A2, {"low-density-structure": 30}, (), (1, 2), [({"N": "low-density-structure"}, 4)], []),
    "processing": (A2, {"processing-unit": 20}, (), (2, 3, 4, 5), [({"N": "processing-unit"}, 8)], ["acid"]),
    "frames": (A2, {"flying-robot-frame": 20}, (), (2, 3, 4), [({"N": "flying-robot-frame"}, 8)], ["lubricant"]),
    "yellow": (A2, {"utility-science-pack": 60}, ("low-density-structure", "processing-unit", "flying-robot-frame"), (1, 2), [({"N": "utility-science-pack"}, 4)], []),
    "modules": (A2, {"productivity-module": 22}, (), (3, 4, 5), [({"N": "productivity-module"}, 4)], []),
    "furnaces": (A2, {"electric-furnace": 20}, (), (2, 3), [({"N": "electric-furnace"}, 4)], []),
    "rails": (A1, {"rail": 300}, (), (1, 2, 3), [({"N": "rail"}, 4)], []),
    "processing b": (A2, {"processing-unit": 17.5}, (), (2, 3, 4, 5), [({"N": "processing-unit"}, 8)], ["acid"]),      # the rocket a minute: 43 of each part, because modules in the silo add 16 %, and a little more
    "lds b": (A2, {"low-density-structure": 36}, (), (1, 2), [({"N": "low-density-structure"}, 4)], []),
    "purple": (A2, {"production-science-pack": 30}, ("rail", "productivity-module", "electric-furnace"), (1, 2), [({"N": "production-science-pack"}, 4)], []),
}


WHY = None      # a list here collects the broken rules of every trial


def small(name):
    """Cached _small(): a block is laid out again only when its definition changes."""
    f = os.path.join(tempfile.gettempdir(), "goal-small-%s-%08x.pkl" % (name, zlib.crc32(repr(SMALL[name]).encode())))
    if not os.path.exists(f):
        try: r = _small(name)
        except AssertionError as e: r = str(e)[:300]
        pickle.dump(r, open(f, "wb"))
    return pickle.load(open(f, "rb"))


def _small(name, evals=400, seeds=3):
    """Lay out one small block. Bounded by a number of trials, so it always gives the same block."""
    asm, targets, extra, rows, goals, fluids = SMALL[name]
    P.STAGES[name] = (asm, targets, tuple(targets)); P.EXTRA[name] = set(extra); ext = P.EXTERNAL | set(extra)
    gs, count, need = P.groups(name); found = []
    for R in rows:
        for k in range(seeds):
            rnd = random.Random(k); s = P.Layout(gs, ext, tuple(targets), R, rnd); c = s.score(); best = (c, s.copy()); n = evals * 100
            for i in range(n):
                T = 900 * (1 - i / n) ** 2 + 2; old = s.copy(); s.move()
                if rnd.random() < .3: s.move()
                d = s.score()
                if d <= c or rnd.random() < math.exp((c - d) / T): c = d
                else: s.restore(old)
                if c < best[0]: best = (c, s.copy())
            s.restore(best[1]); f = s.score(True); st = s.copy()
            if WHY is not None: WHY.append((f["total"], R, f["why"]))
            if not f["why"]: found.append((f["total"], dict(R=R, rows=st[0], side=[[i, j, v] for (i, j), v in st[1].items()], oside=list(st[2].items()), dir=st[3])))
    found.sort(key=lambda r: r[0]); keep = Z.load, Z.count_plans; Z.load = lambda stage, k=0: found[k][1]; Z.count_plans = lambda stage: len(found)
    try: r = Z.block(name, name, [next(iter(targets))], "", goals, fluids=fluids, tries=15, plans=min(len(found), 6))
    finally: Z.load, Z.count_plans = keep
    return real(name, r, need, targets)


def real(name, r, need, targets, margin=1.0):
    """Block from a realised plan."""
    total = {}
    base_ = lambda j: j.split("#")[0]
    for j in r.inputs: same = [q for q in r.inputs if base_(q) == base_(j)]; total[j] = need[base_(j)] * r.loads.get(j, 1) / sum(r.loads.get(q, 1) for q in same)      # several belts of an item share its rate
    ins = {j: ((x - 1, y), E, total[j] * margin) for j, (x, y) in r.inputs.items()}
    outs = {f"out{i}": ((x + 1, y), E, {}) for i, (x, y) in enumerate(r.exits)}
    if len(r.exits) == 1: outs["out0"][2].update(targets)
    b = r.b
    for e in b.ents:
        if e["name"] == A3: e["items"] = fill("speed-module", 4, 4)
    return Block(name, b, ins, outs, {f: [((x - 1, y), E)] for f, (x, y) in r.pipes.items()})


def smelter(n=24, furnace="stone-furnace", first=True):
    """One belt of smelting: ore from the west, plates leave east, coal passes from north to south through the whole stack."""
    b = build.smelter(n); b.power("small-electric-pole"); b.mirror()
    for e in b.ents:
        if e["name"] == "stone-furnace": e["name"] = furnace
    return b


@functools.lru_cache(None)
def smelter_block(item, n=24, furnace="stone-furnace", west=False):
    """west: ore comes straight from the edge of the map, so it is not an input for the router."""
    full = n / 24 * (2 if furnace == "steel-furnace" else 1)
    rate = {"steel-plate": 180, "stone-brick": 450}.get(item, 900) * full; ore = {"steel-plate": "iron-plate", "stone-brick": "stone"}.get(item, item.replace("plate", "ore"))
    b = smelter(n, furnace); x = -(2 * n + 6)
    if west: b.belt((x - 2, 4), (x, 4))
    bl = Block("smelter " + item, b, {} if west else {ore: ((x, 4), E, 900 * full)}, {"out": ((0, 5), E, {item: rate})}); bl.bp_size = n / 24
    bl.west = [(ore, (x - 2, 4))] if west else []
    return bl


def bootstrap(n=10):
    """The first base, small enough to reach everything with a few steps: burner drills that drop ore straight into stone furnaces,
    assemblers for the first parts, labs with red science, and belt makers. Fuel comes by hand; later its belts feed the mall.
    b.drills: [(ore, tile the ore drops on)]; b.order: {entity number: building step}."""
    b = BP("Bootstrap", ["burner-mining-drill"]); b.drills = []; b.order = {}; D = "burner-mining-drill"
    def at(k, e): b.order[e["entity_number"]] = k
    def smelt(x0, y0, n, item, steps, end):
        """n columns of two furnaces around one belt."""
        ore = item.replace("plate", "ore")
        for i in range(n):
            x = x0 + 2 * i; k = next(s for m, s in steps if i < m)
            for e in (b.add(D, x, y0, S), b.add("stone-furnace", x, y0 + 2), b.add("stone-furnace", x, y0 + 7), b.add(D, x, y0 + 9)): at(k, e)
            b.ins(x, y0 + 4, N); b.ins(x, y0 + 6, S); b.drills += [(ore, (x + 1, y0 + 2)), (ore, (x, y0 + 8))]
        b.belt((x0, y0 + 5), (end, y0 + 5)); b.poles += [(x0 + 4 * k + 1, y0 + 4) for k in range((n + 1) // 2)]
    b.poles = [(-1, y) for y in range(4, 29, 6)]; X = 2 * n; end = X + 15
    smelt(0, 0, n, "iron-plate", ((2, 1), (5, 4), (n, 6)), end); smelt(0, 12, n, "iron-plate", ((n, 9),), end); smelt(0, 24, 4, "copper-plate", ((1, 2), (4, 7)), end)
    for y, m, i, o in ((2, 4, S, 0), (8, 6, N, 10)):             # gears go straight into the belt assembler, belts into a chest
        for x in (X + 1, ):
            b.machine(A1, x + 1, y, "iron-gear-wheel"); b.machine(A1, x + 5, y, "transport-belt"); b.ins(x + 3, y, W); b.ins(x + 1, m, i); b.ins(x + 5, m, i)
            b.ins(x + 7, y, W); b.add("iron-chest", x + 8, y)
        b.poles += [(X + 4, m), (X + 8, m)]
    for i, r in enumerate(("iron-gear-wheel", "copper-cable", "electronic-circuit", "inserter", "iron-gear-wheel")):      # fed by hand at first; iron comes from the second belt later
        x = X + 2 + 3 * i; at(5 if i < 4 else 8, b.machine(A1, x, 14, r))
        if i != 1: b.ins(x, 16, S)
    at(5, b.machine(A1, X + 13, 9, "assembling-machine-1"))
    b.poles += [(X + 4, 16), (X + 10, 16), (X + 13, 11), (X + 13, 16)]
    for i in range(3):
        x = X + 2 + 5 * i; at(3 if not i else 8, b.add("lab", x, 20)); at(8, b.machine(A1, x, 24, "automation-science-pack")); at(8, b.ins(x, 22, S)); b.poles += [(x + 1, 22)]
    for i in range(4):                                          # stone drops onto its belt
        x = 11 + 2 * i
        for e, t in ((b.add(D, x, 31, S), (x + 1, 33)), (b.add(D, x, 34), (x, 33))): at(7, e); b.drills.append(("stone", t))
    b.belt((11, 33), (end, 33))
    b.poles = [p for p in dict.fromkeys(b.poles) if p not in b.tile]; b.power("small-electric-pole")
    out = lambda y, item, r: ((end + 1, y), E, {item: r})
    b.room = {(x, y) for x in range(9, 21) for y in range(22, 29)} - set(b.tile)      # for the assembler and the furnace that the game starts with; no belt may pass here
    return Block("bootstrap", b, {}, {"gear iron": out(5, "iron-plate", 60 * n // 2), "iron": out(17, "iron-plate", 60 * n // 2), "copper": out(29, "copper-plate", 120), "stone": out(33, "stone", 120)})


def hub(item, k, rate):
    """Joins k belts of one item into one, for products that no single source makes fast enough."""
    b = BP("hub", [item]); ins = {}
    for i in range(k - 1): b.splitter(4 * i + 1, 0, E); b.add("transport-belt", 4 * i, 1, E); [b.add("transport-belt", 4 * i + x, 0, E) for x in (2, 3, 4)]
    b.add("transport-belt", 0, 0, E)
    for i in range(k): ins[f"{item}#{i}"] = ((-1, 0), E, rate[i]) if not i else ((4 * i - 4, 2), N, rate[i])
    return Block("hub", b, ins, {"out": ((4 * k - 3, 0), E, {item: sum(rate)})})


def raw(item):
    b = BP(item, [item]); b.add("transport-belt", 0, 0, S)
    return Block("raw " + item, b, {}, {"out": ((0, 1), S, {item: 900})})


def labs(cols=5, head=True):
    """Labs for six packs: red+green and blue+military on the middle belts, purple+yellow on two outer belts."""
    b = BP("Labs", ["lab"]); X = 3 * cols
    b.belt((0, 0), (X - 1, 0)); b.belt((-5 if head else 0, 1), (X - 1, 1)); inner = ["automation-science-pack", "logistic-science-pack", "military-science-pack", "chemical-science-pack"]
    flt = lambda l: dict(use_filters=True, filters=[{"index": i + 1, "name": n, "quality": "normal", "comparator": "="} for i, n in enumerate(l)])
    outer = ["production-science-pack", "utility-science-pack", "space-science-pack"]
    for x in range(1, X, 3):
        b.ins(x - 1, -1, S); b.ins(x, -1, S, LONG); b.ins(x - 1, 2, N); b.ins(x, 2, N, LONG)
        for k in range(3):
            b.add("lab", x, -3 - 4 * k); b.add("lab", x, 4 + 4 * k)
            if k:
                b.ins(x, -1 - 4 * k, S, **flt(inner)); b.ins(x, 2 + 4 * k, N, **flt(inner)); b.ins(x - 1, -1 - 4 * k, N, **flt(outer)); b.ins(x - 1, 2 + 4 * k, S, **flt(outer))
        b.ins(x, -13, N); b.ins(x, 14, S)
    b.poles = [(x + 1, y) for x in range(1, X, 6) for y in (-13, -9, -5, -1, 2, 6, 10, 14)]
    if head:
        b.belt((-12, 15), (-10, 15)); b.splitter(-9, 14, E); b.belt((-8, 15), (X - 1, 15)); b.belt((-8, 14), (-8, -14), (X - 1, -14))
    else: b.belt((0, 15), (X - 1, 15)); b.belt((0, -14), (X - 1, -14))
    b.power("small-electric-pole")
    R = 2.0 * 6 * cols * 60 / 30 / 2
    ins = {"red+green": ((-1, 0), E, 120), "chemical-science-pack": ((-4, 0), S, 60), "military-science-pack": ((-4, 2), N, 60),
           "production-science-pack": ((-11, 14), S, 60), "utility-science-pack": ((-11, 16), N, 60)} if head else {}
    r = Block("labs", b, ins); r.late = {j: 4 if j in outer else 2 for j in ins if j != "red+green"}      # stage in which an input starts
    return r


def shut(b):
    """Keep pipes away from fluid ports that a recipe does not use: in the game lubricant came out of one into the acid pipe."""
    for t, l in b.ports.items(): b.ports[t] = [(into, n or "unused") for into, n in l]


def oil_main(advanced=True):
    """The published oil site with its two solids separated and an acid pipe to the outside."""
    import itertools
    for order in [build.OIL_ORDER, *itertools.permutations(build.OIL_ORDER)]:
        b = oil_site(advanced); b.port((23, 9), E, "acid"); shut(b)
        if b.route(list(order)): break
    else: raise AssertionError(b.fail)
    b.belt((-4, 1), (-4, 1), last=W); b.splitter(-5, 1, W); b.ents[-1].update(filter={"name": "sulfur", "quality": "normal", "comparator": "="}, output_priority="left")
    b.belt((27, 0), (22, 0)); b.power("medium-electric-pole")
    return Block("oil", b, {"coal": ((-4, 0), E, 106), "iron-plate": ((26, 1), N, 15), "copper-plate": ((26, -1), S, 15)},
                 {"plastic": ((-6, 1), W, {"plastic-bar": 212}), "sulfur": ((-6, 2), W, {"sulfur": 43}), "battery": ((22, 1), E, {"battery": 22})},
                 {"lubricant": [((24, 7), W)], "acid": [((24, 9), W)], "crude": [((23, 23), W)], "water": [((23, 25), W)]})


def oil_plastic(advanced=True, n=3, light=3):
    """Everything to petroleum, all of it to plastic."""
    def make(gap, dx, heavy):
        b = BP("Plastic", ["plastic-bar"]); y = 9 + gap; yr = y + 7 + gap
        b.belt((-3, 0), (3 * n - 2, 0)); b.belt((3 * n - 1, 1), (-3, 1))
        for i in range(n):
            x = 1 + 3 * i; b.machine(CH, x, 4, "plastic-bar", S, {0: "petroleum"}); b.ins(x - 1, 2, N, LONG); b.ins(x, 2, S, FAST)
        xs = [dx + 4 * k for k in range(light + 1)]; h = xs.pop(heavy)
        b.machine(CH, h, y, "heavy-oil-cracking", S, {0: "water", 1: "heavy", 2: "light"})
        for x in xs: b.machine(CH, x, y, "light-oil-cracking", S, {0: "water", 1: "light", 2: "petroleum"})
        for x in (2, 9, 16): b.machine(REF, x, yr, "advanced-oil-processing" if advanced else "basic-oil-processing", fluids={0: "water", 1: "crude", 2: "heavy", 3: "light", 4: "petroleum"})
        b.port((22, yr + 3), E, "crude"); b.port((22, yr + 5), E, "water"); shut(b); return b, yr
    b, yr = make(2, 6, 2); assert b.route(["crude", "water", "heavy", "light", "petroleum"], pad=(3, 3, 3, 0)), b.fail   # shortest of 250 random tries
    b.power("medium-electric-pole")
    return Block("plastic", b, {"coal": ((-4, 0), E, 175)}, {"plastic": ((-4, 1), W, {"plastic-bar": 351})}, {"crude": [((23, yr + 3), W)], "water": [((23, yr + 5), W)]})


def fuel_site():
    """The published rocket fuel site; coal and iron enter on one belt, one lane each."""
    b = build.fuel(); b.power("medium-electric-pole"); b.belt((-9, 0), (-4, 0))
    for e in b.ents:                                           # one plain plant cracks too little: light oil backs up, the refineries slow down and petroleum gas runs short
        if e.get("recipe") == "light-oil-cracking": e["items"] = fill("speed-module", 3, 4)
    return Block("fuel", b, {"coal": ((-8, -1), S, 60), "iron-plate": ((-8, 1), N, 2)}, {"plastic": ((-4, 1), W, {"plastic-bar": 100}), "fuel": ((36, 0), E, {"rocket-fuel": 12})},
                 {"lubricant": [((38, 7), W)], "acid": [((38, 9), W)], "crude": [((38, 23), W)], "water": [((38, 25), W)]})


def silo():
    """The rocket silo between two belts: structures and processing units to the west, rocket fuel to the east."""
    b = BP("Silo", ["rocket-silo"]); b.add("rocket-silo", 0, 0, items=fill("productivity-module", 4, 4)); b.belt((-6, 3), (-6, -3)); b.belt((6, -3), (6, 3))
    for x, y, d in ((-5, 0, W), (-5, 1, W), (5, 0, E)): b.ins(x, y, d, FAST)
    b.add("medium-electric-pole", -5, 2); b.add("medium-electric-pole", 5, 1)
    return Block("silo", b, {"silo parts": ((-6, 4), N, 20), "rocket-fuel": ((6, -4), S, 12)})


def advanced(pairs=7):
    """All advanced circuits: two rows that share the belt in the middle. Every cable machine stands between two circuit machines and hands them the cable directly."""
    b = BP("Advanced circuits", ["advanced-circuit"]); w = 11 * pairs; ins = {}
    for r, up in ((0, 1), (1, -1)):
        y = lambda k: k if not r else 14 - k                       # the second row is the first one upside down
        a, z = (N, S) if not r else (S, N)
        for k in range(pairs):
            x = 11 * k
            for c in (x + 1, x + 9):
                b.machine(A3, c, y(3), "advanced-circuit", items=fill("speed-module", 4, 4)); b.ins(c, y(1), a, "fast-inserter"); b.ins(c, y(5), a, "long-handed-inserter")
            b.machine(A2, x + 5, y(3), "copper-cable"); b.ins(x + 5, y(5), z, "fast-inserter")
            b.ins(x + 3, y(3), E, "fast-inserter"); b.ins(x + 7, y(3), W, "fast-inserter")
        b.belt((-1, y(0)), (w - 2, y(0))); b.belt((0, y(6)), (w - 5, y(6)))
        t = "" if not r else "#2"; ins["copper-plate" + t] = ((-1, y(6)), E, 90 * pairs)
        ins["electronic-circuit" + t] = ((-1, -1 if not r else 13), S, 90 * pairs); ins["plastic-bar" + t] = ((-1, 1 if not r else 15), N, 90 * pairs)
    b.belt((0, 7), (w, 7)); b.power("medium-electric-pole", {i[0] for i in ins.values()}); b.powered = True
    return Block("advanced", b, ins, {"out0": ((w + 1, 7), E, {"advanced-circuit": 45 * pairs * 2})})


def frames(n=5):
    """Flying robot frames in one strip: electric engines north, batteries south, each on the belt that the frame machines take from. Lubricant comes along the north edge, acid along the south edge."""
    b = BP("Robot frames", ["flying-robot-frame"]); w = 3 * n; F, L = "fast-inserter", "long-handed-inserter"
    def pipe(net, x, y): b.pipes[x, y] = (net, set(VEC)); b.add("pipe", x, y)
    for k in range(3):                                           # electric engines: engines and circuits from the north, past the pipe
        x = 1 + 5 * k; b.machine(A3, x, 2, "electric-engine-unit", items=fill("speed-module", 4, 4)); b.ins(x - 1, 0, N, F); b.ins(x, 4, N, L)
        for y, d in ((0, S), (-2, N)): b.pipes[x, y] = ("lubricant", {d}); b.add("pipe-to-ground", x, y, d)
        b.segs.append((False, (x, -2), (x, 0)))
    for x in range(-1, 12): pipe("lubricant", x, -3)
    b.belt((-1, -1), (w - 1, -1)); b.belt((0, 5), (w, 5)); b.belt((-1, 6), (w, 6)); b.belt((-2, 12), (w - 1, 12)); b.belt((-5, 13), (-4, 13)); b.ug((-3, 13), (0, 13), E); b.belt((1, 13), (w - 1, 13))
    for k in range(n): x = 1 + 3 * k; b.machine(A3, x, 9, "flying-robot-frame", items=fill("speed-module", 4, 4)); b.ins(x - 1, 7, N); b.ins(x, 7, S, L); b.ins(x, 11, S, F)
    for k in range(4): x = 1 + 4 * k; b.machine("chemical-plant", x, 16, "battery", S, items=fill("speed-module", 3, 4)); b.ins(x - 1, 14, N, F); b.ins(x, 14, S, L)
    for x in range(0, 16): pipe("acid", x, 18)
    b.ports, b.nets = {}, {}; b.power("medium-electric-pole"); b.powered = True; b.belt((-2, 6), (-2, 6), last=E)
    return Block("frames", b, {"electronic-circuit": ((-1, -2), S, 56), "engine-unit": ((-1, 0), N, 28), "steel-plate": ((-1, 5), S, 28), "electronic-circuit#2": ((-1, 13), N, 84), "iron-plate": ((-5, 12), S, 56), "copper-plate": ((-5, 14), N, 56)},
                 {"out0": ((w + 1, 5), E, {"flying-robot-frame": 28}), "engines": ((w + 1, 6), E, {"electric-engine-unit": 8})}, {"lubricant": [((-2, -3), E)], "acid": [((16, 18), W)]})


def module_chest(b, n=40):
    """A chest with productivity modules for the player beside the last module maker: the belt takes all others to purple science."""
    x, y = max((e["position"]["x"], e["position"]["y"]) for e in b.ents if e.get("recipe") == "productivity-module"); x += 2
    i = b.add("inserter", x - .5, y - .5, W, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": "productivity-module"}, "constant": n, "comparator": "<"}})
    c = b.add("iron-chest", x + .5, y - .5); p = b.add("medium-electric-pole", x + .5, y + 1.5); b.wires.append([c["entity_number"], 1, i["entity_number"], 1])
    q = min((e for e in b.ents if e["name"] == "medium-electric-pole" and e is not p), key=lambda e: (e["position"]["x"] - x - .5) ** 2 + (e["position"]["y"] - y - 1.5) ** 2); b.wires.append([q["entity_number"], 5, p["entity_number"], 5])
    return [i, c, p]


def beacon_shop(beacons=6, modules=24):
    """Beacons and speed modules for the silo and the oil plants, one machine for each part, into chests that stop when there are enough."""
    b = BP("Beacons and speed modules", ["beacon", "speed-module"]); m = lambda x, y, r: b.machine(A2, x, y, r)
    m(0, 0, "electronic-circuit"); m(0, 4, "advanced-circuit"); m(4, 2, "speed-module"); m(-4, 2, "beacon")
    for x, y in ((0, -4), (0, 8), (-4, -2)): m(x, y, "copper-cable")
    for x, y, d in ((0, -2, N), (0, 6, S), (-4, 0, N), (0, 2, N), (2, 1, W), (2, 3, W), (-2, 1, E), (-2, 3, E), (2, 0, E), (2, -4, E), (2, 5, E), (2, 8, E), (-4, -4, N), (-6, 2, W)): b.ins(x, y, d)
    b.belt((-7, -5), (-3, -5), (-3, -7), (3, -7), (3, 0)); b.belt((3, 11), (3, 5))
    for item, n, (cx, cy), (x, y, d) in (("beacon", beacons, (-4, 5), (-4, 4, N)), ("speed-module", modules, (7, 2), (6, 2, W))):
        c = b.add("iron-chest", cx, cy); i = b.ins(x, y, d, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": item}, "constant": n, "comparator": "<"}})
        b.wires.append([c["entity_number"], 1, i["entity_number"], 1])
    for x, y in ((2, 2), (-6, 1), (2, -3), (-5, -4), (2, 7), (6, 1), (-2, 2)): b.add("medium-electric-pole", x, y)
    b.link(); b.powered = True
    return Block("beacons", b, {"copper-plate": ((-7, -6), S, 60), "iron-plate": ((-7, -4), N, 40), "steel-plate": ((-7, 2), E, 4), "copper-plate#2": ((4, 11), W, 30), "plastic-bar": ((2, 11), E, 9)})


def fuel_boosted():
    """The fuel site with productivity modules where it makes plastic, which runs short, and rocket fuel, which runs short once the plastic is there."""
    r = copy.deepcopy(fuel_site()); r.name = "fuel+"; n = 0
    for e in r.bp.ents:
        if e.get("recipe") == "plastic-bar": e["items"] = fill("productivity-module", 3, 4); n += 1
        if e.get("recipe") == "rocket-fuel": e["items"] = fill("productivity-module", 2, 4)
    assert n; r.outs["plastic"][2]["plastic-bar"] = 112; return r


def fill(name, n, inventory):
    """Module requests of a building, as a blueprint keeps them."""
    return [{"id": {"name": name}, "items": {"in_inventory": [{"inventory": inventory, "stack": i} for i in range(n)]}}]


def silo_boost():
    """Six beacons around the silo and three more inputs. Four productivity modules and six beacons with speed modules make 1.1 rockets a minute:
    in the game the next rocket's parts are made while the last one takes off, so one silo is enough."""
    b = BP("Silo beacons", ["beacon"])
    for x in (-8, 8):
        for y in (-3, 0, 3): b.add("beacon", x, y, items=fill("speed-module", 2, 1))
    for x in (-3, 0, 3): b.add("transport-belt", x, -6, S); b.ins(x, -5, N, FAST)
    for x, y in ((-5, -2), (1, -5)): b.add("medium-electric-pole", x, y)
    b.powered = True
    return Block("silo+", b, {"processing-unit": ((-3, -7), S, 33.2), "low-density-structure": ((0, -7), S, 33.2), "rocket-fuel#2": ((3, -7), S, 33.2)})


BOILERS = 66          # a red belt of coal feeds this many; half of them run on a yellow one


def plant(boilers=198):
    """Steam power in rows: coal comes in on the east side, with boilers on both sides of its belt and two engines behind each. The row grows from east to west.
    units: pieces of the k-th boiler with its engines, in the order of building; base: pieces that come before them, by row."""
    b = BP("Power plant", ["steam-engine", "boiler"]); b.units, b.rows = [], []; cols = BOILERS // 2; b.pitch = 30
    take = lambda n: [e["entity_number"] for e in b.ents[n:]]
    P2 = "pipe-to-ground"; west, poles = [], []
    for r in range(math.ceil(boilers / BOILERS)):
        y = 30 * r; n = len(b.ents)
        if r:                                                    # water from the row above
            for q in (y - 27, y - 16): b.add(P2, 1, q, N)
            for q in (y - 17, y - 6): b.add(P2, 1, q, S)
            for q in (y - 5, y - 4, y - 3): b.add("pipe", 1, q)
            b.add("small-electric-pole", 2, y - 15)
        for q in (y - 2, y + 2): b.add("pipe", 1, q)
        b.add(P2, 1, y - 1, N); b.add(P2, 1, y + 1, S)
        for q in (y - 9, y - 5, y - 1, y + 5, y + 9): b.add("small-electric-pole", 2, q)
        base = take(n); units = []; belts = []
        for c in range(cols):
            x = -3 * c - 2                                       # the boiler covers x to x + 2
            n = len(b.ents); b.belt((x + 2 if c else 6, y), (x, y), last=W); belts.append(take(n))
            for up in (True, False):
                n = len(b.ents); v = -1 if up else 1; box = lambda a, z: [(x + i, y + v * j) for i in range(3) for j in range(a, z)]; d = N if up else S
                b.add("boiler", 0, 0, d, tiles=box(2, 4)); b.add("steam-engine", 0, 0, d, tiles=box(4, 9)); one = take(n); n = len(b.ents)
                b.add("pipe", x + 1, y + v * 9); b.add("steam-engine", 0, 0, d, tiles=box(10, 15)); two = take(n); n = len(b.ents)
                b.ins(x + 1, y + v, S if up else N); arm = take(n); n = len(b.ents)
                if c % 2 == 0: b.add("small-electric-pole", x - 1, y + v * 9) if c + 1 < cols else b.add("small-electric-pole", x, y + v * 9)
                if up and c % 2 == 0: b.add("small-electric-pole", x, y + 1)
                units.append(dict(one=one + take(n), two=two, arm=arm, col=c))
        b.rows.append(dict(base=base, belts=belts, units=units))
    b.powered = True; r = Block("power plant", b); r.west = [("coal", (6, 30 * i)) for i in range(len(b.rows))]; r.water = (2, -2)
    return r


def pad(cols=10):
    """Landing pad east of the labs; white science goes along both sides of them, on the outermost belts."""
    b = BP("Landing pad", ["cargo-landing-pad"]); X = 3 * cols; px, py = X + 4, -3
    b.add("cargo-landing-pad", px, py, request_filters={"sections": [{"index": 1, "filters": [{"index": 1, "name": "space-science-pack", "quality": "normal", "comparator": "=", "count": 1000}]}]})
    b.ins(px + 3, py - 1, S, FAST); b.belt((px + 3, py - 2), (px + 3, -15), (0, -15)); b.ins(px + 3, py + 8, N, FAST); b.belt((px + 3, py + 9), (px + 3, 16), (0, 16))
    for y in (py - 1, py + 8): b.add("small-electric-pole", px + 4, y)
    for x in range(1, X, 3): b.ins(x - 1, -13, N, LONG); b.ins(x - 1, 14, S, LONG)
    return Block("pad", b)


def ammo():
    return Block("ammo", _powered(build.ammo_starter()), {"iron-plate": ((-1, 0), E, 220)}, {"out": ((10, 6), E, {"firearm-magazine": 55})})


def _powered(b): b.power("small-electric-pole"); return b


def ring_entry():
    """Where yellow and red ammo join and enter the defence ring."""
    b = BP("Ring entry", ["firearm-magazine"]); b.splitter(0, 0, S); b.belt((0, 1), (0, 2), last=S)
    r = Block("ring entry", b, {"firearm-magazine": ((0, -1), S, 55), "piercing-rounds-magazine": ((1, -1), S, 15)}); r.late = {"piercing-rounds-magazine": 2}
    return r


def battery(n=2):
    b = BP("Batteries", ["battery"]); b.belt((-5, 0), (3 * n - 1, 0)); b.belt((0, 1), (3 * n - 1, 1))
    for i in range(n):
        x = 1 + 3 * i; b.machine(CH, x, 4, "battery", S, {0: "acid"}); b.ins(x - 1, 2, N, LONG); b.ins(x, 2, S)
    b.port((-1, 7), W, "acid"); shut(b); assert b.route(["acid"]), b.fail
    b.power("medium-electric-pole")
    return Block("battery", b, {"iron-plate": ((-4, -1), S, 22), "copper-plate": ((-4, 1), N, 22)}, {"out": ((3 * n, 1), E, {"battery": 11 * n})}, {"acid": [((-2, 7), E)]})


MORE = ((), ("stone-furnace", ">|", "assembling-machine-1", ">|", "pipe-to-ground", ">|", "electric-mining-drill", ">|", "|<", "underground-belt", "<", "transport-belt", ">", "fast-transport-belt", ">|"))      # extra machines of the mall; the south row, because the north one is longer


def mall(limit=None, more=MORE, makers=3):
    b = base.mall(limit or base.limits({}), more, makers); e = b.ends
    r = {"iron": ("iron-plate", 300), "gear iron": ("iron-plate#gears", 660), "copper": ("copper-plate", 60), "steel": ("steel-plate", 150), "stone": ("stone", 260), "coal": ("coal", 10)}
    return Block("mall", b, {j: (e[k], E, q) for k, (j, q) in r.items() if k in e})


def plain_chests(b):
    """Red chests need advanced circuits, which the mall does not have. Steel chests hold as much."""
    for e in b.ents:
        if e["name"] == "passive-provider-chest": e["name"] = "steel-chest"
    return b


def library(log=print, fresh=False):
    f = os.path.join(tempfile.gettempdir(), "goal-blocks.pkl")
    if os.path.exists(f) and not fresh: return pickle.load(open(f, "rb"))
    import multiprocessing as mp
    with mp.get_context("fork").Pool(4) as p: made = p.map(small, SMALL, chunksize=1)
    bad = [(k, m) for k, m in zip(SMALL, made) if isinstance(m, str)]; assert not bad, bad
    lib = dict(zip(SMALL, made))
    rg, bl = build.science_red_green(), build.science_blue()
    A, L = "automation-science-pack", "logistic-science-pack"
    lib["red-green"] = real("red-green", rg, P.groups("start")[2], {"red+green": 120}); lib["blue"] = real("blue", bl, P.groups("blue")[2], {"chemical-science-pack": 60})
    m = lib["modules"]; m.ins = {j: (t, d, r * 20 / 22) for j, (t, d, r) in m.ins.items()}      # built for 22 because its lanes are uneven, used for 20
    module_chest(m.bp); lib["modules"] = Block(m.name, m.bp, m.ins, m.outs, m.pipes)
    lib["oil"], lib["plastic"], lib["mall"] = oil_main(), oil_plastic(), mall()
    r = build.robot_factory(); lib["robots"] = real("robots", r, P.groups("robots")[2], {}); plain_chests(r.b)
    lib["robots"].outs["out0"][2]["military-science-pack"] = 60; lib["robots"].outs["out1"][2]["piercing-rounds-magazine"] = 15
    r = build.rocket_parts(); lib["rocket parts"] = real("rocket parts", r, P.groups("rocket")[2], {"silo parts": 20}); plain_chests(r.b)
    lib["fuel"], lib["silo"], lib["pad"], lib["ammo"], lib["ring entry"], lib["battery"] = fuel_site(), silo(), pad(), ammo(), ring_entry(), battery()
    lib["fuel+"] = fuel_boosted()
    lib["silo+"], lib["plant"], lib["beacons"] = silo_boost(), plant(), beacon_shop()
    lib["labs"], lib["labs+"] = labs(), labs(head=False)
    for j in ("coal", "stone", "iron-ore"): lib["raw:" + j] = raw(j)
    pickle.dump(lib, open(f, "wb"))
    return lib


if __name__ == "__main__":
    import time
    t = time.time(); lib = library(fresh="--fresh" in sys.argv)
    for k, v in lib.items(): print(f"{k:16} {v.w}x{v.h}", {a: round(c) for a, (_, _, c) in v.ins.items()}, "->", {a: c for a, (_, _, c) in v.outs.items()}, list(v.pipes))
    print(round(time.time() - t), "s")
