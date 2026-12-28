"""Follow every item of a blueprint along its real belts, undergrounds, splitters, inserters, chests, pipes and poles.

trace(game, entities, wires) says for every machine whether it is powered, whether all its ingredients arrive, whether
its product gets anywhere, and which part of full speed inserters and belts allow. score.py uses it for every score.

The blueprint becomes a graph. Nodes: each lane of each belt tile, each chest, each fluid network and the "inbox" of
each machine. Edges: where a belt pushes or an inserter carries, with the set of items allowed. Item sets are bit masks.
Then the demand of the last machines is pulled upstream, lane by lane, to see which lane has to carry more than it can.
"""
import itertools, math, random
from collections import defaultdict

N, E, S, W = 0, 4, 8, 12
VEC = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}
LEFT = {N: W, E: N, S: E, W: S}
SMELT = ["iron-plate", "copper-plate", "stone-brick", "steel-plate"]
EDGE = 3                # a belt or pipe counts as an outside connection when it starts at most this far from the border
ALL = -1
RAW = "iron-ore", "copper-ore", "coal", "stone", "water", "crude-oil"


def rot(x, y, d):
    for _ in range(d // 4): x, y = -y, x
    return x, y


def modules_in(e):
    """{module: count} of a blueprint entity, in the Factorio 2 or the 1.1 format."""
    q = e.get("items")
    if not q: return {}
    if isinstance(q, dict): return q
    out = defaultdict(int)
    for i in q: out[i["id"]["name"]] += sum(x.get("count", 1) for x in i["items"].get("in_inventory", ()))
    return out


class Flow:
    def __init__(s, g, ents, wires=None, supply=None, modules=True, busy=False, raw=False):
        s.g, s.ents, s.supply, s.busy, s.raw = g, ents, supply, busy, raw
        s.bit, s.items = {}, []
        s.up, s.down, s.where, s.cap = [], [], [], []       # per node
        s.issues, s.tile = [], {}
        s.place(); s.power(wires); s.effects(modules); s.belts(); s.pipes(); s.inserters()
        s.jams = []
        for _ in range(4):
            s.reach(); s.usefulness()
            if not s.jammed(): break
        s.rates(); s.report()

    def b(s, item):
        if item not in s.bit: s.bit[item] = 1 << len(s.items); s.items.append(item)
        return s.bit[item]

    def names(s, mask): return [i for i in s.items if mask & s.bit[i]]

    def node(s, x, y, cap=math.inf):
        s.up.append([]); s.down.append([]); s.where.append((x, y)); s.cap.append(cap)
        return len(s.up) - 1

    def edge(s, u, v, mask=ALL): s.down[u].append((v, mask)); s.up[v].append((u, mask))

    # ---- where everything stands
    def place(s):
        g = s.g; s.mach, s.byent, s.chest, s.belt, s.poles, s.pipe = [], {}, {}, {}, [], {}
        s.unknown = set()
        overlaps = 0
        for k, e in enumerate(s.ents):
            n, x, y, d = e["name"], e["position"]["x"], e["position"]["y"], e.get("direction", 0) // 4 * 4 % 16
            w, h = g.size.get(n, (1, 1))
            if d in (E, W): w, h = h, w
            x0, y0 = math.floor(x - w / 2 + .51), math.floor(y - h / 2 + .51)
            for a in range(x0, x0 + w):
                for b in range(y0, y0 + h):
                    if (a, b) in s.tile:
                        overlaps += 1
                        if overlaps <= 3: s.issues.append(("overlap", f"{n} and {s.ents[s.tile[a, b]]['name']} overlap at ({a}, {b})"))
                    s.tile[a, b] = k
            t = g.E.get(n)
            if n in g.M:
                m = dict(ent=k, name=n, x=x, y=y, d=d, box=(x0, y0, x0 + w, y0 + h), recipe=None, kind=g.M[n]["kind"])
                m["recipe"] = e.get("recipe") if e.get("recipe") in g.R else None
                if n == "rocket-silo": m["recipe"] = m["recipe"] or "rocket-part"
                m["in"] = s.node(x, y); s.byent[k] = len(s.mach); s.mach.append(m)
            elif t in ("container", "logistic-container"): s.chest[k] = s.node(x, y)
            elif t in ("transport-belt", "underground-belt", "splitter"): s.belt[k] = None
            elif t == "electric-pole": s.poles.append(k)
            elif t in ("pipe", "pipe-to-ground", "storage-tank", "pump"): s.pipe[k] = None
        xs, ys = [t[0] for t in s.tile] or [0], [t[1] for t in s.tile] or [0]
        s.box = (min(xs), min(ys), max(xs), max(ys))
        floor = defaultdict(int)                             # one inserter drops on a free tile, another picks up there
        for e in s.ents:
            if g.E.get(e["name"]) != "inserter": continue
            v = VEC[e.get("direction", 0) // 4 * 4 % 16]; q = g.arm[e["name"]]
            for bit, z in ((1, q), (2, -q)):
                t = (math.floor(e["position"]["x"]) + v[0] * z, math.floor(e["position"]["y"]) + v[1] * z)
                if t not in s.tile: floor[t] |= bit
        for t, bits in floor.items():
            if bits == 3: s.tile[t] = ("floor", t); s.chest["floor", t] = s.node(*t)

    def outside(s, x, y, d, family):
        """Does the straight line from (x, y) towards d leave the blueprint without meeting more of the same kind?"""
        dx, dy = VEC[d]; k = 0
        while True:
            x, y = x + dx, y + dy
            if not (s.box[0] <= x <= s.box[2] and s.box[1] <= y <= s.box[3]): return k <= EDGE
            if s.tile.get((x, y)) in family: return False
            k += 1

    def clear(s, x, y, d):
        """Is there nothing at all from (x, y) towards d up to the border?"""
        dx, dy = VEC[d]
        while s.box[0] <= x <= s.box[2] and s.box[1] <= y <= s.box[3]:
            x, y = x + dx, y + dy
            if (x, y) in s.tile: return False
        return True

    def lonely(s, u):
        """Does nothing join this lane in its first tiles? Then it is there to be fed from outside."""
        now = {u}
        for _ in range(5):
            if not now or any(len(s.up[v]) > (v != u) for v in now): return False
            now = {w for v in now for w, _ in s.down[v]}
        return True

    def aside(s, t, d):
        """Can a belt that starts at t, going d, be reached from outside by a short way around over free tiles?"""
        x, y = t; back = VEC[(d + 8) % 16]
        while s.box[0] <= x <= s.box[2] and s.box[1] <= y <= s.box[3]:       # the first belt behind it must not aim at it
            x, y = x + back[0], y + back[1]; k = s.tile.get((x, y))
            if k in s.belt:
                if s.beltinfo[k][1] == d: return False
                break
        seen = now = {(t[0] + back[0], t[1] + back[1])}
        for _ in range(EDGE + 1):
            if any(not (s.box[0] <= a <= s.box[2] and s.box[1] <= b <= s.box[3]) or
                   (a, b) not in s.tile and any(s.clear(a, b, q) for q in VEC) for a, b in now): return True
            now = {(a + i, b + j) for a, b in now if (a, b) not in s.tile for i, j in VEC.values()} - seen; seen = seen | now
        return False

    def border(s, t, d, reach):
        """Close enough to the border to go on underground in the next blueprint?"""
        return {N: t[1] - s.box[1], S: s.box[3] - t[1], W: t[0] - s.box[0], E: s.box[2] - t[0]}[d] < reach

    # ---- electricity
    def power(s, wires):
        g, P = s.g, s.poles
        root = {k: k for k in P}
        def find(k):
            while root[k] != k: root[k] = root[root[k]]; k = root[k]
            return k
        num = {s.ents[k].get("entity_number", k + 1): k for k in P}
        copper = [w for w in wires or [] if w[1] == 5 and w[3] == 5 and w[0] in num and w[2] in num]
        if copper:
            for a, _, b, _ in copper: root[find(num[a])] = find(num[b])
        else:                                                # no wires stored: poles join when they are close enough
            cell = defaultdict(list)
            for k in P: cell[s.ents[k]["position"]["x"] // 32, s.ents[k]["position"]["y"] // 32].append(k)
            for (cx, cy), l in cell.items():
                near = [k for i in (-1, 0, 1) for j in (-1, 0, 1) for k in cell.get((cx + i, cy + j), ())]
                for a in l:
                    pa, ra = s.ents[a]["position"], g.pole[s.ents[a]["name"]][1]
                    for b in near:
                        pb = s.ents[b]["position"]
                        if a < b and math.hypot(pa["x"] - pb["x"], pa["y"] - pb["y"]) <= min(ra, g.pole[s.ents[b]["name"]][1]): root[find(a)] = find(b)
        cover = defaultdict(set)
        for k in P:
            p, r = s.ents[k]["position"], g.pole[s.ents[k]["name"]][0]
            for x in range(math.floor(p["x"] - r + .01), math.ceil(p["x"] + r - .01)):
                for y in range(math.floor(p["y"] - r + .01), math.ceil(p["y"] + r - .01)):
                    e = s.tile.get((x, y))
                    if e is not None: cover[e].add(find(k))
        count = defaultdict(int)
        for e, nets in cover.items():
            for n in nets: count[n] += 1
        main = max(count, key=count.get) if count else None
        s.powered = {e for e, nets in cover.items() if main in nets}
        for k, e in enumerate(s.ents):
            n = e["name"]
            need = g.M[n]["kw"] > 0 if n in g.M else n in g.beacon or g.E.get(n) == "inserter" and n != "burner-inserter"
            if need and k not in s.powered:
                p = e["position"]
                s.issues.append(("power", f"{n}{' (' + e['recipe'] + ')' if e.get('recipe') else ''} at ({p['x']:g}, {p['y']:g}) " +
                                 ("is on a separate power network" if cover.get(k) else "has no pole in reach")))
            elif not need: s.powered.add(k)

    # ---- modules and beacons
    def effects(s, on):
        """Speed (crafting speed with everything), productivity (1.08 = 8 % extra) and power factor of every machine."""
        g = s.g
        for m in s.mach: m["speed"], m["prod"], m["power"] = g.M[m["name"]]["speed"], 1.0, 1.0
        if not on: return
        total = {}                                           # machine -> [speed, productivity, consumption]
        for i, m in enumerate(s.mach):
            for n, c in modules_in(s.ents[m["ent"]]).items():
                e = total.setdefault(i, [0.0, 0.0, 0.0])
                for j, q in enumerate(g.modules.get(n, (0, 0, 0))): e[j] += c * q
        near = defaultdict(list)
        for k, e in enumerate(s.ents):
            b = g.beacon.get(e["name"])
            if not b or k not in s.powered: continue
            sp = [sum(c * g.modules.get(n, (0, 0, 0))[j] for n, c in modules_in(e).items()) * b["effect"] for j in range(3)]
            x, y = e["position"]["x"], e["position"]["y"]; h = b["reach"] + 1.5; hit = set()
            for a in range(math.floor(x - h + .01), math.ceil(x + h - .01)):
                for c in range(math.floor(y - h + .01), math.ceil(y + h - .01)):
                    t = s.tile.get((a, c))
                    if t in s.byent: hit.add(s.byent[t])
            for i in hit: near[i].append((sp, b["profile"]))
        for i, l in near.items():
            e = total.setdefault(i, [0.0, 0.0, 0.0]); p = l[0][1]; f = p[min(len(l), len(p)) - 1]
            for sp, _ in l:
                for j in range(3): e[j] += sp[j] * f
        for i, (v, p, c) in total.items():
            m = s.mach[i]; m["speed"] *= max(.2, 1 + v); m["prod"] = 1 + max(0.0, p); m["power"] = max(.2, 1 + c)

    # ---- belts
    def belts(s):
        g, tile, info = s.g, s.tile, {}
        for k in s.belt:
            e = s.ents[k]; n, d = e["name"], e.get("direction", 0) // 4 * 4 % 16; p = e["position"]; c = g.lane[n]
            if g.E[n] == "splitter":
                halves = [(math.floor(p["x"]), math.floor(p["y"] - .5)), (math.floor(p["x"]), math.floor(p["y"] + .5))] if d in (E, W) else \
                         [(math.floor(p["x"] - .5), math.floor(p["y"])), (math.floor(p["x"] + .5), math.floor(p["y"]))]
                s.belt[k] = [(t, s.node(*t, c), s.node(*t, c)) for t in halves]
                info[k] = ("splitter", d)
            else:
                t = (math.floor(p["x"]), math.floor(p["y"]))
                s.belt[k] = [(t, s.node(*t, c), s.node(*t, c))]
                info[k] = ("belt" if g.E[n] == "transport-belt" else e.get("type", "input"), d)
        s.beltinfo = info
        feeders = defaultdict(list)                          # tile -> what pushes onto it
        for k, parts in s.belt.items():
            kind, d = info[k]
            if kind == "input": continue
            for t, a, b in parts: feeders[t[0] + VEC[d][0], t[1] + VEC[d][1]].append((k, d, a, b))
        s.feeders = feeders
        for f, l in feeders.items():
            k = tile.get(f)
            if k not in s.belt: continue
            kind, d = info[k]
            part = next(q for q in s.belt[k] if q[0] == f)
            behind = [q for q in l if q[1] == d]; side = [q for q in l if q[1] in (LEFT[d], (LEFT[d] + 8) % 16)]
            for _, fd, a, b in behind:
                if kind == "output": continue
                if kind == "splitter":
                    e = s.ents[k]; flt = e.get("filter"); pr = e.get("output_priority")
                    first = 0 if d in (E, N) else 1           # index of the left half
                    for h, (_, u, v) in enumerate(s.belt[k]):
                        m = ALL
                        if flt and pr:
                            bit = s.b(flt["name"] if isinstance(flt, dict) else flt)
                            m = bit if h == (first if pr == "left" else 1 - first) else ~bit
                        s.edge(a, u, m); s.edge(b, v, m)
                else: s.edge(a, part[1]); s.edge(b, part[2])
            if kind == "splitter": continue
            for _, fd, a, b in side:
                if kind == "belt" and not behind and len(side) == 1: s.edge(a, part[1]); s.edge(b, part[2]); continue   # a curve
                near = part[1] if fd == (LEFT[d] + 8) % 16 else part[2]
                if kind == "belt": s.edge(a, near); s.edge(b, near)
                else:                                        # half of an underground is covered
                    open_side = (d + 8) % 16 if kind == "input" else d
                    s.edge(a if LEFT[fd] == open_side else b, near)
        for k, (kind, d) in info.items():
            if kind != "input": continue
            (t, a, b), n = s.belt[k][0], s.ents[k]["name"]
            for i in range(1, g.under[n] + 1):
                q = tile.get((t[0] + VEC[d][0] * i, t[1] + VEC[d][1] * i))
                if q in s.belt and s.ents[q]["name"] == n and info[q][1] == d:
                    if info[q][0] == "output": s.edge(a, s.belt[q][0][1]); s.edge(b, s.belt[q][0][2]); s.belt[k].append(q)
                    break
            if len(s.belt[k]) == 1 and not s.border(t, d, g.under[n]): s.loose = getattr(s, "loose", []) + [("belt", f"underground belt at {t} has no exit")]

    # ---- pipes
    def pipes(s):
        g, tile = s.g, s.tile
        root = {}
        def find(a):
            while root[a] != a: root[a] = root[root[a]]; a = root[a]
            return a
        ends = {}                                            # (tile, direction out of it) -> network key
        for k in s.pipe:
            e = s.ents[k]; n, d = e["name"], e.get("direction", 0) // 4 * 4 % 16; x, y = e["position"]["x"], e["position"]["y"]
            root[k] = k
            if g.E[n] == "pipe": con = [(0, 0, q) for q in VEC]
            elif g.E[n] == "pipe-to-ground": con = [(0, 0, 0)]
            else: con = g.ports.get(n, [[]])[0][2:] if g.ports.get(n) else []
            for cx, cy, cd in con:
                a, b = rot(cx, cy, d); ends[(math.floor(x + a), math.floor(y + b)), (cd + d) % 16] = k
        s.portof = []
        for i, m in enumerate(s.mach):
            if not m["recipe"]: continue
            r = g.R[m["recipe"]]; boxes = g.ports.get(m["name"])
            if not boxes: continue
            for way, names in (("input", r.get("fi")), ("output", r.get("fo"))):
                if not names: continue
                idx = [j for j, q in enumerate(boxes) if q[0] == way]
                for item, at in names.items():
                    some = idx if len(names) == 1 and len(idx) == 2 and not at else [idx[at - 1] if at else idx[list(names).index(item)]]
                    for j in some:                            # a lone fluid may use either port
                        q = boxes[j]; key = ("port", i, item, j); root[key] = key
                        s.portof.append((i, way, item, key))
                        for cx, cy, cd in q[2:]:
                            if s.ents[m["ent"]].get("mirror"): cx, cd = -cx, (16 - cd) % 16
                            a, b = rot(cx, cy, m["d"]); ends[(math.floor(m["x"] + a), math.floor(m["y"] + b)), (cd + m["d"]) % 16] = key
        for (t, d), k in ends.items():
            o = ends.get(((t[0] + VEC[d][0], t[1] + VEC[d][1]), (d + 8) % 16))
            if o is not None: root[find(k)] = find(o)
        for k in s.pipe:                                      # tunnels
            e = s.ents[k]
            if g.E[e["name"]] != "pipe-to-ground": continue
            d = e.get("direction", 0) // 4 * 4 % 16; o = (d + 8) % 16; t = (math.floor(e["position"]["x"]), math.floor(e["position"]["y"]))
            for i in range(1, 11):
                q = tile.get((t[0] + VEC[o][0] * i, t[1] + VEC[o][1] * i))
                if q in s.pipe and s.ents[q]["name"] == e["name"]:
                    qd = s.ents[q].get("direction", 0) // 4 * 4 % 16
                    if qd == o: root[find(k)] = find(q); break
                    if qd == d: break
            else: s.issues.append(("pipe", f"pipe to ground at {t} has no other end"))
        s.net = {}
        for k in root:
            r = find(k)
            if r not in s.net:
                p = s.ents[k]["position"] if not isinstance(k, tuple) else s.ents[s.mach[k[1]]["ent"]]["position"]
                s.net[r] = s.node(p["x"], p["y"])
        s.findnet = lambda k: s.net[find(k)]
        s.opennet = {}                                       # network -> free tile beside an open pipe end at the border
        for (t, d), k in ends.items():
            if not isinstance(k, tuple) and (t[0] + VEC[d][0], t[1] + VEC[d][1]) not in tile and s.outside(*t, d, s.pipe): s.opennet[s.findnet(k)] = (t[0] + VEC[d][0], t[1] + VEC[d][1])
        for i, way, item, key in s.portof:
            v = s.findnet(key)
            if way == "input": s.edge(v, s.mach[i]["in"], s.b(item))
            else: s.mach[i].setdefault("fluidout", []).append((v, s.b(item)))

    # ---- machines and inserters
    def inserters(s):
        g = s.g
        for m in s.mach:
            r = g.R.get(m["recipe"]) if m["recipe"] else None
            m["need"] = {i: a for i, a in r["i"].items()} if r else {}
            m["out"] = dict(r["o"]) if r else {}
            if m["kind"] == "lab": m["need"] = {}
            m["accept"] = sum(s.b(i) for i in m["need"])
            m["src"], m["dst"], m["ok"], m["why"] = [], list(m.pop("fluidout", [])), False, None
            if m["kind"] == "furnace" and g.M[m["name"]]["kw"] == 0: m["burner"] = True
        for i in ("coal", "iron-ore", "copper-ore", "stone", *SMELT): s.b(i)
        s.packs = sum(s.b(p) for p in g.packs)
        smelt_in = s.b("iron-ore") | s.b("copper-ore") | s.b("stone") | s.b("iron-plate") | s.b("coal")
        for m in s.mach:
            if m["kind"] == "furnace": m["accept"] = smelt_in
            if m["kind"] == "lab": m["accept"] = s.packs
        wet = sum(s.b(i) for i in {i for m in s.mach for i in m["need"]} & g.fluids)
        for k, e in enumerate(s.ents):
            if g.E.get(e["name"]) != "inserter": continue
            d = e.get("direction", 0) // 4 * 4 % 16; r = g.arm[e["name"]]
            x, y = math.floor(e["position"]["x"]), math.floor(e["position"]["y"]); v = VEC[d]
            a, b = s.tile.get((x + v[0] * r, y + v[1] * r)), s.tile.get((x - v[0] * r, y - v[1] * r))
            flt = ALL
            if e.get("use_filters", bool(e.get("filters"))) and e.get("filters"):
                flt = 0
                for q in e["filters"]: flt |= s.b(q["name"])
                if e.get("filter_mode") == "blacklist": flt = ~flt
            where = f"{e['name']} at ({x}, {y})"
            takes = a in s.belt or a in s.chest or a in s.byent; gives = b in s.belt or b in s.chest or b in s.byent
            if not takes or not gives:
                if (a in s.byent or b in s.byent or a in s.belt or b in s.belt) and g.E.get(s.ents[b]["name"] if isinstance(b, int) else "") not in ("ammo-turret", "roboport", "boiler"):
                    s.issues.append(("inserter", f"{where} has nothing to {'take from' if not takes else 'put things into'}"))
                continue
            if k not in s.powered: continue
            speeds = g.ins.get(e["name"], g.ins["fast-inserter"])
            rate = speeds[("belt" if a in s.belt else "chest") + ("-belt" if b in s.belt else "-chest")]
            if b in s.belt:
                kind, bd = s.beltinfo[b]; t = (x - v[0] * r, y - v[1] * r)
                part = next(q for q in s.belt[b] if isinstance(q, tuple) and q[0] == t); go = (d + 8) % 16
                to = part[1] if LEFT[bd] == go else part[2] if (LEFT[bd] + 8) % 16 == go else part[2] if bd == go else part[1]
                mask = flt
            elif b in s.chest: to, mask = s.chest[b], flt
            else: to, mask = s.mach[s.byent[b]]["in"], flt & s.mach[s.byent[b]]["accept"] & ~wet
            if a in s.belt:
                t = (x + v[0] * r, y + v[1] * r); part = next(q for q in s.belt[a] if isinstance(q, tuple) and q[0] == t); src = [part[1], part[2]]
            elif a in s.chest: src = [s.chest[a]]
            elif s.mach[s.byent[a]]["kind"] == "lab": src = [s.mach[s.byent[a]]["in"]]
            else: src = None; s.mach[s.byent[a]]["dst"].append((to, mask)); s.mach[s.byent[a]].setdefault("outrate", []).append((rate, mask))
            for u in src or (): s.edge(u, to, mask)
            if b in s.byent: s.mach[s.byent[b]]["src"].append((rate, src, mask, s.byent[a] if src is None else None))

    # ---- which items get where
    def back(s, want, start):
        """Spread wishes upstream."""
        todo = list(start)
        while todo:
            v = todo.pop(); w = want[v]
            for u, m in s.up[v]:
                n = w & m & ~want[u]
                if n: want[u] |= n; todo.append(u)

    def spread(s, have, start):
        todo = list(start)
        while todo:
            u = todo.pop(); h = have[u]
            for v, m in s.down[u]:
                n = h & m & ~have[v]
                if n: have[v] |= n; todo.append(v)

    def supplies(s, ways, mix=True):
        """One item for each lane that comes from outside: the choice that feeds most machines, the same on both lanes if possible."""
        bits = lambda m: [s.b(i) for i in s.names(m)] or [0]
        if all(m.bit_count() < 2 for x in ways.values() for m in x): return ways
        keys = sorted(ways, key=lambda k: s.where[k[0]]); lanes = [u for k in keys for u in k]
        cand = {u: m for k in keys for u, m in zip(k, ways[k])}
        token = [0] * len(s.up); every = 0
        for j, u in enumerate(lanes):
            token[u] |= 1 << j; every |= cand[u]
        todo = list(lanes)
        while todo:
            u = todo.pop()
            for v, mask in s.down[u]:
                if mask & every and token[u] & ~token[v]: token[v] |= token[u]; todo.append(v)
        users = defaultdict(int)
        rate = defaultdict(float)                             # items per minute that the machines ask for
        for m in s.mach:
            if token[m["in"]] and m["accept"] & every and m["kind"] != "lab":
                users[m["accept"] & every, token[m["in"]]] += 1
                if m["kind"] == "furnace":
                    p = m["may"][0][2]; r = s.g.R[p]
                    for i, a in r["i"].items(): rate[s.b(i)] += 60 * a * m["speed"] / r["t"]
                    if m.get("burner"): rate[s.b("coal")] += 1.35
                elif m["recipe"]:
                    r = s.g.R[m["recipe"]]
                    for i, a in m["need"].items(): rate[s.b(i)] += 60 * a * m["speed"] / r["t"]
        total = sum(rate.values()); room = [s.cap[k[0]] for k in keys]; crowd = .3 * sum(users.values()) / max(1, len(rate))
        options = [sorted(((x, y) for x in bits(ways[k][0]) for y in bits(ways[k][1])), key=lambda q: q[0] != q[1]) for k in keys]
        lab = any(m["kind"] == "lab" for m in s.mach)
        def value(c):
            got = 0.0
            for (need, t), n in users.items():
                h = 0
                for j, q in enumerate(c):
                    if t >> 2 * j & 1: h |= q[0]
                    if t >> 2 * j & 2: h |= q[1]
                h &= need; got += n * (h == need) + .01 * n * h.bit_count()
            lanes = defaultdict(float)
            for (x, y), q in zip(c, room): got += .2 * (x == y); lanes[x] += q; lanes[y] += q
            for i, q in rate.items():
                l = lanes.get(i, 0)
                if i & every: got += crowd * (min(1, l / (.75 * q)) + q / total * l / (l + q))   # enough belts for what is asked (full speed is rarely needed)
            return got + (.1 * len({i for q in c for i in q}) if lab else 0)
        def climb(c, options):
            best = value(c)
            for _ in range(6):
                old = best
                for j, o in enumerate(options):
                    for q in o:
                        if q != c[j]:
                            d = c[:j] + [q] + c[j + 1:]; w = value(d)
                            if w > best: best, c = w, d
                for i in range(len(c)):                      # exchange two belts
                    for j in range(i):
                        if c[i] != c[j] and c[j] in options[i] and c[i] in options[j]:
                            d = list(c); d[i], d[j] = c[j], c[i]; w = value(d)
                            if w > best: best, c = w, d
                if best == old: break
            return best, c
        same = [[q for q in o if q[0] == q[1]] or o for o in options]     # whole belts first, then lane by lane
        if math.prod(len(o) for o in same) <= 600: c = list(max(itertools.product(*same), key=value))
        else:
            rnd = random.Random(1)
            c = max((climb([rnd.choice(o) for o in same], same) for _ in range(8)), key=lambda q: q[0])[1]
        def lacks(c):
            for need, t in users:
                h = 0
                for j, q in enumerate(c):
                    if t >> 2 * j & 1: h |= q[0]
                    if t >> 2 * j & 2: h |= q[1]
                if need & ~h: return True
        if mix and lacks(c): c = climb(c, options)[1]                 # two items on one belt only where whole belts leave something out
        return dict(zip(keys, c))

    def streams(s):
        """Lanes joined by belts, splitters and side loading (not by inserters) form one stream."""
        root = list(range(len(s.up)))
        def find(a):
            while root[a] != a: root[a] = root[root[a]]; a = root[a]
            return a
        lane = [c < math.inf for c in s.cap]
        for u, l in enumerate(s.down):
            if lane[u]:
                for v, _ in l:
                    if lane[v]: root[find(u)] = find(v)
        return find

    def products(s, sm, keys, groups):
        """What each stream of furnaces makes: steel if plates of other furnaces go in, else the choice that feeds most machines."""
        plates = sum(q[0] for q in sm); token = [0] * len(s.up); start = []
        for j, k in enumerate(keys):
            for m in groups[k]:
                for v, mask in m["dst"]:
                    if mask & plates: token[v] |= 1 << j; start.append(v)
        while start:
            u = start.pop()
            for v, mask in s.down[u]:
                if mask & plates and token[u] & ~token[v]: token[v] |= token[u]; start.append(v)
        options = []
        for j, k in enumerate(keys):
            w = 0; plated = False
            for m in groups[k]: w |= m["w"]; plated |= bool(token[m["in"]] & ~(1 << j))
            o = [sm[3]] if plated and w & sm[3][0] else [q for q in sm[:3] if w & q[0]] or [q for q in sm if w & q[0]] or sm[:1]
            options.append(o)
        users = defaultdict(int)                              # (plates a machine needs, streams that reach it) -> machines
        for m in s.mach:
            if m["kind"] != "furnace" and token[m["in"]] and m["accept"] & plates: users[m["accept"] & plates, token[m["in"]]] += 1
        for j, k in enumerate(keys):
            for m in groups[k]:
                if options[j] == [sm[3]] and token[m["in"]] & ~(1 << j): users[sm[0][0], token[m["in"]] & ~(1 << j)] += 1
        def value(c):
            got = 0
            for (need, t), n in users.items():
                h = 0
                for j, q in enumerate(c):
                    if t >> j & 1: h |= q[0]
                got += n * (need & h).bit_count() / need.bit_count()
            return got
        best = [o[0] for o in options]
        if math.prod(len(o) for o in options) <= 3000: return list(max(itertools.product(*options), key=value))
        for _ in range(3):
            for j, o in enumerate(options): best[j] = max(o, key=lambda q: value(best[:j] + [q] + best[j + 1:]))
        return best

    def reach(s):
        g, n = s.g, len(s.up)
        want = [0] * n
        for m in s.mach: want[m["in"]] |= m["accept"] if m["kind"] != "furnace" else 0
        s.back(want, [m["in"] for m in s.mach if m["kind"] != "furnace"])
        furn = [m for m in s.mach if m["kind"] == "furnace"]
        sm = [(s.b(p), s.b(next(iter(g.R[p]["i"]))), p) for p in SMELT]; coal = s.b("coal")
        while True:                                          # what a furnace makes follows from who wants it
            ch = []
            for m in furn:
                w = 0
                for v, mask in m["dst"]: w |= want[v] & mask
                need = sum(i for p, i, _ in sm if w & p) | (coal if m.get("burner") else 0)
                if need & ~want[m["in"]]: want[m["in"]] |= need; ch.append(m["in"])
            if not ch: break
            s.back(want, ch)
        s.want = want
        inside = 0
        for m in s.mach:
            for i in m["out"]: inside |= s.b(i)
        # furnaces on the same stream of belts make the same thing; streams that could be several things share them out
        stream = s.streams(); groups = defaultdict(list)
        for m in furn:
            w = 0
            for v, mask in m["dst"]: w |= want[v] & mask
            m["w"] = w; groups[min((stream(v) for v, _ in m["dst"]), default=-1)].append(m)
        first = {}                                           # furnaces that eat from the same belts also make the same thing
        for k in sorted(groups):
            if k < 0: continue
            to = k
            for f in {frozenset(stream(u) for u, _ in s.up[m["in"]]) for m in groups[k]}:
                if f: to = min(to, first.get(f, to))
            for m in groups[k]:
                f = frozenset(stream(u) for u, _ in s.up[m["in"]])
                if f: first[f] = min(to, first.get(f, to))
            if to != k: groups[to] += groups.pop(k)
        keys = sorted(groups); may = s.products(sm, keys, groups)
        for k, pick in zip(keys, may):
            inside |= pick[0]
            for m in groups[k]: m["may"] = [pick]
        if s.supply is not None:                             # the ore that reaches a furnace settles what it makes
            ore = [0] * n; start = []
            for parts in s.belt.values():
                for q in parts:
                    if isinstance(q, tuple):
                        for i in (0, 1):
                            j = s.supply.get((*q[0], i))
                            if j: ore[q[1 + i]] |= s.b(j); start.append(q[1 + i])
            s.spread(ore, start)
            for m in furn:
                l = [x for x in sm if x[2] != "steel-plate" and ore[m["in"]] & x[1]]
                if len(l) == 1: x = l[0]; m["may"] = [(x[0], x[1], x[2])]; inside |= x[0]
        want = [0] * n                                       # again, now that every furnace has one product
        for m in s.mach: want[m["in"]] = m["accept"] if m["kind"] != "furnace" else m["may"][0][1] | (coal if m.get("burner") else 0)
        for m in furn: m["accept"] = want[m["in"]]
        for m in furn:                                       # inserters bring only what this furnace uses
            for u, mask in list(s.up[m["in"]]):
                s.down[u] = [(v, x & m["accept"] if v == m["in"] else x) for v, x in s.down[u]]
            s.up[m["in"]] = [(u, x & m["accept"]) for u, x in s.up[m["in"]]]
        s.back(want, [m["in"] for m in s.mach]); s.want = want
        s.inside = inside
        have = [0] * n; s.outer = {}
        ways, maybe, s.pairs = {}, {}, {}
        for k, parts in s.belt.items():                      # belts that come from outside
            kind, d = s.beltinfo[k]
            if kind == "output" and (s.up[parts[0][1]] or not s.border(parts[0][0], (d + 8) % 16, g.under[s.ents[k]["name"]])): continue
            if kind == "splitter" and any(s.feeders.get(q[0]) for q in parts): continue
            for q in parts:
                if not isinstance(q, tuple): continue
                t, a, b = q; behind = (t[0] - VEC[d][0], t[1] - VEC[d][1])
                if s.feeders.get(t) or s.feeders.get(behind) or s.tile.get(behind) in s.belt: continue
                sure = s.outside(*t, (d + 8) % 16, s.belt)
                if not sure and not (s.lonely(a) and s.lonely(b) and (s.clear(*t, (d + 8) % 16) or s.aside(t, d))): continue
                x = [want[u] & ~inside for u in (a, b)]
                if x[0] | x[1]: (ways if sure else maybe)[a, b] = x
        if maybe and s.supply is None:                                            # further from the border: only for what the sure belts cannot bring
            sure = [0] * n
            for l, x in s.supplies(ways, False).items():
                for u, i in zip(l, x): sure[u] |= i
            s.spread(sure, [u for l in ways for u in l]); users = {m["in"]: m["accept"] for m in s.mach}
            for l, x in maybe.items():
                for j in (0, 1):
                    miss = 0; seen, todo = {l[j]}, [l[j]]
                    while todo:
                        u = todo.pop(); miss |= users.get(u, 0) & ~sure[u]
                        for v, _ in s.down[u]:
                            if v not in seen: seen.add(v); todo.append(v)
                    x[j] &= miss
                if x[0] | x[1]: ways[l] = x
        if s.supply is not None:                                                  # what the caller knows holds wherever the belt lies
            for parts in s.belt.values():
                for q in parts:
                    if isinstance(q, tuple) and (*q[0], 0) in s.supply: maybe[q[1], q[2]] = 0
            ways = {(a, b): [s.b(s.supply[(*s.where[a], i)]) if (*s.where[a], i) in s.supply else 0 for i in (0, 1)] for a, b in {**ways, **maybe}}
        for (a, b), x in (ways if s.supply is not None else s.supplies(ways)).items():
            s.pairs[a, b] = x
            for u, i in zip((a, b), x):
                if i: have[u] |= i; s.outer[u] = i
        for k, e in enumerate(s.ents):                       # robots bring what a requester chest asks for
            if k in s.chest and e["name"] in ("requester-chest", "buffer-chest"): have[s.chest[k]] |= want[s.chest[k]]; s.outer[s.chest[k]] = want[s.chest[k]]
            elif k in s.chest and not s.up[s.chest[k]]:      # filled by hand, such as wood
                x = want[s.chest[k]] & s.b("wood")
                if x: have[s.chest[k]] |= x; s.outer[s.chest[k]] = x
        for v in s.opennet:
            x = want[v] & ~inside
            if x: have[v] |= x; s.outer[v] = x
        if s.raw:
            raw = sum(s.b(i) for i in RAW)
            for v in range(1, n):
                x = want[v] & raw
                if x and not s.up[v]: have[v] |= x; s.outer[v] = s.outer.get(v, 0) | x
        s.spread(have, list(s.outer))
        s.have = have
        left = [m for m in s.mach if m["kind"] != "lab"]
        for m in s.mach: m["on"] = m["ent"] in s.powered and (m["kind"] == "lab" or m["kind"] == "furnace" or m["recipe"] is not None)
        while True:
            fresh, rest = [], []
            for m in left:
                h = have[m["in"]]; out = 0
                if m["on"]:
                    if m["kind"] == "furnace":
                        if not m.get("burner") or h & coal:
                            for p, i, name in m["may"]:
                                if h & i: out |= p
                    elif h & m["accept"] == m["accept"]: out = sum(s.b(i) for i in m["out"])
                if out and (m["kind"] != "furnace" or out == sum(q[0] for q in m["may"])): m["ok"] = True
                if out:
                    m["made"] = out
                    for v, mask in m["dst"]:
                        x = out & mask & ~have[v]
                        if x: have[v] |= x; fresh.append(v)
                if not m["ok"]: rest.append(m)
            left = rest
            if not fresh: break
            s.spread(have, fresh)
        for m in furn: m["ok"] = bool(m.get("made"))
        for m in s.mach:
            if m["kind"] == "lab": m["ok"] = m["on"] and bool(have[m["in"]] & s.packs)

    # ---- does the product get anywhere
    def usefulness(s):
        n = len(s.up); goal = list(s.want); start = []; s.filled = {v for m in s.mach for v, _ in m["dst"]}
        s.exits = set()
        for k, parts in s.belt.items():
            kind, d = s.beltinfo[k]
            if kind == "input": continue
            for q in parts:
                if isinstance(q, tuple) and not s.down[q[1]] and not s.down[q[2]] and s.outside(*q[0], d, s.belt):
                    f = s.tile.get((q[0][0] + VEC[d][0], q[0][1] + VEC[d][1]))
                    if f is None or f not in s.belt: s.exits |= {q[1], q[2]}
        orphan = set()
        for k, parts in s.belt.items():
            for q in parts:
                if isinstance(q, tuple) and not s.up[q[1]] and not s.up[q[2]] and not ({q[1], q[2]} & (set(s.outer) | s.filled)): orphan.add(q[0])
        s.exits = {v for v in s.exits if not any((math.floor(s.where[v][0]) + a, math.floor(s.where[v][1]) + b) in orphan for a, b in VEC.values())}
        for v in s.exits: goal[v] = ALL; start.append(v)
        s.back(goal, start); away = list(goal)
        for k, v in s.chest.items():
            if not s.down[v]: goal[v] = ALL; start.append(v)
        s.back(goal, start)
        for m in s.mach:
            m["stock"] = m["leaves"] = False
            if m["kind"] == "rocket-silo": continue
            if m["kind"] == "lab" or not m["ok"]: continue
            solid = [i for i in s.names(m["made"]) if i not in s.g.fluids]
            if not solid: continue
            hit = False; chest = True
            for v, mask in m["dst"]:
                x = m["made"] & mask & goal[v]
                if x:
                    hit = True
                    if s.want[v] & m["made"] or not s.stockpile(v): chest = False
            if not hit: m["ok"] = False; m["why"] = ("stuck", solid[0])
            m["stock"] = hit and chest; m["leaves"] = any(m["made"] & mask & away[v] for v, mask in m["dst"])

    def jammed(s):
        """A lane that carries something nobody takes any more fills up, and what shares the lane is stuck behind it."""
        n = len(s.up); live = [0] * n; start = []
        for m in s.mach:
            if m["ok"]: live[m["in"]] = m["accept"]; start.append(m["in"])
        for v in s.exits: live[v] = ALL; start.append(v)
        for v in s.chest.values():
            if not s.down[v]: live[v] = ALL; start.append(v)
        s.back(live, start); cut = []
        for v in range(n):
            if s.cap[v] == math.inf: continue
            stuck, good = s.have[v] & ~live[v], s.have[v] & live[v]
            if stuck and good and s.down[v]: cut.append(v); s.jams.append((v, s.names(stuck)[0], s.names(good)[0]))
        for v in cut:
            for w, _ in s.down[v]: s.up[w] = [q for q in s.up[w] if q[0] != v]
            s.down[v] = []
        return cut

    def stockpile(s, v):
        return v in s.chestnodes if hasattr(s, "chestnodes") else v in s.__dict__.setdefault("chestnodes", set(s.chest.values()))

    # ---- how much each lane has to carry
    def rates(s):
        g, n = s.g, len(s.up)
        order, deg = [], [len(u) for u in s.up]
        todo = [v for v in range(n) if not deg[v]]
        while todo:
            u = todo.pop(); order.append(u)
            for v, _ in s.down[u]:
                deg[v] -= 1
                if not deg[v]: todo.append(v)
        if len(order) < n: seen = set(order); order += [v for v in range(n) if v not in seen]   # loops
        rank = {v: i for i, v in enumerate(order)}
        prod, cons = defaultdict(list), defaultdict(list)
        for m in s.mach:
            m["rate"], m["fed"] = 0.0, 1.0
            if not m["ok"]: continue
            if m["kind"] == "lab":
                m["full"] = 2.0                                # the packs' own machines set the pace
                continue
            if m["kind"] == "furnace":
                q = next(q for q in m["may"] if q[0] & m["made"]); r = g.R[q[2]]
                m["need"] = dict(r["i"]); m["out"] = {q[2]: r["o"][q[2]]}
            else: r = g.R[m["recipe"]]
            m["out"] = {i: a * m["prod"] for i, a in m["out"].items()}
            m["full"] = 60 / r["t"] * m["speed"]                 # crafts a minute
            # inserters
            for i, a in m["out"].items():
                if i in g.fluids or m["kind"] == "rocket-silo": continue
                c = sum(q for q, mask in m.get("outrate", ()) if mask & s.b(i)); m["full"] = min(m["full"], c / a)
            solid = {i: a for i, a in m["need"].items() if i not in g.fluids}
            lim, total = 1.0, 0.0
            for i, a in solid.items():
                c = 0.0
                for q, src, mask, frm in m["src"]:
                    if mask & s.b(i) and (any(s.have[u] & s.b(i) for u in src) if src is not None else s.mach[frm]["ok"] and s.mach[frm].get("made", 0) & s.b(i)): c += q
                lim = min(lim, c / (a * m["full"])) if m["full"] else 0
            total = sum(q for q, *_ in m["src"])
            if solid and m["full"]: lim = min(lim, total / (sum(solid.values()) * m["full"]))
            m["full"] *= lim; m["speedlimit"] = m["full"] / (60 / r["t"] * m["speed"])
            for i in m["out"]: prod[i].append(m)
            for i, a in m["need"].items(): cons[i].append((m, a))
        # users before makers
        seq, seen = [], set()
        uses = defaultdict(set)
        for i, l in cons.items():
            for m, _ in l:
                for o in m["out"]:
                    if o != i: uses[i].add(o)
        def visit(i):
            if i in seen: return
            seen.add(i)
            for o in uses[i]: visit(o)
            seq.append(i)
        for i in set(prod) | set(cons): visit(i)
        nodes = defaultdict(list)
        for v in order:
            h = s.have[v]
            while h:
                low = h & -h; nodes[low.bit_length() - 1].append(v); h ^= low
        last = [m for m in s.mach if m["ok"] and m["kind"] != "lab" and not m["stock"] and (s.busy and m["leaves"] or not any(cons.get(i) for i in m["out"]))]
        plan = [m["full"] for m in last]                      # the last machines of a chain run at full speed
        s.push(last, plan, prod, cons, seq, nodes)
        best = [m["rate"] * m["fed"] for m in last]
        for _ in range(3):                                    # a starved machine takes less, and that leaves more for the others
            if all(b > .97 * p for b, p in zip(best, plan)): break
            t = [b + .4 * (p - b) for b, p in zip(best, plan)]
            s.push(last, t, prod, cons, seq, nodes); new = [m["rate"] * m["fed"] for m in last]
            if sum(new) < 1.01 * sum(best): s.push(last, plan, prod, cons, seq, nodes); break
            best, plan = new, t
        for m in last:
            if m["full"]: m["fed"] *= m["rate"] / m["full"]

    def push(s, last, plan, prod, cons, seq, nodes):
        g, n = s.g, len(s.up); s.load = [0.0] * n; flows = {}
        for m in s.mach: m["rate"], m["fed"] = 0.0, 1.0
        for m, q in zip(last, plan): m["rate"] = q
        for i in seq:
            bit = s.b(i)
            if i in g.fluids:
                need = sum(a * (m["rate"] if m["kind"] != "lab" else 0) for m, a in cons.get(i, ())); cap = sum(m["full"] * m["out"][i] for m in prod.get(i, ()))
                for m in prod.get(i, ()): m["rate"] = max(m["rate"], min(m["full"], need / cap * m["full"]) if cap else 0)
                continue
            V = nodes[s.items.index(i)]
            local = defaultdict(float); who = defaultdict(list)
            for m in prod.get(i, ()):
                for v, mask in m["dst"]:
                    if mask & bit and not (who[v] and who[v][-1] is m): local[v] += m["full"] * m["out"][i]; who[v].append(m)
            pot = {}
            for v in V:
                p = local.get(v, 0.0) + (1e4 if s.outer.get(v, 0) & bit else 0)
                for u, mask in s.up[v]:
                    if mask & bit and pot.get(u): p += pot[u] / max(1, len(s.down[u]))
                pot[v] = p
            dem = defaultdict(float)
            if cons.get(i):
                for m, a in cons[i]: dem[m["in"]] += a * (m["rate"] or (m["full"] if m["kind"] == "lab" else 0))
                choices = lambda m: len({v for v, mask in m["dst"] if mask & bit})
                split = {}; spare = {id(m): m["full"] * m["out"][i] for m in prod.get(i, ())}
                for v in reversed(V):
                    d = dem.get(v, 0.0)
                    if d <= 1e-9: continue
                    s.load[v] += d
                    here = sum(spare[id(m)] for m in who[v]) if v in who else 0.0
                    used = min(d, here); part = ()
                    if used > 1e-9:
                        part, rest = [], used                 # first the makers that serve nobody else
                        for ways, l in itertools.groupby(sorted(who[v], key=choices), key=choices):
                            l = list(l); have = sum(spare[id(m)] for m in l); x = min(rest, have); rest -= x
                            if x > 1e-9: part += [(m, x * spare[id(m)] / have) for m in l]
                        for m, x in part: spare[id(m)] -= x; m["rate"] = min(m["full"], m["rate"] + x / m["out"][i]) if s.busy and m["leaves"] else m["rate"] + x / m["out"][i]
                    rest = d - used
                    if s.outer.get(v, 0) & bit: split[v] = (d, part, rest, []); continue
                    ups = [(u, pot[u]) for u, mask in s.up[v] if mask & bit and pot.get(u)]
                    tot = sum(p for _, p in ups); l = []
                    if rest > 1e-9 and tot:
                        for u, p in ups: dem[u] += rest * p / tot; l.append((u, rest * p / tot))
                    split[v] = (d, part, 0.0, l)
                flows[i] = (V, split)
            else:                                             # leaves the blueprint: push it to the exits
                put = defaultdict(float)
                for m in prod.get(i, ()):
                    t = [v for v, mask in m["dst"] if mask & bit]
                    for v in t: put[v] += m["rate"] * m["out"][i] / len(t)
                for v in V:
                    p = put.get(v, 0.0)
                    if not p: continue
                    s.load[v] += p
                    d = [w for w, mask in s.down[v] if mask & bit]
                    for w in d: put[w] += p / len(d)
        # back from ore to product: how much of what each machine asks for arrives
        s.over = [v for v in range(n) if s.load[v] > s.cap[v] * 1.02]
        for i in reversed(seq):
            if i not in flows: continue
            V, split = flows[i]; got = {}
            for v in V:
                if v not in split: continue
                d, part, a, l = split[v]
                for m, x in part: a += x * m["fed"]
                for u, q in l: a += q * got.get(u, 0.0)
                got[v] = min(1.0, a / d, s.cap[v] / s.load[v] if s.load[v] else 1.0)   # a full lane further up has already cut the load
            for m, a in cons[i]: m["fed"] = min(m["fed"], got.get(m["in"], 1.0))

    # ---- in words
    def report(s):
        g = s.g; s.shortages = []
        at = lambda m: f"{m['name']}{' (' + m['recipe'] + ')' if m['recipe'] and m['name'] != 'rocket-silo' else ''} at ({m['x']:g}, {m['y']:g})"
        makers = defaultdict(list)
        for m in s.mach:
            for i in m["out"]: makers[i].append(m)
            if m["kind"] == "furnace" and "may" in m:
                for q in m["may"]: makers[q[2]].append(m)
        groups = defaultdict(list)
        for m in s.mach:
            if m["ent"] not in s.powered: continue
            if m["kind"] == "lab":
                if not m["ok"] and s.want: groups["science packs", None].append(m)
                continue
            if m["why"]: groups["out", m["why"][1]].append(m); continue
            if m["ok"] or not m["on"]: continue
            h = s.have[m["in"]]
            lack = [i for i in m["need"] if not h & s.b(i)] if m["kind"] != "furnace" else \
                   (["coal"] if m.get("burner") and not h & s.b("coal") else []) + ([s.names(m["may"][0][1])[0]] if not any(h & q[1] for q in m["may"]) else [])
            for i in lack:
                mk = makers.get(i, [])
                if not mk or any(x["ok"] or x["why"] for x in mk): groups["in", i].append(m)       # else the fault is further up
        if not groups:                                       # everything waits for something else: name what is missing
            for m in s.mach:
                if m["on"] and not m["ok"]:
                    for i in m["need"]:
                        if not s.have[m["in"]] & s.b(i): groups["in", i].append(m)
        for (way, i), l in groups.items():
            m = l[0]; more = f" and {len(l) - 1} more" if len(l) > 1 else ""
            if way == "in": s.issues.append(("feed", f"no {i} reaches {at(m)}{more}" + s.gap(m, i)))
            elif way == "out": s.issues.append(("output", f"{i} from {at(m)}{more} goes nowhere" + s.stop(i)))
            else: s.issues.append(("feed", f"no science pack reaches the lab at ({m['x']:g}, {m['y']:g}){more}"))
        if s.issues: s.issues += getattr(s, "loose", [])      # often left on purpose for a later stage
        if s.jams:
            v, a, b = s.jams[0]; s.issues.append(("jam", f"{a} fills the belt lane at {s.where[v]}, so {b} cannot pass"))
        worst = defaultdict(lambda: (0, None))
        for v in s.over:
            i = ", ".join(s.names(s.have[v])[:3]); r = s.load[v] / s.cap[v]
            if r > worst[i][0]: worst[i] = (r, v)
        for i, (r, v) in worst.items(): s.shortages.append(f"belt lane at ({s.where[v][0]:g}, {s.where[v][1]:g}) would need {r:.0%} of its capacity ({i})")

    def supplied(s):
        out = {}
        for x in s.pairs.items():
            for i, (u, m) in enumerate(zip(*x)):
                if m: out[(*s.where[u], i)] = s.names(m)[0]
        return out

    def connections(s):
        """Where things enter and leave: belts [(item, x, y, lane 1 or 2)], fluids [(name, x, y)] beside the pipe end, exits [(x, y)]."""
        belts, fluids = [], []
        for v, mask in s.outer.items():
            l = s.names(mask)
            if s.cap[v] < math.inf:
                lane = 2 if v and s.where[v - 1] == s.where[v] and s.cap[v - 1] < math.inf and (v - 1) in s.outer else 1
                belts.append((l[(lane - 1) % len(l)], *s.where[v], lane))
            elif v in s.opennet: fluids.append((l[0], *s.opennet[v]))
        return belts, fluids, sorted({s.where[v] for v in s.exits})

    def made(s, item):
        """Items a minute the machines for `item` can make with what reaches them."""
        return sum(m["full"] * m["fed"] * m["out"][item] for m in s.mach if m["ok"] and item in m["out"] and "full" in m)

    def gap(s, m, i):
        """Where the belts that should bring item i start with nothing on them."""
        bit, seen, todo, heads = s.b(i), {m["in"]}, [m["in"]], []
        while todo:
            v = todo.pop(); ups = [u for u, mask in s.up[v] if mask & bit]
            if not ups and v != m["in"]: heads.append(s.where[v])
            for u in ups:
                if u not in seen: seen.add(u); todo.append(u)
        if len(seen) == 1: return ": no inserter or pipe brings it"
        return f": its belt or pipe starts empty at {heads[0]}" + s.stop(i) if heads else s.stop(i)

    def stop(s, i):
        bit = s.b(i)
        l = [s.where[v] for v in range(len(s.up)) if s.have[v] & bit and not s.want[v] & bit and v not in s.exits and not any(mask & bit for _, mask in s.down[v]) and s.cap[v] < math.inf]
        return f"; {i} stops at {l[0]}" if l else ""


def trace(g, ents, wires=None, supply=None, modules=True, busy=False, raw=False):
    """supply: what comes in where, {(x, y, 0 or 1 for the lane): item}, from supplied() of an earlier version. Without it, it is worked out.
    busy: ask for every product that leaves at full speed at once, instead of what the machines inside ask for.
    raw: raw materials come in wherever a belt or pipe that wants them starts, also far from the border."""
    return Flow(g, ents, wires, supply, modules, busy, raw)
