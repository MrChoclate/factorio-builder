#!/usr/bin/env python3
"""Generate every blueprint into ../blueprints. Usage: python3 scripts/build.py"""
import json, os, random, sys
from collections import Counter
from bplib import *
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
TESTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")
A2, CH, LONG, FAST = "assembling-machine-2", "chemical-plant", "long-handed-inserter", "fast-inserter"


from oil import oil_site
from realize import block


def robot_factory():
    b = BP("Robot factory: 10 robots/min", ["construction-robot", "logistic-robot"],
           "Inputs on the west side, top to bottom: steel, iron, copper, coal. Water and crude oil from the south-east.")
    asm = lambda x, y, r, **k: b.machine(A2, x, y, r, **k)
    chest = lambda x, y, bar: b.add("passive-provider-chest", x, y, bar=bar)
    # spine 1: belt A (iron|copper) y=0, belt B (steel|green circuits) y=1
    b.belt((-9, -1), (-8, -1), last=S); b.belt((-9, 1), (-8, 1), last=N)
    b.belt((-8, 0), (-7, 0)); b.ug((-6, 0), (-1, 0), E)
    b.belt((0, 0), (45, 0), (45, -8))
    b.belt((-9, -3), (-4, -3), (-4, 0), last=S)
    b.belt((-5, 1), (-4, 1)); b.ug((-3, 1), (-1, 1), E)
    b.belt((0, 1), (46, 1), (46, -10), (10, -10))          # B snakes back west as belt C
    b.belt((53, -11), (18, -11))                             # belt D: batteries | electric engines
    # row U
    asm(2, -3, "copper-cable"); asm(6, -3, "electronic-circuit"); asm(10, -3, "copper-cable"); asm(14, -3, "electronic-circuit")
    b.ins(2, -1, S, FAST); b.ins(10, -1, S, FAST)
    for y in (-4, -3):
        b.ins(4, y, W, FAST); b.ins(8, y, E, FAST); b.ins(12, y, W, FAST)
    for cx in (6, 14):
        b.ins(cx - 1, -1, N, LONG); b.ins(cx, -1, S, FAST); b.ins(cx + 1, -1, N, LONG)
    for i, r in enumerate(["pipe", "engine-unit", "iron-gear-wheel", "engine-unit", "pipe", "engine-unit", "iron-gear-wheel"]):
        cx = 18 + 4 * i
        asm(cx, -3, r)
        if r != "engine-unit":
            b.ins(cx, -1, S)
            if i > 0: b.ins(cx - 2, -3, E)
            if i < 6: b.ins(cx + 2, -3, W)
        else:
            b.ins(cx, -1, S, LONG); b.ins(cx, -5, S)
            asm(cx, -7, "electric-engine-unit", d=E, fluids={0: "lubricant"})
            b.ins(cx + 1, -9, N); b.ins(cx - 1, -9, S, LONG)
    # frames and robots
    for cx in (35, 31, 27, 23, 19):
        asm(cx, -14, "flying-robot-frame")
        b.ins(cx - 1, -12, S); b.ins(cx + 1, -12, S, LONG); b.ins(cx, -16, S)
    b.belt((36, -17), (18, -17)); b.splitter(17, -18, W)
    b.belt((16, -17), (11, -17)); b.belt((16, -18), (3, -18), (3, -17))
    asm(11, -14, "construction-robot"); b.ins(11, -16, N); b.ins(11, -12, S, LONG); b.ins(9, -14, E); chest(8, -14, 2)
    asm(3, -14, "logistic-robot"); b.ins(3, -16, N); b.ins(1, -14, W); b.ins(5, -14, W); chest(6, -14, 2)
    # row D: roboports, red circuits, ammo
    b.belt((46, 7), (-2, 7), (-2, -14), (0, -14))            # belt H: plastic | red circuits
    asm(2, 4, "iron-gear-wheel"); b.ins(2, 2, N, LONG); b.ins(4, 4, W)
    asm(6, 4, "roboport"); b.ins(6, 2, N)
    # keep 2 roboports in stock, then leave the red circuits to the logistic robots
    stop = dict(control_behavior={"circuit_enabled": True, "circuit_condition": {
        "first_signal": {"name": "roboport"}, "constant": 2, "comparator": "<"}})
    c = chest(9, 4, 1)["entity_number"]
    for i in (b.ins(8, 4, W, **stop), b.ins(6, 6, S, **stop)):
        b.wires.append([c, 1, i["entity_number"], 1])
    asm(22, 4, "copper-cable"); b.ins(22, 2, N, LONG)
    for cx, s in ((18, E), (26, W)):
        asm(cx, 4, "advanced-circuit"); b.ins(cx, 2, N); b.ins(cx - 1, 6, S); b.ins(cx + 1, 6, N)
        b.ins((cx + 22) // 2, 4, s)
    asm(32, 4, "firearm-magazine"); b.ins(32, 2, N, LONG); b.ins(30, 4, E); chest(29, 4, 3); b.ins(34, 4, W)
    asm(36, 4, "piercing-rounds-magazine"); b.ins(35, 2, N); b.ins(36, 2, N, LONG); b.ins(38, 4, W); chest(39, 4, 3)
    # chemistry
    chem = lambda x, y, r, d, f, **k: b.machine(CH, x, y, r, d=d, fluids=f, **k)
    chem(49, -3, "battery", N, {0: "acid"}); chem(49, -7, "battery", S, {0: "acid"})
    for y in (-3, -7):
        b.ins(47, y, W, LONG); b.ins(51, y, W)
    b.belt((52, -2), (52, -10))
    chem(49, 1, "sulfuric-acid", S, {0: "water", 2: "acid"}); b.ins(47, 0, W, LONG); b.ins(51, 1, E)
    chem(53, 1, "sulfur", S, {0: "water", 1: "petroleum"})
    b.belt((-9, 10), (42, 10)); chem(45, 10, "plastic-bar", E, {0: "petroleum"}); b.ins(43, 10, W); b.ins(45, 8, S)
    chem(57, -8, "lubricant", E, {0: "heavy", 2: "lubricant"})
    hc = chem(61, -2, "heavy-oil-cracking", S, {0: "water", 1: "heavy", 2: "light"}, control_behavior={
        "circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "fluid", "name": "heavy-oil"},
                                                       "constant": 5000, "comparator": ">"}})
    chem(67, -2, "light-oil-cracking", S, {0: "water", 1: "light", 2: "petroleum"})
    b.machine("oil-refinery", 66, 7, "advanced-oil-processing",
              fluids={0: "water", 1: "crude", 2: "heavy", 3: "light", 4: "petroleum"})
    t = b.add("storage-tank", 60, 5)
    for p, into in (((59, 3), S), ((62, 6), W), ((61, 7), N), ((58, 4), E)):
        b.port(p, into, "heavy" if into == S else None)
        if into != S: b.ports[p] = [(into, "heavy")]
    b.wires.append([t["entity_number"], 1, hc["entity_number"], 1])
    b.port((65, 13), S, "water"); b.port((67, 13), S, "crude")
    return b


def smelter_tile():
    b = BP("Smelter tile: 8 furnaces", ["stone-furnace"],
           "Drag to repeat it: sideways up to 6 per yellow belt, up or down for a new array. Outer belts: ore on one lane, coal on the other. Centre belt: plates.")
    b.grid = (8, 11); b.origin = (0, 0)
    for y in (0, 5, 10):
        b.belt((0, y), (7, y))
    for x in (0, 4):
        for fx, ix in ((0, 1), (2, 2)):
            b.add("stone-furnace", x + fx, 2); b.add("stone-furnace", x + fx, 7)
            b.ins(x + ix, 1, N); b.ins(x + ix, 4, N); b.ins(x + ix, 6, S); b.ins(x + ix, 9, S)
    b.poles = [(x, y) for x in (3, 7) for y in (1, 4, 9)]
    return b


def smelter(n=12):
    """Four rows of n furnaces: each ore and coal belt feeds the rows on both sides of it, and all plates join on the middle belt."""
    b = BP("Smelter: 1 full yellow belt (iron, copper, steel, brick)", ["stone-furnace", "iron-plate"],
           "Upper input: ore, or iron plates to make steel. Lower input: coal. Output: centre belt, east side. Drag up or down to stack more.")
    w = 2 * n
    b.grid = (w + 9, 21); b.origin = (-7, 0)
    b.belt((-7, 9), (-7, 9), last=E); b.splitter(-6, 9, E)       # ore, split to the west side of both merges
    b.belt((-5, 9), (-5, 7), (-4, 7)); b.belt((-5, 10), (-5, 13), (-4, 13))
    b.belt((-7, 11), (-7, 11), last=E); b.ug((-6, 11), (-4, 11), E); b.splitter(-3, 10, E)  # coal, split to the east side
    b.belt((-2, 10), (-2, 7), (-2, 7), last=W); b.belt((-2, 11), (-2, 13), (-2, 13), last=W)
    b.belt((-3, 7), (-3, 5), (w - 2, 5)); b.belt((-3, 13), (-3, 15), (w - 2, 15))
    b.belt((0, 0), (w, 0), (w, 9)); b.belt((0, 20), (w, 20), (w, 11)); b.belt((0, 10), (w + 1, 10))
    for i in range(n):
        x, ix = 2 * i, 2 * i + (1 - i % 2)
        for y, up, down in ((2, S, S), (7, N, N), (12, S, S), (17, N, N)):
            b.add("stone-furnace", x, y); b.ins(ix, y - 1, up); b.ins(ix, y + 2, down)
    b.poles = [(x, y) for x in range(3, w, 4) for y in (1, 6, 9, 14, 19)]
    return b


def ammo_starter():
    b = BP("Starter ammo: 55 magazines/min", ["firearm-magazine"], "Iron plates in from the west, magazines out to the east.")
    b.belt((0, 0), (6, 0)); b.belt((0, 6), (9, 6))
    for x, a, c in ((1, 1, 2), (5, 5, 4)):
        b.machine("assembling-machine-1", x, 3, "firearm-magazine")
        b.ins(a, 1, N); b.ins(c, 1, N); b.ins(c, 5, N)
    b.poles = [(3, 3)]
    return b


def defence():
    b = BP("Defence wall: tile sideways", ["gun-turret", "stone-wall"],
           "Enemies to the north. Drag sideways to repeat it; ammo flows east on the belt.")
    b.grid = (16, 8); b.origin = (0, 0)
    for x in range(16):
        b.add("stone-wall", x, 0); b.add("stone-wall", x, 1)
    for x in (1, 5, 9, 13):
        b.add("gun-turret", x, 4); b.ins(x, 6, S)
    b.belt((0, 7), (15, 7))
    b.poles = [(x, 6) for x in (-1, 3, 7, 11, 15)]  # the first one overlaps the previous section
    return b


def science_red_green():
    """One block that makes each intermediate once; layout found by planner.py, belts by realize.py."""
    return block("start", "Red and green science: 60/min", ["automation-science-pack", "logistic-science-pack"],
                 "West side: iron on the upper belt, copper on the lower one. Red (north lane) and green (south lane) leave on one belt on the east side.",
                 [({"N": "automation-science-pack", "S": "logistic-science-pack"}, 8)], "small-electric-pole")


def science_blue():
    """One block that makes each intermediate once; plastic and sulfur come from the oil site."""
    return block("blue", "Blue science: 60/min", ["chemical-science-pack"],
                 "West side, top to bottom: steel, iron, copper, plastic, sulfur. Blue science leaves on the east side.",
                 [({"N": "chemical-science-pack"}, 8)])


OIL_ORDER = ["heavy", "water", "acid", "crude", "petroleum", "light", "lubricant"]  # shortest pipes of 180 random orders


def oil(advanced):
    b = oil_site(advanced)
    assert b.route(OIL_ORDER)
    return b


def labs():
    """Science passes from lab to lab, so only the labs beside the belts touch them."""
    b = BP("30 labs", ["lab"], "Upper belt: red and green. Lower belt: blue on one lane, room for the next science on the other. Labs hand packs on to the labs behind them.")
    b.grid = (15, 24); b.origin = (0, -12 + 1)
    b.belt((0, 0), (14, 0)); b.belt((0, 1), (14, 1))
    for x in range(1, 15, 3):
        b.ins(x - 1, -1, S); b.ins(x, -1, S, LONG); b.ins(x - 1, 2, N); b.ins(x, 2, N, LONG)
        for k in range(3):
            b.add("lab", x, -3 - 4 * k); b.add("lab", x, 4 + 4 * k)
            if k: b.ins(x, -1 - 4 * k, S); b.ins(x, 2 + 4 * k, N)
    b.poles = [(x, y) for x in (2, 8, 14) for y in (-9, -5, -1, 2, 6, 10)]
    return b


META = {
 "smelter-column": dict(title="Smelter column", stage="start", order=10, summary="48 stone furnaces that turn one full yellow belt of ore into plates; the same blueprint makes steel or bricks.",
   inputs=[{"item": "iron-ore", "per_min": 900, "where": "west side, upper belt"}, {"item": "coal", "per_min": 65, "where": "west side, lower belt"}], outputs=[{"item": "iron-plate", "per_min": 900, "where": "east side, centre belt"}],
   requires=["logistics", "electronics"], steps=["Drag up or down to add more columns; they touch with no gap, and the power joins by itself. Each column needs its own ore and coal belts.", "Paste one for iron and one for copper, with ore on the upper input and coal on the lower input.", "Paste a third one fed with iron plates instead of ore to make 180 steel per minute."],
   expansion="Upgrade to steel furnaces and red belts in place to double the output."),
 "smelter-tile": dict(title="Smelter tile", stage="start", order=11, summary="8 stone furnaces that join end to end, so you can start small and grow to a full belt.",
   inputs=[{"item": "iron-ore", "per_min": 150, "where": "west side, one lane of both outer belts"}, {"item": "coal", "per_min": 11, "where": "west side, other lane of both outer belts"}],
   outputs=[{"item": "iron-plate", "per_min": 150, "where": "east side, centre belt"}], requires=["logistics", "electronics"],
   steps=["Hold the mouse button and drag to repeat it, sideways to make an array longer or up and down to add another array.", "Put ore on one lane and coal on the other lane of both outer belts.", "Six tiles in a row use one full yellow belt of ore."],
   expansion="Add tiles to the east, up to 6 in a row, then start a new array directly above or below."),
 "ammo-starter": dict(title="Starter ammo", stage="start", order=20, summary="Two assemblers that put 55 magazines per minute on a belt for your turrets.",
   inputs=[{"item": "iron-plate", "per_min": 220, "where": "west side, north belt"}], outputs=[{"item": "firearm-magazine", "per_min": 55, "where": "east side, south belt"}], requires=["automation", "logistics"],
   steps=["Feed iron plates from the west and run the output belt along your defence wall."], expansion="Swap to assembler 2 in place."),
 "defence-wall": dict(title="Defence wall section", stage="start", order=30, summary="A 16-tile wall with four gun turrets fed by an ammo belt, made to repeat side by side.",
   inputs=[{"item": "firearm-magazine", "per_min": 10, "where": "west end of the belt; only used while turrets fire"}], outputs=[], requires=["gun-turret", "stone-wall", "logistics"],
   steps=["Paste it with the wall facing the biters, and press R to rotate it.", "Drag it sideways to repeat it, and join the ammo belts by hand at corners."],
   expansion="Two free rows between the wall and the turrets; lasers or flamethrowers fit behind the belt."),
 "mall": dict(title="Mall", stage="start", order=35, summary="Makes all 25 buildings the other blueprints use, so nothing has to be crafted by hand. Every chest stops at the amount the base needs.",
   inputs=[{"item": "iron-plate", "per_min": 300, "where": "west side, 1st belt from the top"}, {"item": "copper-plate", "per_min": 120, "where": "west side, 2nd belt"},
           {"item": "steel-plate", "per_min": 60, "where": "west side, 3rd belt; can come later"}, {"item": "stone", "per_min": 100, "where": "west side, 4th belt"},
           {"item": "coal", "per_min": 5, "where": "west side, bottom belt"}, {"item": "wood", "per_min": 0, "where": "by hand, in the chest beside the small pole assembler"}],
   outputs=[], requires=["automation", "logistics"], steps=["Connect the five belts on the west side. Steel can wait until you have it.", "Put wood in the chest west of the small pole assembler.", "To change how much is kept, click the inserter that fills a chest and edit its number."], expansion="Upgrade to assembler 2 in place."),
 "science-red-green": dict(title="Red and green science", stage="start", order=40, summary="One compact block of 30 basic assemblers that makes 60 red and 60 green science packs per minute, with every intermediate made once.",
   inputs=[{"item": "iron-plate", "per_min": 450, "where": "west side, upper belt"}, {"item": "copper-plate", "per_min": 150, "where": "west side, lower belt"}],
   outputs=[{"item": "automation-science-pack", "per_min": 60, "where": "east side, left lane"}, {"item": "logistic-science-pack", "per_min": 60, "where": "east side, right lane"}],
   requires=["automation", "logistics", "logistic-science-pack"], steps=["Connect iron and copper on the west side.", "Run the east belt into the upper belt of the lab block."],
   expansion="Swap to assembler 2 and fast inserters in place for up to 90 of each per minute."),
 "labs": dict(title="30 labs", stage="start", order=50, summary="30 labs that hand science packs to each other, enough for 60 packs of each colour per minute at 30 seconds a pack.",
   inputs=[{"item": "automation-science-pack", "per_min": 60, "where": "west side, upper belt"}, {"item": "logistic-science-pack", "per_min": 60, "where": "west side, upper belt"},
           {"item": "chemical-science-pack", "per_min": 60, "where": "west side, lower belt"}], outputs=[],
   requires=["automation-science-pack", "logistics"], steps=["Connect red and green science to the upper belt, and blue to the lower belt once you have it."],
   expansion="The belts end on the east side, so a second lab block can continue from there."),
 "science-blue": dict(title="Blue science", stage="robots", order=20, summary="One compact block of 52 assemblers that makes 60 blue science packs per minute, with every intermediate made once.",
   inputs=[{"item": "steel-plate", "per_min": 60, "where": "west side, belt 1 from the top"}, {"item": "iron-plate", "per_min": 445, "where": "west side, belt 2"}, {"item": "copper-plate", "per_min": 450, "where": "west side, belt 3"}, {"item": "plastic-bar", "per_min": 180, "where": "west side, belt 4, from the oil site"}, {"item": "sulfur", "per_min": 30, "where": "west side, belt 5, from the oil site"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 60, "where": "east side"}], requires=["chemical-science-pack", "automation-2", "fast-inserter", "electric-energy-distribution-1"],
   steps=["Paste the oil site first: it makes the plastic and sulfur.", "Connect steel, iron, copper, plastic and sulfur on the west side.", "Run the east belt into the lower belt of the lab block."],
   expansion="The assemblers can be swapped for faster ones in place."),
 "oil-site": dict(title="Oil site", stage="robots", order=15, summary="All plastic, sulfur, batteries and lubricant for the robots stage in one place, starting on basic oil processing.",
   inputs=[{"item": "coal", "per_min": 55, "where": "west side, upper belt"}, {"item": "iron-plate", "per_min": 6, "where": "east side, upper belt, south lane"}, {"item": "copper-plate", "per_min": 5, "where": "east side, upper belt, north lane"}, {"item": "crude-oil", "per_min": 3600, "where": "south-east pipe"}, {"item": "water", "per_min": 870, "where": "south-east pipe, below the crude"}],
   outputs=[{"item": "plastic-bar", "per_min": 110, "where": "west side, lower belt"}, {"item": "sulfur", "per_min": 17, "where": "west side, lower belt"}, {"item": "battery", "per_min": 9, "where": "east side, lower belt"}], requires=["oil-processing", "plastics", "sulfur-processing", "battery"],
   steps=["Connect crude and water at the south-east corner, coal on the west and iron and copper on the east.", "It runs on basic oil at first, enough for about 35 blue science per minute; the crackers wait.", "After advanced oil processing and lubricant, paste the advanced version over it: nothing has to be removed."],
   expansion="Paste the advanced oil site over it to double the output from the same crude."),
 "oil-site-advanced": dict(title="Oil site, advanced recipe", stage="robots", order=25, summary="Paste it over the oil site: the same buildings switch to advanced oil processing with cracking and give twice as much from the same crude.",
   inputs=[{"item": "coal", "per_min": 106, "where": "west side, upper belt"}, {"item": "iron-plate", "per_min": 15, "where": "east side, upper belt, south lane"}, {"item": "copper-plate", "per_min": 15, "where": "east side, upper belt, north lane"}, {"item": "crude-oil", "per_min": 3600, "where": "south-east pipe"}, {"item": "water", "per_min": 6700, "where": "south-east pipe, below the crude"}],
   outputs=[{"item": "plastic-bar", "per_min": 212, "where": "west side, lower belt"}, {"item": "sulfur", "per_min": 43, "where": "west side, lower belt"}, {"item": "battery", "per_min": 22, "where": "east side, lower belt"}, {"item": "lubricant", "per_min": 165, "where": "east side pipe"}], requires=["advanced-oil-processing", "lubricant"],
   steps=["Paste it exactly over the oil site; only the recipes change.", "The heavy oil cracker runs only while the tank holds more than 5,000 heavy oil, so lubricant always comes first."],
   expansion="Paste a second site next to it when purple and yellow science need more plastic."),
 "robot-factory": dict(title="Robot factory", stage="robots", order=10, summary="One compact block that makes about 5 construction and 5 logistic robots per minute, plus roboports and ammo.",
   inputs=[{"item": "steel-plate", "per_min": 40, "where": "west side, 1st belt from the top"}, {"item": "iron-plate", "per_min": 300, "where": "west side, 2nd belt"},
           {"item": "copper-plate", "per_min": 240, "where": "west side, 3rd belt"}, {"item": "coal", "per_min": 20, "where": "west side, bottom belt"},
           {"item": "water", "per_min": 2900, "where": "south-east, left pipe"}, {"item": "crude-oil", "per_min": 1200, "where": "south-east, right pipe"}],
   outputs=[{"item": "construction-robot", "per_min": 5.6, "where": "north-west chest, right; stops at 100"}, {"item": "logistic-robot", "per_min": 5.6, "where": "north-west chest, left; stops at 100"},
            {"item": "roboport", "per_min": 0.2, "where": "south-west chest; stops at 2 in stock"}, {"item": "firearm-magazine", "per_min": 8.8, "where": "south chest, left of the ammo pair; stops when 3 slots are full"},
            {"item": "piercing-rounds-magazine", "per_min": 8.8, "where": "south chest, right of the ammo pair; stops when 3 slots are full"}],
   requires=["construction-robotics", "logistic-robotics", "advanced-oil-processing", "military-2", "automation-2", "fast-inserter", "electric-energy-distribution-1"],
   steps=["Paste it, then connect the four belts on the west side, top to bottom: steel, iron, copper, coal.", "Connect the south-east pipes: water on the left, crude oil on the right.", "Take robots, roboports and ammo from the red chests."],
   expansion="Keep 12 tiles free on the north side for beacons; upgrade the assemblers, belts and inserters in place."),
}


def routed(make, pad=(3, 3)):
    """Try random net orders and keep the pipe layout with the fewest pieces."""
    best, fails = None, {}
    for seed in range(int(os.environ.get("TRIES", 30))):
        b = make(); order = list(b.nets); random.Random(seed).shuffle(order)
        n = b.route(order, pad=pad)
        if n is None: fails[str(b.fail[0])] = b.fail; continue
        if best is None or n < best[0]: best = (n, order)
    if not best: sys.exit(f"no pipe routing: {fails}")
    b = make(); b.route(best[1], pad=pad)
    return b


def main():
    os.makedirs(OUT, exist_ok=True)
    import base
    red_green = science_red_green()
    blue = science_blue()
    ports = {"science-red-green": red_green, "science-blue": blue}   # where the tests connect the belts
    json.dump({k: {"belts": [[j, *t] for j, t in r.inputs.items()], "sinks": r.exits} for k, r in ports.items()}, open(os.path.join(os.path.dirname(TESTED), "ports.json"), "w"))
    for k, r in ports.items():  # the layout decides the order of the belts
        order = sorted(r.inputs, key=lambda j: r.inputs[j][1])
        META[k]["inputs"] = [{**i, "where": f"west side, belt {order.index(i['item']) + 1} from the top" + (", from the oil site" if i["item"] in ("plastic-bar", "sulfur", "battery") else "")}
                             for i in sorted(META[k]["inputs"], key=lambda i: order.index(i["item"]))]
        r.b.description = "West side, top to bottom: " + ", ".join(j.replace("-", " ") for j in order) + ". Science leaves on the east side."
    red_green, blue = red_green.b, blue.b
    bps = {"smelter-column": smelter(), "smelter-tile": smelter_tile(), "ammo-starter": ammo_starter(), "defence-wall": defence(), "science-red-green": red_green,
           "labs": labs(), "science-blue": blue, "oil-site": oil(False), "oil-site-advanced": oil(True), "robot-factory": routed(robot_factory)}
    for id, b in bps.items():
        if not b.powered: b.power("medium-electric-pole" if id in ("robot-factory", "oil-site", "oil-site-advanced") else "small-electric-pole"); b.powered = True
    # the mall stocks what the whole set needs: four smelters, everything else once
    count = Counter()
    for id, b in bps.items():
        for e in b.ents: count[e["name"]] += {"smelter-column": 4, "smelter-tile": 0, "defence-wall": 0, "oil-site-advanced": 0}.get(id, 1)
    bps["mall"] = base.mall(base.limits(count))
    tested = json.load(open(TESTED)) if os.path.exists(TESTED) else {}
    items = []
    for id, b in bps.items():
        b.check()
        s = encode(b.obj())
        open(os.path.join(OUT, id + ".txt"), "w").write(s + "\n")
        m = {"id": id, **META[id], "power_kw": b.kw(), "tested": "in-game" if tested.get(id) == s else "calculated"}
        json.dump(m, open(os.path.join(OUT, id + ".json"), "w"), indent=1)
        items.append({**b.obj(), "index": len(items)})
        print(id, len(b.ents), "entities", b.kw(), "kW", len(s), "chars")

    book = {"blueprint_book": {"item": "blueprint-book", "label": "Robot milestone", "icons": [{"signal": {"name": "construction-robot"}, "index": 1}],
            "blueprints": items, "active_index": 0, "version": 562954249764864}}
    json.dump({"id": "robot-milestone-book", "title": "Robot milestone (all in one book)", "stage": "robots", "order": 5,
               "summary": "Smelter, starter ammo, defence wall, mall, red, green and blue science, the oil site, labs and the robot factory in one blueprint book.",
               # everything at full rate, plates counted as ore (steel = 5 iron); stone furnaces burn 4 MJ coal
               "inputs": [{"item": "iron-ore", "per_min": 1670, "where": "iron smelters; 500 of it becomes steel"}, {"item": "copper-ore", "per_min": 840, "where": "copper smelter"},
                          {"item": "coal", "per_min": 343, "where": "217 for the smelters, 106 for the oil site, 20 for the robot factory"},
                          {"item": "water", "per_min": 8000, "where": "oil site and robot factory"}, {"item": "stone", "per_min": 100, "where": "mall, only while it fills up"}, {"item": "crude-oil", "per_min": 4800, "where": "3,600 for the oil site, 1,200 for the robot factory"}],
               "outputs": META["science-red-green"]["outputs"] + META["science-blue"]["outputs"] + META["robot-factory"]["outputs"],
               "steps": ["Import the book once, then use the blueprints from it."],
               "tested": "in-game" if all(tested.get(k) == encode(v.obj()) for k, v in bps.items()) else "calculated"},
              open(os.path.join(OUT, "robot-milestone-book.json"), "w"), indent=1)
    open(os.path.join(OUT, "robot-milestone-book.txt"), "w").write(encode(book) + "\n")


if __name__ == "__main__":
    main()
