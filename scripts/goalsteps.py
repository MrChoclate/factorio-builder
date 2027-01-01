#!/usr/bin/env python3
"""Goal-down optimiser: cut a finished base into small building steps with the materials of each, for steps.py and the scripted player.
Usage: goalsteps.py base.pkl steps.json [--cap 3300]
Inside a stage producers come before consumers, so that a step works as soon as it stands. The bootstrap comes first: burner drills and
furnaces, then the assemblers of the mall that make parts for all the others, fed by hand until their belts arrive."""
import base64, json, math, os, pickle, sys, zlib
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base, goalbase as G, robotnet
from base import STACK
from bplib import BP, KW, encode

BOOT = {1: "iron", 2: "copper", 3: "power and one lab", 4: "more iron", 5: "assemblers", 6: "all iron", 7: "copper and stone", 8: "red science", 9: "second iron belt"}
LOOSE = {1: {"coal": 2, "stone": 2}, 4: {"coal": 2, "stone": 2}, 6: {"coal": 2, "stone": 2}, 9: {"coal": 4}}      # burner drills that stand anywhere: fuel, and stone for the first furnaces
PER_DRILL = 30                                                  # ore a minute of an electric drill
SOON = {"steel0", "iron-plate3"}                                # upgraded long before the other smelters: the mall ran out of steel and a step waited 20 minutes for its steel furnaces
BASIC = {"advanced-oil-processing": "basic-oil-processing"}




def group(b, e):
    """The block or belt that a piece belongs to."""
    n = e["entity_number"]
    if n in b.part: return b.part[n]
    if n in b.net_of:
        p, c = b.net_users[b.net_of[n]]; return c if b.site[c][3] >= b.site[p][3] else p
    return "power" if "pole" in e["name"] else "pipes"


def order(b, keys, s):
    """Producers first; what the mall uses before everything else."""
    after = defaultdict(set)
    for _, p, _, c, _, _ in b.links:
        if p in keys and c in keys and p != c: after[c].add(p)
    first = {"power", "pipes", "workshop", "space", "processing"} | after["workshop"] | (after["space"] - {"processing", "lds"})      # the shop needs time to make its beacons and modules
    after["space"] -= {"processing", "lds"}                      # its concrete takes longest, so it need not wait for the rest of the silo's parts
    out, todo = [], sorted(keys, key=lambda k: (k not in ("power", "pipes"), k not in first, k != "space", k))
    while todo:
        k = next((k for k in todo if not after[k] - set(out)), todo[0]); todo.remove(k); out.append(k)
    return out


def stacks(c): return sum(math.ceil(n / STACK.get(k, 100 if "belt" in k or "wall" in k or "pipe" in k else 50)) for k, n in c.items())


QUICK = "speed-module", "concrete"
SLOW = {"fast-transport-belt": "transport-belt", "fast-splitter": "splitter", "steel-furnace": "stone-furnace"}      # what the blue stage gets at first


def quick(b):
    """The makers of modules and concrete get the fastest assembler and modules themselves, before everything else."""
    for e in b.ents:
        if e.get("recipe") in QUICK and group(b, e) in ("workshop", "space") and "_up" not in e:
            e["_up"] = (G.FASTER, "assembling-machine-3"); e["_ms"] = G.FASTER; e["items"] = [{"id": {"name": "speed-module", "quality": "normal"}, "items": {"in_inventory": [{"inventory": 4, "stack": i} for i in range(4)]}}]


def split(net, bots, out, n):
    """The first roboports come as soon as possible, the others bots["gap"] steps later, because all of them together wait for advanced circuits and steel."""
    k = bots.get("ports", 99); seen = 0; now, rest = [], []
    for e in net:                                              # each port is followed by the poles that lead to it
        seen += e["name"] == "roboport"; (now if e["name"] == "passive-provider-chest" or seen <= k else rest).append(e)
    out.insert(n, [net[0]["_s"], ["roboports"], now, False])
    if rest: out.insert(n + bots.get("gap", 2), [net[0]["_s"], ["more roboports"], rest, False])


def lit(b, parts):
    """Coal for a smelter column comes through the columns between it and its coal belt, so those of the same step or an earlier one have to stand first. Without this rule a whole column stood cold for 30 minutes."""
    ways = defaultdict(list)
    for k, v in b.site.items():
        if k.startswith(("iron-plate", "copper-plate", "steel", "stone-brick")) and not k.endswith(" coal"): ways[v[1] > 200].append((v[2], k))
    before = {}
    for east, l in ways.items():
        l = [k for _, k in sorted(l, reverse=not east)]
        for i, k in enumerate(l): before[k] = l[:i]
    have = {p[0]: p for p in parts}; out, done = [], set()
    for p in parts:
        for k in (*before.get(p[0], ()), p[0]):
            if k in have and k not in done or k == p[0] and p[2]: done.add(k); out.append(p if k == p[0] else have[k])
    return out


def cut(b, cap=3300, ring=False):
    """[(stage, name, entities, hand fed)]. b.plan, found by schedule.py for one layout, can change the order inside a stage and where a step starts:
    {"move": {"stage:part": places earlier or later}, "break": ["stage:part"], "join": ["stage:part"]}."""
    plan = getattr(b, "plan", {}); bots = {**robotnet.PLAN, **plan.get("robots", {})}; move, starts, joins = (plan.get(k, ()) for k in ("move", "break", "join"))
    by = defaultdict(lambda: defaultdict(list)); out = []; ups = defaultdict(list); net, soon = [], []
    red = []
    for e in b.ents:
        if plan.get("yellow first") and e["_s"] == 4 and e["name"] in SLOW and "_up" not in e:      # the step after red and green science waited 14 minutes for 600 red belts that nothing needs before the robots
            red.append({**e, "_s": 6}); e = {**e, "name": SLOW[e["name"]]}
        by[e["_s"]][group(b, e)].append(e)
        if "_up" in e or "_ms" in e:                           # replaces the piece on the same spot, or brings its modules
            s, name = e.get("_up", (e.get("_ms"), e["name"])); fast = "furnace" not in name and "belt" not in name and "splitter" not in name; s = s if fast else max(s, G.FASTER)      # the mall makes the red belts and steel furnaces meanwhile
            (net if name == "passive-provider-chest" else soon if bots["steel"] and not fast and group(b, e) in SOON else ups[s, fast]).append({**{k: v for k, v in e.items() if k not in ("_up", "_ms")}, "_s": s, "name": name})
    for s in sorted(by):
        g = by[s]; net += g.pop("network", [])
        if s >= G.RING and not ring: continue
        if s >= G.RING: out.append((s, "ammo ring" if s == G.RING else "wall", [e for l in g.values() for e in l], False)); continue
        parts = []
        for k in order(b, set(g), s):
            l = g[k]
            if k == "plant": continue                              # document() gives each step the engines that it needs
            if k == "boot":                                      # its own small steps, because each pair of drill and furnace pays for the next
                n0 = min(n for n, q in b.part.items() if q == "boot") - 1; step = b.site["boot"][0].bp.order; by_step = defaultdict(list)
                for e in l: by_step[plan.get("boot", {}).get(e["entity_number"] - n0, step.get(e["entity_number"] - n0, plan.get("boot poles", 3) if "pole" in e["name"] else 10))].append(e)
                parts += [(f"bootstrap {i + 1}: {BOOT.get(q, 'belts and belt makers')}", by_step[q], True, q) for i, q in enumerate(sorted(by_step))]
            else: parts.append((k, l, False, 0 if k == "power" and s > 1 else 11))
        if s == 1: parts.sort(key=lambda p: p[3])
        plates = lambda k: k.startswith(("iron-plate", "copper-plate"))
        if s == 2: parts.sort(key=lambda p: (p[0] not in ("power", "pipes"), not plates(p[0])))      # the first real smelters are a step of their own: they feed the mall while the player places the rest
        parts = [p for p in parts if p[1]]; cur = None
        if move: parts = [p for _, _, p in sorted((i + move.get(f"{s}:{p[0]}", 0), i, p) for i, p in enumerate(parts))]
        if s > 5: parts = lit(b, parts)                       # the first hours are proven in games
        b.parts = getattr(b, "parts", {}); b.parts[s] = [p[0] for p in parts if not p[2]]
        for k, l, hand, _ in parts:
            here = f"{s}:{k}"
            if cur and not hand and here not in starts and (here in joins or not (s <= 2 and not plates(k) and any(map(plates, cur[1])))) and not cur[3] and len(cur[2]) + len(l) <= cap and stacks(Counter(e["name"] for e in cur[2] + l)) <= 70: cur[1].append(k); cur[2].extend(l)
            else: cur = [s, [k], list(l), hand]; out.append(cur)
        for fast in (True, False):
            l = sorted(ups[s, fast], key=lambda e: (e["position"]["y"] // 12, e["position"]["x"])); first = [e for e in l if fast and e.get("recipe") in (*QUICK, *plan.get("quick", ())) and group(b, e) in ("workshop", "space", "advanced", "frames")]
            if first: out.append([s, ["faster workshop"], first, False]); l = [e for e in l if e not in first]      # it makes the modules for all the others
            for i in range(0, len(l), cap): out.append([s, ["fastest assemblers and modules" if fast else "upgrade smelters"], l[i:i + cap], False])
    late = [c for c in out if c[0] == G.FASTER]                # the shops make modules, beacons and steel furnaces while the player builds the next stage
    if G.FASTER + 1 in by: out = [c for c in out if c[0] != G.FASTER]; n = max(i for i, c in enumerate(out) if c[0] <= G.FASTER + 1 and c[1] != ["upgrade smelters"]) + 1; out[n:n] = [[G.FASTER + 1, *c[1:]] for c in late]
    for late_one in plan.get("last", ()):                      # a site that stands right after the silo, at once with its fastest machines: yellow science takes the electric engines that the silo itself needs
        spots = {}
        for c in out:
            for e in c[2]:
                if group(b, e) == late_one: spots[e["position"]["x"], e["position"]["y"]] = e
            c[2][:] = [e for e in c[2] if group(b, e) != late_one]; c[1][:] = [k for k in c[1] if k != late_one] or c[1]
        out = [c for c in out if c[2]]; out.insert(next(i for i, c in enumerate(out) if "silo" in c[1]) + 1, [G.ROCKET, [late_one], [{**e, "_s": G.ROCKET} for e in spots.values()], False])
    if red: n = [i for i, c in enumerate(out) if c[0] == 6][plan["yellow first"]]; out.insert(n, [6, ["red belts"], red, False])
    if plan.get("labs first"):                                 # the drills for the first large smelters take ten minutes: meanwhile the player places red and green science and the labs
        n = [i for i, c in enumerate(out) if c[0] == 2]; assert len(n) == 2, [out[i][1] for i in n]; out[n[0]], out[n[1]] = out[n[1]], out[n[0]]
    if plan.get("first modules"):                              # advanced circuits hold up everything between the robots and automation 3: their makers get the first modules while they are still assemblers 2
        l = [{**{k: v for k, v in e.items() if k not in ("_up", "_ms")}, "_s": 6, "items": [{"id": {"name": "speed-module", "quality": "normal"}, "items": {"in_inventory": [{"inventory": 4, "stack": i} for i in range(2)]}}]}
             for e in b.ents if e.get("recipe") in plan.get("boost", ("advanced-circuit",)) and "_up" in e and group(b, e) in ("advanced", "frames")]
        n = max(i for i, c in enumerate(out) if c[0] == 6 and "advanced" in c[1]); out.insert(n + plan["first modules"], [6, ["first modules"], l, False])
    if soon:                                                   # before the first step of a stage, or right after the step with this name
        k = bots["steel"]; n = next(i for i, c in enumerate(out) if c[0] == k or c[1] == [k]); n, k = (n + 1, out[n][0]) if isinstance(k, str) else (n, k); out.insert(n, [k, ["faster steel"], [{**e, "_s": k} for e in soon], False])
    if net: b.parts["ports"] = True; n = next(i for i, c in enumerate(out) if c[0] == net[0]["_s"]) + bots["at"]; split(net, bots, out, n)
    return out


def ores(b, s, plant=True):
    """Ore a minute that a stage needs, by the block that takes it. A boiler burns 27 coal."""
    B = {k: (v[0], v[3]) for k, v in b.site.items()}; d = G.demand(B, b.links, s); out = {}
    for k, r in d.items():
        for ore, _ in B[k][0].west: out[k, ore] = r * (2 if ore == "stone" else 1)
    for j, p, _, c, r, i in b.links:
        if p.startswith("raw ") and max(B[c][1], getattr(B[c][0], "start", {}).get(i, 0)) <= s: out[p, j] = out.get((p, j), 0) + r
    for k, (bl, _, _, st) in b.site.items():                     # coal for the columns from the west edge
        if k.endswith(" coal") and bl.west and st <= s: out[k, "coal"] = sum(r / {"smelter steel-plate": 180, "smelter stone-brick": 450}.get(B[q][0].name, 900) * 65 for q, r in d.items() if getattr(B[q][0], "half", "west") == getattr(bl, "half", "west"))
    if plant and s in b.boilers: out["plant", "coal"] = 27 * b.boilers[s]
    return out


def wire(b, cuts, silo):
    """Bring poles forward so that every step is connected to the power net as soon as it stands."""
    near = defaultdict(set); poles = {e["entity_number"]: e for e in b.ents if "pole" in e["name"]}
    for x, _, z, _ in b.wires:
        if x in poles and z in poles: near[x].add(z); near[z].add(x)
    done = set(); root = None
    for s, _, l, _ in place_silo(cuts, silo, lambda c: c[1], lambda c: c[0]):
        new = {e["entity_number"] for e in l} & set(poles); done |= new
        if not done: continue
        root = root or min(done); fits = {n for n, e in poles.items() if e["_s"] <= s}
        def reach(start, ok):
            back = {start: None}; todo = [start]
            for n in todo:
                for z in sorted(near[n]):
                    if z in ok and z not in back: back[z] = n; todo.append(z)
            return back
        live = set(reach(root, done))
        while done - live:
            back = reach(min(done - live), fits); n = next((n for n in back if n in live), None)
            assert n is not None, ("no wire to", poles[min(done - live)]["position"])
            while n is not None:
                if n not in done:
                    done.add(n)
                    for c in cuts:
                        if poles[n] in c[2]: c[2].remove(poles[n])
                    l.append(poles[n])
                n = back[n]
            live = set(reach(root, done))


def place_silo(l, silo, name, stage):
    """The steps with the silo later, because its materials take long to make. Only the stages after its own come after it."""
    l = list(l); i = next((i for i, x in enumerate(l) if "silo" in (name(x).split(", ") if isinstance(name(x), str) else name(x))), None)
    if i is not None: x = l.pop(i); l.insert(min(next((n for n, q in enumerate(l) if stage(q) > stage(x) or n >= i and name(q) in ("yellow", ["yellow"])), len(l)), i + silo), x)
    return l


def stock(ents, most):
    """Set the limits of the mall's chests."""
    full = []
    for e in ents:
        c = e.get("control_behavior", {}).get("circuit_condition", {}); i = c.get("first_signal", {}).get("name")
        if i in most and c.get("comparator") == "<" and c["constant"] != 50: full.append((e, c, i))
    chests = Counter(i for _, _, i in full)
    for e, c, i in full: e["control_behavior"] = {**e["control_behavior"], "circuit_condition": {**c, "constant": math.ceil(most[i] * min(1, 2 / chests[i]))}}      # two full chests of an item are enough


def supply_power(b, cuts, last):
    """Add to every step the engines that its machines and drills need; belts and inserters of the plant wait until the bootstrap is over."""
    todo = sorted((e for e in b.ents if "_k" in e), key=lambda e: e["_k"]); kw = Counter(); belts = []
    for n, (s, names, l, hand) in enumerate(cuts):
        end = not any(c[0] == s for c in cuts[n + 1:]); kw["now"] += sum(KW.get(e["name"], 0) for e in l)
        if s > last or hand and n < getattr(b, "plan", {}).get("dark", 4): continue
        goal = 10 ** 9 if end else math.ceil((kw["now"] * G.load(s) + (0 if hand else G.power_need(b, s) - G.power_need(b, s, False))) / 900)
        new = [e for e in todo if e["_s"] <= s and e["_k"] <= goal]; todo = [e for e in todo if e not in new]
        if hand: belts += [e for e in new if "belt" in e["name"] or "inserter" in e["name"]]; new = [e for e in new if e not in belts]
        else: new += belts; belts = []
        l.extend(new)


def document(b, cap=3300, silo=99):
    """silo: steps that the silo waits, because its processing units take long to make."""
    G.finish(b); last = max(e["_s"] for e in b.ents if e["_s"] < G.RING); at = {}; done = Counter(); steps = []; kw = 0; engines = 0; tier = 0; bots = ()
    ox, oy = b.origin; where = defaultdict(list)
    for k, (bl, x, y, _) in b.site.items():
        for ore, t in getattr(bl.bp, "drills", []): where[k].append((ore, x + t[0], y + t[1]))
    need = {s: ores(b, s) for s in range(1, last + 1)}
    pulled = Counter(); jacks = False
    cuts = cut(b, cap); supply_power(b, cuts, last); wire(b, cuts, silo)
    for n, (s, names, l, hand) in enumerate(cuts):
        p = BP("Step", ["transport-belt"], ""); p.powered = True; p.grid, p.origin, p.absolute = (32, 32), b.origin, True
        drills = [e for e in l if e["name"] == "burner-mining-drill"]; keep = [e for e in l if e["name"] != "burner-mining-drill"]
        p.ents = [{**{a: v for a, v in e.items() if a[0] != "_" and not (a == "items" and "_ms" in e)}, "entity_number": i + 1} for i, e in enumerate(keep)]
        num = {e["entity_number"]: i + 1 for i, e in enumerate(keep)}; p.wires = [[num[a], c, num[z], d] for a, c, z, d in b.wires if a in num and z in num]
        name = names if isinstance(names, str) else ", ".join(names); st = dict(id=f"{n + 1:02}", name=name, stage=min(s, 90), blueprint=encode(p.obj()), pieces=len(l)); out = defaultdict(Counter); extra = Counter()
        if drills:
            boxes = {(e["position"]["x"], e["position"]["y"]) for e in drills}; st["burner"] = Counter(); st["drills"] = []
            for k, w in where.items():
                for ore, x, y in w:
                    if any(abs(x + .5 - q[0]) <= 1 and abs(y + .5 - q[1]) < 2 for q in boxes): st["burner"][ore] += 1; st["drills"].append(["burner-mining-drill", ore, x - ox, y - oy])
        if hand:
            st["hand_fed"] = True
            for ore, c in getattr(b, "plan", {}).get("loose", LOOSE).get(n + 1, {}).items(): st.setdefault("burner", Counter())[ore] += c; extra["burner-mining-drill"] += c
        if s <= last:
            for (k, ore), r in need[s].items():                   # drills come with the step that brings their belt, or with the first of a later stage that needs more
                c = math.ceil(r / PER_DRILL)
                if not hand and c > pulled[k, ore] and (b.site[k][3] < s or any(q == k for q in (names if not isinstance(names, str) else [names]))):
                    out["electric-mining-drill"][ore] += c - pulled[k, ore]; pulled[k, ore] = c
        ref = sum(e["name"] == "oil-refinery" for e in l)
        if ref and "fastest assemblers and modules" not in names: out["pumpjack"] = 2 * ref if not jacks else 6 * ref; jacks = True      # speed modules in the refineries later drink half again as much
        if out: st["outside"] = {k: dict(v) if isinstance(v, Counter) else v for k, v in out.items() if v}
        same = {(e["position"]["x"], e["position"]["y"]): e["name"] for e in b.ents} if "fastest assemblers and modules" in names else {}
        m = Counter(e["name"] for e in l if same.get((e["position"]["x"], e["position"]["y"])) != e["name"]) + extra; d = sum(out["electric-mining-drill"].values()) if "electric-mining-drill" in out else 0
        for k, v in out.items(): m[k] += sum(v.values()) if isinstance(v, Counter) else v
        if d: m["small-electric-pole"] += math.ceil(d / 2); m["transport-belt"] += 2 * d
        for k in ("boiler", "oil-refinery"):                      # one pump on the shore for the plant, one for the oil
            if m[k] and k not in at: m["offshore-pump"] += 1; at[k] = 1
        for e in l:
            for q in () if "_ms" in e else e.get("items", ()): m[q["id"]["name"]] += len(q["items"]["in_inventory"])
        if "roboports" in names: how = {**robotnet.PLAN, **getattr(b, "plan", {}).get("robots", {})}; bots = how["more"]; st["robots"] = how["first"]; m["construction-robot"] += how["first"]
        elif bots:
            if bots[0]: st["robots"] = bots[0]; m["construction-robot"] += bots[0]
            bots = bots[1:]
        net = next((i for i, q in enumerate(steps) if q["name"] == "roboports"), None)
        if net is not None and n - net in how["speed"]: st["needs"] = [f"worker-robots-speed-{1 + how['speed'].index(n - net)}"]
        st["materials"] = dict(m); st["stacks"] = stacks(m)
        if any(e.get("recipe") in BASIC for e in l): st["recipe_first"] = BASIC
        steps.append(st)
    steps = place_silo(steps, silo, lambda x: x["name"], lambda x: x["stage"])
    for i, x in enumerate(steps): x["id"] = f"{i + 1:02}"
    max((x for x in steps if x["stage"] <= 2), key=lambda x: x["id"])["stop_feeding"] = True      # the first real smelters feed the mall now; bringing coal to the bootstrap costs more than it gives
    most = base.limits({k: max(x["materials"].get(k, 0) for x in steps) for k in {k for x in steps for k in x["materials"]}})      # the mall keeps enough of everything for the biggest step
    for i in ("steel-furnace", "assembling-machine-2", "chemical-plant", "fast-splitter", "oil-refinery", "long-handed-inserter", "fast-inserter"): most[i] = sum(x["materials"].get(i, 0) for x in steps)      # they take long to make, so the mall may collect all of them while the player builds
    most["steel-chest"] = most.get("steel-chest", 0) + max(x["materials"].get("passive-provider-chest", 0) for x in steps)      # the chests that robots can take from are made of them: the first roboports waited five minutes for 43
    most["electric-mining-drill"] = min(most.get("electric-mining-drill", 0), 70)      # in each of two chests: with more, 500 drills piled up and ate the iron of the belts and gears
    for x in steps:
        d = json.loads(zlib.decompress(base64.b64decode(x["blueprint"][1:]))); stock(d["blueprint"]["entities"], most); x["blueprint"] = encode(d)
    supply = [[j, x - ox, y - oy] for (x, y, lane), j in G.supplied(b).items() if lane]
    for k, (bl, x, y, _) in b.site.items():
        if k == "boot": supply += [["iron-plate", x - ox, y + 5 - oy], ["iron-plate", x - ox, y + 17 - oy], ["copper-plate", x - ox, y + 29 - oy], ["stone", x + 11 - ox, y + 33 - oy]]
    circuit = None
    if getattr(b, "auto", None):                               # the circuit mall with its wires and the poles that carry its signal, to paste over what stands
        talk = {q for a, c, z, d in b.wires if c != 5 for q in (a, z) if "pole" in b.ents[q - 1]["name"]}; l = [e for e in b.ents if b.part.get(e["entity_number"]) == "late mall" and e["_s"] == last or e["entity_number"] in talk]
        p = BP("Circuit mall", ["selector-combinator"], ""); p.powered = True; p.grid, p.origin, p.absolute = (32, 32), b.origin, True; num = {e["entity_number"]: i + 1 for i, e in enumerate(l)}
        p.ents = [{**{a: v for a, v in e.items() if a[0] != "_"}, "entity_number": i + 1} for i, e in enumerate(l)]; p.wires = [[num[a], c, num[z], d] for a, c, z, d in b.wires if a in num and z in num]; circuit = dict(string=encode(p.obj()), want=b.auto)
    return {"circuit": circuit, "grid": [32, 32], "origin_note": "all blueprints on the absolute 32-tile grid of the published base", "steps": steps, "sized": True, "supply": supply, "stock": most}


if __name__ == "__main__":
    b = pickle.load(open(sys.argv[1], "rb")); doc = document(b, int(sys.argv[sys.argv.index("--cap") + 1]) if "--cap" in sys.argv else 3300)
    json.dump(doc, open(sys.argv[2], "w"))
    for s in doc["steps"]: print(s["id"], s["stage"], s["pieces"], s["stacks"], "hand" if s.get("hand_fed") else "", s["name"][:80], s.get("outside", ""), dict(s.get("burner", {})))
