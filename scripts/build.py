#!/usr/bin/env python3
"""Generate every blueprint into ../blueprints. Usage: python3 scripts/build.py"""
import json, os, random, sys
from collections import Counter
from bplib import *
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
TESTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")
A2, CH, LONG, FAST = "assembling-machine-2", "chemical-plant", "long-handed-inserter", "fast-inserter"


from oil import fuel_site, oil_site, oil_wing
from nauvis import NOT_INWARD
from planner import groups
from realize import block


def robot_factory():
    """Robots, military science and ammo in one block; plastic, batteries and lubricant come from the oil site."""
    r = block("robots", "Robots, military science and ammo", ["construction-robot", "logistic-robot", "military-science-pack"], "",
                 [({"N": "military-science-pack"}, 8), ({"N": "piercing-rounds-magazine"}, 20)], fluids=["lubricant"])
    # military science takes the red ammo it needs, the ammo ring gets the rest
    f = next(e for e in r.b.ents if e.get("filter", {}).get("name") == "piercing-rounds-magazine")
    s = next(e for e in r.b.ents if e["name"] == "splitter" and "filter" not in e and e["position"] == {"x": f["position"]["x"] + 2, "y": f["position"]["y"]})
    s["output_priority"] = "left"
    return r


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


def smelter(n=24):
    """Two rows of n furnaces between ore and coal belts, plates on the middle belt. Design "Early Smelting (easy to do by hand)",
    https://factorioprints.xyz, https://www.factorio.school/view/-NR5CebXEP_hJ8qeNN8u, brought to 2.1. n is a multiple of 6."""
    b = BP("Smelter: 1 full yellow belt (iron, copper, steel, brick)", ["stone-furnace", "iron-plate"],
           "Ore from the east, or iron plates to make steel. Plates leave west. Coal comes from the north and passes on to the next smelter below. Design: Early Smelting, factorioprints.")
    w = 2 * n
    b.grid = (w + 5, 11); b.origin = (0, 0)
    b.add("underground-belt", w, 1, S, type="output"); b.belt((w, 2), (w, 2), last=S); b.splitter(w, 3, S); b.belt((w, 4), (w, 8)); b.add("underground-belt", w, 9, S, type="input")  # coal
    b.belt((w + 1, 4), (w + 1, 4), last=E); b.splitter(w + 2, 4, E); b.splitter(w + 4, 4, W)                 # coal from the west, ore from the east: one lane each
    b.belt((w + 3, 4), (w + 3, 0), (1, 0)); b.belt((w + 3, 5), (w + 3, 10), (1, 10)); b.belt((w - 2, 5), (0, 5))
    for i in range(n):
        x = 2 * i; ix = x + 1 - i % 2
        b.add("stone-furnace", x, 2); b.add("stone-furnace", x, 7)
        b.ins(ix, 1, N); b.ins(ix, 4, N); b.ins(ix, 6, S); b.ins(ix, 9, S)
    b.poles = [(x + d, y) for x in range(0, w, 12) for d in (3, 8) for y in (1, 6, 9)]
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


def fuel():
    b = fuel_site()
    assert b.route(['crude', 'acid', 'light', 'lubricant', 'heavy', 'petroleum', 'water'])
    return b


def rocket_parts():
    return block("rocket", "Rocket parts, silo and platform starter packs", ["rocket-silo", "low-density-structure", "processing-unit"], "",
                 [({"N": "low-density-structure", "S": "processing-unit"}, 8)], fluids=["lubricant", "water", "acid"])


def purple_yellow():
    """The player's own block, made in the game (scripts/purple-yellow.txt). Added here: the three pipe ends on its south side."""
    b = BP.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "purple-yellow.txt")).read(), "Purple and yellow science",
                ["production-science-pack", "utility-science-pack"],
                "North side: ten belts of iron ore, eight of copper ore (signs show which), one of coal. West side: coal, then stone twice. South side pipes from west to east: lubricant, sulfuric acid, petroleum. Both sciences leave south on one belt.")
    for x in (50, 76, 108):
        b.pipes[x, 116] = (str(x), {S}); b.add("pipe-to-ground", x, 116, S)
    return b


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
            if k: b.ins(x, -1 - 4 * k, S, **NOT_INWARD); b.ins(x, 2 + 4 * k, N, **NOT_INWARD)
    b.poles = [(x, y) for x in (2, 8, 14) for y in (-9, -5, -1, 2, 6, 10)]
    return b


META = {
 "smelter-column": dict(title="Smelter column", stage="start", order=10, summary="48 stone furnaces that turn one full yellow belt of ore into plates; the same blueprint makes steel or bricks. Design: Early Smelting (easy to do by hand), from factorioprints.",
   source={"title": "Early Smelting (easy to do by hand)", "url": "https://fbe.factorygamefan.com/?source=https://factorioprints.xyz/api/blueprintData/4ca8459a62911b0c07d4af1f7633785978ab4248/position/0"},
   inputs=[{"item": "iron-ore", "per_min": 900, "where": "east side, row 5 from the top"}, {"item": "coal", "per_min": 65, "where": "north side, into the underground belt 5 tiles from the east edge"}], outputs=[{"item": "iron-plate", "per_min": 900, "where": "west side, centre belt"}],
   requires=["logistics", "electronics"], steps=["Paste more columns directly above or below; power and coal pass from one to the next, so coal is connected only once, at the top.", "Each column needs its own ore belt on the east side.", "Feed a column with iron plates instead of ore to make 180 steel per minute.", "Press H to flip it if your ore comes from the west."],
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
 "rocket-fuel-site": dict(title="Rocket fuel site", stage="space", order=4, summary="Turns crude oil into rocket fuel first, then uses the petroleum that comes with it for plastic, and adds acid and lubricant pipes for the rocket parts block.",
   inputs=[{"item": "coal", "per_min": 60, "where": "west side, upper belt, north lane"}, {"item": "iron-plate", "per_min": 2, "where": "west side, upper belt, south lane"}, {"item": "crude-oil", "per_min": 3600, "where": "south-east pipe"}, {"item": "water", "per_min": 5000, "where": "south-east pipe, below the crude"}],
   outputs=[{"item": "rocket-fuel", "per_min": 12, "where": "east side belt"}, {"item": "plastic-bar", "per_min": 100, "where": "west side, lower belt"}, {"item": "lubricant", "per_min": 100, "where": "east side, upper pipe"}, {"item": "sulfuric-acid", "per_min": 100, "where": "east side, lower pipe"}],
   requires=["rocket-fuel", "advanced-oil-processing", "lubricant", "sulfur-processing"], steps=["Connect crude and water at the south-east corner and one belt with coal and iron on the west side.", "Light oil is only cracked while its tank holds more than 5,000, so rocket fuel always comes first."],
   expansion="Paste a second one beside it for more launches."),
 "rocket-parts": dict(title="Rocket parts and silo", stage="space", order=5, summary="Makes the low density structures and processing units for a rocket every 5 minutes, and also builds the silo itself, the landing pad and platform starter packs.",
   inputs=[], outputs=[{"item": "low-density-structure", "per_min": 10, "where": "east side, north lane"}, {"item": "processing-unit", "per_min": 10, "where": "east side, south lane"},
     {"item": "rocket-silo", "per_min": 0.03, "where": "red chest beside its assembler; stops at 1"}, {"item": "cargo-landing-pad", "per_min": 0.03, "where": "red chest; stops at 1"}, {"item": "space-platform-starter-pack", "per_min": 0.03, "where": "red chest; stops at 1"}],
   requires=["rocket-silo", "low-density-structure", "processing-unit", "concrete", "lubricant"], steps=["Connect the belts and pipes on the west side.", "Take the silo from its red chest after about 40 minutes and place it beside the output belt.", "Run rocket fuel to the silo from the rocket fuel site."],
   expansion="Assemblers can be swapped for faster ones in place."),
 "science-purple-yellow": dict(title="Purple and yellow science", stage="space", order=20, summary="One big block with its own smelters: ore in, 65 purple and 55 yellow science packs per minute out on one belt.",
   inputs=[{"item": "iron-ore", "per_min": 5300, "where": "north side, ten belts in five pairs from the west"}, {"item": "copper-ore", "per_min": 4100, "where": "north side, the next eight belts in four pairs"},
     {"item": "coal", "per_min": 950, "where": "west side, upper belt, for the furnaces; and the single belt between the last two copper pairs, for plastic"}, {"item": "stone", "per_min": 780, "where": "west side, the two belts below the coal"},
     {"item": "petroleum-gas", "per_min": 9500, "where": "south side, east pipe"}, {"item": "sulfuric-acid", "per_min": 1200, "where": "south side, middle pipe"}, {"item": "lubricant", "per_min": 310, "where": "south side, west pipe"}],
   outputs=[{"item": "production-science-pack", "per_min": 65, "where": "south side, west lane"}, {"item": "utility-science-pack", "per_min": 55, "where": "south side, east lane"}],
   requires=["production-science-pack", "utility-science-pack", "low-density-structure", "processing-unit", "robotics", "advanced-material-processing-2", "effect-transmission", "productivity-module", "speed-module"],
   steps=["Paste it with the pipes to the south, toward the oil site.", "Connect the ore belts: the signs on the north side show iron and copper.", "It asks for 288 productivity modules and 70 speed modules; before you have them it makes about 35 purple and 40 yellow per minute."],
   expansion="Better modules and furnaces go in place."),
 "oil-extension": dict(title="Oil site extension", stage="space", order=21, summary="Eight refineries whose oil is cracked completely: 9,300 petroleum gas per minute, almost four times the first oil site. It joins the same crude and water pipes.",
   inputs=[{"item": "crude-oil", "per_min": 9600, "where": "east side, bottom pipe"}, {"item": "water", "per_min": 9500, "where": "east side pipe"}],
   outputs=[{"item": "petroleum-gas", "per_min": 9300, "where": "east side, middle pipe"}], requires=["advanced-oil-processing"], steps=["Connect crude and water on the east side.", "Take petroleum from the pipe in the middle of the east side."],
   expansion="Put speed modules in the refineries."),
 "base-1-first-hours": dict(title="Whole base 1: first hours", stage="start", order=1, summary="Smelters, the mall, red and green science at 60 a minute, 30 labs and starter ammo in one blueprint, all connected.",
   inputs=[{"item": "iron-ore", "per_min": 900, "where": "west side, fourth belt from the north"}, {"item": "copper-ore", "per_min": 230, "where": "west side, third belt from the north; 900 while everything fills up"}, {"item": "coal", "per_min": 125, "where": "west side, second belt from the north"}, {"item": "stone", "per_min": 130, "where": "west side, northernmost belt; only while the mall fills up"}],
   outputs=[{"item": "automation-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "logistic-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "firearm-magazine", "per_min": 55, "where": "south side, where the defence ring starts"}],
   requires=["automation", "logistics", "electronics", "logistic-science-pack"],
   steps=["Pick a flat place of about 200 by 160 tiles. The blueprint moves in steps of 32 tiles, so all base blueprints line up by themselves.", "Connect the four belts on the west side and the power.", "Put wood in the chest beside the small pole assembler.", "You can place it piece by piece: smelters first, then the mall, then science."],
   expansion="Paste base 2 over it: nothing has to be removed."),
 "base-ring": dict(title="Whole base: defence ring", stage="start", order=2, summary="Ammo belt, turrets and a wall around the whole base, with the ore belts and pipes already passing underneath.",
   inputs=[{"item": "firearm-magazine", "per_min": 55, "where": "from the base, south side; red ammo joins with base 2"}], outputs=[], requires=["gun-turret", "stone-wall", "logistics"],
   steps=["Paste it on the same spot as base 1; it lines up by itself.", "Move the ore belts to the underground belts outside the wall.", "Each side has a 4-tile gap in the wall so that you can walk out."],
   expansion="Add turrets between the others along the belt."),
 "base-2-robots": dict(title="Whole base 2: robots", stage="robots", order=1, summary="Paste it over base 1. It adds blue and military science at 60 a minute, the oil site, robots and red ammo, and removes nothing.",
   inputs=[{"item": "iron-ore", "per_min": 2600, "where": "west side, three belts"}, {"item": "copper-ore", "per_min": 890, "where": "west side, third belt from the north"}, {"item": "coal", "per_min": 780, "where": "west side, second belt from the north"}, {"item": "stone", "per_min": 700, "where": "west side, northernmost belt"}, {"item": "crude-oil", "per_min": 3600, "where": "south side, left pipe"}, {"item": "water", "per_min": 900, "where": "south side, right pipe"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 35, "where": "straight into the labs; 60 with base 3"}, {"item": "military-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "piercing-rounds-magazine", "per_min": 15, "where": "onto the ammo ring"}],
   requires=["chemical-science-pack", "military-science-pack", "oil-processing", "battery", "automation-2", "fast-inserter", "electric-energy-distribution-1", "construction-robotics", "logistic-robotics"],
   steps=["Paste it on the same spot as base 1; pieces that are already there stay.", "Connect two more iron ore belts, crude oil and water.", "Robots start with base 3, because they need lubricant."],
   expansion="Paste base 3 over it after researching advanced oil processing."),
 "base-3-advanced-oil": dict(title="Whole base 3: advanced oil", stage="robots", order=2, summary="Paste it over base 2. Only recipes change: the same oil site gives twice as much, blue science reaches 60 a minute and the robots start.",
   inputs=[{"item": "iron-ore", "per_min": 2600, "where": "west side, three belts"}, {"item": "copper-ore", "per_min": 890, "where": "west side, third belt from the north"}, {"item": "coal", "per_min": 780, "where": "west side, second belt from the north"}, {"item": "stone", "per_min": 700, "where": "west side, northernmost belt"}, {"item": "crude-oil", "per_min": 3600, "where": "south side, left pipe"}, {"item": "water", "per_min": 6800, "where": "south side, right pipe"}],
   outputs=[{"item": "chemical-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "military-science-pack", "per_min": 60, "where": "straight into the labs"}, {"item": "construction-robot", "per_min": 5.5, "where": "red chest in the robots block"}, {"item": "logistic-robot", "per_min": 5.5, "where": "red chest in the robots block"}, {"item": "piercing-rounds-magazine", "per_min": 15, "where": "onto the ammo ring"}],
   requires=["advanced-oil-processing", "lubricant"], steps=["Paste it on the same spot as base 2."], expansion="Paste base 4 over it for the rocket silo and white science."),
 "base-4-rocket": dict(title="Whole base 4: rocket silo and white science", stage="space", order=1, summary="Paste it over base 3. It adds a second area to the east with a rocket silo that gets parts for a rocket every 5 minutes, and a landing pad whose white science goes straight to the labs. It removes nothing.",
   inputs=[{"item": "iron-ore", "per_min": 900, "where": "east side"}, {"item": "copper-ore", "per_min": 900, "where": "east side"}, {"item": "stone", "per_min": 45, "where": "east side"}, {"item": "coal", "per_min": 260, "where": "east side"}, {"item": "crude-oil", "per_min": 3600, "where": "south side, left pipe of the east part"}, {"item": "water", "per_min": 5000, "where": "south side, right pipe of the east part"}],
   outputs=[{"item": "rocket-part", "per_min": 10, "where": "in the silo"}, {"item": "space-science-pack", "per_min": 60, "where": "from the landing pad into the labs, as fast as your platform sends it"}, {"item": "space-platform-starter-pack", "per_min": 0.05, "where": "red chest in the rocket parts block"}],
   requires=["rocket-silo", "low-density-structure", "processing-unit", "rocket-fuel", "concrete", "space-science-pack"], steps=["Paste it on the same spot as base 3.", "The silo and the landing pad are built by the rocket parts block itself; robots place them when they are ready.", "The landing pad already asks for white science."],
   expansion="Paste base 5 over it for purple and yellow science."),
 "base-ring-east": dict(title="Whole base: defence ring, east part", stage="space", order=2, summary="Ammo belt, turrets and wall around the rocket area, fed by the end of the first ring.",
   inputs=[{"item": "firearm-magazine", "per_min": 55, "where": "from the first ring"}], outputs=[], requires=["gun-turret", "stone-wall", "logistics"], steps=["Paste it on the same spot, after base 4."], expansion="Add turrets between the others along the belt."),
 "base-5-purple-yellow": dict(title="Whole base 5: purple and yellow science", stage="space", order=3, summary="Paste it over base 4. It adds a big block to the north that turns ore into 65 purple and 55 yellow science a minute, sends both to the labs, and makes the first oil site almost four times bigger. It removes nothing.",
   inputs=[{"item": "iron-ore", "per_min": 5300, "where": "north side, ten belts in five pairs from the west"}, {"item": "copper-ore", "per_min": 4100, "where": "north side, the next eight belts in four pairs"}, {"item": "coal", "per_min": 950, "where": "west side of the north area, and one belt on the north side between the last two copper pairs"}, {"item": "stone", "per_min": 780, "where": "west side of the north area"}, {"item": "crude-oil", "per_min": 13200, "where": "south side of the first area, the same pipe as before"}, {"item": "water", "per_min": 19500, "where": "south side of the first area, the same pipe as before"}],
   outputs=[{"item": "production-science-pack", "per_min": 65, "where": "straight into the labs"}, {"item": "utility-science-pack", "per_min": 55, "where": "straight into the labs"}],
   requires=["production-science-pack", "utility-science-pack", "advanced-oil-processing", "low-density-structure", "processing-unit", "advanced-material-processing-2", "effect-transmission", "productivity-module", "speed-module"],
   steps=["Paste it on the same spot as base 4. Two mall assemblers switch to steel furnaces and red belts, so stock those first.", "Connect the ore belts; the signs on the north side show iron and copper.", "Add pumpjacks and pumps to the two pipes on the south side: this stage uses almost four times more crude oil.", "Craft the 35 beacons, 20 red undergrounds and 13 red splitters in any free assembler. The 288 productivity and 70 speed modules can come later: without them the block makes about 35 purple and 40 yellow per minute.", "While the mall fills its chests, red and green science run slower."],
   expansion="Next steps: better modules, more beacons, then foundries from Vulcanus."),
 "base-ring-north": dict(title="Whole base: defence ring, north part", stage="space", order=4, summary="Ammo belt, turrets and wall around the purple and yellow area, fed by the end of the east ring.",
   inputs=[{"item": "firearm-magazine", "per_min": 55, "where": "from the east ring"}], outputs=[], requires=["gun-turret", "stone-wall", "logistics"], steps=["Paste it on the same spot, after base 5."], expansion="Add turrets between the others along the belt."),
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
    blue = science_blue(); robots = robot_factory(); rocket = rocket_parts(); block5 = purple_yellow(); wing = oil_wing()
    ports = {"science-red-green": red_green, "science-blue": blue, "robot-factory": robots, "rocket-parts": rocket}   # where the tests connect the belts
    json.dump({k: {"belts": [[j.split("#")[0], *t] for j, t in r.inputs.items()], "sinks": r.exits, "fluids": [[{"acid": "sulfuric-acid"}.get(f, f), t[0] - 1, t[1]] for f, t in r.pipes.items()]} for k, r in ports.items()}, open(os.path.join(os.path.dirname(TESTED), "ports.json"), "w"))
    for k, r in ports.items():  # the layout decides the order of the belts
        order = sorted(r.inputs, key=lambda j: r.inputs[j][1]); item = lambda j: j.split("#")[0]
        need = groups(r.stage)[2]; split = Counter(map(item, order)); site = ", from the rocket fuel site" if k == "rocket-parts" else ", from the oil site"
        full = lambda f: {"acid": "sulfuric-acid"}.get(f, f)
        META[k]["inputs"] = [{"item": item(j), "per_min": round((r.loads[j] if split[item(j)] > 1 else need[j]) + .4), "where": f"west side, belt {n + 1} from the top" + (site if j in ("plastic-bar", "sulfur", "battery") else "")} for n, j in enumerate(order)]
        META[k]["inputs"] += [{"item": full(f), "per_min": round(need[full(f)] + .4), "where": "west side pipe" + ("" if f == "water" else site)} for f in r.pipes]
        r.b.description = "West side, top to bottom: " + ", ".join(item(j).replace("-", " ") for j in order) + ". Products leave on the east side."
    red_green, blue, robots, rocket = (r.b for r in ports.values())
    bps = {"smelter-column": smelter(), "smelter-tile": smelter_tile(), "ammo-starter": ammo_starter(), "defence-wall": defence(), "science-red-green": red_green,
           "labs": labs(), "science-blue": blue, "oil-site": oil(False), "oil-site-advanced": oil(True), "rocket-fuel-site": fuel(), "oil-extension": wing, "science-purple-yellow": block5, "robot-factory": robots, "rocket-parts": rocket}
    for id, b in bps.items():
        if not b.powered: b.power("medium-electric-pole" if id in ("robot-factory", "oil-site", "oil-site-advanced", "rocket-fuel-site") else "small-electric-pole"); b.powered = True
    # the whole base: once to count what it needs, then again with a mall that stocks exactly that
    parts = {"labs": bps["labs"], "ammo": bps["ammo-starter"], "oil": bps["oil-site-advanced"],
             "robots": ports["robot-factory"], "science-blue": ports["science-blue"], "science-red-green": ports["science-red-green"], "rocket-parts": ports["rocket-parts"], "rocket-fuel-site": bps["rocket-fuel-site"],
             "oil-wing": wing, "purple-yellow": block5}
    for name, n in (("smelter-west", 24), ("smelter-small-west", 12), ("smelter-east", 24)):   # west: plates leave west
        parts[name] = smelter(n); parts[name].power("small-electric-pole")
        if name == "smelter-east": parts[name].mirror()
    for turn in range(2):
        parts["mall"] = base.mall(base.limits(Counter(e["name"] for e in whole.ents if e["_s"] in nauvis.EARLY) if turn else Counter()))   # later stages raise the limits
        whole = nauvis.base(parts)
    bps["mall"] = parts["mall"]
    stages, base_ports = nauvis.stages(whole); bps.update(stages)
    json.dump(base_ports, open(os.path.join(os.path.dirname(TESTED), "base-ports.json"), "w"))
    tested = json.load(open(TESTED)) if os.path.exists(TESTED) else {}
    items = []
    for id, b in bps.items():
        if "ring" not in id and "purple-yellow" not in id: b.check()   # the player's block has a few spare inserters; for rings, its first inserter row stands on belts of the base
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
