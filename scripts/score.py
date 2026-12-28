#!/usr/bin/env python3
"""Fast approximate benchmark: how long does it take to build this base from nothing? Lower is better.

Score = simulated time until the rocket silo is researched AND the base can make the target rate of every Nauvis
science at once. You start with one assembling machine 1 and one stone furnace.

  python3 scripts/score.py blueprints/base-1.txt blueprints/base-2.txt ...   stages, in building order
     --rate 60       science packs per minute, of each kind
     --no-placing    building is instant: no walking, no placing by hand or by robots
     --fill          add an ideal block for whatever the target still lacks, so an unfinished base gets a number
     --json          machine-readable result
     --set K=V       change any number in PARAMS
     --check         compare the model with the rates measured in the game
     --extract FILE  rebuild score-data.json from a data.raw dump

A stage may repeat the previous one with additions (paste over) or be a separate block. For an optimiser, call
load() once per blueprint and score() as often as needed.

flow.py first follows every item along the real belts, undergrounds, splitters, inserters, pipes and power poles. A
machine that is not powered, not fed, or cannot get rid of its product counts for nothing, and a belt lane that would
have to carry more than it can slows down what it feeds. The report names the place of each fault.

What it leaves out: which item enters on which belt is worked out, not known; machines of one recipe share their work
wherever they stand, furnaces and miners always work on the ore that is needed, power is sized for
every machine at full load, biters and wood gathering do not exist. Modules and beacons
count once all of a stage are in; the ingredients that productivity saves count for the final rates only. Differences of a few percent
between two bases are noise: compare them with the same settings.

How it works: every kind of machine is a queue with a capacity. An order (some machines with their share of belts,
inserters, poles, miners and power) is expanded into work for every recipe; it is ready when the slowest queue is.
Machines that are ready add capacity. The next order is always for the machine whose remaining work would take longest.
"""
import base64, heapq, json, math, os, sys, time, zlib
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from flow import modules_in, trace
SCIENCES = ["automation-science-pack", "logistic-science-pack", "military-science-pack", "chemical-science-pack",
            "production-science-pack", "utility-science-pack"]
PARAMS = dict(
    # guesses about the player
    place_click=0.35,      # seconds to place one machine by hand
    place_drag=0.10,       # seconds per piece for things placed in rows: belts, pipes, poles, inserters, walls
    rotate=2.0,            # seconds to turn the next piece by hand when it faces another way than the one before
    aim=0.25,              # seconds more for every inserter that does not stand right beside one of the same type and direction
    beside=0.15,           # seconds to place a machine that touches an identical one and stands in line with it: the button stays down
    run=0.5,               # seconds more for every straight piece of belt: a new start
    crooked=1.0,           # seconds more for a machine that stands out of line with the one beside it
    pickup=0.5,            # seconds to take one kind of item out of the mall
    detour=1.3,            # walked distance / straight distance
    robots=50,             # construction robots ordered as soon as the base can make them (0: never)
    roboports=4,
    robot_handling=1.0,    # seconds per piece on top of the flight
    # guesses about the site
    hand_mining=0.5,       # ore per second without any miner, to get started
    lookback=120.0,        # seconds of production that belts and chests can hold ahead of an order
    packs_ahead=300.0,     # seconds of science packs that may wait in front of the labs
    crude_per_pumpjack=10.0,  # per second, a 100 % field
    # game values
    walk_speed=9.0, reach=10.0, robot_speed=3.6, starter_power=75.0)
BOILER_KW, BOILER_COAL, FURNACE_COAL = 1800.0, 0.45, 0.0225      # two engines per boiler; coal is 4 MJ
DRILL, BURNER = 0.5, 0.25
SOLID = {"iron-ore", "copper-ore", "coal", "stone"}
FREE = {"water", "wood", "crude-oil", "steam"}
OIL = ("heavy-oil", "light-oil", "petroleum-gas")
CLICKED = {"furnace", "assembling-machine", "lab", "rocket-silo", "mining-drill", "boiler", "generator", "roboport", "storage-tank", "offshore-pump", "underground-belt", "splitter"}

OLD = {"stack-inserter": "bulk-inserter", "filter-inserter": "fast-inserter", "stack-filter-inserter": "bulk-inserter", "logistic-chest-passive-provider": "passive-provider-chest"}


# ---------------------------------------------------------------- game data

def extract(path):
    raw = json.load(open(path))
    recipes, techs, machines, items = {}, {}, {}, {}
    for n, r in raw["recipe"].items():
        if n.endswith("-recycling") or n.endswith("-barrel") or not r.get("results"): continue
        ing = r.get("ingredients") or []
        if not isinstance(ing, list) or any("amount" not in x for x in r["results"]): continue
        recipes[n] = dict(t=r.get("energy_required", .5), cat=r.get("categories") or [r.get("category", "crafting")],
                          on=r.get("enabled", True) is not False, i={x["name"]: x["amount"] for x in ing},
                          o={x["name"]: x["amount"] * x.get("probability", 1) for x in r["results"]})
        for k, l in (("fi", ing), ("fo", r["results"])):            # fluids and their fixed ports
            f = {x["name"]: x.get("fluidbox_index", 0) for x in l if x["type"] == "fluid"}
            if f: recipes[n][k] = f
    for n, t in raw["technology"].items():
        u = t.get("unit") or {}
        if u and "count" not in u: continue
        techs[n] = dict(pre=t.get("prerequisites") or [], count=u.get("count", 0), time=u.get("time", 0),
                        packs={a: b for a, b in u.get("ingredients") or []}, trig=t.get("research_trigger"),
                        recipes=[e["recipe"] for e in t.get("effects") or [] if e["type"] == "unlock-recipe"])
    for k in ("furnace", "assembling-machine", "lab", "rocket-silo"):
        for n, m in raw[k].items():
            w = float(m["energy_usage"].replace("kW", "")) if m["energy_usage"].endswith("kW") else 0
            size = math.ceil(m["collision_box"][1][0] * 2)
            machines[n] = dict(kind=k, speed=m.get("crafting_speed") or m.get("researching_speed"), size=size,
                               kw=w if m["energy_source"]["type"] == "electric" else 0, cat=m.get("crafting_categories") or [])
    for k in raw:
        for n, m in raw[k].items():
            if isinstance(m, dict) and "collision_box" in m and n in raw["item"]: items[n] = k
    size, ports = {}, {}
    for n, k in items.items():
        m = raw[k][n]; (a, b), (c, d) = m["collision_box"]; size[n] = [max(1, math.ceil(c - a)), max(1, math.ceil(d - b))]
        boxes = m.get("fluid_boxes") or ([m["fluid_box"]] if k == "storage-tank" else [])
        ports[n] = [[f.get("production_type", "any"), 0] + [[c["position"][0], c["position"][1], c["direction"]] for c in f["pipe_connections"] if "position" in c] for f in boxes if isinstance(f, dict)]
    out = dict(recipes=recipes, techs=techs, machines=machines, entities=items, size={n: v for n, v in size.items() if v != [1, 1]}, ports={n: v for n, v in ports.items() if v},
               pole={n: [m["supply_area_distance"], m["maximum_wire_distance"]] for n, m in raw["electric-pole"].items()},
               lane={n: round(m["speed"] * 14400) for k in ("transport-belt", "underground-belt", "splitter") for n, m in raw[k].items()},
               under={n: m["max_distance"] for n, m in raw["underground-belt"].items()},
               arm={n: round(math.hypot(*m["pickup_position"])) for n, m in raw["inserter"].items() if "pickup_position" in m},
               fluids=sorted(raw["fluid"]),
               modules={n: [m["effect"].get(k, 0) for k in ("speed", "productivity", "consumption")] for n, m in raw["module"].items()},
               beacon={n: dict(reach=m["supply_area_distance"], effect=m["distribution_effectivity"], profile=m["profile"], kw=float(m["energy_usage"][:-2])) for n, m in raw["beacon"].items()})
    json.dump(out, open(os.path.join(HERE, "score-data.json"), "w"), separators=(",", ":"))


class Game:
    def __init__(s):
        d = json.load(open(os.path.join(HERE, "score-data.json")))
        s.R, s.T, s.M, s.E = d["recipes"], d["techs"], d["machines"], d["entities"]
        s.size, s.ports, s.pole, s.lane, s.under, s.arm, s.fluids, s.modules, s.beacon = d["size"], d["ports"], d["pole"], d["lane"], d["under"], d["arm"], set(d["fluids"]), d["modules"], d["beacon"]
        s.packs = SCIENCES
        s.ins = json.load(open(os.path.join(HERE, "inserters.json")))
        s.by_recipe = defaultdict(list)
        for t, v in s.T.items():
            for r in v["recipes"]: s.by_recipe[r].append(t)
        s._flat, s._clos, s._unl, s._grp, s._loc = {}, {}, {}, {}, {}

    def recipe(s, item):
        return "solid-fuel-from-light-oil" if item == "solid-fuel" else item

    def flat(s, item):
        """Work to make one item: {recipe: crafts}, ores and oil products included as pseudo recipes."""
        if item in s._flat: return s._flat[item]
        out = defaultdict(float)
        if item in SOLID or item in OIL: out[item] = 1.0
        elif item not in FREE:
            r = s.R.get(s.recipe(item))
            if r is None: raise ValueError(f"no recipe for {item}")
            n = 1 / r["o"][item]; out[s.recipe(item)] = n
            for j, a in r["i"].items():
                for k, v in s.flat(j).items(): out[k] += v * a * n
        s._flat[item] = dict(out); return s._flat[item]

    def lean(s, items, prod):
        """Like vector(), when machines with productivity modules (group -> 1.08) need fewer crafts and ingredients."""
        memo = {}
        def flat(item):
            if item in memo: return memo[item]
            if item in SOLID or item in OIL or item in FREE: return s.flat(item)
            r = s.R[s.recipe(item)]; n = 1 / r["o"][item]; k = prod.get(group_of(s, s.recipe(item)), 1.0); out = defaultdict(float)
            out[s.recipe(item)] = n                          # capacity already counts the free products
            for j, a in r["i"].items():
                for q, v in flat(j).items(): out[q] += v * a * n / k
            memo[item] = out; return out
        out = defaultdict(float)
        for i, n in items.items():
            for q, v in flat(i).items(): out[q] += v * n
        return out

    def vector(s, items):
        out = defaultdict(float)
        for i, n in items.items():
            if n > 0:
                for k, v in s.flat(i).items(): out[k] += v * n
        return out

    def closure(s, tech):
        if tech not in s._clos:
            seen = []
            for p in s.T[tech]["pre"]: seen += [x for x in s.closure(p) if x not in seen]
            s._clos[tech] = seen + [tech]
        return s._clos[tech]

    def unlocker(s, recipe):
        """Cheapest technology that unlocks a recipe, or None if it is known from the start."""
        if recipe not in s._unl:
            t = [x for x in s.by_recipe[recipe]] if recipe in s.R and not s.R[recipe]["on"] else []
            s._unl[recipe] = min(t, key=lambda x: len(s.closure(x))) if t else None
        return s._unl[recipe]


def group_of(g, recipe):
    k = g._grp.get(recipe)
    if k is None: k = g._grp[recipe] = _group_of(g, recipe)
    return k


def _group_of(g, recipe):
    r = g.R[recipe]
    if "smelting" in r["cat"]: return "smelt"
    if "oil-processing" in r["cat"]: return "refinery"
    if recipe.startswith("solid-fuel"): return "solid-fuel-from-light-oil"
    return recipe


# ---------------------------------------------------------------- blueprints

def decode(text):
    b = json.loads(zlib.decompress(base64.b64decode(text.strip()[1:])))
    def walk(o):
        if "blueprint" in o: return [o["blueprint"]]
        return [x for c in o.get("blueprint_book", {}).get("blueprints", []) for x in walk(c)]
    return walk(b)


TURNED = {"transport-belt", "underground-belt", "splitter", "lane-splitter", "loader", "inserter", "pump", "boiler", "mining-drill", "offshore-pump"}
AXIS = {"pipe-to-ground", "generator", "storage-tank", "gate"}   # looks the same after half a turn, or the game turns the second end itself


def facing(g, e):
    """Which way a piece has to be turned before it is placed; None if that does not matter."""
    t, d = g.E.get(e["name"]), e.get("direction", 0)
    if t in TURNED: return d
    if t in AXIS: return d % 8
    if t in ("assembling-machine", "furnace") and any(i in g.fluids for i in (*g.R.get(e.get("recipe"), {"i": ()})["i"], *g.R.get(e.get("recipe"), {"o": ()})["o"])): return d
    return None


def rotations(g, ents, cell=14.0):
    """How often the player has to turn the piece in hand. They work through the site in areas that they can reach from one spot,
    one kind of piece at a time, and place everything that faces the same way together."""
    areas = {}
    for e in ents:
        d = facing(g, e)
        if d is not None: areas.setdefault((e["position"]["x"] // cell, e["position"]["y"] // cell), {}).setdefault(e["name"], set()).add(d)
    turns, now = 0, None
    for _, kinds in sorted(areas.items()):
        left = dict(kinds)
        while left:
            n = next((n for n in sorted(left) if now in left[n]), None) or min(left)      # first a kind that goes on with the direction in hand
            ways = left.pop(n); turns += len(ways) - (now in ways or now is None)
            rest = sorted(ways - {now}) if len(ways) > 1 else sorted(ways)
            now = next((d for d in rest if any(d in w for w in left.values())), rest[0])     # end with a direction that the next kind needs
    return turns


def inserter_rows(g, ents):
    """How many separate rows of inserters there are: neighbours side by side, of the same type and direction, are placed in one go."""
    ins = {(e["position"]["x"], e["position"]["y"]): (e["name"], e.get("direction", 0)) for e in ents if g.E.get(e["name"]) == "inserter"}
    return sum(ins.get((x, y - 1) if q[1] % 8 == 4 else (x - 1, y)) != q for (x, y), q in ins.items())


def belt_runs(g, ents):
    """How many straight pieces of belt there are; one is laid in one go."""
    b = {(e["position"]["x"], e["position"]["y"]): e.get("direction", 0) for e in ents if g.E.get(e["name"]) == "transport-belt"}
    return sum(b.get((x - (d == 4) + (d == 12), y + (d == 0) - (d == 8))) != d for (x, y), d in b.items())


def rows_of(g, ents):
    """(machines that touch an identical one and stand in line with it, machines out of line with one of the same size at most 2 tiles away)"""
    at = {(e["position"]["x"], e["position"]["y"]): (tuple(g.size.get(e["name"], (1, 1))), e["name"]) for e in ents if e["name"] in g.M}
    beside = crooked = 0
    for (x, y), ((w, h), n) in at.items():
        beside += at.get((x - w, y), ("", ""))[1] == n or at.get((x, y - h), ("", ""))[1] == n
        near = [(i / 2, j / 2) for i in range(-2 * w - 4, 2 * w + 5) for j in range(-2 * h - 4, 2 * h + 5) if (i or j) and at.get((x + i / 2, y + j / 2), ("",))[0] == (w, h)]
        crooked += not any(i == 0 or j == 0 for i, j in near) and any(abs(i) < w or abs(j) < h for i, j in near)
    return beside, crooked


def handwork(g, ents, p, cell=14.0):
    """Seconds of work by hand on top of putting each piece down: {what: seconds}."""
    beside, crooked = rows_of(g, ents)
    return dict(turning=rotations(g, ents, cell) * p["rotate"], aiming=inserter_rows(g, ents) * p["aim"], belts=belt_runs(g, ents) * p["run"],
                crooked=crooked * p["crooked"], beside=beside * (p["beside"] - p["place_click"]))


def local(g, recipe):
    """Can it be made with what this planet has? Recipes that need science or materials from space are left out."""
    if recipe not in g._loc:
        try: g.flat(next(iter(g.R[recipe]["o"]))); t = g.unlocker(recipe); g._loc[recipe] = not t or all(set(g.T[x]["packs"]) <= set(SCIENCES) and (not g.T[x]["trig"] or g.T[x]["trig"].get("item") or g.T[x]["trig"]["type"] == "mine-entity") for x in g.closure(t))
        except (KeyError, ValueError): g._loc[recipe] = False
    return g._loc[recipe]


def part(m):
    """Share of full speed that a traced machine reaches."""
    if not m["ok"]: return 0.0
    return 1.0 if m["kind"] == "lab" else min(1.0, m.get("speedlimit", 1.0)) * (m["fed"] if m["fed"] < .97 else 1.0)


def load(g, blueprint, label=None, traced=None):
    """One blueprint -> what the simulator needs to know about it. This is the slow part; keep the result.
    Ore, coal, stone, water and crude oil are there wherever a belt or pipe for them starts, also in the middle of the blueprint."""
    ents = blueprint.get("entities", [])
    if blueprint.get("version", 1 << 49) >> 48 < 2:             # Factorio 1.1: 8 directions, other inserter names
        ents = [dict(e, direction=e.get("direction", 0) * 2, name=OLD.get(e["name"], e["name"])) for e in ents]
    skipped = Counter(i for e in ents for i in (e["name"], e.get("recipe"), *modules_in(e)) if i in g.R and i not in FREE and not local(g, i))
    if skipped:                                              # space parts: neither built nor counted
        ents = [{k: v for k, v in e.items() if (k != "recipe" or v not in skipped) and (k != "items" or not any(i in skipped for i in modules_in(e)))} for e in ents if e["name"] not in skipped]
    mods = Counter()
    for e in ents:
        for n, c in modules_in(e).items(): mods[n] += c
    beacons = Counter(e["name"] for e in ents if e["name"] in g.beacon)
    full = traced or trace(g, ents, blueprint.get("wires"), raw=True)
    f = trace(g, ents, blueprint.get("wires"), full.supplied(), False, raw=True) if mods else full      # what works before the modules are there
    others = Counter(e["name"] for e in ents if e["name"] not in g.M and e["name"] not in g.beacon)
    mach, groups, dead = [], {}, Counter()
    for m in f.mach:
        n, rec, k = m["name"], m["recipe"], m["kind"]
        grp = "smelt" if k == "furnace" else "lab" if k == "lab" else "silo" if k == "rocket-silo" else group_of(g, rec) if rec else None
        mach.append((n, rec, grp, m["x"], m["y"]))
        if grp is None: continue
        works = part(m)
        if not works: dead[rec or n] += 1
        c = groups.setdefault((n, grp), [0, 0.0, []])
        c[0] += 1; c[1] += g.M[n]["speed"] * works; c[2].append((m["x"], m["y"]))
    better, prod, extra_kw = Counter(), defaultdict(lambda: [0.0, 0.0]), 0.0
    if mods:                                                 # what modules and beacons add
        for a, b, (n, _, grp, *_) in zip(f.mach, full.mach, mach):
            if grp is None: continue
            better[grp] += b["speed"] * part(b) * b["prod"] - a["speed"] * part(a)
            w = b["speed"] * part(b); prod[grp][0] += w * b["prod"]; prod[grp][1] += w
            extra_kw += g.M[n]["kw"] * (b["power"] - 1)
        extra_kw += sum(g.beacon[n]["kw"] * c for n, c in beacons.items())
    f = full
    upgrade = dict(items=dict(mods + beacons), better={k: v for k, v in better.items() if abs(v) > 1e-6}, kw=extra_kw,
                   prod={k: a / b for k, (a, b) in prod.items() if b and a / b > 1.0001}) if mods else None
    mall = [(x, y) for n, rec, grp, x, y, *_ in mach if rec in g.E and g.E[rec] != "roboport"]
    return dict(label=label or blueprint.get("label", "?"), groups=groups, others=others,
                issues=[t for _, t in f.issues], shortages=f.shortages, dead=dead, outside=sorted({i for v in f.outer.values() for i in f.names(v)}),
                basic="basic-oil-processing" in {m[1] for m in mach}, advanced="advanced-oil-processing" in {m[1] for m in mach},
                upgrade=upgrade,
                mall=(sum(p[0] for p in mall) / len(mall), sum(p[1] for p in mall) / len(mall)) if len(mall) > 5 else None,
                ents=ents, skipped=skipped,
                keys={(e["name"], e["position"]["x"], e["position"]["y"]) for e in ents})


def stages_of(g, loaded):
    """Differences between consecutive stages."""
    out, pc, po, pk, mall = [], {}, Counter(), set(), None
    for b in loaded:
        over = pk and len(pk & b["keys"]) > .5 * len(pk)       # pasted over the previous stage?
        prev, prevo = (pc, po) if over else ({}, Counter())
        mall = (over and mall) or b["mall"]
        build, convert = [], []
        room = Counter()
        for k, c in b["groups"].items(): room[k[0]] += c[0]
        for k, c in prev.items(): room[k[0]] -= c[0]
        for (n, grp) in sorted(set(b["groups"]) | set(prev)):
            c, p = b["groups"].get((n, grp), [0, 0., []]), prev.get((n, grp), [0, 0., []])
            dn = c[0] - p[0]
            if dn > 0:
                new = min(dn, max(0, room[n])); room[n] -= new
                unit = c[1] / c[0]
                old = set(p[2]); xy = [q for q in c[2] if q not in old] or c[2]
                xs, ys = [q[0] for q in xy], [q[1] for q in xy]
                dist = math.dist((sum(xs) / len(xs), sum(ys) / len(ys)), mall) if mall else 40.0
                w, h = max(xs) - min(xs), max(ys) - min(ys)     # walk along the site: its long side, more if it is wide too
                tour = min(max(w, h, w * h / (2 * PARAMS["reach"])), math.sqrt(w * h * len(xy)) + w + h)
                if new: build.append([n, grp, new, unit, min(dist, 400.0), tour / new])
                gain = c[1] - p[1] - new * unit                  # recipe changes, and machines that are only fed from this stage on
            else: gain = c[1] - p[1]
            if abs(gain) > 1e-6: convert.append((grp, gain))
        extra = {i: max(0, c - prevo[i]) for i, c in b["others"].items() if i in g.E}
        out.append(dict(label=b["label"], build=build, convert=convert, extra={i: c for i, c in extra.items() if c}, ents=b["ents"], advanced=b["advanced"], upgrade=b["upgrade"]))
        if over: pc, po, pk = b["groups"], b["others"], b["keys"]
        else: pc, po, pk = b["groups"], b["others"], b["keys"]
    return out


# ---------------------------------------------------------------- simulation

class Queue:
    """Machines of one kind. F: when they finish what is already ordered."""
    __slots__ = ("F", "cap", "pend", "total", "log")
    def __init__(s): s.F, s.cap, s.pend, s.total, s.log = 0.0, 0.0, [], 0.0, []

    def add(s, t, c):
        heapq.heappush(s.pend, (t, c)); s.total += c; s.log.append((t, c))

    def serve(s, work, now, commit=True):
        F, cap, pend = s.F, s.cap, s.pend if commit else list(s.pend)
        while pend and pend[0][0] <= F:                       # new machines share the existing backlog
            t, c = heapq.heappop(pend)
            if cap + c > 1e-9: F = max(t, t + (F - t) * cap / (cap + c))
            cap = max(0.0, cap + c)
        if now > F: F = now
        while True:
            if pend and (cap <= 1e-9 or pend[0][0] < F + work / cap):
                t, c = heapq.heappop(pend)
                if t > F: work -= cap * (t - F); F = t
                cap = max(0.0, cap + c)
            elif cap <= 1e-9: return math.inf
            else: break
        F += max(0.0, work) / cap
        if commit: s.F, s.cap = F, cap
        return F


class Sim:
    def __init__(s, g, stages, rate, par, placing, policy, fill=False):
        s.g, s.rate, s.placing, s.fill = g, rate, placing, fill
        s.hold, s.batch, s.ahead, s.par = policy[0], policy[1], policy[2], {**par, "parallel": policy[3]}
        s.stages = [dict(x, build=[list(b) for b in x["build"]], extra=dict(x["extra"])) for x in stages]
        s.q = defaultdict(Queue)
        s.q["hand"].add(0, .5); s.q["smelt"].add(0, 1.0); s.q["mine"].add(0, par["hand_mining"]); s.q["person"].add(0, 1.0)
        s.unlock = {}                                   # tech -> time
        s.waiting = defaultdict(list)                   # tech -> capacity that waits for it
        s.oil = [0.0, 0.0, 0.0, 0.0]; s.adv = math.inf
        s.kw, s.supply = 0.0, par["starter_power"]
        s.prepaid = defaultdict(float)
        s.blame = defaultdict(lambda: defaultdict(float)); s.spent = Counter()
        s.robots_at = math.inf
        s.ok, s.block = {}, {}                          # item -> since when it can be made, what it lacks
        s.target = g.vector({p: rate / 60 for p in SCIENCES})
        w = s.loads(s.target, 1.0, True)
        ore = sum(s.target.get(i, 0) for i in SOLID) - s.direct(s.target)
        s.ore_per_smelter = ore / w["smelt"]
        s.last_stage_time = {}

    # ---- demand
    def direct(s, v):
        """Ore that is not smelted (coal for plastic, stone for rails, iron ore for concrete)."""
        return sum(v[r] * a for r in v if r in s.g.R and "smelting" not in s.g.R[r]["cat"] for i, a in s.g.R[r]["i"].items() if i in SOLID)

    def cycles(s, h, l, p, adv, hc=True, lc=True):
        """Refinery cycles for a mix of products, with cracking: (cycles, heavy crafts, light crafts)."""
        if not adv: return p / 45, 0, 0
        def spare(c):
            hv = max(0, c * 25 - h) if hc else 0
            lt = c * 45 + hv * .75 - l
            return hv, lt
        c = max(h / 25, (l + (.75 * h if hc else 0)) / (45 + (18.75 if hc else 0)))
        if lc: c = max(c, (p + (l + (.75 * h if hc else 0)) * 2 / 3) / (55 + (45 + (18.75 if hc else 0)) * 2 / 3))
        else: c = max(c, p / 55)
        short = max(0, p - c * 55); lt = min(short * 1.5, max(0, spare(c)[1])) if lc else 0
        hv = min(max(0, (l + lt - 45 * c) / .75), spare(c)[0]) if hc else 0
        return c, hv / 40, lt / 30

    def loads(s, v, scale=1.0, adv=True):
        """Machine-seconds per queue for a vector of crafts."""
        out = defaultdict(float)
        for r, n in v.items():
            if r in SOLID: out["mine"] += n * scale
            elif r not in OIL: out[group_of(s.g, r)] += n * scale * s.g.R[r]["t"]
        if any(v.get(o) for o in OIL):
            c, h, l = s.cycles(*(v.get(o, 0) * scale for o in OIL), adv)
            out["refinery"] += c * 5
            if h > 1e-9: out["heavy-oil-cracking"] += h * 2
            if l > 1e-9: out["light-oil-cracking"] += l * 2
        return out

    # ---- can it be made now?
    def handable(s, r): return any(c in ("crafting", "advanced-crafting") for c in s.g.R[r]["cat"])

    def can(s, v, now):
        for r in v:
            if r in SOLID: continue
            if r in OIL:
                if s.q["refinery"].total <= 0 or (r != "petroleum-gas" and s.adv > now): return r
                continue
            t = s.g.unlocker(r)
            if t and s.unlock.get(t, math.inf) > now: return r
            k = group_of(s.g, r)
            if s.q[k].total <= 1e-9 and not s.handable(r): return r
        return None

    def lacks(s, item, now):
        """What stops one item from being made now, or None. Remembers answers: what can be made stays possible."""
        if s.ok.get(item, math.inf) <= now: return None
        b = s.block.get(item)
        if b and s.can((b,), now): return b
        b = s.block[item] = s.can(s.g.flat(item), now)
        if not b: s.ok[item] = now
        return b

    # ---- run one order through the queues; returns when it is ready and what held it up
    def by_hand(s, v, lo):
        """Seconds of crafting that the spare first machine ("hand") takes over, per recipe: from the machines that would finish last, so that all are done at the same time."""
        g, q, l = s.g, s.q, []
        for r, n in v.items():
            if r in g.R and n > 1e-9:
                k = q[group_of(g, r)]
                if k.total > 1e-9 and s.handable(r): w = n * g.R[r]["t"]; l.append((r, w, k.serve(w, lo, False), k.total))
        if not l: return {}
        a, z = lo, min(1e7, max(x[2] for x in l)); over = lambda T: {r: min(w, (t - T) * c) for r, w, t, c in l if t > T}
        for _ in range(10):
            m = (a + z) / 2
            if q["hand"].serve(sum(over(m).values()), lo, False) < m: z = m
            else: a = m
        return over(z)

    def order(s, v, now):
        g, q, lo = s.g, s.q, max(0.0, now - s.par["lookback"])
        fin, why, end, last = {}, {}, now, None
        solid = 0.0
        for r in SOLID:
            if v.get(r): solid += v[r]
        if solid:
            t = q["mine"].serve(solid, lo)
            for r in SOLID: fin[r], why[r] = t, "mine"
            end, last = max(end, t), "mine"
        if any(v.get(o) for o in OIL):
            adv = s.adv <= now
            if adv and not s.oil[3]: s.oil = [0.0, 0.0, 0.0, 1.0]
            hc, lc = q["heavy-oil-cracking"].total > 0, q["light-oil-cracking"].total > 0
            a = s.cycles(*s.oil[:3], adv, hc, lc)
            for i, o in enumerate(OIL): s.oil[i] += v.get(o, 0)
            b = s.cycles(*s.oil[:3], adv, hc, lc)
            t, w = q["refinery"].serve(max(0, b[0] - a[0]) * 5, lo), "refinery"
            for k, n in (("heavy-oil-cracking", b[1] - a[1]), ("light-oil-cracking", b[2] - a[2])):
                if n > 1e-9:
                    u = q[k].serve(n * 2, lo)
                    if u > t: t, w = u, k
            for o in OIL: fin[o], why[o] = t, w
            if t > end: end, last = t, w
        share = s.by_hand(v, lo)
        for r in sorted((r for r in v if r in g.R), key=s.depth):
            n = v[r]
            if s.prepaid.get(r):
                d = min(n, s.prepaid[r]); n -= d; s.prepaid[r] -= d
            rec = g.R[r]; k = group_of(g, r); up, uw = 0.0, None
            for i in rec["i"]:
                i = i if i in fin else g.recipe(i)
                if fin.get(i, 0) > up: up, uw = fin[i], why[i]
            qk = q[k]
            if qk.total <= 1e-9: k = "hand"
            elif r in share: up = max(up, q["hand"].serve(share[r], lo)); n -= share[r] / rec["t"]
            t = q[k].serve(n * rec["t"], lo)
            up += rec["t"] if n else 0
            if t >= up: fin[r], why[r] = t, k
            else: fin[r], why[r] = up, uw
            if fin[r] > end or last is None: end, last = fin[r], why[r]
        return end, last

    _depth = {}
    def depth(s, r):
        d = s._depth.get(r)
        if d is None:
            d = s._depth[r] = 1 + max([0] + [s.depth(s.g.recipe(i)) for i in s.g.R[r]["i"] if s.g.recipe(i) in s.g.R and i not in OIL and i not in FREE and i not in SOLID])
        return d

    # ---- technologies
    def plan(s):
        g, seq, stage, later = s.g, [], {}, []
        def want(t, k):
            for x in g.closure(t):
                if x not in stage: stage[x] = k; seq.append(x)
        for t in ("steam-power", "electronics", "automation", "electric-mining-drill", "logistics"): want(t, 0)
        for k, st in enumerate(s.stages):
            need = {b[0] for b in st["build"]} | set(st["extra"]) | {r for b in st["build"] for r in [b[1]] if r in g.R}
            for r in sorted(need, key=lambda r: (len(g.closure(g.unlocker(r))) if g.unlocker(r) else 0, r)):
                if r == "rocket-silo": continue
                for x in g.vector({r: 1}) if r in g.E else [r]:
                    if x in g.R and g.unlocker(x): want(g.unlocker(x), k)
            if st["advanced"]: want("advanced-oil-processing", k)
            for i in (st.get("upgrade") or {}).get("items", ()): later.append(g.unlocker(i))
        want("rocket-silo", len(s.stages))
        for p in SCIENCES: want(p, len(s.stages))
        for r in s.target:
            if r in g.R and g.unlocker(r): want(g.unlocker(r), len(s.stages))
        if s.placing and s.par["robots"] and any(b[1] == "construction-robot" for st in s.stages for b in st["build"]):
            want("construction-robotics", len(s.stages))
        for t in later:
            if t: want(t, len(s.stages))
        # keep prerequisites first, but let what an early stage needs come early
        s.techs, s.tech_stage = seq, stage

    def research(s, now, k):
        """Research the first possible technology. False if nothing can be researched now."""
        for i, t in enumerate(s.techs):
            T = s.g.T[t]
            if any(p not in s.unlock for p in T["pre"]): continue
            if T["trig"]:
                kind, item = T["trig"]["type"], T["trig"].get("item")
                if kind == "mine-entity": item = "pumpjack"
                n = T["trig"].get("count", 1)
                v = s.g.vector({item: n})
                if s.can(v, now): continue
                end, why = s.order(v, now); s.prepaid[item] += n / s.g.R[item]["o"][item]
                s.done(t, end, now, why, i); return True
            if s.q["lab"].total <= 0: continue
            if s.tech_stage[t] > k and s.bought(k) < s.hold: continue
            v = s.g.vector({p: a * T["count"] for p, a in T["packs"].items()})
            if s.can(v, now): continue
            ready, why = s.order(v, now)
            labs = s.q["lab"].serve(T["count"] * T["time"], now)
            for r, w in s.loads(v).items(): s.W[r] -= w
            s.W["lab"] -= T["count"] * T["time"]
            s.done(t, max(ready, labs), now, "lab" if labs >= ready else why, i)
            s.TR = max(ready, labs - s.par["packs_ahead"]); return True
        return False

    def done(s, t, end, now, why, i):
        s.unlock[t] = end; del s.techs[i]; s.TR = end
        s.blame["research"][why] += end - now
        for k, c in s.waiting.pop(t, []): s.q[k].add(max(end, c[0]), c[1])
        if t == "advanced-oil-processing" and s.adv_stage: s.adv = max(end, s.adv_stage[0])

    # ---- buildings
    def bought(s, k):
        if k >= len(s.stages): return 1.0
        left = sum(b[2] for b in s.stages[k]["build"]); return 1 - left / max(1, s.size[k])

    def bundle(s, n, grp, count, now, share):
        """Items for some machines with their part of belts, inserters, poles, miners and power."""
        items, m = Counter({n: count}), s.g.M[n]
        for i, c in share.items(): items[i] += c * count
        kw, ore, burn = m["kw"] * count, 0.0, 0.0
        if grp == "smelt":
            ore = s.ore_per_smelter * m["speed"] * count
            burn = FURNACE_COAL * count if not m["kw"] else 0
        elif grp in s.need and grp in s.g.R:
            r = s.g.R[grp]; ore = sum(a for i, a in r["i"].items() if i in SOLID) / r["t"] * m["speed"] * count
        elif grp == "refinery":
            jacks = 20 * count / s.par["crude_per_pumpjack"]
            items["pumpjack"] += jacks; items["pipe"] += 5 * jacks; kw += 90 * jacks
        s.mine_new = ore
        def drills(x):
            nonlocal kw
            if s.unlock.get("electric-mining-drill", math.inf) <= now:
                items["electric-mining-drill"] += x / DRILL; items["transport-belt"] += 1.5 * x / DRILL
                items["small-electric-pole"] += .3 * x / DRILL; kw += 90 * x / DRILL
            else: items["burner-mining-drill"] += x / (BURNER - .0375)
        drills(ore + burn)
        s.kw += kw
        if s.kw > s.supply:
            b = math.ceil((s.kw - s.supply) / BOILER_KW); s.supply += b * BOILER_KW
            items["steam-engine"] += 2 * b; items["boiler"] += b; items["pipe"] += 4 * b; items["offshore-pump"] += b / 20
            drills(b * BOILER_COAL)
        return items

    def place(s, items, dist, walk, ready, now, more=0.0):
        """Walking and placing; more: turning, aiming, belts and so on, seconds per piece, by hand only. Robots take over when they are faster."""
        if not s.placing: return ready, False
        p = s.par; clicks = drags = 0.0
        for i, c in items.items():
            if s.g.E.get(i) in CLICKED: clicks += c
            else: drags += c
        kinds = sum(1 for c in items.values() if c > .5)
        trip = (2 * max(0.0, dist - p["reach"]) + walk) * p["detour"] / p["walk_speed"]
        hand = trip + kinds * p["pickup"] + clicks * p["place_click"] + drags * p["place_drag"] + (clicks + drags) * more
        if s.robots_at <= now:
            bot = (clicks + drags) * (2 * min(dist, 55.0) / p["robot_speed"] + p["robot_handling"]) / p["robots"]
            if bot < hand:
                t = s.q["robots"].serve(bot, now); s.spent["robots"] += bot
                return max(ready, t), t > ready
        t = s.q["person"].serve(hand, now); s.spent["person"] += hand
        return max(ready + hand, t), t > ready + hand

    def choose(s, now, last=99):
        """Next machine: the one whose remaining work would take longest, in the first stage where something can be built."""
        hand_eta = sum(w for r, w in s.W.items() if w > 0 and r in s.g.R and s.q[r].total <= 1e-9) / .5
        soon = Counter()
        for l in s.waiting.values():
            for grp, c in l: soon[grp] += c[1]
        for k, st in enumerate(s.stages):
            if k > last: break
            best = None
            for j, (n, grp, left, unit, dist, _) in enumerate(st["build"]):
                if left <= 0: continue
                w = max(0.0, s.W.get(grp, 0.0)); cap = s.q[grp].total + soon[grp]
                eta = w / cap if cap > 1e-9 else (1e12 if grp == "lab" else hand_eta if w > 0 else 0)
                key = (eta, s.need.get(grp, 0) > 0, w)
                if best is None or key > best[0]:
                    if s.lacks(n, now) or s.g.M[n]["kw"] and s.lacks("steam-engine", now): continue
                    if grp == "refinery" and s.lacks("pumpjack", now): continue
                    best = key, j
            if best: return k, best[1]
            for i, c in st["extra"].items():                    # loose pieces that were not ready with their machines
                if c > .5 and s.bought(k) >= 1 and not s.lacks(i, now): return k, i
        return None

    def build(s, k, j, now, slot):
        st = s.stages[k]
        if isinstance(j, str):
            items, dist, grp = Counter({j: st["extra"].pop(j)}), 40.0, None; walk = 0
            if s.g.E.get(j) == "roboport": s.kw += 50 * items[j]
        else:
            b = st["build"][j]; n, grp, left, unit, dist, step = b
            have = s.q[grp].total / unit if unit else 0
            c = min(left, max(1, int(have * s.batch)))
            machines_left = sum(x[2] for x in st["build"])
            share = {}
            for i, e in st["extra"].items():
                if not s.lacks(i, now): share[i] = e / machines_left
            for i, e in share.items(): st["extra"][i] -= e * c
            b[2] -= c; walk = step * c
            items = s.bundle(n, grp, c, now, share)
        v = s.g.vector(items)
        for r, w in s.loads(v).items(): s.W[r] -= w
        ready, why = s.order(v, now)
        end, slow = s.place(items, dist, walk, ready, now, st.get("more", 0.0))
        s.blame[st["label"]]["walking and placing" if slow else why] += end - now
        heapq.heapreplace(s.slots, end)
        s.last_stage_time[k] = max(s.last_stage_time.get(k, 0), end)
        s.first.setdefault(k, now)
        if grp:
            s.count += c
            if s.mine_new: s.q["mine"].add(end, s.mine_new)
            s.activate(grp, end, unit * c)

    def improve(s, k, now):
        """Modules and beacons of a stage, once its machines stand. They count when all of them are in."""
        u = s.stages[k]["upgrade"]; items = Counter(u["items"]); last = now
        old = s.stages[k - 1]["upgraded"] if k and s.stages[k - 1].get("upgraded") else {}
        for i, c in old.items(): items[i] -= c               # already there from the stage before
        s.stages[k]["upgraded"] = dict(u["items"])
        kinds = [(i, c) for i, c in items.items() if c > 0]; todo = []
        for i, c in kinds:                                   # in batches, like machines
            while c > 0: n = min(c, 20); todo.append((i, n)); c -= n
        extra = Counter()
        s.kw += u["kw"]
        if s.kw > s.supply:
            b = math.ceil((s.kw - s.supply) / BOILER_KW); s.supply += b * BOILER_KW; x = b * BOILER_COAL / DRILL
            extra = Counter({"steam-engine": 2 * b, "boiler": b, "pipe": 4 * b, "offshore-pump": b / 20, "electric-mining-drill": x, "transport-belt": 1.5 * x})
        for i, n in todo:
            it = Counter({i: n}) + extra; extra = Counter()
            ready, why = s.order(s.g.vector(it), now)
            end, slow = s.place(it, 60.0, n, ready, now); last = max(last, end)
            s.blame[s.stages[k]["label"] + ": modules"]["walking and placing" if slow else why] += end - now
        for grp, c in u["better"].items(): s.q[grp].add(last, c)
        s.prod, s.prod_at = u["prod"], last
        s.last_stage_time[k] = max(s.last_stage_time.get(k, 0), last); s.upgrade_time[k] = (now, last)
        heapq.heapreplace(s.slots, last)

    def activate(s, grp, t, cap):
        u = s.g.unlocker("basic-oil-processing" if grp == "refinery" else grp) if grp == "refinery" or grp in s.g.R else None
        if u and u not in s.unlock: s.waiting[u].append((grp, (t, cap)))
        else: s.q[grp].add(max(t, s.unlock.get(u, 0)), cap)

    def fill_stage(s):
        have = defaultdict(float)
        for st in s.stages:
            for n, grp, c, unit, *_ in st["build"]: have[grp] += c * unit
            for grp, c in st["convert"]: have[grp] += c
        build = []
        for grp, w in sorted(s.need.items()):
            if grp == "mine": continue
            short = w - have[grp]
            if short <= 1e-6: continue
            n = "stone-furnace" if grp == "smelt" else "oil-refinery" if grp == "refinery" else "chemical-plant" if "chemistry" in s.g.R[grp]["cat"] else "assembling-machine-2"
            u = s.g.M[n]["speed"]; build.append([n, grp, math.ceil(short / u - 1e-6), u, 60.0, 4.0])
        if not have["lab"]: build.append(["lab", "lab", 30, 1.0, 40.0, 2.0])
        t = sum(b[2] for b in build)
        s.added = {f"{b[0]}: {b[1]}": b[2] for b in build}
        if t: s.stages.append(dict(label="Added by --fill", build=build, convert=[], advanced=True,
                                   extra={"transport-belt": 12 * t, "inserter": 3 * t, "medium-electric-pole": t // 2 + 1}))

    # ---- the whole run
    def run(s):
        g = s.g
        s.need = dict(s.loads(s.target)); s.added = {}
        if s.fill: s.fill_stage()
        s.plan()
        s.size = [sum(b[2] for b in st["build"]) for st in s.stages]
        s.TR, s.count, s.first = 0.0, 0, {}
        s.slots = [0.0] * int(s.par["parallel"])
        s.adv_stage = []
        # all the work ahead, to know what will be the bottleneck
        W = Counter()
        for st in s.stages:
            it = Counter(st["extra"])
            for n, grp, c, *_ in st["build"]: it[n] += c
            it["steam-engine"] += sum(g.M[b[0]]["kw"] * b[2] for b in st["build"]) / 900
            sm = sum(b[2] for b in st["build"] if b[1] == "smelt"); it["electric-mining-drill"] += sm * s.ore_per_smelter / DRILL
            for i, c in it.items():
                for k, v in g.flat(i).items(): W[k] += v * c
        for t in s.techs:
            T = g.T[t]
            for p, a in T["packs"].items():
                for k, v in g.flat(p).items(): W[k] += v * a * T["count"]
        s.W = s.loads(W); s.W["lab"] = sum(g.T[t]["count"] * g.T[t]["time"] for t in s.techs)
        converted, k_now, robots = set(), 0, False
        want_robots = s.par["robots"] > 0 and "construction-robotics" in s.techs
        s.stuck = None; s.prod, s.prod_at, s.upgrade_time = {}, 0.0, {}
        for _ in range(20000):
            nb = s.slots[0]
            while k_now < len(s.stages) and s.bought(k_now) >= 1: k_now += 1
            for k, st in enumerate(s.stages):                  # recipe changes are free, once the stage has begun
                if k not in converted and (k < k_now or (k == k_now and not s.size[k])) :
                    converted.add(k)
                    for grp, c in st["convert"]:
                        if c > 0: s.activate(grp, nb, c)
                        else: s.q[grp].add(nb, c)
                    if st["advanced"] and not s.adv_stage:
                        s.adv_stage = [nb]
                        if "advanced-oil-processing" in s.unlock: s.adv = max(nb, s.unlock["advanced-oil-processing"])
            if want_robots and not robots and s.unlock.get("construction-robotics", math.inf) <= nb and s.q["construction-robot"].total > 0:
                it = {"construction-robot": s.par["robots"], "roboport": s.par["roboports"]}
                v = g.vector(it)
                if not s.can(v, nb):
                    robots = True; t, why = s.order(v, nb); s.robots_at = t; s.q["robots"].add(t, 1.0); heapq.heapreplace(s.slots, t)
                    continue
            if s.techs and s.TR <= nb and s.research(s.TR, k_now): continue
            c = s.choose(nb, k_now + s.ahead)
            if c:
                s.build(*c, nb, None); continue
            up = next((k for k, st in enumerate(s.stages) if st.get("upgrade") and not st.get("upgraded") and s.bought(k) >= 1
                       and not any(s.lacks(i, nb) for i in st["upgrade"]["items"])), None)
            if up is not None:
                s.improve(up, nb); continue
            if not s.techs and all(s.bought(k) >= 1 for k in range(len(s.stages))) and not any(c > .5 for st in s.stages for c in st["extra"].values()):
                if all(st.get("upgraded") or not st.get("upgrade") for st in s.stages): break
                soon = [t for t in [*s.unlock.values(), *s.slots, *(t for q in s.q.values() for t, _ in q.log)] if nb < t < math.inf]
                if not soon: break                             # the modules cannot be made at all
                heapq.heapreplace(s.slots, min(soon)); continue
            if s.techs and s.TR > nb: later = s.TR
            else:
                times = [t for t in list(s.unlock.values()) + s.slots + [s.adv, s.TR] if nb < t < math.inf]
                if not times:
                    if s.techs and s.research(max(nb, s.TR), len(s.stages)): continue
                    c = s.choose(nb)
                    if c: s.build(*c, nb, None); continue
                    s.stuck = s.explain(nb); break
                later = min(times)
            if s.techs and nb >= s.TR and s.TR < later: s.TR = nb if s.TR < nb else later
            heapq.heapreplace(s.slots, later)
        return s.result()

    def explain(s, now):
        out = {}
        for t in s.techs:
            if all(p in s.unlock for p in s.g.T[t]["pre"]):
                x = s.can(s.g.vector(s.g.T[t]["packs"] or {}), now)
                if x: out["research " + t] = x
        for st in s.stages:
            for n in [b[0] for b in st["build"] if b[2] > 0] + [i for i, c in st["extra"].items() if c > .5]:
                x = s.can(s.g.vector({n: 1}), now)
                if x: out["build " + n] = x
        return out

    def needs(s, items):
        """Ways to supply a mix of items: without productivity modules, and with them once they are in."""
        out = [(s.loads(s.g.vector(items)), 0.0)]
        if s.prod: out.append((s.loads(s.g.lean(items, s.prod)), s.prod_at))
        return out

    def soonest(s, items):
        best = None
        for need, after in s.needs(items):
            t, short = s.when(need); t = max(t, after)
            if best is None or (t, len(short)) < (best[0], len(best[1])): best = t, short, need
        return best

    def when(s, need):
        """First moment at which every queue can carry the load; (inf, queues) if some never can."""
        t, short = 0.0, {}
        for k, w in need.items():
            have = 0.0
            for a, c in sorted(s.q[k].log):
                have += c
                if have >= w * .999: break
            total = s.q[k].total
            if total < w * .98: short[k] = round(total / w, 3)     # 2 % tolerance
            else: t = max(t, a)
        return (math.inf if short else t), short

    def result(s):
        g = s.g
        # the last miners, if smelters alone did not bring enough
        target = {p: s.rate / 60 for p in SCIENCES}; need = s.soonest(target)[2]
        gap = need["mine"] - s.q["mine"].total
        if gap > 0 and not [k for k in s.when(need)[1] if k != "mine"] and "electric-mining-drill" in s.unlock:
            now = max(s.slots); n = math.ceil(gap / DRILL)
            t, _ = s.order(g.vector({"electric-mining-drill": n, "transport-belt": 1.5 * n}), now)
            s.q["mine"].add(s.place({"electric-mining-drill": n, "transport-belt": 1.5 * n}, 60, 3 * n, t, now)[0], gap)
        silo = s.unlock.get("rocket-silo", math.inf)
        base, short, _ = s.soonest(target)
        base = max([base] + [s.unlock.get(p, math.inf) for p in SCIENCES])
        each, upto = {}, Counter()
        for p in SCIENCES:
            t, sh, _ = s.soonest({p: s.rate / 60})
            top, lim = max(min((s.q[k].total / w, k) for k, w in need.items()) for need, _ in s.needs({p: s.rate / 60}))
            each[p] = dict(ready=max(t, s.unlock.get(p, math.inf)), max_rate=s.rate * top, limit=lim)
            if sh: continue
            upto[p] = s.rate / 60
        together = s.soonest(upto)[0] if upto else math.inf
        most = max(min((s.q[k].total / w, k) for k, w in need.items()) for need, _ in s.needs(target))
        if upto: together = max([together] + [s.unlock.get(p, math.inf) for p in upto])
        stages = []
        for k, st in enumerate(s.stages):
            b = s.blame.get(st["label"], {}); tot = sum(b.values()) or 1
            stages.append(dict(label=st["label"], start=s.first.get(k), end=s.last_stage_time.get(k), complete=s.bought(k) >= 1 and not any(c > .5 for c in st["extra"].values()),
                               limits=[(a, round(c / tot, 2)) for a, c in sorted(b.items(), key=lambda x: -x[1])[:4]]))
        b = s.blame["research"]; tot = sum(b.values()) or 1
        return dict(all_rate=s.rate * most[0], all_limit=most[1], modules_at=[v for v in s.upgrade_time.values()], score=max(silo, base), silo=silo, base=base, missing=short, sciences=each, together=(list(upto), together), stages=stages,
                    research_limits=[(a, round(c / tot, 2)) for a, c in sorted(b.items(), key=lambda x: -x[1])[:4]],
                    power_mw=round(s.kw / 1000, 1), boilers=round(s.supply / BOILER_KW), mining=round(s.q["mine"].total * 60),
                    person_h=s.spent["person"] / 3600, robots_at=s.robots_at, stuck=s.stuck, added=s.added,
                    policy=dict(hold=s.hold, batch=s.batch, ahead=s.ahead, parallel=s.par["parallel"]))


# Ways to order the work: part of a stage to build before researching for the next one, batch size relative to the
# machines that stand, stages to build ahead, orders at once.
POLICIES = [(.5, b, 1, p) for b, p in ((.1, 3), (.1, 8), (.2, 4), (.2, 6), (.3, 4))]


def score(g, loaded, rate=60, placing=True, fill=False, par=None, policies=POLICIES):
    """Best result over a few ways to order the work (a player would not pick a bad one)."""
    st = stages_of(g, loaded); trouble = []; p = {**PARAMS, **(par or {})}
    for q in st: q["more"] = sum(handwork(g, q["ents"], p).values()) / max(1, len(q["ents"]))
    for k, b in enumerate(loaded):                           # faults that the next stage repairs only wait for it
        later = loaded[k + 1] if k + 1 < len(loaded) and len(b["keys"] & loaded[k + 1]["keys"]) > .5 * len(b["keys"]) else None
        dead = {i: n for i, n in b["dead"].items() if not later or later["dead"].get(i, 0) >= n}
        if later and not dead: continue
        if b["issues"] or b["shortages"] or dead: trouble.append(dict(label=b["label"], issues=b["issues"], shortages=b["shortages"], dead=dead))
    runs = [Sim(g, st, rate, p, placing, x, fill).run() for x in policies]
    r = min(runs, key=lambda r: (r["score"], r["silo"], r["together"][1], -len(r["together"][0])))
    return dict(r, connections=trouble, skipped=dict(sum((b["skipped"] for b in loaded), Counter())))


# ---------------------------------------------------------------- report

def hm(t):
    return "never" if t is None or t == math.inf else f"{int(t // 3600)}:{int(t % 3600 // 60):02d}"


NAMES = {"smelt": "furnaces", "mine": "mining", "hand": "the first assembler", "lab": "labs"}
def name(k): return NAMES.get(k, k)


def report(r, rate):
    out = [f"SCORE {hm(r['score'])} (h:mm)" + ("" if r["score"] < math.inf else ": the target is not reached")]
    out.append(f"  rocket silo researched {hm(r['silo'])}   all sciences at {rate:g}/min {hm(r['base'])}")
    if r["score"] == math.inf and r["together"][0]:
        out.append(f"  reached: {', '.join(p.split('-')[0] for p in r['together'][0])} together at {rate:g}/min after {hm(r['together'][1])}")
    if not r["connections"]: out.append("Connections: every machine is powered, fed and emptied; no belt lane is overloaded")
    for c in r["connections"]:
        out.append(f"Broken in {c['label']}: " + (", ".join(f"{n}x {i}" for i, n in c["dead"].items()) + " do nothing" if c["dead"] else "see below"))
        out += [f"  - {t}" for t in (c["issues"] + c["shortages"])[:8]] + ([f"  - and {len(c['issues'] + c['shortages']) - 8} more"] if len(c["issues"] + c["shortages"]) > 8 else [])
    out.append("Science            ready   most/min  limited by")
    for p, e in r["sciences"].items(): out.append(f"  {p.split('-')[0]:15} {hm(e['ready']):>6} {e['max_rate']:9.0f}  {name(e['limit'])}")
    out.append(f"  all six together    {r['all_rate']:12.0f}  {name(r['all_limit'])}")
    if r["missing"]: out.append("Short for the target (have/need): " + ", ".join(f"{name(k)} {v:.0%}" for k, v in r["missing"].items()))
    if r["added"]: out.append("Added by --fill: " + ", ".join(f"{c}x {k}" for k, c in r["added"].items()))
    out.append("Phase                          from     to  what orders waited for")
    for s in r["stages"]:
        if s["start"] is None and s["complete"]: out.append(f"  {s['label'][:27]:27} only recipes change"); continue
        out.append(f"  {s['label'][:27]:27} {hm(s['start']):>6} {hm(s['end']):>6}  " + ", ".join(f"{name(a)} {c:.0%}" for a, c in s["limits"]) + ("" if s["complete"] else "  (not finished)"))
    out.append(f"  {'Research':27} {'0:00':>6} {'':>6}  " + ", ".join(f"{name(a)} {c:.0%}" for a, c in r["research_limits"]))
    out.append(f"Power {r['power_mw']} MW ({r['boilers']} boilers), mining {r['mining']}/min. Walking and placing by hand {r['person_h']:.1f} h, robots from {hm(r['robots_at'])}.")
    if r["skipped"]: out.append("Left out, not from this planet: " + ", ".join(f"{c}x {i}" for i, c in r["skipped"].items()))
    for a, b in r["modules_at"]: out.append(f"Modules and beacons: made and placed from {hm(a)} to {hm(b)}")
    if r["stuck"]: out.append("Blocked: " + "; ".join(f"{a} needs {name(b)}" for a, b in r["stuck"].items()))
    return "\n".join(out)


# blueprint, what it makes per minute together, what the game measured (expect in test_ingame.py), inputs it gets from outside
CHECKS = [
    ("science-red-green", {"automation-science-pack": 60, "logistic-science-pack": 60}, 59),
    ("science-blue", {"chemical-science-pack": 60}, 58),
    ("robot-factory", {"flying-robot-frame": 10.8, "military-science-pack": 59.5, "piercing-rounds-magazine": 14.5}, 10.8),
    ("rocket-parts", {"low-density-structure": 12, "processing-unit": 11}, 12),
    ("ammo-starter", {"firearm-magazine": 60}, 54),
    ("oil-site-advanced", {"plastic-bar": 202, "sulfur": 74, "battery": 21, "lubricant": 160}, 202),
    ("rocket-fuel-site", {"rocket-fuel": 11, "plastic-bar": 100, "lubricant": 99, "sulfuric-acid": 95}, 11),
    ("smelter-tile", {"iron-plate": 1780 / 12}, 1780 / 12),
]


def check(g):
    print("Highest rate by the model, next to the rate the game test requires (all products of a block together)")
    for f, made, got in CHECKS:
        b = load(g, decode(open(os.path.join(HERE, "parts", f + ".txt")).read())[0])
        cap = defaultdict(float)
        for (n, k), c in b["groups"].items(): cap[k] += c[1]
        s = Sim(g, [], 60, PARAMS, False, (0, .1, 9, 8))
        need = s.loads(g.vector({i: n / 60 for i, n in made.items()}))
        inside = {k: cap[k] / w for k, w in need.items() if cap[k] and w}
        k = min(inside, key=inside.get); first = next(iter(made))
        print(f"  {f:20} {first:24} model {made[first] * inside[k]:7.1f}  game {got:7.1f}  ({made[first] * inside[k] / got - 1:+.0%}, limited by {name(k)})")


def main(a):
    if "--extract" in a: return extract(a[a.index("--extract") + 1])
    g = Game()
    if "--check" in a: return check(g)
    rate, par, files, i = 60.0, {}, [], 0
    while i < len(a):
        if a[i] == "--rate": rate = float(a[i + 1]); i += 1
        elif a[i] == "--set": k, v = a[i + 1].split("="); assert k in PARAMS, k; par[k] = float(v); i += 1
        elif not a[i].startswith("--"): files.append(a[i])
        i += 1
    if not files: return print(__doc__)
    t0 = time.perf_counter()
    loaded = [load(g, b) for f in files for b in decode(open(f).read())]
    t1 = time.perf_counter()
    r = score(g, loaded, rate, "--no-placing" not in a, "--fill" in a, par)
    t2 = time.perf_counter()
    if "--json" in a: print(json.dumps({k: (None if v == math.inf else v) for k, v in r.items()}, default=str))
    else: print(report(r, rate)); print(f"Read in {(t1 - t0) * 1000:.0f} ms, scored in {(t2 - t1) * 1000:.0f} ms.")


if __name__ == "__main__": main(sys.argv[1:])
