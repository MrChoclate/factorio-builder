#!/usr/bin/env python3
"""Generate every blueprint into ../blueprints. Usage: python3 scripts/build.py"""
import json, os, random, sys
from bplib import *
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
TESTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")
A2, CH, LONG, FAST = "assembling-machine-2", "chemical-plant", "long-handed-inserter", "fast-inserter"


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


TILE = 10  # tiles per smelter section: 4 furnaces on each side


def smelter_section(b, x):
    """8 furnaces; inserters in pairs, one pole between every two furnaces."""
    for fx, ix in ((0, 1), (2, 2), (5, 6), (7, 7)):
        for y in (2, 7):
            b.add("stone-furnace", x + fx, y)
        b.ins(x + ix, 1, N); b.ins(x + ix, 4, N); b.ins(x + ix, 6, S); b.ins(x + ix, 9, S)
    return [(x + px, y) for px in (4, 9) for y in (3, 7)]


def smelter_tile():
    b = BP("Smelter tile: 8 furnaces", ["stone-furnace"],
           "Drag to repeat it: sideways up to 6 per yellow belt, up or down for a new array. Outer belts: ore on one lane, coal on the other. Centre belt: plates.")
    b.grid = (TILE, 11); b.origin = (0, 0)
    for y in (0, 5, 10):
        b.belt((0, y), (TILE - 1, y))
    b.poles = [(-1, 3), (-1, 7)] + smelter_section(b, 0)  # the first two overlap the previous tile and join the power
    return b


def smelter():
    b = BP("Smelter: 1 full yellow belt (iron, copper, steel, brick)", ["stone-furnace", "iron-plate"],
           "Upper input: ore, or iron plates to make steel. Lower input: coal. Output: centre belt, east side. Drag up or down to stack more.")
    b.grid = (67, 11); b.origin = (-7, 0)
    b.belt((-7, 4), (-7, 4), last=E); b.splitter(-6, 4, E)       # ore, split to the west side of both merges
    b.belt((-5, 4), (-5, 2), (-4, 2)); b.belt((-5, 5), (-5, 8), (-4, 8))
    b.belt((-7, 6), (-7, 6), last=E); b.ug((-6, 6), (-4, 6), E); b.splitter(-3, 5, E)  # coal, split to the east side
    b.belt((-2, 5), (-2, 2), (-2, 2), last=W); b.belt((-2, 6), (-2, 8), (-2, 8), last=W)
    end = 6 * TILE - 1
    b.belt((-3, 2), (-3, 0), (end, 0)); b.belt((-3, 8), (-3, 10), (end, 10)); b.belt((0, 5), (end, 5))
    b.poles = [(-1, 3), (-1, 7)]
    for i in range(6):
        b.poles += smelter_section(b, i * TILE)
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
    b = BP("Red and green science: 30/min", ["automation-science-pack", "logistic-science-pack"],
           "West side, top to bottom: iron, copper. Red and green leave on one belt on the east side.")
    A1 = "assembling-machine-1"
    asm = lambda x, y, r: b.machine(A1, x, y, r)
    b.belt((-4, -1), (-1, -1), last=S); b.belt((-4, 1), (-1, 1), last=N)
    b.belt((-1, 0), (23, 0)); b.belt((1, 1), (32, 1))         # A: iron|copper, B: belts|gears
    for x in (2, 6):
        asm(x, -3, "iron-gear-wheel"); b.ins(x - 1, -1, S); b.ins(x, -1, S); b.ins(x + 1, -1, N, LONG)
    for x in (10, 13, 16, 19, 22):
        asm(x, -3, "automation-science-pack"); b.ins(x - 1, -1, S); b.ins(x, -1, S, LONG); b.ins(x, -5, S)
    asm(2, 4, "copper-cable"); b.ins(2, 2, N, LONG); b.ins(4, 3, W); b.ins(4, 4, W)
    asm(6, 4, "electronic-circuit"); b.ins(6, 2, N, LONG); b.ins(8, 4, W)
    asm(10, 4, "inserter"); b.ins(9, 2, N); b.ins(10, 2, N, LONG); b.ins(10, 6, N)
    asm(13, 4, "transport-belt"); b.ins(12, 2, N); b.ins(13, 2, N, LONG); b.ins(14, 2, S)
    for x in range(16, 32, 3):
        asm(x, 4, "logistic-science-pack"); b.ins(x, 2, N); b.ins(x - 1, 6, S); b.ins(x, 6, N, LONG)
    b.belt((10, 7), (31, 7))
    b.belt((10, -6), (35, -6), (35, 0), last=S); b.belt((16, 8), (35, 8), (35, 2), last=N); b.belt((35, 1), (38, 1))
    return b


def science_blue():
    b = BP("Blue science: 28/min", ["chemical-science-pack"],
           "West side, top to bottom: iron, copper, coal, steel. Water and crude oil from the south-west. Science leaves on the east side.")
    asm = lambda x, y, r: b.machine(A2, x, y, r)
    b.belt((-16, -31), (-12, -31), last=S); b.belt((-16, -29), (-12, -29), last=N)
    b.belt((-12, -30), (27, -30), (27, 0), (0, 0))              # iron|copper, along the top and back along the bottom
    b.belt((-6, -23), (25, -23)); b.belt((2, -24), (25, -24))   # plastic|green circuits, cable
    for x in (2, 10, 18):
        asm(x, -27, "copper-cable"); b.ins(x, -29, N, FAST); b.ins(x, -25, N, FAST)
    for x in (6, 14):
        asm(x, -27, "electronic-circuit"); b.ins(x, -29, N, FAST); b.ins(x, -25, N, LONG)
        b.ins(x - 2, -27, W, FAST); b.ins(x + 2, -27, E, FAST)
    for x in range(9, 25, 3):
        asm(x, -20, "advanced-circuit"); b.ins(x - 1, -22, N); b.ins(x, -22, N, LONG); b.ins(x, -18, N, LONG)
    b.belt((30, -16), (29, -16)); b.ug((28, -16), (26, -16), W); b.belt((25, -16), (0, -16))   # sulfur|red circuits
    b.belt((0, -17), (25, -17)); b.ug((26, -17), (28, -17), E); b.belt((29, -17), (33, -17))   # science out
    b.belt((-16, -8), (-2, -8), (-2, -9), last=N); b.belt((-3, -10), (24, -10))                # engines|steel
    for k in range(8):
        asm(3 * k + 1, -13, "chemical-science-pack")
        b.ins(3 * k + 2, -11, S); b.ins(3 * k, -15, N); b.ins(3 * k + 1, -15, S, LONG)
        asm(3 * k + 1, -3, "iron-gear-wheel" if k % 2 else "pipe"); b.ins(3 * k + 1, -1, S)
    for k in range(7):  # each engine sits across one pipe and one gear assembler
        asm(3 * k + 2, -7, "engine-unit")
        b.ins(3 * k + 1, -5, S); b.ins(3 * k + 3, -5, S); b.ins(3 * k + 1, -9, S); b.ins(3 * k + 2, -9, N)
    b.machine(CH, -6, -20, "plastic-bar", S, {0: "petroleum"}); b.ins(-6, -22, S, FAST)
    b.belt((-16, -20), (-9, -20)); b.ins(-8, -20, W, FAST)
    b.machine(CH, 30, -13, "sulfur", S, {0: "water", 1: "petroleum"}); b.ins(30, -15, S)
    for x in (-7, -13):
        b.machine("oil-refinery", x, -13, "basic-oil-processing", fluids={1: "crude", 4: "petroleum"})
    b.port((-10, -4), S, "water"); b.port((-8, -4), S, "crude")
    return b


def labs():
    b = BP("16 labs", ["lab"], "Upper belt: red and green. Lower belt: blue on one lane, room for the next science on the other.")
    b.grid = (24, 10); b.origin = (0, -4)
    b.belt((0, 0), (23, 0)); b.belt((0, 1), (23, 1))
    b.poles = [(x, y) for x in range(-4, 24, 6) for y in (-1, 2)]  # the first two overlap the previous block
    for x in range(0, 24, 3):
        b.add("lab", x + 1, -3); b.ins(x, -1, S); b.ins(x + 1, -1, S, LONG)
        b.add("lab", x + 1, 4); b.ins(x, 2, N); b.ins(x + 1, 2, N, LONG)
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
 "science-red-green": dict(title="Red and green science", stage="start", order=40, summary="One block that makes 30 red and 30 green science packs per minute with basic assemblers.",
   inputs=[{"item": "iron-plate", "per_min": 225, "where": "west side, upper belt"}, {"item": "copper-plate", "per_min": 75, "where": "west side, lower belt"}],
   outputs=[{"item": "automation-science-pack", "per_min": 30, "where": "east side, left lane"}, {"item": "logistic-science-pack", "per_min": 30, "where": "east side, right lane"}],
   requires=["automation", "logistics", "logistic-science-pack"], steps=["Connect iron and copper on the west side.", "Run the east belt into the upper belt of the lab block."],
   expansion="Upgrade to assembler 2 in place for 45 of each per minute."),
 "labs": dict(title="16 labs", stage="start", order=50, summary="16 labs around two belts, enough for 30 packs of each colour per minute.",
   inputs=[{"item": "automation-science-pack", "per_min": 30, "where": "west side, upper belt"}, {"item": "logistic-science-pack", "per_min": 30, "where": "west side, upper belt"},
           {"item": "chemical-science-pack", "per_min": 30, "where": "west side, lower belt"}], outputs=[],
   requires=["automation-science-pack", "logistics"], steps=["Connect red and green science to the upper belt, and blue to the lower belt once you have it."],
   expansion="The belts end on the east side, so a second lab block can continue from there."),
 "science-blue": dict(title="Blue science", stage="start", order=60, summary="One block that makes 28 blue science packs per minute from plates, coal and crude oil.",
   inputs=[{"item": "iron-plate", "per_min": 210, "where": "west side, 1st belt from the top"}, {"item": "copper-plate", "per_min": 225, "where": "west side, 2nd belt"},
           {"item": "coal", "per_min": 45, "where": "west side, 3rd belt"}, {"item": "steel-plate", "per_min": 30, "where": "west side, bottom belt"},
           {"item": "water", "per_min": 225, "where": "south-west, left pipe"}, {"item": "crude-oil", "per_min": 2400, "where": "south-west, right pipe"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 28, "where": "east side"}],
   requires=["chemical-science-pack", "automation-2", "fast-inserter", "oil-processing", "sulfur-processing", "plastics", "advanced-circuit", "engine", "electric-energy-distribution-1"],
   steps=["Connect the four belts on the west side, top to bottom: iron, copper, coal, steel.", "Connect the south-west pipes: water on the left, crude oil on the right.", "Run the east belt into the lower belt of the lab block."],
   expansion="Switch the refineries to advanced oil processing later; upgrade assemblers in place."),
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


def routed(make):
    """Try random net orders and keep the pipe layout with the fewest pieces."""
    best, fails = None, {}
    for seed in range(int(os.environ.get("TRIES", 30))):
        b = make(); order = list(b.nets); random.Random(seed).shuffle(order)
        n = b.route(order)
        if n is None: fails[str(b.fail[0])] = b.fail; continue
        if best is None or n < best[0]: best = (n, order)
    if not best: sys.exit(f"no pipe routing: {fails}")
    b = make(); b.route(best[1])
    return b


def main():
    os.makedirs(OUT, exist_ok=True)
    bps = {"smelter-column": smelter(), "smelter-tile": smelter_tile(), "ammo-starter": ammo_starter(), "defence-wall": defence(), "science-red-green": science_red_green(),
           "labs": labs(), "science-blue": routed(science_blue), "robot-factory": routed(robot_factory)}
    tested = json.load(open(TESTED)) if os.path.exists(TESTED) else {}
    items = []
    for id, b in bps.items():
        b.power("medium-electric-pole" if id in ("robot-factory", "science-blue") else "small-electric-pole"); b.check()
        s = encode(b.obj())
        open(os.path.join(OUT, id + ".txt"), "w").write(s + "\n")
        m = {"id": id, **META[id], "power_kw": b.kw(), "tested": "in-game" if tested.get(id) == s else "calculated"}
        json.dump(m, open(os.path.join(OUT, id + ".json"), "w"), indent=1)
        items.append({**b.obj(), "index": len(items)})
        print(id, len(b.ents), "entities", b.kw(), "kW", len(s), "chars")

    book = {"blueprint_book": {"item": "blueprint-book", "label": "Robot milestone", "icons": [{"signal": {"name": "construction-robot"}, "index": 1}],
            "blueprints": items, "active_index": 0, "version": 562954249764864}}
    json.dump({"id": "robot-milestone-book", "title": "Robot milestone (all eight in one book)", "stage": "robots", "order": 5,
               "summary": "Smelter, starter ammo, defence wall, red, green and blue science, labs and the robot factory in one blueprint book.",
               # everything at full rate, plates counted as ore (steel = 5 iron); stone furnaces burn 4 MJ coal
               "inputs": [{"item": "iron-ore", "per_min": 1085, "where": "iron smelters; 350 of it becomes steel"}, {"item": "copper-ore", "per_min": 540, "where": "copper smelter"},
                          {"item": "coal", "per_min": 207, "where": "142 for the smelters, 45 for blue science, 20 for the robot factory"},
                          {"item": "water", "per_min": 3125, "where": "robot factory and blue science"}, {"item": "crude-oil", "per_min": 3600, "where": "2,400 for blue science, 1,200 for the robot factory"}],
               "outputs": META["science-red-green"]["outputs"] + META["science-blue"]["outputs"] + META["robot-factory"]["outputs"],
               "steps": ["Import the book once, then use the eight blueprints from it."],
               "tested": "in-game" if all(tested.get(k) == encode(v.obj()) for k, v in bps.items()) else "calculated"},
              open(os.path.join(OUT, "robot-milestone-book.json"), "w"), indent=1)
    open(os.path.join(OUT, "robot-milestone-book.txt"), "w").write(encode(book) + "\n")


main()
