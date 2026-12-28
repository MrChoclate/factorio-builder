#!/usr/bin/env python3
"""Goal-down optimiser: publish a generated base on the site as books of small building steps, each with its materials.
Usage: goalpublish.py <base.pkl> <log of goalgame.py for the same base> <hours of the scripted player, e.g. "6 h 10 min"> <the same until all sciences stand>
Writes blueprints/base-*.txt and .json, and marks them as tested if the log shows a clean run."""
import base64, json, math, os, pickle, re, sys, zlib
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, goalsteps
from bplib import encode

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SAME = "Every step also holds all steps before it, so paste it over what already stands, in the order of the book. Hold Ctrl+Shift when you paste: later steps replace stone furnaces and yellow belts of the smelters by steel furnaces and red belts on the same spot."
row = lambda item, n, where=None: {"item": item, "per_min": n, **({"where": where} if where else {})}
labs = lambda *p: [row(f"{j}-science-pack", 60, "straight into the labs") for j in p]
WORDS = {"copper-plate": "copper", "iron-plate": "iron", "stone-brick": "bricks", "steel": "steel", "rg": "red and green science", "labs": "labs", "mall": "mall", "ammo": "ammo", "oil": "oil", "blue": "blue science",
         "mil": "military science", "robots": "robots", "fuel": "rocket fuel", "rocket": "rocket parts", "modules": "modules", "pl": "plastic", "purple": "purple science", "rails": "rails", "furnaces": "electric furnaces",
         "battery": "batteries", "pu": "processing units", "frames": "robot frames", "lds": "low density structure", "yellow": "yellow science", "pad": "landing pad", "silo": "rocket silo", "beacons": "shop for beacons and speed modules"}
# stages in a book; the silo stands in the last step, because its materials take longest
ROCKETS = (11,)          # the book with the last stage; the silo step is in it too
BOOKS = {
 (1,): dict(id="base-1-bootstrap", title="Whole base 1: bootstrap and mall", stage="start", order=1,
   summary="Starts with one assembler and one furnace: ten tiny steps with burner drills, then the mall. You make nothing by hand. A scripted player built the whole base in the game in @T@.",
   outputs=[row("automation-science-pack", 15, "straight into three labs")], requires=[],
   steps=["Pick a flat place of about @S@ tiles for the whole base with its ring. The blueprints move in steps of 32 tiles, so they all line up by themselves.",
          "Every step also holds all steps before it: paste it over what already stands, and only the new pieces are added. Its description lists the materials of the new pieces; start when you have them all.",
          "The burner drills need ore under them. The ones on coal, and the first two on stone, are not in the blueprint, because they can stand on any patch. Put the bootstrap on ore if you can; otherwise mine the ore elsewhere and carry it to the furnaces.",
          "The first boilers need coal on the belt from the east side: three drills are enough for this book.",
          "Put the parts into the five assemblers of the bootstrap by hand until their belts arrive, and wood in the chest beside the small pole assembler."],
   expansion="Go on with the second book: nothing has to be removed."),
 (2, 3): dict(id="base-2-red-green", title="Whole base 2: red and green science, ammo", stage="start", order=2,
   summary="Smelters on electric drills, red and green science at 60 a minute, 60 labs, steel, and yellow ammo for the ring.",
   outputs=labs("automation", "logistic") + [row("firearm-magazine", 40, "south side, where the ammo ring starts")],
   requires=["automation", "logistics", "electronics", "steel-processing", "electric-energy-distribution-1", "logistic-science-pack"], steps=[], expansion="Go on with the third book."),
 (4, 5): dict(id="base-3-blue-robots", title="Whole base 3: blue and military science, robots", stage="robots", order=1,
   summary="Adds oil, blue and military science at 60 a minute, robots, roboports and red ammo.",
   outputs=labs("chemical", "military") + [row("construction-robot", 5, "steel chest in the robots block"), row("logistic-robot", 5, "steel chest in the robots block, once the construction robots are stocked"), row("piercing-rounds-magazine", 15, "onto the ammo ring")],
   requires=["chemical-science-pack", "military-science-pack", "oil-processing", "battery", "automation-2", "fast-inserter", "construction-robotics", "logistic-robotics"],
   steps=["The refineries start on basic oil. Step @A@ switches them to advanced oil, which the robots need, so research advanced oil processing before you paste it.", "The base places no roboports: put them where you want robots to work, then drop robots in."], expansion="Go on with the last book."),
 (6, 7, 8, 9, 10): dict(id="base-4-purple-yellow", title="Whole base 4: rocket parts, purple and yellow science", stage="space", order=1,
   summary="Adds rocket parts, and purple and yellow science at 60 a minute. All sciences but the white one run at the end of this book; a scripted player got there in @U@.",
   outputs=labs("production", "utility"),
   requires=["low-density-structure", "processing-unit", "rocket-fuel", "concrete", "production-science-pack", "utility-science-pack", "advanced-material-processing-2", "productivity-module", "robotics"],
   steps=["New belts take 20 to 40 minutes to fill, and the older sciences run slower meanwhile."],
   expansion="Go on with the last book."),
 ROCKETS: dict(id="base-5-rocket-a-minute", title="Whole base 5: one rocket a minute", stage="space", order=2,
   summary="Adds the rocket silo with four productivity modules and six beacons, and the fuel, processing units and low density structures for one rocket a minute, while all sciences go on at 60 a minute.",
   outputs=[row("rocket", 1, "in the silo; send it by hand or let your platforms ask for it"), row("space-science-pack", 60, "from the landing pad into the labs, as fast as your platform sends it")],
   requires=["rocket-silo", "speed-module", "productivity-module", "effect-transmission", "concrete", "low-density-structure", "processing-unit", "rocket-fuel", "space-science-pack"],
   steps=["The small shop with beacons and speed modules needs about 40 minutes for all of them; go on with the other steps meanwhile.", "Put the modules in by hand if you have no robots: two speed modules in each beacon, three in the plant that cracks light oil in each of the four fuel sites, four productivity modules in the silo, three in each plastic plant and two in each rocket fuel machine of the new fuel sites. The productivity modules lie in the iron chest at the east end of the module block.", "The silo comes last because its processing units take longest. Place it earlier if you have them."],
   expansion="Next step: better modules, and foundries from Vulcanus."),
}
META = {
 G.RING: dict(id="base-ring", title="Whole base: ammo ring", stage="start", order=2,
   summary="Ammo belt with 176 gun turrets around the whole base, with the ore belts and pipes already passing underneath.",
   inputs=[row("firearm-magazine", 55, "from the base, south side; red ammo joins with the third book")], outputs=[], requires=["gun-turret", "logistics"],
   steps=["Paste it on the same spot as the first book; it lines up by itself.", "Move the ore belts to the underground belts outside the ring.", "The second blueprint of the book is the same ring with red ore belts. Paste it over the first with Ctrl+Shift once the smelters behind it have red belts."], expansion="Add turrets between the others along the belt."),
 G.WALL: dict(id="base-wall", title="Whole base: wall", stage="robots", order=2,
   summary="1,428 wall pieces around the ammo ring. It is separate because it can wait until blue science.",
   inputs=[row("stone-wall", 10, "from the mall; any rate is fine")], outputs=[], requires=["stone-wall"],
   steps=["Paste it on the same spot, after the ammo ring.", "Each side has a gap so that you can walk out."], expansion="Double it where attacks are heavy."),
}


def where(b, item, n):
    """Where the belts of an item come in, as places a player can count: west side from the north, north side from the west."""
    born = {t: e["_s"] for t, e in b.tile.items()}
    ports = [(j, o, born[t]) for j, l in G.inputs(b).items() for t, o in zip(l, b.outer[j])]
    west = sorted((p for p in ports if p[1][0] < b.ring[0]), key=lambda p: p[1][1]); east = sorted((p for p in ports if p[1][0] > b.ring[2]), key=lambda p: p[1][1]); north = sorted((p for p in ports if b.ring[0] <= p[1][0] <= b.ring[2]), key=lambda p: p[1][0])
    out = []
    for side, l, start in (("west", west, "north"), ("north", north, "west"), ("east", east, "north")):
        k = [str(i + 1) for i, p in enumerate(l) if p[0] == item and p[2] <= n]
        if k: out.append(f"{side} side, belt{'s' * (len(k) > 1)} {' and '.join([', '.join(k[:-1]), k[-1]] if len(k) > 1 else k)} of {len(l)} from the {start}")
    return "; ".join(out)


def title(st):
    """What a step builds, in words."""
    if st.get("hand_fed"): n = st["name"].split(": ")[1]; return "Bootstrap: " + n
    out = []
    if st["name"].startswith("upgrade smelters"): return "Upgrade smelters to steel furnaces and red belts"
    for q in st["name"].split(", "):
        k = re.match(r"[a-z-]+?(?=\d*\+?$|\d)", q); w = "beacons for the silo" if q == "silo+" else k and WORDS.get(k[0])
        if w and w not in out: out.append(w)
    out.sort(key=lambda w: w in ("iron", "copper", "bricks", "steel"))    # what is new first
    t = ", ".join(out[:3]) + (" and more" if len(out) > 3 else ""); return t[0].upper() + t[1:]


def pages(b, steps, stages, most):
    """One blueprint per step. Each holds the steps before it too, so that it is clear where to paste it; the recipes are those of its stage, and the mall keeps enough for the biggest step."""
    spot = lambda e, dx=0, dy=0: (e["position"]["x"] - dx, e["position"]["y"] - dy); born = defaultdict(list); out = []; top = 0      # born: spot -> [(step, name)], more than one if it is upgraded
    for n, st in enumerate(steps):
        for e in json.loads(zlib.decompress(base64.b64decode(st["blueprint"][1:])))["blueprint"].get("entities", []): born[spot(e)].append((n, e["name"]))
        aim = [(x + .5, y + .5) for _, _, x, y in st.get("drills", [])]      # burner drills: the step file keeps them apart
        for e in b.ents:
            k = spot(e, *b.origin)
            if e["name"] == "burner-mining-drill" and any(abs(u - k[0]) <= 1 and abs(v - k[1]) < 2 for u, v in aim): born[k].append((n, e["name"]))
    full = [s.obj()["blueprint"] for s in stages]
    assert {(k, l[-1][1]) for k, l in born.items()} == {(spot(e), e["name"]) for e in full[-1]["entities"]}, "the steps do not hold the tested base"
    boost = next(i for i, x in enumerate(steps) if "silo+" in x["name"])      # this step brings the speed modules of the chemical plants
    for n, st in enumerate(steps):
        top = max(top, st["stage"]); p = dict(full[len(stages) - 1 if n == len(steps) - 1 else top - 1]); num = {}; ents = []; new = 0
        for e in p["entities"]:
            now = [q for q in born[spot(e)] if q[0] <= n]
            if n < boost and goalsteps.late(e): e = {k: v for k, v in e.items() if k != "items"}
            if now: num[e["entity_number"]] = len(ents) + 1; ents.append({**e, "entity_number": len(ents) + 1, "name": now[-1][1]}); new += now[-1][0] == n
        assert new == st["pieces"], (st["name"], "misses pieces", new, st["pieces"])
        goalsteps.stock(ents, most)
        p["entities"] = ents; p["wires"] = [[num[a], c, num[z], d] for a, c, z, d in p.get("wires", []) if a in num and z in num]; describe(p, st, sum(len(l) > 1 and any(q[0] == n for q in l[1:]) for l in born.values())); out.append({"blueprint": p})
    return out


def describe(p, st, better):
    """Name of a step, and as description the materials of its new pieces."""
    name = lambda j: j.replace("-", " ")
    t = ["New in this step: " + ", ".join(f"{n} {name(j)}" for j, n in sorted(st["materials"].items(), key=lambda v: -v[1]) if n) + "."]
    o = st.get("outside", {}); drill = {**{j: (n, "burner") for j, n in st.get("burner", {}).items()}, **{j: (n, "electric") for j, n in o.get("electric-mining-drill", {}).items()}}
    if drill: t.append("Drills on ore: " + ", ".join(f"{n} {k} on {name(j)}" for j, (n, k) in drill.items()) + ".")
    rest = [f"{n} {name(j)}" for j, n in o.items() if j != "electric-mining-drill"]
    if rest: t.append("Not in the blueprint: " + ", ".join(rest) + ".")
    if st["materials"].get("offshore-pump"): t.append("The offshore pump goes on the nearest shore: lead its water to the pipe on the " + ("side where the oil comes in." if st["stage"] > 1 else "east side of the base."))
    if better: t.append(f"{better} pieces replace older ones on the same spot: paste this step with Ctrl+Shift (super force build), or the old pieces stay.")
    p["label"] = f"{st['id']} {title(st)}"; p["description"] = "\n".join(t)


def main():
    b = pickle.load(open(sys.argv[1], "rb")); log = open(sys.argv[2]).read(); doc = goalsteps.document(b); st = G.finish(b); every = dict(zip((s["id"] for s in doc["steps"]), pages(b, doc["steps"], st[:-2], doc["stock"])))
    rate = [float(v) for v in re.findall(r"labs ([\d.]+)", log)]; made = {j: max(float(v) for v in re.findall(rf" {j} \+[\d.]+ -([\d.]+)", log)) for j in ("crude-oil", "water")}
    ok = bool(rate) and rate[-1] >= 55 and not any(w in log for w in ("GHOST LEFT", "REMOVED", "SPLIT", "UNPOWERED", "no belt", "rror"))
    path = os.path.join(ROOT, "scripts", "tested.json"); tested = {k: v for k, v in json.load(open(path)).items() if not k.startswith("base-")}
    for f in os.listdir(os.path.join(ROOT, "blueprints")):
        if f.startswith("base-"): os.remove(os.path.join(ROOT, "blueprints", f))

    def write(m, text, kw):
        if ok: tested[m["id"]] = text
        out = os.path.join(ROOT, "blueprints", m["id"]); open(out + ".txt", "w").write(text + "\n")
        json.dump({**m, "power_kw": kw, "tested": "in-game" if ok else "calculated"}, open(out + ".json", "w"), indent=1); print(m["id"], len(text), kw, "tested" if ok else "calculated")

    size = " by ".join(str(-10 * int(-(max(e["position"][a] for e in b.ents) - min(e["position"][a] for e in b.ents) + 2) // 10)) for a in "xy")
    drills = Counter(); engines = pumps = 0
    for stages, m in BOOKS.items():
        m = dict(m); steps = [s for s in doc["steps"] if (ROCKETS[0] if s is doc["steps"][-1] else s["stage"]) in stages]; book = [every[s["id"]] for s in steps]; last = stages[-1]
        for s in steps:
            o = s.get("outside", {}); drills.update(o.get("electric-mining-drill", {})); engines += s["materials"].get("steam-engine", 0); pumps += o.get("pumpjack", 0)
        m["summary"] = m["summary"].replace("@T@", sys.argv[3]).replace("@U@", sys.argv[4]); m["steps"] = [t.replace("@S@", size).replace("@A@", next(s["id"] for s in doc["steps"] if s["stage"] > G.BASIC)) for t in m["steps"]]
        m["inputs"] = [row(j, n * goalsteps.PER_DRILL, where(b, j, last)) for j, n in drills.items()]
        m["inputs"].append(row("water", 360 * math.ceil(engines / 2), "east side, pipe, for the power plant"))
        if pumps: m["inputs"] += [row(j, 100 * round(made[j] / 100 * pumps / sum(s.get("outside", {}).get("pumpjack", 0) for s in doc["steps"])), f"{'north' if b.wells[j][1] < b.ring[1] + 40 else 'south'} side, pipe") for j in made]
        m["steps"] = ([SAME] if stages != (1,) else []) + m["steps"] + [f"The power plant is part of the steps: {engines} steam engines at the end of this book, on coal from the east side."]
        book = {"blueprint_book": {"item": "blueprint-book", "label": m["title"], "blueprints": [{**d, "index": i} for i, d in enumerate(book)], "active_index": 0, "version": book[0]["blueprint"]["version"]}}
        write(m, encode(book), st[last - 1].kw())
    ring = st[-2].obj(); slow = json.loads(json.dumps(ring))      # the ore belts under the ring turn red with their smelters
    for e in slow["blueprint"]["entities"]: e["name"] = e["name"].replace("fast-", "") if "belt" in e["name"] else e["name"]
    slow["blueprint"]["label"] = "Ammo ring"; ring["blueprint"]["label"] = "Ammo ring with red ore belts"
    if slow != ring:
        write(META[G.RING], encode({"blueprint_book": {"item": "blueprint-book", "label": META[G.RING]["title"], "blueprints": [{**slow, "index": 0}, {**ring, "index": 1}], "active_index": 0, "version": ring["blueprint"]["version"]}}), st[-2].kw()); st = st[:-2] + st[-1:]
    for k, s in zip((G.RING, G.WALL)[-(len(st) - len(G.STEPS)):], st[len(G.STEPS):]): write(META[k], encode(s.obj()), s.kw())
    json.dump(tested, open(path, "w"), indent=1)


if __name__ == "__main__":
    main()
