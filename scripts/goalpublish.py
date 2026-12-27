#!/usr/bin/env python3
"""Goal-down optimiser: publish a generated base as the whole base of the site.
Usage: goalpublish.py <base.pkl> <log of goalgame.py for the same base>
Writes blueprints/base-*.txt and .json, base-ports.json for test_base.py, and marks the blueprints as tested if the log shows a clean run."""
import json, math, os, pickle, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, goalgame
from bplib import encode

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SAME = "Paste it on the same spot; it lines up by itself, and pieces that are already there stay."
row = lambda item, n, where=None: {"item": item, "per_min": n, **({"where": where} if where else {})}
labs = lambda *p: [row(f"{j}-science-pack", 60, "straight into the labs") for j in p]
# per stage: what the base used in the game at full rate, and what it makes
USE = {1: {"iron-ore": 3400, "copper-ore": 550, "coal": 420, "stone": 220},
       2: {"iron-ore": 4500, "copper-ore": 810, "coal": 970, "stone": 610, "crude-oil": 3600, "water": 7100},
       3: {"iron-ore": 5100, "copper-ore": 1600, "coal": 1100, "stone": 960, "crude-oil": 7200, "water": 12200},
       4: {"iron-ore": 7500, "copper-ore": 5700, "coal": 2200, "stone": 1400, "crude-oil": 14400, "water": 23200}}
META = {
 1: dict(id="base-1-first-hours", title="Whole base 1: red and green science", stage="start", order=1,
   summary="Smelters, the mall, red and green science at 60 a minute, 60 labs and yellow ammo in one blueprint, all connected. You add the power plant, mines and oil wells. Building all four stages takes an estimated 3 h 26 min, or 3 h 46 min with the ammo ring and the wall.",
   outputs=labs("automation", "logistic") + [row("firearm-magazine", 55, "south side, where the ammo ring starts")],
   requires=["automation", "logistics", "electronics", "steel-processing", "electric-energy-distribution-1", "logistic-science-pack"],
   steps=["Pick a flat place of about 410 by 340 tiles for the whole base with its ring. The blueprint moves in steps of 32 tiles, so all base blueprints line up by themselves.",
          "Build these yourself, because no stage contains them: the power plant, the mines and the oil wells. The mall makes the drills, pumpjacks, boilers, steam engines and offshore pumps for them.",
          "Put wood in the chest beside the small pole assembler.", "You can place it piece by piece: one iron and one copper smelter first, then the mall, then science."],
   expansion="Paste base 2 over it: nothing has to be removed."),
 2: dict(id="base-2-robots", title="Whole base 2: blue and military science, robots", stage="robots", order=1,
   summary="Paste it over base 1. It adds blue and military science at 60 a minute, an oil site, robots, roboports and red ammo, and removes nothing.",
   outputs=[row("chemical-science-pack", 60, "straight into the labs; about 35 until advanced oil processing")] + labs("military") + [row("construction-robot", 5, "steel chest in the robots block, after advanced oil processing"), row("logistic-robot", 5, "steel chest in the robots block, once the construction robots are stocked"), row("piercing-rounds-magazine", 15, "onto the ammo ring")],
   requires=["chemical-science-pack", "military-science-pack", "oil-processing", "battery", "automation-2", "fast-inserter", "construction-robotics", "logistic-robotics"],
   steps=[SAME, "The three refineries start on basic oil. As soon as advanced oil processing is researched, set them to that recipe: blue science speeds up and the robots start.", "The robots block makes roboports, but the blueprint places none: put them where you want robots to work, then drop robots in.", "Blue science takes about 30 minutes to reach full speed, and the older sciences run slower while the new belts fill."],
   expansion="Paste base 3 over it for the rocket silo."),
 3: dict(id="base-3-rocket", title="Whole base 3: rocket silo and white science", stage="space", order=1,
   summary="Paste it over base 2. It adds rocket parts, rocket fuel, the silo and a landing pad whose white science goes straight to the labs. It removes nothing.",
   outputs=[row("rocket-part", 10, "in the silo"), row("space-science-pack", 60, "from the landing pad into the labs, as fast as your platform sends it")],
   requires=["rocket-silo", "low-density-structure", "processing-unit", "rocket-fuel", "concrete", "space-science-pack"],
   steps=[SAME, "The rocket parts block makes the silo and the landing pad itself; place them when they are ready.", "The landing pad already asks for white science."],
   expansion="Paste base 4 over it for purple and yellow science."),
 4: dict(id="base-4-purple-yellow", title="Whole base 4: purple and yellow science", stage="space", order=2,
   summary="Paste it over base 3. It adds purple and yellow science at 60 a minute, without modules or beacons, and removes nothing.",
   outputs=labs("production", "utility"),
   requires=["production-science-pack", "utility-science-pack", "low-density-structure", "processing-unit", "advanced-material-processing-2", "productivity-module", "robotics"],
   steps=[SAME, "Let the mall stock belts first: this stage places about 11,400.", "Add oil wells: this stage uses twice as much crude oil.", "It takes about 40 minutes until every science runs at 60 a minute."],
   expansion="Next steps: modules and beacons, then foundries from Vulcanus."),
 G.RING: dict(id="base-ring", title="Whole base: ammo ring", stage="start", order=2,
   summary="Ammo belt with 176 gun turrets around the whole base, with the ore belts and pipes already passing underneath.",
   inputs=[row("firearm-magazine", 55, "from the base, south side; red ammo joins with base 2")], outputs=[], requires=["gun-turret", "logistics"],
   steps=["Paste it on the same spot as base 1; it lines up by itself.", "Move the ore belts to the underground belts outside the ring."], expansion="Add turrets between the others along the belt."),
 G.WALL: dict(id="base-wall", title="Whole base: wall", stage="robots", order=2,
   summary="1,428 wall pieces around the ammo ring. It is separate because it can wait until base 2, which saves over an hour at the start.",
   inputs=[row("stone-wall", 10, "from the mall; any rate is fine")], outputs=[], requires=["stone-wall"],
   steps=["Paste it on the same spot, after the ammo ring.", "Each side has a gap so that you can walk out."], expansion="Double it where attacks are heavy."),
}


def where(b, item, n):
    """Where the belts of an item come in, as places a player can count: west side from the north, north side from the west."""
    born = {t: e["_s"] for t, e in b.tile.items()}
    ports = [(j, o, born[t]) for j, l in G.inputs(b).items() for t, o in zip(l, b.outer[j])]
    west = sorted((p for p in ports if p[1][0] < b.ring[0]), key=lambda p: p[1][1]); north = sorted((p for p in ports if p[1][0] >= b.ring[0]), key=lambda p: p[1][0])
    out = []
    for side, l, start in (("west", west, "north"), ("north", north, "west")):
        k = [str(i + 1) for i, p in enumerate(l) if p[0] == item and p[2] <= n]
        if k: out.append(f"{side} side, belt{'s' * (len(k) > 1)} {' and '.join([', '.join(k[:-1]), k[-1]] if len(k) > 1 else k)} of {len(l)} from the {start}")
    return "; ".join(out)


def main():
    b = pickle.load(open(sys.argv[1], "rb")); log = open(sys.argv[2]).read(); st = G.finish(b); ports = goalgame.ports(b, st)
    rate = [float(v) for v in re.findall(r"labs ([\d.]+)", log)]
    ok = bool(rate) and rate[-1] >= 55 and not any(w in log for w in ("GHOST LEFT", "REMOVED", "SPLIT", "UNPOWERED", "no belt", "rror"))
    path = os.path.join(ROOT, "scripts", "tested.json"); tested = {k: v for k, v in json.load(open(path)).items() if not k.startswith("base-")}
    for f in os.listdir(os.path.join(ROOT, "blueprints")):
        if f.startswith("base-"): os.remove(os.path.join(ROOT, "blueprints", f))
    for k, s in zip((1, 2, 3, 4, G.RING, G.WALL), st):
        m = dict(META[k]); text = encode(s.obj()); kw = s.kw()
        if k < G.RING:
            m["inputs"] = [row(j, n, {"crude-oil": "south side, left pipe", "water": "south side, right pipe"}.get(j) or where(b, j, k)) for j, n in USE[k].items()]
            m["steps"] = m["steps"] + [f"Power: about {math.ceil(kw / 9000) * 10} steam engines in total at this stage."]
        if ok: tested[m["id"]] = text
        out = os.path.join(ROOT, "blueprints", m["id"]); open(out + ".txt", "w").write(text + "\n")
        json.dump({**m, "power_kw": kw, "tested": "in-game" if ok else "calculated"}, open(out + ".json", "w"), indent=1); print(m["id"], len(s.ents), kw, "tested" if ok else "calculated")
    for p in ports:
        p["id"] = META[int(p["id"])]["id"]; p["packs"] = len(p["packs"]); del p["string"]
    json.dump(dict(stages=ports, dx=-b.origin[0], dy=-b.origin[1]), open(os.path.join(ROOT, "scripts", "base-ports.json"), "w"))
    json.dump(tested, open(path, "w"), indent=1)


if __name__ == "__main__":
    main()
