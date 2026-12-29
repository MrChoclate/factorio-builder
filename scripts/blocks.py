"""Goal-down optimiser, step 3: the library of block designs, each with its connections and rates.

Published blocks come from build.py; the small blocks for military, purple and yellow science are laid out by planner.py
and realize.py. The library takes about two minutes to build and is kept in goal-blocks.pkl next to the temporary files.
"""
import copy, functools, os, zlib, pickle, sys, tempfile
import base, build, hub as the_hub, mall as the_mall, mallgen, nauvis, planner as P, realize as Z
from bplib import *
POLE = "small-electric-pole"      # wood costs nothing; medium poles need steel and copper
from compose import Block
import math, random
from collections import defaultdict
from oil import *

A1, A2, A3 = "assembling-machine-1", "assembling-machine-2", "assembling-machine-3"
FLUID = {"acid": "acid", "lubricant": "lubricant", "water": "water", "crude": "crude"}
# assembler, targets a minute, items brought in from other blocks, rows to try, goal lanes, fluids
GREEN, RED_C = "electronic-circuit", "advanced-circuit"
SMALL = {
    "circuits": (A2, {GREEN: 635}, (), (1, 2, 3), [({"N": GREEN, "S": GREEN}, 8)], []),      # one site for all of them would need more copper than a red belt carries
    "robots": (A2, {"construction-robot": 5, "logistic-robot": 5, mallgen.add("roboport"): .15}, (GREEN, RED_C, "flying-robot-frame"), (1, 2), [], []),
    "purple": (A2, {"production-science-pack": 60}, (GREEN, RED_C), (3, 4, 5, 6), [({"N": "production-science-pack"}, 8)], []),
    "processing": (A2, {"processing-unit": 88}, (RED_C,), (4, 5, 6, 7), [({"N": "processing-unit"}, 8)], ["acid"]),
    "lds": (A2, {"low-density-structure": 106}, (), (1, 2), [({"N": "low-density-structure"}, 4)], []),
    "yellow": (A2, {"utility-science-pack": 60}, ("low-density-structure", "processing-unit", "flying-robot-frame"), (1, 2), [({"N": "utility-science-pack"}, 4)], []),
    "space": (A2, {"rocket-silo": .05, "cargo-landing-pad": .02, "space-platform-starter-pack": .02}, ("low-density-structure", "processing-unit", "electric-engine-unit"), (2, 3, 4), [], ["water"]),
}
SMALL.update(mallgen.small())
P.KIND.update({(k, j): A3 for k, j in (("processing", "processing-unit"), ("lds", "low-density-structure"), ("yellow", "utility-science-pack"))})      # these come after purple science, when the fastest assemblers exist
P.RED |= {"circuits", "processing", "lds", "purple"}
P.SPREAD.update({"processing": 130, "purple": 130, "space": 130}); P.CIRCUIT_SPARE["processing"] = 1.05; P.KIND["robots", "roboport"] = A2

EAST2 = bool(os.environ.get("EAST2"))
WHY = None      # a list here collects the broken rules of every trial


def small(name):
    """Cached _small(): a block is laid out again only when its definition changes."""
    f = os.path.join(tempfile.gettempdir(), "goal-small-%s-%08x.pkl" % (name, zlib.crc32(repr(SMALL[name]).encode())))
    if not os.path.exists(f):
        try: r = _small(name)
        except AssertionError as e: r = str(e)[:300]
        pickle.dump(r, open(f, "wb"))
    return pickle.load(open(f, "rb"))


def _small(name, evals=400, seeds=4):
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
    try: r = Z.block(name, name, [next(iter(targets))], "", goals, pole=POLE, fluids=fluids, tries=15, plans=min(len(found), 12 if name in mallgen.BLOCKS else 6))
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
    if west and item == "steel-plate": b.belt((0, 11), (x - 2, 11), (x - 2, 4), (x, 4))      # in line with the others: its plates come from the base, on a belt below the column to the side where the others get their ore
    elif west: b.belt((x - 2, 4), (x, 4))
    inside = west and item == "steel-plate"
    bl = Block("smelter " + item, b, {ore: ((1, 11), W, 900 * full)} if inside else {} if west else {ore: ((x, 4), E, 900 * full)}, {"out": ((0, 5), E, {item: rate})}); bl.bp_size = n / 24
    bl.west = [(ore, (x - 2, 4))] if west and not inside else []
    return bl


def bootstrap(n=10):
    """The first base, small enough to reach everything with a few steps: burner drills that drop ore straight into stone furnaces,
    assemblers for the first parts, labs with red science, and belt makers. Fuel comes by hand; no belt leaves it: the player collects its plates and parts.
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
        b.belt((x0, y0 + 5), (end, y0 + 5)); b.poles += [(x0 + 4 * k + 3, y0 + 4) for k in range((n + 1) // 2)]
    b.poles = [(-1, y) for y in range(4, 29, 6)]; X = 2 * n; end = X + 15
    smelt(0, 0, n, "iron-plate", ((2, 1), (5, 4), (n, 6)), end); smelt(0, 12, n, "iron-plate", ((n, 9),), end); smelt(0, 24, 4, "copper-plate", ((1, 2), (4, 7)), X + 5)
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
    b.belt((11, 33), (X, 33))
    n0 = len(b.ents); z = X + 19; b.belt((end + 1, 17), (z, 17), (z, 35), (X + 2, 35))      # circuits and inserters hold up the first hour: made between the copper belt and the second iron belt, nothing carried by hand
    for k, (x, r) in enumerate(((X + 4, "copper-cable"), (X + 8, "electronic-circuit"), (X + 12, "inserter"), (X + 16, "iron-gear-wheel"))):
        b.machine(A1, x, 32, r)
        if k: b.ins(x, 34, S); b.ins(x, 30, S); b.add("iron-chest", x, 29); b.ins(x - 2, 32, W if k < 3 else E); b.poles.append((x - 2, 30))
        else: b.ins(x, 30, N)
        b.poles += [(x + 2, 34)]
    b.poles.append((X + 6, 27))
    for e in b.ents[n0:]: at(9, e)
    for x, r in ((X + 2, "iron-gear-wheel"), (X + 6, "pipe"), (X + 14, "iron-gear-wheel")):      # in the mall the pipe makers stand last on the iron belt and get nothing for the first two hours
        b.machine(A1, x, 38, r); b.ins(x, 36, N); b.ins(x, 40, N); b.add("iron-chest", x, 41); b.poles += [(x + 2, 36), (x + 2, 40)]
    b.machine(A1, X + 10, 38, "logistic-science-pack")          # fed by hand, so that the spare assembler can make parts
    # it stands outside the ammo ring, where the ore is: the player carries what it makes; only a power line passes the wall
    w = nauvis.WALL_LAYERS; b.ring = R = end + 8 + w
    b.poles += [(R - 5, 16), (R + 2, 16)]
    b.poles = [p for p in dict.fromkeys(b.poles) if p not in b.tile]; b.power("small-electric-pole")
    b.room = {(x, y) for x in range(9, 21) for y in range(22, 29)} - set(b.tile)      # for the assembler and the furnace that the game starts with; no belt may pass here
    return Block("bootstrap", b)


def hub(item, k, rate):
    """Joins k belts of one item into one, for products that no single source makes fast enough."""
    b = BP("hub", [item]); ins = {}
    for i in range(k - 1): b.splitter(4 * i + 1, 0, E); b.add("transport-belt", 4 * i, 1, E); [b.add("transport-belt", 4 * i + x, 0, E) for x in (2, 3, 4)]
    b.add("transport-belt", 0, 0, E)
    for i in range(k): ins[f"{item}#{i}"] = ((-1, 0), E, rate[i]) if not i else ((4 * i - 4, 2), N, rate[i])
    return Block("hub", b, ins, {"out": ((4 * k - 3, 0), E, {item: sum(rate)})})


def raw(item, west=False):
    """Where ore comes in. On the west side its first tiles belong to it, so that no other belt cuts it off from the edge."""
    b = BP(item, [item])
    if west: b.belt((0, 0), (3, 0)); return Block("raw " + item, b, {}, {"out": ((4, 0), E, {item: 900})})
    b.add("transport-belt", 0, 0, S)
    return Block("raw " + item, b, {}, {"out": ((0, 1), S, {item: 900})})


def labs(cols=5, head=True):
    """Labs for six packs: red+green and blue+military on the middle belts, purple+yellow on two outer belts."""
    b = BP("Labs", ["lab"]); X = 3 * cols
    b.belt((0, 0), (X - 1, 0)); b.belt((-5 if head else 0, 1), (X - 1, 1)); inner = ["automation-science-pack", "logistic-science-pack", "military-science-pack", "chemical-science-pack"]
    flt = lambda l: dict(use_filters=True, filters=[{"index": i + 1, "name": n, "quality": "normal", "comparator": "="} for i, n in enumerate(l)])
    outer = ["production-science-pack", "utility-science-pack", "space-science-pack"]
    for n, x in enumerate(range(1, X, 3), 0 if head else cols):      # an arm of a lab stands beside the same arm of the next lab
        q = 1 if n % 2 else -1
        b.ins(x + q, -1, S); b.ins(x - q, -1, S, LONG); b.ins(x + q, 2, N); b.ins(x - q, 2, N, LONG)
        for k in range(3):
            b.add("lab", x, -3 - 4 * k); b.add("lab", x, 4 + 4 * k)
            if k:
                b.ins(x + q, -1 - 4 * k, S, **flt(inner)); b.ins(x + q, 2 + 4 * k, N, **flt(inner)); b.ins(x - q, -1 - 4 * k, N, **flt(outer)); b.ins(x - q, 2 + 4 * k, S, **flt(outer))
        b.ins(x + q, -13, N); b.ins(x + q, 14, S)
    b.poles = [(x, y) for x in range(1, X, 6) for y in (-13, -9, -5, -1, 2, 6, 10, 14)]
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
    b.belt((27, 0), (22, 0)); b.power(POLE)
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
    b.power(POLE)
    return Block("plastic", b, {"coal": ((-4, 0), E, 175)}, {"plastic": ((-4, 1), W, {"plastic-bar": 351})}, {"crude": [((23, yr + 3), W)], "water": [((23, yr + 5), W)]})


def fuel_site():
    """The published rocket fuel site; coal and iron enter on one belt, one lane each."""
    b = build.fuel(); b.power(POLE); b.belt((-9, 0), (-4, 0))
    for e in b.ents:                                           # one plain plant cracks too little: light oil backs up, the refineries slow down and petroleum gas runs short
        if e.get("recipe") == "light-oil-cracking": e["items"] = fill("speed-module", 3, 4)
    return Block("fuel", b, {"coal": ((-8, -1), S, 60), "iron-plate": ((-8, 1), N, 2)}, {"plastic": ((-4, 1), W, {"plastic-bar": 100}), "fuel": ((36, 0), E, {"rocket-fuel": 12})},
                 {"lubricant": [((38, 7), W)], "acid": [((38, 9), W)], "crude": [((38, 23), W)], "water": [((38, 25), W)]})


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
        t = "" if not r else "#2"; ins["copper-plate" + t] = ((-1, y(6)), E, 67 * pairs)
        ins["electronic-circuit" + t] = ((-1, -1 if not r else 13), S, 67 * pairs); ins["plastic-bar" + t] = ((-1, 1 if not r else 15), N, 65 * pairs)
    b.belt((0, 7), (w, 7)); b.power(POLE, {i[0] for i in ins.values()}); b.powered = True
    for t, e in b.tile.items():
        if t[1] in (0, 14) and e["name"] == "transport-belt": e["_red"] = 1      # one lane of circuits and one of plastic: red once the machines are fast
    r = Block("advanced", b, ins, {"out0": ((w + 1, 7), E, {"advanced-circuit": 45 * pairs * 2})})
    r.wait = {e["entity_number"] for t, e in b.tile.items() if t[1] > 7 and "pole" not in e["name"]}; r.late = dict.fromkeys((j for j in ins if j.endswith("#2")), 6)      # until robots the first row is enough; the second one gets its circuits from the second site
    return r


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
    for k in range(n): x = 1 + 3 * k; b.machine(A3, x, 9, "flying-robot-frame", items=fill("speed-module", 4, 4)); b.ins(x, 7, N); b.ins(x - 1, 7, S, L); b.ins(x, 11, S, F)
    for k in range(4): x = 1 + 4 * k; b.machine("chemical-plant", x, 16, "battery", S, items=fill("speed-module", 3, 4)); b.ins(x - 1, 14, N, F); b.ins(x, 14, S, L)
    for x in range(0, 16): pipe("acid", x, 18)
    b.ports, b.nets = {}, {}; b.grouping = False; b.power(POLE); b.powered = True; b.belt((-2, 6), (-2, 6), last=E)      # moved arms would leave one machine without motors
    return Block("frames", b, {"electronic-circuit": ((-1, -2), S, 56), "engine-unit": ((-1, 0), N, 22), "steel-plate": ((-1, 5), S, 28), "electronic-circuit#2": ((-1, 13), N, 84), "iron-plate": ((-5, 12), S, 56), "copper-plate": ((-5, 14), N, 56)},
                 {"out0": ((w + 1, 5), E, {"flying-robot-frame": 28}), "engines": ((w + 1, 6), E, {"electric-engine-unit": 10})}, {"lubricant": [((-2, -3), E)], "acid": [((16, 18), W)]})


def module_chest(b, n=8):
    """A chest with productivity modules for the player beside the last module maker: the belt takes all others to purple science."""
    at = [(e["position"]["x"] - .5, e["position"]["y"] - .5) for e in b.ents if e.get("recipe") == "productivity-module"]
    x, y, o = next((int(x) + 2 * o, int(y) + r, o) for x, y in at for o in (1, -1) for r in (0, 1, -1) if not {(x + 2 * o, y + r), (x + 3 * o, y + r)} & set(b.tile))
    i = b.add("inserter", x, y, W if o > 0 else E, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": "productivity-module"}, "constant": n, "comparator": "<"}})
    c = b.add("iron-chest", x + o, y); b.wires.append([c["entity_number"], 1, i["entity_number"], 1])
    if not any("pole" in e["name"] and max(abs(e["position"]["x"] - x - .5), abs(e["position"]["y"] - y - .5)) <= 2 for e in b.ents):
        b.add(POLE, *next((x + i, y + j) for i in range(-2, 3) for j in range(-2, 3) if (x + i, y + j) not in b.tile)); b.link(POLE)


def blue_strip(packs=16, engines=5):
    """Blue science and all engines in one strip: every engine machine hands its engines straight to the pack machine below it. The last ones make the engines for robot frames."""
    b = BP("Blue science and engines", ["chemical-science-pack", "engine-unit"]); n = packs + engines; w = 3 * n; F, L = "fast-inserter", "long-handed-inserter"
    b.belt((-12, -6), (-3, -6)); b.belt((-7, 0), (w - 2, 0)); b.belt((-13, 1), (w - 2, 1)); b.belt((0, 11), (3 * packs, 11)); b.belt((-1, 12), (3 * packs - 2, 12)); b.belt((3 * packs + 1, 7), (w, 7))
    for x, r in ((-10, "iron-gear-wheel"), (-6, "pipe"), (-3, "pipe")): b.machine(A2, x, -3, r); b.ins(x, -5, N, F)
    b.ins(-11, -5, N, F); b.ins(-10, -1, N, L); b.ins(-9, -1, N, L); b.ins(-6, -1, N, F); b.ins(-3, -1, N, F)
    for k in range(n):
        x = 3 * k + 1; b.machine(A2, x, 4, "engine-unit"); b.ins(x - 1, 2, N); b.ins(x, 2, N, L); b.ins(x, 6, N)
        if k < packs: b.machine(A2, x, 8, "chemical-science-pack"); b.ins(x - 1, 10, S, L); b.ins(x, 10, N)
    ins = {"iron-plate": ((-13, -6), E, 330), "steel-plate": ((-12, 0), S, 84), "advanced-circuit": ((-1, 11), S, 90), "sulfur": ((-1, 13), N, 30)}
    b.power(POLE, {i[0] for i in ins.values()} | {(w + 1, 7), (3 * packs + 1, 11)}); b.powered = True
    return Block("blue", b, ins, {"out0": ((3 * packs + 1, 11), E, {"chemical-science-pack": 60}), "engines": ((w + 1, 7), E, {"engine-unit": 24})})


AMMO = 3             # stage that makes the first magazines; the rest of the military site comes at stage MILITARY
MILITARY = 6


def military(packs=7, red=4):
    """Military science and all ammo in one strip. Magazines and red ammo share the belt at y 14, one lane each. It passes the pack machines first;
    the inserter at its end hands what is left to the ring. The filter of that inserter (b.switch) chooses yellow or red ammo."""
    b = BP("Military science and ammo", ["military-science-pack", "firearm-magazine"]); w = 3 * packs; F, L = "fast-inserter", "long-handed-inserter"; early = []
    def first(*l): early.extend(e["entity_number"] for e in l if e)
    n = len(b.ents); b.belt((-16, 8), (-10, 8)); b.belt((-14, 14), (w, 14))
    for x in (-14, -11): b.machine(A1, x, 11, "firearm-magazine"); b.ins(x, 9, N, F); b.ins(x, 13, N)
    flt = lambda i: dict(use_filters=True, filters=[{"index": 1, "name": i, "quality": "normal", "comparator": "="}])
    b.switch = b.ins(w + 1, 14, W, F, **flt("firearm-magazine"))["entity_number"]; first(*b.ents[n:])
    b.belt((-9, 8), (-9, 1), (w - 2, 1)); b.belt((0, 6), (w, 6)); b.belt((-2, 11), (-2, 13), (w - 2, 13)); b.belt((-12, 20), (3 * red - 13, 20))
    b.ug((-4, 0), (-4, 2), S); b.belt((-4, 3), (-4, 8), (-6, 8)); b.machine(A2, -5, 11, "stone-wall"); b.ins(-6, 9, N, F); b.ins(-5, 9, N, F); b.ins(-3, 11, W, F)
    for k in range(red): x = 3 * k - 10; b.machine(A2, x, 17, "piercing-rounds-magazine"); b.ins(x - 1, 15, N); b.ins(x, 15, S); b.ins(x, 19, S)
    for k in range(packs):
        x = 3 * k + 1; b.machine(A2, x, 4, "grenade"); b.ins(x, 2, N, F); b.machine(A2, x, 10, "military-science-pack")
        b.ins(x, 7, N, L); b.ins(x - 1, 8, S, L); b.ins(x, 12, S); b.ins(x - 1, 12, S, L)
    ins = {"iron-plate": ((-16, 7), S, 390), "coal": ((-16, 9), N, 300), "stone-brick": ((-4, -1), S, 390), "steel-plate": ((-12, 19), S, 30), "copper-plate": ((-12, 21), N, 60)}
    n = len(b.ents); b.power("small-electric-pole", {i[0] for i in ins.values()} | {(w + 2, 14), (w + 1, 6)}); b.powered = True; first(*b.ents[n:])
    c = b.add("iron-chest", w, 13); i = b.ins(w - 1, 13, W, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": "stone-wall"}, "constant": 1600, "comparator": "<"}}); b.wires.append([c["entity_number"], 1, i["entity_number"], 1])
    r = Block("military", b, ins, {"out0": ((w + 1, 6), E, {"military-science-pack": 60}), "ammo": ((w + 2, 14), E, {"firearm-magazine": 30})})
    r.wait, r.wait_stage = {e["entity_number"] for e in b.ents} - set(early), MILITARY; r.late = {j: MILITARY for j in ins if j != "iron-plate"}; r.first = {"out0": MILITARY}
    return r


def workshop(modules=400, fast=90, beacons=45):
    """Speed modules, beacons and the fastest assemblers for the upgrades, into chests that stop when there are enough. The assemblers are made from gears up."""
    b = BP("Workshop", ["speed-module", "beacon", A3]); m = lambda x, y, r: b.machine(A2, x, y, r); L = "long-handed-inserter"; T = [8, 11, 14, 17, 20]
    m(0, 0, "iron-gear-wheel"); m(4, -2, A1); m(4, 2, A2); m(8, 2, A3); m(24, -2, "beacon"); m(28, -2, "copper-cable")
    for x in T: m(x, -2, "speed-module"); b.ins(x, -4, N); b.ins(x, 0, N)
    b.belt((-3, 2), (-3, -6), (5, -6)); b.belt((30, -5), (3, -5)); b.belt((21, 1), (11, 1)); b.belt((30, 1), (24, 1)); b.belt((-3, 5), (4, 5))
    for x, y, d, k in ((-2, 0, W, "inserter"), (2, -1, W, "inserter"), (2, 1, W, "inserter"), (4, 0, N, "inserter"), (4, -4, N, "inserter"), (3, -4, N, L), (4, 4, S, "inserter"), (6, 2, W, "inserter"), (10, 1, E, "inserter"), (24, -4, N, "inserter"), (24, 0, S, "inserter"), (26, -2, E, "inserter"), (28, 0, S, "inserter")): b.ins(x, y, d, k)
    for item, n, c, i in ((A3, fast, (8, 5), (8, 4)), ("speed-module", modules, (12, 3), (12, 2)), ("beacon", beacons, (23, 1), (23, 0))):
        c = b.add("iron-chest", *c); i = b.ins(*i, N, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": item}, "constant": n, "comparator": "<"}}); b.wires.append([c["entity_number"], 1, i["entity_number"], 1])
    ins = {"iron-plate": ((-3, 3), N, 40), "steel-plate": ((-3, 4), S, 3), "electronic-circuit#2": ((-3, 6), N, 10), "electronic-circuit": ((30, -6), S, 45), "advanced-circuit": ((30, -4), N, 48), "copper-plate": ((30, 0), S, 5), "steel-plate#2": ((30, 2), N, 10)}
    b.power(POLE, {i[0] for i in ins.values()} | {(9, 5), (13, 3), (22, 1)}); b.powered = True
    return Block("workshop", b, ins)


def flipped(bl):
    """The same block, mirrored left to right, for the half of the base that is fed from the east."""
    r = copy.deepcopy(bl); r.bp.mirror(); f = {E: W, W: E}; m = lambda t: (-t[0] - 1, t[1]); g = lambda d: f.get(d, d)
    r.ins = {j: (m(t), g(d), q) for j, (t, d, q) in r.ins.items()}; r.outs = {o: (m(t), g(d), q) for o, (t, d, q) in r.outs.items()}
    r.pipes = {n: [(m(t), g(d)) for t, d in l] for n, l in r.pipes.items()}; r.west = [(j, m(t)) for j, t in r.west]
    r.box = (-r.box[2] - 1, r.box[1], -r.box[0] - 1, r.box[3]); r.mirrored = not getattr(r, "mirrored", False)
    return r


def upside(bl):
    """The same block, mirrored top to bottom."""
    r = copy.deepcopy(bl); r.bp.upside(); f = {N: S, S: N}; m = lambda t: (t[0], -t[1] - 1); g = lambda d: f.get(d, d)
    r.ins = {j: (m(t), g(d), q) for j, (t, d, q) in r.ins.items()}; r.outs = {o: (m(t), g(d), q) for o, (t, d, q) in r.outs.items()}
    r.west = [(j, m(t)) for j, t in r.west]; r.box = (r.box[0], -r.box[3] - 1, r.box[2], -r.box[1] - 1); r.__dict__.pop("kinds", None); r.over = True
    return r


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
    b.power(POLE); b.powered = True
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
    b.power(POLE, {(x, y) for x in range(-4, 5) for y in range(-4, 5)} | {(-5, 0), (-5, 1), (5, 0), (-6, 3), (6, 3)} | {(s, y) for s in (-6, 6) for y in range(-4, 5)})      # room for the silo and its belts
    b.powered = True
    return Block("silo+", b, {"processing-unit": ((-3, -7), S, 33.2), "low-density-structure": ((0, -7), S, 33.2), "rocket-fuel#2": ((3, -7), S, 33.2)})


def defer(bl, share):
    """bl.wait: the pieces that a site does not need while it works at this share of its rate. Machines that hand things to each other stay together; belts that then lead nowhere wait too."""
    b = bl.bp; T = {t: e["entity_number"] for t, e in b.tile.items()}; ent = {e["entity_number"]: e for e in b.ents}; hands = []; near = defaultdict(set)
    for t, e in b.tile.items():
        if "inserter" in e["name"]:
            d = VEC[e.get("direction", 0)]; k = 2 if "long" in e["name"] else 1; a, z = ((t[0] + s * k * d[0], t[1] + s * k * d[1]) for s in (1, -1)); hands.append((e["entity_number"], a, z))
            if all("assembling" in b.tile.get(q, {"name": ""})["name"] for q in (a, z)): near[T[a]].add(T[z]); near[T[z]].add(T[a])
    groups, seen = [], set()
    for n, e in ent.items():
        if "assembling" in e["name"] and n not in seen:
            g = {n}; todo = [n]
            for q in todo: todo += [z for z in near[q] if z not in g and not g.add(z)]
            seen |= g; groups.append(g)
    under = {p if b.tile[p]["type"] == "input" else q: q if b.tile[p]["type"] == "input" else p for _, p, q in b.bsegs}
    def nxt(t):
        e = b.tile[t]
        if t in under: return [under[t]]
        d = VEC[e.get("direction", 0)]; own = [q for q, v in b.tile.items() if v is e] if "splitter" in e["name"] else [t]
        return [(q[0] + d[0], q[1] + d[1]) for q in own if "belt" in b.tile.get((q[0] + d[0], q[1] + d[1]), {"name": ""})["name"] or "splitter" in b.tile.get((q[0] + d[0], q[1] + d[1]), {"name": ""})["name"]]
    belts = [t for t, e in b.tile.items() if "belt" in e["name"] or "splitter" in e["name"]]; go = {t: nxt(t) for t in belts}; back = defaultdict(list)
    for t, l in go.items(): [back[q].append(t) for q in l]
    def flood(start, g):
        s = set(start); todo = list(s)
        for t in todo: todo += [q for q in g[t] if q not in s and not s.add(q)]
        return s
    ends_in = [(t[0] + VEC[d][0], t[1] + VEC[d][1]) for t, d, _ in bl.ins.values()]; ends_out = [(t[0] - VEC[d][0], t[1] - VEC[d][1]) for t, d, _ in bl.outs.values()]; one = lambda q: q in go
    def waits(off):
        hold = {h for h, a, z in hands if T.get(a) in off or T.get(z) in off}; live = [(a, z) for h, a, z in hands if h not in hold]
        fed = flood([t for t in ends_in if one(t)] + [z for a, z in live if one(z)], go); used = flood([t for t in ends_out if one(t)] + [a for a, z in live if one(a)], back); keep = {T[t] for t in fed & used}
        return off | hold | {T[t] for t in belts} - keep
    out = set(ends_out); main = [e["recipe"] for e in ent.values() if e.get("recipe") in {j for _, _, q in bl.outs.values() for j in q}]; total = len(main); rate = lambda g: sum(ent[n].get("recipe") in main for n in g); off = set(); left = total
    while True:
        c = [(len(waits(off | g)) - len(waits(off)), i) for i, g in enumerate(groups) if not g & off and rate(g) and left - rate(g) >= share * total - .01]
        if not c: break
        g = groups[max(c)[1]]; off |= g; left -= rate(g)
    bl.wait = waits(off); return bl


def full_silo():
    b = silo_boost().bp; b.add("rocket-silo", 0, 0, items=fill("productivity-module", 4, 4))
    return Block("silo", b, {"processing-unit": ((-3, -7), S, 43.2), "low-density-structure": ((0, -7), S, 43.2), "rocket-fuel": ((3, -7), S, 43.2)})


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
    for n, x in enumerate(range(1, X, 3)): q = 1 if n % 2 else -1; b.ins(x - q, -13, N, LONG); b.ins(x - q, 14, S, LONG)
    return Block("pad", b)


def ammo():
    return Block("ammo", _powered(build.ammo_starter()), {"iron-plate": ((-1, 0), E, 220)}, {"out": ((10, 6), E, {"firearm-magazine": 55})})


def _powered(b): b.power("small-electric-pole"); return b


def ring_entry():
    """Where yellow and red ammo join and enter the defence ring."""
    b = BP("Ring entry", ["firearm-magazine"]); b.belt((0, 0), (0, 2), last=S)
    r = Block("ring entry", b, {"firearm-magazine": ((0, -1), S, 30)})
    return r


def battery(n=2):
    b = BP("Batteries", ["battery"]); b.belt((-5, 0), (3 * n - 1, 0)); b.belt((0, 1), (3 * n - 1, 1))
    for i in range(n):
        x = 1 + 3 * i; b.machine(CH, x, 4, "battery", S, {0: "acid"}); b.ins(x - 1, 2, N, LONG); b.ins(x, 2, S)
    b.port((-1, 7), W, "acid"); shut(b); assert b.route(["acid"]), b.fail
    b.power(POLE)
    return Block("battery", b, {"iron-plate": ((-4, -1), S, 22), "copper-plate": ((-4, 1), N, 22)}, {"out": ((3 * n, 1), E, {"battery": 11 * n})}, {"acid": [((-2, 7), E)]})


def mall(limit=None):
    b = the_mall.mall(limit); r = {"iron": ("iron-plate", 360), "gear iron": ("iron-plate#gears", 600), "copper": ("copper-plate", 420), "steel": ("steel-plate", 160), "stone": ("stone", 60), "brick": ("stone-brick", 210)}
    m = Block("mall", b, {j: (b.ends[k], E, q) for k, (j, q) in r.items()}); m.wait = b.when; return m


def red_green():
    b = the_hub.hub(); xs = [t[0] for t in b.tile]
    r = Block("red-green", b, {j: (b.ends[k], E, q) for k, (j, q) in the_hub.RATE.items()}, {"out": ((max(xs) + 1, 15), E, {"red+green": 120})}); r.wait = b.when
    return r


def plain_chests(b):
    """Red chests need advanced circuits, which the mall does not have. Steel chests hold as much."""
    for e in b.ents:
        if e["name"] == "passive-provider-chest": e["name"] = "steel-chest"
    return b


def oil_site_one():
    b = oil_one(fill=fill); half = 1480
    outs = {f"plastic{k}": (t, N, {"plastic-bar": half * n / 13}) for (k, t), n in zip(enumerate(b.plastic), (4, 4, 5))}
    outs["sulfur"] = (b.sulfur, E, {"sulfur": 40}); outs["fuel"] = (b.fuel, E, {"rocket-fuel": 43.5})
    return Block("oil", b, {"coal": (b.coal, W, 740), "iron-plate": (b.iron, W, 30)}, outs, {"crude": [((-3, 21), E)], "water": [((-3, 19), E)], "acid": [(b.out["acid"], N)], "lubricant": [(b.out["lubricant"], S)]})


def library(log=print, fresh=False):
    f = os.path.join(tempfile.gettempdir(), "goal-blocks.pkl")
    if os.path.exists(f) and not fresh: return pickle.load(open(f, "rb"))
    import multiprocessing as mp
    with mp.get_context("fork").Pool(4) as p: made = p.map(small, SMALL, chunksize=1)
    bad = [(k, m) for k, m in zip(SMALL, made) if isinstance(m, str)]; assert not bad, bad
    lib = dict(zip(SMALL, made))
    lib["red-green"] = red_green()
    m = lib["purple"]; module_chest(m.bp); lib["purple"] = Block(m.name, m.bp, m.ins, m.outs, m.pipes)
    lib["blue"] = blue_strip(); lib["circuits2"] = flipped(lib["circuits"]) if EAST2 else Block("circuits2", *(getattr(lib["circuits"], a) for a in ("bp", "ins", "outs", "pipes")))
    lib["advanced"], lib["frames"], lib["workshop"], lib["oil"], lib["mall"] = advanced(), frames(), workshop(), oil_site_one(), mall()
    lib["pad"], lib["military"], lib["ring entry"], lib["silo"], lib["plant"] = pad(), military(), ring_entry(), full_silo(), plant()
    plain_chests(lib["robots"].bp); plain_chests(lib["space"].bp)
    m = lib["robots"]; m.ins = {j: (t, d, r * .8) for j, (t, d, r) in m.ins.items()}      # they are only made until there are enough
    m = lib["space"]; m.ins = {j: (t, d, r * .4) for j, (t, d, r) in m.ins.items()}
    for k in mallgen.BLOCKS:                                   # each chest is filled once, so these sites count for little; what they take is spare capacity
        plain_chests(lib[k].bp); lib[k].ins = {j: (t, d, min(r, 2)) for j, (t, d, r) in lib[k].ins.items()}
    lib["late mall"] = Block("late mall", *(lambda b, ins, pipes: (b, ins, {}, pipes))(*mallgen.join({**{k: lib.pop(k) for k in mallgen.BLOCKS}, "batteries": battery(1)})))
    for k in ("purple", "processing", "lds", "yellow", "space", "silo"): lib[k] = flipped(lib[k])
    lib["labs"], lib["labs+"] = labs(), labs(head=False)
    for j in ("coal", "stone", "iron-ore"): lib["raw:" + j], lib["raw west:" + j] = raw(j), raw(j, True)
    pickle.dump(lib, open(f, "wb"))
    return lib


if __name__ == "__main__":
    import time
    t = time.time(); lib = library(fresh="--fresh" in sys.argv)
    for k, v in lib.items(): print(f"{k:16} {v.w}x{v.h}", {a: round(c) for a, (_, _, c) in v.ins.items()}, "->", {a: c for a, (_, _, c) in v.outs.items()}, list(v.pipes))
    print(round(time.time() - t), "s")
