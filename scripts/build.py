#!/usr/bin/env python3
"""Generate every blueprint into ../blueprints. Usage: python3 scripts/build.py"""
import json, os, random, sys
from collections import Counter
from bplib import *
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
TESTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")
A2, CH, LONG, FAST = "assembling-machine-2", "chemical-plant", "long-handed-inserter", "fast-inserter"


from oil import oil_site
from planner import groups
from realize import block


def robot_factory():
    """Robots, military science and ammo in one block; plastic, batteries and lubricant come from the oil site."""
    return block("robots", "Robots, military science and ammo", ["construction-robot", "logistic-robot", "military-science-pack"], "",
                 [({"N": "military-science-pack"}, 8), ({"N": "piercing-rounds-magazine"}, 20)], fluids=["lubricant"])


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
 "robot-factory": dict(title="Robots, military science and ammo", stage="robots", order=30, summary="One compact block that makes 5.5 construction and 5.5 logistic robots, 60 military science packs and 15 spare red ammo magazines per minute, plus roboports.",
   inputs=[],
   outputs=[{"item": "construction-robot", "per_min": 5.5, "where": "red chest beside its assembler; stops at 100. The two kinds share 11 a minute"}, {"item": "logistic-robot", "per_min": 5.5, "where": "red chest beside its assembler; stops at 100. The two kinds share 11 a minute"},
            {"item": "military-science-pack", "per_min": 60, "where": "east side, upper belt"}, {"item": "piercing-rounds-magazine", "per_min": 15, "where": "east side, lower belt, for the ammo ring"},
            {"item": "roboport", "per_min": 0.1, "where": "red chest beside its assembler; stops at 2"}],
   requires=["construction-robotics", "logistic-robotics", "lubricant", "military-science-pack", "military-2", "stone-wall", "automation-2", "fast-inserter", "electric-energy-distribution-1"],
   steps=["Paste the oil site and its advanced version first: they make the plastic, batteries and lubricant.", "Connect the belts on the west side, and the lubricant pipe at the north-west.", "Send military science to the free lane of the lab block, and the ammo belt to your turrets.", "Take robots and roboports from the red chests."],
   expansion="Assemblers and inserters can be swapped for faster ones in place."),
 "base-1-first-hours": dict(title="Whole base 1: first hours", stage="start", order=1, summary="Smelters, the mall, red and green science at 60 a minute, 30 labs and starter ammo in one blueprint, all connected.",
   inputs=[{"item": "iron-ore", "per_min": 900, "where": "west side"}, {"item": "copper-ore", "per_min": 230, "where": "west side, below the iron; 900 while everything fills up"}, {"item": "coal", "per_min": 125, "where": "west side, below the copper"}, {"item": "stone", "per_min": 130, "where": "west side, bottom belt; only while the mall fills up"}],
   outputs=[{"item": "automation-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "logistic-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "firearm-magazine", "per_min": 55, "where": "south side, where the defence ring starts"}],
   requires=["automation", "logistics", "electronics", "logistic-science-pack"],
   steps=["Pick a flat place of about 200 by 160 tiles. The blueprint moves in steps of 32 tiles, so all base blueprints line up by themselves.", "Connect the four belts on the west side and the power.", "Put wood in the chest beside the small pole assembler.", "You can place it piece by piece: smelters first, then the mall, then science."],
   expansion="Paste base 2 over it: nothing has to be removed."),
 "base-ring": dict(title="Whole base: defence ring", stage="start", order=2, summary="Ammo belt, turrets and a wall around the whole base, with the ore belts and pipes already passing underneath.",
   inputs=[{"item": "firearm-magazine", "per_min": 55, "where": "from the base, south side; red ammo joins with base 2"}], outputs=[], requires=["gun-turret", "stone-wall", "logistics"],
   steps=["Paste it on the same spot as base 1; it lines up by itself.", "Move the ore belts to the underground belts outside the wall.", "Each side has a 4-tile gap in the wall so that you can walk out."],
   expansion="Add turrets between the others along the belt."),
 "base-2-robots": dict(title="Whole base 2: robots", stage="robots", order=1, summary="Paste it over base 1. It adds blue and military science at 60 a minute, the oil site, robots and red ammo, and removes nothing.",
   inputs=[{"item": "iron-ore", "per_min": 2600, "where": "west side, three belts"}, {"item": "copper-ore", "per_min": 890, "where": "west side"}, {"item": "coal", "per_min": 780, "where": "west side"}, {"item": "stone", "per_min": 700, "where": "west side, bottom belt"}, {"item": "crude-oil", "per_min": 3600, "where": "north side, left pipe"}, {"item": "water", "per_min": 900, "where": "north side, right pipe"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 35, "where": "straight into the labs; 60 with base 3"}, {"item": "military-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "piercing-rounds-magazine", "per_min": 15, "where": "onto the ammo ring"}],
   requires=["chemical-science-pack", "military-science-pack", "oil-processing", "battery", "automation-2", "fast-inserter", "electric-energy-distribution-1", "construction-robotics", "logistic-robotics"],
   steps=["Paste it on the same spot as base 1; pieces that are already there stay.", "Connect two more iron ore belts, crude oil and water.", "Robots start with base 3, because they need lubricant."],
   expansion="Paste base 3 over it after researching advanced oil processing."),
 "base-3-advanced-oil": dict(title="Whole base 3: advanced oil", stage="robots", order=2, summary="Paste it over base 2. Only recipes change: the same oil site gives twice as much, blue science reaches 60 a minute and the robots start.",
   inputs=[{"item": "iron-ore", "per_min": 2600, "where": "west side, three belts"}, {"item": "copper-ore", "per_min": 890, "where": "west side"}, {"item": "coal", "per_min": 780, "where": "west side"}, {"item": "stone", "per_min": 700, "where": "west side, bottom belt"}, {"item": "crude-oil", "per_min": 3600, "where": "north side, left pipe"}, {"item": "water", "per_min": 6800, "where": "north side, right pipe"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "military-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "construction-robot", "per_min": 5.5, "where": "red chest in the robots block"}, {"item": "logistic-robot", "per_min": 5.5, "where": "red chest in the robots block"}, {"item": "piercing-rounds-magazine", "per_min": 15, "where": "onto the ammo ring"}],
   requires=["advanced-oil-processing", "lubricant"], steps=["Paste it on the same spot as base 2."], expansion="Purple and yellow science connect on the east side."),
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
    import base, nauvis
    red_green = science_red_green()
    blue = science_blue(); robots = robot_factory()
    ports = {"science-red-green": red_green, "science-blue": blue, "robot-factory": robots}   # where the tests connect the belts
    json.dump({k: {"belts": [[j, *t] for j, t in r.inputs.items()], "sinks": r.exits, "fluids": [[f, t[0] - 1, t[1]] for f, t in r.pipes.items()]} for k, r in ports.items()}, open(os.path.join(os.path.dirname(TESTED), "ports.json"), "w"))
    for k, r in ports.items():  # the layout decides the order of the belts
        order = sorted(r.inputs, key=lambda j: r.inputs[j][1])
        need = groups(r.stage)[2]
        META[k]["inputs"] = [{"item": j, "per_min": round(need[j] + .4), "where": f"west side, belt {n + 1} from the top" + (", from the oil site" if j in ("plastic-bar", "sulfur", "battery") else "")} for n, j in enumerate(order)]
        META[k]["inputs"] += [{"item": f, "per_min": round(need[f] + .4), "where": "west side pipe, from the oil site"} for f in r.pipes]
        r.b.description = "West side, top to bottom: " + ", ".join(j.replace("-", " ") for j in order) + ". Products leave on the east side."
    red_green, blue, robots = red_green.b, blue.b, robots.b
    bps = {"smelter-column": smelter(), "smelter-tile": smelter_tile(), "ammo-starter": ammo_starter(), "defence-wall": defence(), "science-red-green": red_green,
           "labs": labs(), "science-blue": blue, "oil-site": oil(False), "oil-site-advanced": oil(True), "robot-factory": robots}
    for id, b in bps.items():
        if not b.powered: b.power("medium-electric-pole" if id in ("robot-factory", "oil-site", "oil-site-advanced") else "small-electric-pole"); b.powered = True
    # the whole base: once to count what it needs, then again with a mall that stocks exactly that
    parts = {"smelter": bps["smelter-column"], "labs": bps["labs"], "ammo": bps["ammo-starter"], "oil": bps["oil-site-advanced"],
             "robots": ports["robot-factory"], "science-blue": ports["science-blue"], "science-red-green": ports["science-red-green"]}
    for turn in range(2):
        parts["mall"] = base.mall(base.limits(Counter(e["name"] for e in whole.ents) if turn else Counter()))
        whole = nauvis.base(parts)
    bps["mall"] = parts["mall"]
    stages, base_ports = nauvis.stages(whole); bps.update(stages)
    json.dump(base_ports, open(os.path.join(os.path.dirname(TESTED), "base-ports.json"), "w"))
    tested = json.load(open(TESTED)) if os.path.exists(TESTED) else {}
    items = []
    for id, b in bps.items():
        if id != "base-ring": b.check()   # its first inserter row stands on belts of the base
        s = encode(b.obj())
        open(os.path.join(OUT, id + ".txt"), "w").write(s + "\n")
        m = {"id": id, **META[id], "power_kw": b.kw(), "tested": "in-game" if tested.get(id) == s else "calculated"}
        json.dump(m, open(os.path.join(OUT, id + ".json"), "w"), indent=1)
        if not id.startswith("base-"): items.append({**b.obj(), "index": len(items)})   # the base has its own pages
        print(id, len(b.ents), "entities", b.kw(), "kW", len(s), "chars")

    book = {"blueprint_book": {"item": "blueprint-book", "label": "Robot milestone", "icons": [{"signal": {"name": "construction-robot"}, "index": 1}],
            "blueprints": items, "active_index": 0, "version": 562954249764864}}
    json.dump({"id": "robot-milestone-book", "title": "Robot milestone (all in one book)", "stage": "robots", "order": 5,
               "summary": "Smelter, starter ammo, defence wall, mall, red, green and blue science, the oil site, labs and the robot factory in one blueprint book.",
               # everything at full rate, plates counted as ore (steel = 5 iron); stone furnaces burn 4 MJ coal
               "inputs": [{"item": "iron-ore", "per_min": 1910, "where": "iron smelters; 540 of it becomes steel"}, {"item": "copper-ore", "per_min": 815, "where": "copper smelter"},
                          {"item": "coal", "per_min": 625, "where": "217 for the smelters, 106 for the oil site, 300 for grenades"},
                          {"item": "water", "per_min": 6700, "where": "oil site"}, {"item": "stone", "per_min": 700, "where": "600 becomes bricks for military science; the mall uses the rest while it fills up"}, {"item": "crude-oil", "per_min": 3600, "where": "oil site"}],
               "outputs": META["science-red-green"]["outputs"] + META["science-blue"]["outputs"] + META["robot-factory"]["outputs"],
               "steps": ["Import the book once, then use the blueprints from it."],
               "tested": "in-game" if all(tested.get(k) == encode(v.obj()) for k, v in bps.items()) else "calculated"},
              open(os.path.join(OUT, "robot-milestone-book.json"), "w"), indent=1)
    open(os.path.join(OUT, "robot-milestone-book.txt"), "w").write(encode(book) + "\n")


if __name__ == "__main__":
    main()
