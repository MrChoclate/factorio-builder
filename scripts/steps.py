#!/usr/bin/env python3
"""Score a base that is built in small steps. Lower is better.

  python3 scripts/steps.py steps.json              time until the rocket silo is researched and all sciences run
     --log          one line per step
     --set K=V      change a number in score.PARAMS or HAND

steps.json: {"steps": [step, ...]} in building order. A step has
  id, name     blueprint   string with only the new pieces, all steps on one absolute grid
  materials    {item: count} in hand before the step starts (default: what the step contains)
  outside      {"electric-mining-drill": {ore: n} or n, "steam-engine": n, "boiler": n, "pumpjack": n}: not in the blueprint
  burner       {ore: n} burner drills that stand anywhere
  drills       [[drill, ore, x, y], ...] drills that drop their ore on the furnace or belt at this tile (part of outside/burner)
  (top level) start [x, y]: where the first assembler and furnace stand
  (top level) sized   true: the sites are made to measure, so science packs come at the speed of their machines
  (top level) supply  [[item, x, y], ...] belt tiles where ore from the mines, or plates of drill-fed furnaces, come in
  needs        technologies      recipe_first  {recipe: the one to use until it is researched}
  stop_feeding true: from the end of this step on the player no longer brings coal to the bootstrap
  hand_fed     true: the player carries ingredients to these machines       remove  [[x, y], ...] pieces picked up again

What it charges: a step starts when every material is ready and the player is free; one round past the machines that
make the materials, the walk to the site, one walk along the pieces and the time to put each down; for hand-fed
machines every visit. A machine counts from the step that completes its whole chain back to the ore, plus the time the
first items need along the new belts.
"""
import json, math, os, sys, time
from collections import Counter, defaultdict
from heapq import heappop, heappush

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score as S
from flow import trace

# hand_share (part of the time a hand-fed machine really works), carry_factor, detour, pickup and coal_visit (seconds to refuel one
# furnace and its drill) were fitted to game runs. Layout 138 ends step 15 at 2:00 here and 2:01 in the game, and step 22 at 4:37 and 4:44.
# Runs in which a part of the mall starved were up to 40 minutes slower in the game: the score does not see an empty lane.
# fill: in four runs all six sciences ran at 60 a minute 13 to 19 minutes after the last piece that they need.
HAND = dict(fill=900.0, coal_visit=2.0, detour=2.2, pickup=6.0, feed=0.35, visit_work=60.0, coal_work=300.0, hand_share=0.1, carry_factor=1.0, visit_walk=1.0, round_work=100.0, belt_speed=1.875, chest_s=300.0, stacks=80, cell=14.0, recharge=0.15, robot_share=0.8)
FASTER = {"worker-robots-speed-1": .35, "worker-robots-speed-2": .4}
STEELY = ("engine-unit", "piercing-rounds-magazine", "rail", "electric-furnace", "low-density-structure")
VIRTUAL = ("electric-mining-drill", "burner-mining-drill", "steam-engine", "boiler", "offshore-pump", "pumpjack")
SM = {"iron-plate": "iron-ore", "copper-plate": "copper-ore", "stone-brick": "stone", "steel-plate": "iron-plate"}
count = lambda v: sum(v.values()) if isinstance(v, dict) else v


class Base:
    """All steps together: which piece comes when, and from which step on every machine is really fed."""
    def __init__(b, g, doc):
        b.g, b.steps, b.ents, b.at = g, doc["steps"], [], []; g._grp["steel-plate"] = "steel"      # steel has furnaces of its own: they were the limit once, while the pooled furnaces looked idle
        for k, st in enumerate(b.steps):
            for e in S.decode(st["blueprint"])[0].get("entities", []) if st.get("blueprint") else []:
                b.ents.append(dict(e, entity_number=len(b.ents) + 1)); b.at.append(k)
        # a better piece on the spot of an older one of the same kind replaces it: the old piece takes its name, and swap keeps what was there first
        kind = lambda n: next((k for k in ("transport-belt", "underground-belt", "splitter", "furnace", "inserter", "oil-refinery", "chemical-plant", "chest") if n.endswith(k)), "assembler" if n.startswith("assembling-machine") else None); b.mods = defaultdict(list); spot, b.swap, drop = {}, defaultdict(list), set()
        for i, e in enumerate(b.ents):
            q = (e["position"]["x"], e["position"]["y"], kind(e["name"]))
            m = Counter()
            for x in e.get("items") or []: m[x["id"]["name"]] += len(x["items"].get("in_inventory", []))
            if m: b.mods[b.at[i]].append((spot[q] if q[2] and q in spot else i, dict(m)))
            if q[2] and q in spot and b.ents[spot[q]]["name"] == e["name"]: drop.add(i)
            elif q[2] and q in spot: b.swap[b.at[i]].append((spot[q], b.ents[spot[q]]["name"], e["name"])); b.ents[spot[q]]["name"] = e["name"]; drop.add(i)
            else: spot[q] = i
        b.first = {i: o for l in reversed([b.swap[k] for k in sorted(b.swap)]) for i, o, _ in l}      # piece -> its name when it was placed
        if drop:
            new = {}; keep = [i for i in range(len(b.ents)) if i not in drop]
            for n, i in enumerate(keep): new[i] = n
            b.ents, b.at = [dict(b.ents[i], entity_number=n + 1) for n, i in enumerate(keep)], [b.at[i] for i in keep]
            b.mods = {k: [(new[i], m) for i, m in l] for k, l in b.mods.items()}
            b.swap = {k: [(new[i], o, n) for i, o, n in l] for k, l in b.swap.items()}; b.first = {new[i]: o for i, o in b.first.items()}
        b.gone = {}                                            # piece -> step that removes it
        where = {(math.floor(e["position"]["x"]), math.floor(e["position"]["y"])): i for i, e in enumerate(b.ents)}
        for k, st in enumerate(b.steps):
            for t in st.get("remove") or []:
                i = where.get((math.floor(t[0]), math.floor(t[1])))
                if i is not None and b.at[i] < k: b.gone[i] = k
        b.keep = [i for i in range(len(b.ents)) if i not in b.gone]
        b.hand = {i for i in range(len(b.ents)) if b.steps[b.at[i]].get("hand_fed")}
        main = b.keep
        sup = {(x, y, lane): i for i, x, y in doc.get("supply", []) for lane in (0, 1)} or None      # what comes in where, else flow.py guesses it
        held = {}                                              # modules that each piece holds in the end; dict form, as flow.py also reads it
        for k in sorted(b.mods):
            for i, m in b.mods[k]: held[i] = m
        b.f = trace(g, [dict(b.ents[i], items=held.get(i, {})) for i in main], None, sup); b.main = main
        if doc.get("sized"):                                   # every site of a planned base is as big as its users need; the check asks all stocks for full speed at once and would starve the sciences
            for m in b.f.mach:
                if (m["recipe"] or "").endswith("science-pack") and m["ok"]: m["fed"] = 1.0
        b.connect(); share = b.boosts(held)
        b.mach = []                                            # (piece, name, recipe, group, x, y, step it counts from, delay, by hand)
        for m in b.f.mach:
            i = main[m["ent"]]; c, d = b.conn[m["ent"]]
            byhand = (i in b.hand or m["kind"] == "lab") and c > b.at[i]
            if byhand: b.mach.append((i, m["name"], b.recipe(m), b.group(m), m["x"], m["y"], b.at[i], 0.0, True, 1.0))
            if c < math.inf or not byhand: b.mach.append((i, m["name"], b.recipe(m), b.group(m), m["x"], m["y"], c, d, False, share(m, c)))
        for i in sorted(b.gone):
            e = b.ents[i]
            if e["name"] in g.M:
                k = g.M[e["name"]]["kind"]; r = e.get("recipe")
                b.mach.append((i, e["name"], r, "smelt" if k == "furnace" else "lab" if k == "lab" else S.group_of(g, r) if r else None,
                               e["position"]["x"], e["position"]["y"], b.at[i], 0.0, True, 1.0))
        # the first assembler and furnace stand where the player starts: beside the first hand-fed assemblers
        l = [(m[4], m[5]) for m in b.mach if m[8] and g.M[m[1]]["kind"] == "assembling-machine"][:8] or [(m[4], m[5]) for m in b.mach[:4]] or [(0.0, 0.0)]
        b.start = tuple(doc.get("start") or (sorted(p[0] for p in l)[len(l) // 2], sorted(p[1] for p in l)[len(l) // 2]))
        near = {(math.floor(x) + p, math.floor(y) + q) for st in b.steps for _, _, x, y in st.get("drills") or [] for p in (-1, 0, 1) for q in (-1, 0, 1)}
        b.drilled = {i for i, e in enumerate(b.ents) if g.M.get(e["name"], {}).get("kind") == "furnace" and (math.floor(e["position"]["x"]), math.floor(e["position"]["y"])) in near}
        made = {v: k for k, v in SM.items() if k != "steel-plate"}; b.found = defaultdict(list)       # item -> [(step, x, y)] beside hand-fed machines
        for k, st in enumerate(b.steps):
            for _, ore, x, y in st.get("drills") or []:
                if ore in made: b.found[made[ore]].append((k, x, y))
        for i, n, rec, grp, x, y, c, d, h, ok in b.mach:
            if h and rec in g.R:
                for o in g.R[rec]["o"]: b.found[o].append((c, x, y))
        b.materials = []
        for k, st in enumerate(b.steps):
            c = Counter([b.first.get(i, e["name"]) for i, e in enumerate(b.ents) if b.at[i] == k] + [n for _, _, n in b.swap.get(k, [])])
            for n, v in (st.get("outside") or {}).items(): c[n] += count(v)
            c["burner-mining-drill"] += count(st.get("burner") or {})
            for n, v in (st.get("materials") or {}).items(): c[n] = max(c[n], v)
            b.materials.append({n: v for n, v in c.items() if v > 0})

    def recipe(b, m): return None if m["kind"] in ("furnace", "lab") else m["recipe"]
    def group(b, m):
        return ("steel" if m.get("may") and m["may"][0][2] == "steel-plate" else "smelt") if m["kind"] == "furnace" else "lab" if m["kind"] == "lab" else "silo" if m["kind"] == "rocket-silo" else S.group_of(b.g, m["recipe"]) if m["recipe"] else None

    def boosts(b, held):
        """Modules and beacons often come in a later step than the machine. b.boost: step -> [(piece, share of its plain speed from then on)];
        returns share(machine, step). A machine that its arms or belts hold back in the end is not held back at a lower speed."""
        f, g = b.f, b.g; plain = lambda m: m["speed"] / g.M[m["name"]]["speed"] * m["prod"]
        most = {m["ent"]: S.part(m) * plain(m) for m in f.mach}; b.boost, was = {}, {m["ent"]: min(1.0, most[m["ent"]]) for m in f.mach}; first = dict(was)
        final, ents, powered = [(m["speed"], m["prod"], m["power"]) for m in f.mach], f.ents, f.powered; now = {}
        for k in sorted(b.mods):
            now.update(b.mods[k])
            f.ents = [dict(e, items=now.get(b.main[j], {})) for j, e in enumerate(ents)]
            f.powered = {j for j in powered if ents[j]["name"] not in g.beacon or b.at[b.main[j]] <= k}
            f.effects(True)
            for m in f.mach:
                j = m["ent"]; v = min(plain(m), most[j]) if S.part(m) else 0.0
                if abs(v - was[j]) > 1e-9: b.boost.setdefault(k, []).append((b.main[j], v)); was[j] = v
        f.ents, f.powered = ents, powered
        for m, (m["speed"], m["prod"], m["power"]) in zip(f.mach, final): pass
        at = defaultdict(list)
        for k in sorted(b.boost):
            for i, v in b.boost[k]: at[i].append((k, v))
        return lambda m, c: next((v for k, v in reversed(at[b.main[m["ent"]]]) if k <= c), first[m["ent"]])

    def connect(b):
        """For every machine the first step after which all its ingredients can reach it: a shortest path where a path is as late as its last piece."""
        f, g = b.f, b.g; at = [b.at[i] for i in b.main]; node = [0] * len(f.up)
        for k, parts in f.belt.items():
            for q in parts:
                if isinstance(q, tuple): node[q[1]] = node[q[2]] = at[k]
        for k, v in f.chest.items():
            if isinstance(k, int): node[v] = at[k]
        nets = defaultdict(list)
        for k in f.pipe: nets[f.findnet(k)].append(at[k])
        for v, l in nets.items(): node[v] = min(l)
        b.at_main, b.node = at, node
        arms = defaultdict(int)
        for m in f.mach: node[m["in"]] = at[m["ent"]]
        for i in f.items: f.b(i)
        got = {m["ent"]: {} for m in f.mach}; b.conn = {}
        def depth(i, _c={}):
            if i in S.SOLID or i in S.FREE: return 0
            if i in _c: return _c[i]
            _c[i] = 99
            if i in S.OIL: _c[i] = 1; return 1
            r = g.R.get(g.recipe(i)); _c[i] = 1 + max([0] + [depth(j) for j in r["i"]]) if r else 0
            return _c[i]
        makers = defaultdict(list)
        for m in f.mach:
            if m["kind"] == "furnace":
                m["_need"] = [SM[m["may"][0][2]]] if m.get("may") else []; outs = [m["may"][0][2]] if m.get("may") else []
            else: m["_need"], outs = list(m["need"]), list(m["out"])
            for i in outs: makers[i].append(m)
        def settle(m):
            own = at[m["ent"]]; best = (own, 0.0)
            for i in m["_need"]:
                t = got[m["ent"]].get(i)
                if t is None: return (math.inf, 0.0)
                if t[0] > best[0] or t[0] == best[0] and t[1] > best[1]: best = t if t[0] >= own else best
            t = got[m["ent"]].get("coal") if m["kind"] == "furnace" else None      # a smelter stands cold until its coal comes, often through the column beside it
            if t and t[0] > best[0]: best = t
            return best
        for i in sorted(f.items, key=lambda i: (depth(i), S.OIL.index(i) if i in S.OIL else 0)):
            bit = f.b(i); best = {}; heap = []
            def push(v, t, d):
                if node[v] > t: t, d = node[v], 0.0
                if v not in best or (t, d) < best[v]: best[v] = (t, d); heappush(heap, (t, d, v))
            for v, mask in f.outer.items():
                if mask & bit: push(v, 0, 0.0)
            for m in makers[i]:
                c = b.conn[m["ent"]] = settle(m)
                if c[0] < math.inf:
                    for v, mask in m["dst"]:
                        if mask & bit: push(v, *c)
            while heap:
                t, d, v = heappop(heap)
                if best[v] != (t, d): continue
                for w, mask in f.down[v]:
                    if mask & bit and f.have[w] & bit:
                        push(w, t, d + math.dist(f.where[v], f.where[w]))
            for m in f.mach:
                if m["in"] in best and (m["kind"] == "lab" or i in m["_need"] or i == "coal" and m["kind"] == "furnace"): got[m["ent"]][i] = best[m["in"]]
        for m in f.mach:
            if m["kind"] == "lab": b.conn[m["ent"]] = got[m["ent"]].get(S.SCIENCES[0], (math.inf, 0.0))
            elif m["ent"] not in b.conn: b.conn[m["ent"]] = settle(m)


def tour(points, start):
    """Length of a walk that always goes to the nearest point left, and where it ends."""
    left, at, d = list(points), start, 0.0
    while left:
        j = min(range(len(left)), key=lambda i: (left[i][0] - at[0]) ** 2 + (left[i][1] - at[1]) ** 2)
        p = left.pop(j); d += math.dist(p, at); at = p
    return d, at


def run(b, rate=60, par=None):
    g = b.g; par = {**S.PARAMS, "parallel": 1, **HAND, **(par or {})}
    s = S.Sim(g, [], rate, par, True, (0, .1, 9, 1)); s.W = Counter(); s.need = dict(s.loads(s.target)); s.TR = 0.0; s.adv_stage = []; s.prod = {}; s.stuck = None
    s.q["person"] = S.Queue(); s.q["hand"].add(0, .5 * par["hand_share"] - .5); walk = par["detour"] / par["walk_speed"]
    seq, seen = [], set()
    def want(t):
        for x in g.closure(t):
            if x not in seen: seen.add(x); seq.append(x)
    for k, st in enumerate(b.steps):
        for t in st.get("needs") or []: want(t)
        for i in b.materials[k]:
            for r in g.vector({i: 1}):
                if r in g.R and g.unlocker(r): want(g.unlocker(r))
        for m in b.mach:
            if m[6] == k and m[2] in g.R and g.unlocker(m[2]) and m[2] not in (st.get("recipe_first") or {}): want(g.unlocker(m[2]))
    want("rocket-silo")
    for m in b.mach:
        if m[2] in g.R and g.unlocker(m[2]): want(g.unlocker(m[2]))
    for p in S.SCIENCES: want(p)
    s.techs, s.tech_stage = seq, dict.fromkeys(seq, 0)
    joins = defaultdict(list)
    for m in b.mach:
        if m[3] and m[6] < math.inf: joins[m[6]].append(m)
    makers = defaultdict(list)                                  # item -> [(step, x, y)]
    for m in b.mach:
        if m[2] in g.R and m[6] < math.inf:
            for i in g.R[m[2]]["o"]: makers[i].append((m[6], m[4], m[5]))
    byhand, linked = Counter(), Counter()                      # group -> hand-fed machines
    pos = b.start; P = 0.0; issue = 0.0; log = []; spent = Counter(); stuck = None; prev = 0.0; power = [0.0, par["starter_power"]]; short = None
    def study(until):
        while s.techs and s.TR <= until:
            t = next((t for t in s.techs if all(p in s.unlock for p in g.T[t]["pre"])), None)
            if t and any(s.q[p].total <= 0 for p in g.T[t]["packs"]): break      # packs from the first assembler: only when a step needs them
            if not learn(): break
    def at(i, here=None):
        l = [q for q in b.found.get(i, []) if q[0] < now_step[0]] if i != "lab" else [(0, m[4], m[5]) for m in b.mach if m[3] == "lab"]
        return min(l, key=lambda q: math.dist(q[1:], here or b.start))[1:] if l else b.start
    robots, ports, taken, cut, cuts = 0, [], 0.0, 0.0, []; now_step = [0]; off = set(); speed = dict(b.first); live = {}      # speed: name of a piece that is upgraded later, as it stands now
    def learn():
        nonlocal P
        left = {t: g.T[t] for t in s.techs}
        if not s.research(max(s.TR, 0.0), 99): return False
        for t in left:
            if t not in s.techs and left[t]["packs"] and not linked["lab"] and byhand["lab"]:      # packs carried to the labs, ten at a time
                c = 2 * max(0.0, math.dist(at(next(iter(left[t]["packs"]))), at("lab")) - par["reach"]) * walk + math.ceil(left[t]["count"] / byhand["lab"] / 10) * byhand["lab"] * (par["feed"] * len(left[t]["packs"]) + .3)
                P += c; spent["carry"] += c
        return True
    def missing(items, st):
        out = {t for t in st.get("needs") or []}
        for r in g.vector(items):
            if r in g.R and g.unlocker(r): out.add(g.unlocker(r))
        return [t for t in out if t not in s.unlock]
    for k, st in enumerate(b.steps):
        now_step[0] = k; need = b.materials[k]; study(issue)
        while missing(need, st):
            if not learn():
                stuck = f"step {k} ({st.get('name', st.get('id'))}) waits for {missing(need, st)[:3]}"; break
        if stuck: break
        now = max([issue] + [s.unlock[t] for t in st.get("needs") or []] + [s.unlock[g.unlocker(r)] for r in g.vector(need) if r in g.R and g.unlocker(r)])
        bad = s.can(g.vector(need), now)
        if bad: stuck = f"step {k} ({st.get('name', st.get('id'))}) needs {bad}, which nothing makes"; break
        v = g.vector(need); ready, why = s.order(v, now)
        # carrying ingredients to machines without belts
        carry = 0.0
        for r, n in v.items():
            if r not in g.R: continue
            grp = S.group_of(g, r); h = byhand[grp]; total = s.q[grp].total
            if total > 0 and not h: continue
            unit = 1.0 if h == 0 else h; part = 1.0 if total <= 0 else min(1.0, h / total)
            visits = math.ceil(n * part * g.R[r]["t"] / (par["coal_work"] if grp == "smelt" and b.drilled else par["visit_work"]))      # drills bring the ore: only coal is carried
            here = at(next(iter(g.R[r]["o"]))); far = max([0.0] + [math.dist(at(i, here), here) for i in g.R[r]["i"] if i not in S.SOLID])
            carry += math.ceil(n * part * g.R[r]["t"] / unit / par["round_work"]) * 2 * max(0.0, far - par["reach"]) * walk
            carry += visits * (par["coal_visit"] if grp == "smelt" and b.drilled else par["carry_factor"] * (par["feed"] * (len(g.R[r]["i"]) + .3) + par["pickup"] + par["visit_walk"]))
        pts = {}
        for i in need:
            l = [(x, y) for c, x, y in makers.get(i, []) if c < k]
            q = min(l, key=lambda q: math.dist(q, pos)) if l else pos
            pts[round(q[0] / 8), round(q[1] / 8)] = q
        d1, p1 = tour(pts.values(), pos)
        cells = {}; fresh = {i for i, _, _ in b.swap.get(k, [])}
        for i, e in enumerate(b.ents):
            if b.at[i] == k or i in fresh: cells.setdefault((e["position"]["x"] // par["cell"], e["position"]["y"] // par["cell"]), (e["position"]["x"], e["position"]["y"]))
        d2, p2 = tour(cells.values(), p1)
        clicks = sum(c for i, c in need.items() if g.E.get(i) in S.CLICKED); drags = sum(need.values()) - clicks
        new = [e for i, e in enumerate(b.ents) if b.at[i] == k or i in fresh]; more = S.handwork(g, new, par, par["cell"])
        away = sum(1 for i, q in b.gone.items() if q == k)
        t = dict(carry=carry, walking=(d1 + max(0, d2 - par["reach"])) * walk, taking=len(need) * par["pickup"], placing=clicks * par["place_click"] + (drags + away) * par["place_drag"], **more)
        start = max(ready, P + carry); end = start + t["walking"] + t["taking"] + t["placing"] + sum(more.values())
        if robots:                                             # construction robots bring what is in their reach from the mall, while the player places the rest
            xy = [(e["position"]["x"], e["position"]["y"]) for e in new]; mine = [q for q in xy if any(max(abs(q[0] - x), abs(q[1] - y)) < 52 for x, y in ports)]
            if mine and end > start:
                far = sum(math.dist(q, ports[0]) for q in mine) / len(mine); fly = 2 * far / (par["robot_speed"] * (1 + sum(v for t, v in FASTER.items() if s.unlock.get(t, math.inf) <= start))) * (1 + par["recharge"]) + par["robot_handling"]
                n = len(xy); hand = n / (end - start); air = robots * par["robot_share"] / fly; share = min(len(mine) / n, air / (air + hand)); spent["robots"] += share * (end - start); end -= share * (end - start)
        for a, c in t.items(): spent[a] += c
        spent["waiting"] += max(0.0, ready - P - carry); s.blame["steps"][why if ready > P + carry else "player"] += end - P
        out = dict(st.get("outside") or {}); el, bu = count(out.get("electric-mining-drill", 0)), count(st.get("burner") or {}) + count(out.get("burner-mining-drill", 0))
        built = Counter(b.ents[i]["name"] for i in range(len(b.ents)) if b.at[i] == k)      # a power plant inside the blueprint counts like one outside
        ore = el * S.DRILL + bu * (S.BURNER - .0375) - (count(out.get("boiler", 0)) + built["boiler"]) * S.BOILER_COAL
        if ore: s.q["mine"].add(end, ore)
        power[1] += 900 * (count(out.get("steam-engine", 0)) + built["steam-engine"]); power[0] += 90 * (el + count(out.get("pumpjack", 0)))
        power[0] += sum(g.M[b.ents[i]["name"]]["kw"] for i in range(len(b.ents)) if b.at[i] == k and b.ents[i]["name"] in g.M)
        if power[0] > power[1] * 1.02 and short is None: short = (k, round(power[0]), round(power[1]))
        if count(out.get("pumpjack", 0)) and "oil-processing" in s.techs and all(x in s.unlock for x in g.T["oil-processing"]["pre"]):
            s.unlock["oil-processing"] = end; s.techs.remove("oil-processing")
            for q, c in s.waiting.pop("oil-processing", []): s.q[q].add(max(end, c[0]), c[1])
        for i, n, r, grp, x, y, _, d, h, ok in joins[k]:
            if ok <= 0: continue
            if not h and i in off: continue
            if not h and (i in b.hand or n == "lab") and k > b.at[i]: byhand[grp] -= 1; linked[grp] += 1; s.q[grp].add(end, g.M[n]["speed"] * (1 - par["hand_share"]) if n != "lab" and i not in b.drilled else 0.0); continue      # belts take over
            linked[grp] += not h
            live[i] = (grp, ok)
            if not h and byhand[grp] > 0 and grp != "lab":         # belts feed this now: nobody carries for the hand-fed ones any more
                for m in b.mach:
                    if m[8] and m[3] == grp and b.at[m[0]] <= k and m[0] not in off and not (grp == "smelt" and m[0] in b.drilled): off.add(m[0]); byhand[grp] -= 1; s.q[grp].add(end, -g.M[m[1]]["speed"] * par["hand_share"])
            s.activate(grp, end + d / par["belt_speed"], g.M[speed[i] if i in speed else n]["speed"] * ok * (par["hand_share"] if h and i not in b.drilled and n != "lab" else 1.0))
            if grp in STEELY and not h: taken += g.M[speed[i] if i in speed else n]["speed"] * ok * g.R[grp]["i"]["steel-plate"] / g.R[grp]["t"] * g.R["steel-plate"]["t"]
            if h and i not in off: byhand[grp] += 1
            if grp == "refinery" and not s.adv_stage: s.adv_stage = [end]; s.adv = max(end, s.unlock.get("advanced-oil-processing", math.inf))
        for i, o, n in b.swap.get(k, []):                      # a faster machine on the spot of an old one
            if n in g.M and live.get(i): s.q[live[i][0]].add(end, (g.M[n]["speed"] - g.M[o]["speed"]) * live[i][1])
            speed[i] = n
        for i, v in b.boost.get(k, []):                        # modules or a beacon for machines that already stand
            if live.get(i) and abs(v - live[i][1]) > 1e-9:
                n = speed.get(i, b.ents[i]["name"]); s.q[live[i][0]].add(end, g.M[n]["speed"] * (v - live[i][1])); live[i] = (live[i][0], v)
        q = s.q["steel"]; gross = q.total + cut; now_cut = min(taken, .75 * gross)      # what the sciences take is not left for the mall, but a splitter always gives it a share
        if abs(now_cut - cut) > 1e-9: q.add(end, cut - now_cut); cuts.append((end, cut - now_cut)); cut = now_cut
        if st.get("stop_feeding"):                             # nobody brings coal to the burner drills and their furnaces any more
            for m in b.mach:
                if m[8] and m[3] == "smelt" and b.at[m[0]] <= k and m[0] not in off: off.add(m[0]); byhand["smelt"] -= 1; s.q["smelt"].add(end, -g.M[m[1]]["speed"] * (1.0 if m[0] in b.drilled else par["hand_share"]))
        for i, q in b.gone.items():
            if q == k and b.ents[i]["name"] in g.M:
                m = next(m for m in b.mach if m[0] == i); s.q[m[3]].add(end, -g.M[m[1]]["speed"] * (par["hand_share"] if m[8] and i not in b.drilled and m[1] != "lab" else 1.0)); byhand[m[3]] -= m[8]
        log.append(dict(step=k, name=st.get("name", st.get("id")), ready=ready, why=why, start=start, end=end, pieces=sum(need.values()), **{a: round(c, 1) for a, c in t.items()}))
        robots += st.get("robots", 0)
        ports += [(e["position"]["x"], e["position"]["y"]) for e in new if e["name"] == "roboport"]
        issue, prev = max(now, prev), start; P = end; pos = p2
    s.q["steel"].log = [x for x in s.q["steel"].log if x not in cuts]; s.q["steel"].total += cut      # the rates of the sciences below count what they take themselves
    while s.techs:
        if not s.research(max(s.TR, 0.0), 99): break
    s.stages, s.size = [], []; r = result(s, b, par["fill"])
    r.update(steps=log, spent=dict(spent), stuck=stuck, power_short=short, placed=P)
    return r


def result(s, b, fill):
    """When everything that stands can carry the target, with the furnaces and miners that are really there."""
    target = {p: s.rate / 60 for p in S.SCIENCES}; need = s.loads(s.g.vector(target)); out = {}
    for p in S.SCIENCES:
        t, short = s.when(s.loads(s.g.vector({p: s.rate / 60}))); out[p] = (max(t, s.unlock.get(p, math.inf)), short)
    t, short = s.when(need); t = max([t] + [s.unlock.get(p, math.inf) for p in S.SCIENCES]); silo = s.unlock.get("rocket-silo", math.inf)
    t += fill                                        # after the last piece the chains still have to fill
    return dict(score=max(t, silo), silo=silo, base=t, missing=short, sciences={p: a for p, (a, _) in out.items()}, techs=dict(s.unlock), blame={k: round(v) for k, v in sorted(s.blame["steps"].items(), key=lambda x: -x[1])[:6]})


def main(a):
    g = S.Game(); par, files, i = {}, [], 0
    while i < len(a):
        if a[i] == "--set": k, v = a[i + 1].split("="); par[k] = float(v); i += 1
        elif not a[i].startswith("--"): files.append(a[i])
        i += 1
    if not files: return print(__doc__)
    t0 = time.perf_counter(); b = Base(g, json.load(open(files[0]))); t1 = time.perf_counter(); r = run(b, 60, par); t2 = time.perf_counter()
    hm = S.hm
    print(f"SCORE {hm(r['score'])} (h:mm)   silo {hm(r['silo'])}   all sciences {hm(r['base'])}   last piece {hm(r['placed'])}")
    print("  " + ", ".join(f"{p.split('-')[0]} {hm(t)}" for p, t in r["sciences"].items()))
    print("  hours: " + ", ".join(f"{k} {v / 3600:.2f}" for k, v in r["spent"].items()) + "   held up by: " + ", ".join(f"{k} {v // 60}m" for k, v in r["blame"].items()))
    if r["stuck"]: print("STUCK: " + r["stuck"])
    if r["power_short"]: print("Power short from step %d: %d kW needed, %d kW there" % r["power_short"])
    if r["missing"]: print("Short for the target (have/need): " + ", ".join(f"{k} {v:.0%}" for k, v in r["missing"].items()))
    print(f"{len(b.mach)} machines, {sum(m[6] == math.inf for m in b.mach)} never fed, {sum(b.at[m[0]] < m[6] < math.inf for m in b.mach)} fed only in a later step than their own")
    if "--log" in a:
        for x in r["steps"]: print(f"{x['step'] + 1:4} {str(x['name'])[:34]:34} ready {hm(x['ready'])} ({x['why']}) start {hm(x['start'])} end {hm(x['end'])}  {x['pieces']:.0f} pieces, walk {x['walking']:.0f} s, place {x['placing']:.0f} s, turn {x['turning']:.0f} s, aim {x['aiming']:.0f} s, belts {x['belts']:.0f} s, crooked {x['crooked']:.0f} s, carry {x['carry']:.0f} s")
    print(f"Read in {t1 - t0:.1f} s, scored in {(t2 - t1) * 1000:.0f} ms.")


if __name__ == "__main__": main(sys.argv[1:])
