#!/usr/bin/env python3
"""Goal-down optimiser: one whole base from the block library, placed, connected and scored.
  python3 scripts/goalbase.py [--seed 0] [--steps 3000] [--cols 3] [--gap 7] [--corr 18] [--out folder]"""
import copy, json, math, os, pickle, random, sys, time
from collections import defaultdict
from blocks import *
from compose import *
from layout import *
import base, layout, nauvis

MADE = {"iron-plate": 1, "copper-plate": 1, "stone-brick": .5}     # smelted next to the west edge: plates per ore
# (what a stage adds, library blocks by key). Small stages, each of which works as soon as it is placed; plan() sizes the smelters to fit.
STEPS = [("bootstrap and mall", {"mall": "mall"}),
         ("red and green science", {"rg": "red-green", "labs": "labs"}),
         ("ammo", {"ammo": "ammo", "ring": "ring entry"}),
         ("blue science", {"blue": "blue", "oil1": "oil"}),
         ("military science, robots", {"robots": "robots"}),
         ("rocket parts and fuel", {"rocket": "rocket parts", "fuel": "fuel"}),
         ("rocket silo", {"silo": "silo"}),
         ("half of purple science", {"oil2": "oil", "pl1": "plastic", "modules": "modules", "furnaces": "furnaces", "rails1": "rails", "purple1": "purple"}),
         ("all of purple science", {"rails2": "rails", "purple2": "purple"}),
         ("yellow science", {"pl2": "plastic", "battery": "battery", "lds1": "lds", "lds2": "lds", "pu1": "processing", "pu2": "processing", "frames": "frames", "yellow": "yellow"})]
STAGES = {i + 1: name for i, (name, _) in enumerate(STEPS)}
BLOCKS = {k: (n, i + 1) for i, (_, d) in enumerate(STEPS) for k, n in d.items()}
FULL_MALL = 3          # stage that adds the machines of the mall that need steel or bricks, or that no earlier stage uses
CORE = {"transport-belt", "underground-belt", "splitter", "inserter", "long-handed-inserter", "assembling-machine-1", "electric-mining-drill", "steam-engine", "boiler", "offshore-pump",
        "stone-furnace", "lab", "iron-chest", "small-electric-pole", "copper-cable", "electronic-circuit", "iron-gear-wheel", "pipe"}
FAST = {"transport-belt": "fast-transport-belt", "underground-belt": "fast-underground-belt", "splitter": "fast-splitter"}
RED = False            # whether smelters may also get red belts: that saves columns, but in the game the player waited half an hour for each batch of belts
BASIC = 4              # up to this stage the refineries run on the basic recipe
RING, WALL = 90, 91  # tags of the ammo ring with its turrets and of the wall around it, blueprints of their own: the wall costs most and can wait for stage 2


def pack(want, bins, new=None, tries=3000, seed=0, full=900, fits=None):
    """Give every consumer one source. want: [(stage, rate, key)]; bins: [[stage, capacity, name]] that exist.
    new(consumers): cost of a source made to measure, for smelters; fits(consumers) says whether one source can serve them all (default: full a minute). Returns [(bin, [consumers])] with the least cost."""
    rnd = random.Random(seed); best = None; want = sorted(want, key=lambda w: (w[0], -w[1]))
    for t in range(tries):
        B = [[st, cap, name, []] for st, cap, name in bins]; ok = True
        W = want if not t else sorted(want, key=lambda w: (w[0], -w[1] * rnd.uniform(.4, 1)))
        for st, r, k in W:
            fit = [b for b in B if b[0] <= st and (fits(b[3] + [(st, r, k)]) if fits else b[1] - sum(x[1] for x in b[3]) >= r - .5)]
            if fit and (not new or rnd.random() < .97): min(fit, key=lambda b: b[1] - sum(x[1] for x in b[3]) + (rnd.random() * 300 if t else 0))[3].append((st, r, k))
            elif new: B.append([st, max(full, r), None, [(st, r, k)]])
            else: ok = False; break
        if not ok: continue
        c = sum(new(b[3]) for b in B) if new else 0
        if best is None or c < best[0]: best = (c, B)
        if not new: break
    if not best: raise ValueError(f"cannot share {want} over {bins}")
    return best[1]


class Column:
    """Size of a smelter column for its users [(stage, rate, (block, input))]. Before stage `red` it has stone furnaces and yellow belts; from then on the
    same column may get steel furnaces and, for more than one yellow belt, red belts. grow: {user: (stage, rate before it)} of users that grow too."""
    def __init__(c, item, us, red, grow={}):
        steel = item == "steel-plate"; per = 7.5 if steel else 37.5 * MADE[item]; belt = 166 if steel else 850 * MADE[item]; c.total = sum(u[1] for u in us)
        c.load = lambda s: sum(grow[k][1] if k in grow and s < grow[k][0] else r for st, r, k in us if st <= s)
        stages = range(min(u[0] for u in us), len(STEPS) + 1); early = max([c.load(s) for s in stages if s < red], default=0); can = item != "stone-brick"      # one inserter is too slow for bricks in a steel furnace
        size = lambda rate, f: 6 * math.ceil(min(24 * per * f, 1.05 * rate) / (6 * per * f) - .01)
        c.n = max(6, size(early, 1), size(c.total, 2)) if can else size(c.total, 1)
        c.ok = early <= belt + .5 and c.total <= belt * (2 if can and RED else 1) + .5
        c.up = next((s for s in stages if s >= red and can and (stages[0] >= red or 1.05 * c.load(s) > per * c.n + .5 or c.load(s) > belt)), None); c.red = c.total > belt + .5
        c.grow = (c.up, early) if c.up and c.up > stages[0] else None
        c.cost = c.n + 4 + 3 * c.red


def column(item, c, west):
    b = copy.copy(smelter_block(item, c.n, "steel-furnace" if c.up else "stone-furnace", west)); b.up, b.red = c.up, c.red
    return b


def plan(lib, blocks=BLOCKS, late=99, start=None):
    """Goal down: from the science blocks to plastic, steel, plates and ore. Returns (blocks with stage, links, smelters).
    late: from this stage on, smelters may be upgraded in place to steel furnaces and red belts."""
    B = {k: (lib[n], st) for k, (n, st) in blocks.items()}; links, wall = [], []
    lib["mall"].late = {"steel-plate": FULL_MALL, "coal": FULL_MALL, "iron-plate": 2, "iron-plate#gears": 2, "copper-plate": 2, "stone": 2}
    def late_in(k, j):
        l = getattr(B[k][0], "late", {}).get(j)
        if k == "mall" and l: return l
        return min((st for b, st in B.values() for o in b.outs.values() if j in o[2]), default=0) if l else 0      # labs and ring start before all of their inputs exist
    for k, (b, st) in B.items(): b.start = {j: late_in(k, j) for j in getattr(b, "late", {})}
    def wants(item): return [(max(st, late_in(k, j)), r, (k, j)) for k, (b, st) in B.items() for j, (t, d, r) in b.ins.items() if j.split("#")[0] == item]
    # everything that library blocks make themselves
    outs = defaultdict(list)
    for k, (b, st) in B.items():
        for o, (t, d, items) in b.outs.items():
            for j, r in items.items(): outs[j].append([st, r, (k, o)])
    for j, bins in outs.items():
        need, have = sum(w[1] for w in wants(j)), sum(b[1] for b in bins)
        if len(bins) > 1 and len(wants(j)) == 1:               # several makers, one user
            key = f"hub {j}"; B[key] = (hub(j, len(bins), [b[1] for b in bins]), min(b[0] for b in bins))
            links += [(j, *b[2], key, b[1], f"{j}#{i}") for i, b in enumerate(sorted(bins, key=lambda b: b[0]))]; bins = [[min(b[0] for b in bins), have, (key, "out")]]
            w = [x for x in wants(j) if x[2][0] != key]
        else:
            w = wants(j)
            try: pack(w, bins)
            except ValueError:                                 # one user needs more than any single maker has: join makers for it
                u = max(w, key=lambda u: u[1]); bigs = sorted((b for b in bins if b[0] <= u[0]), key=lambda b: -b[0])
                n = next(n for n in range(2, len(bigs) + 1) if sum(b[1] for b in bigs[:n]) >= u[1]); key = f"hub {j}"; got = bigs[:n]
                B[key] = (hub(j, n, [b[1] for b in got]), u[0]); links += [(j, *b[2], key, b[1], f"{j}#{i}") for i, b in enumerate(got)]
                w = [x for x in w if x is not u]; bins = [b for b in bins if b not in got]; links.append((j, key, "out", u[2][0], u[1], u[2][1]))
        for st, cap, name, us in pack(w, bins): links += [(j, *name, k, r, jj) for _, r, (k, jj) in us]
    # steel: one stack of columns; two of them are joined for a group of users that needs more than one column makes
    steel, grow = [], {}; col = lambda us: Column("steel-plate", us, late)
    for i, (st, _, _, us) in enumerate(pack(wants("steel-plate"), [], lambda us: col(us).cost if col(us).ok else 60 + sum(u[1] for u in us) / 3, fits=lambda us: col(us).ok)):
        half = 1 if col(us).ok else 2; src = []                 # two columns for a user that needs more than one column makes
        for i2 in range(half):
            part = [(u[0], u[1] / half, u[2]) for u in us]; c = col(part); assert c.ok, us; k = f"steel{len(steel)}"
            if i2: st = next(t for t in sorted({u[0] for u in us}) if sum(u[1] for u in us if u[0] <= t) > 164)      # the second column waits until the first one is not enough
            b = column("steel-plate", c, False); (j, (t, d, _)), = b.ins.items(); b.ins = {j: (t, d, 5.1 * c.total)}
            if c.grow: grow[k, j] = (c.grow[0], 5.1 * c.grow[1])
            steel.append((k, b, st)); B[k] = (b, st); src.append((k, c.total))
        out = src[0][0]; st = us and min(u[0] for u in us)
        if len(src) > 1:
            out = f"hub steel{i}"; B[out] = (hub("steel-plate", 2, [r for _, r in src]), st); links += [("steel-plate", k, "out", out, r, f"steel-plate#{n}") for n, (k, r) in enumerate(src)]
        links += [("steel-plate", out, "out", c, r, j) for _, r, (c, j) in us]
    steel.sort(key=lambda q: (q[2], q[0]))
    # bootstrap: burner drills and furnaces beside the mall feed it until the real smelters stand
    B["boot"] = (bootstrap(), 1)
    for j, item, o in (("iron-plate", "iron-plate", "iron"), ("iron-plate#gears", "iron-plate", "gear iron"), ("copper-plate", "copper-plate", "copper"), ("stone", "stone", "stone")):
        links.append((item, "boot", o, "mall", next(iter(B["boot"][0].outs[o][2].values())), j))
    # plates and bricks: columns made to measure; a full belt keeps 5 % free, because machines at full speed ask for a bit more than the plan
    for item in MADE:
        col = lambda us: Column(item, us, late, grow)
        for i, (st, _, _, us) in enumerate(pack([w for w in wants(item) if not w[2][1].startswith("#")], [], lambda us: col(us).cost, tries=1500, fits=lambda us: col(us).ok)):
            c = col(us); assert c.ok, (item, us); k = f"{item}{i}"; b = column(item, c, True); wall.append((k, b, st)); B[k] = (b, st)
            links += [(item, k, "out", c, r, j) for _, r, (c, j) in us]
    # coal and stone that do not go to the west wall come from the north
    coal = Item([]) if 0 else None
    return B, links, wall, steel


def demand(B, links, stage):
    """Items a minute that every smelter column has to make once the blocks up to a stage run: {column: rate}."""
    out = {}; use = defaultdict(list); ore = {k: next(iter(b.outs["out"][2].items())) for k, (b, _) in B.items() if b.name.startswith("smelter ")}
    for _, k, o, c, r, j in links: use[k].append((c, r))
    def rate(k):
        """What block k passes on: smelters and hubs only as much as their users take, everything else its full rate."""
        if k not in out: out[k] = sum(part(c, r) for c, r in use[k])
        return out[k]
    def part(c, r):
        if B[c][1] > stage: return 0
        if c.startswith("steel"): return 5 * rate(c)
        if c.startswith("hub"): n = sum(1 for _, k, o, q, _, _ in links if q == c and B[k][1] <= stage); return rate(c) / n
        return r
    return {k: rate(k) for k in ore if B[k][1] <= stage}


def thin(b, site, links, n):
    """Tag the furnaces of every column with the stage that needs them, so that no stage places furnaces ahead of time."""
    B = {k: (v[0], v[3]) for k, v in site.items()}; have = defaultdict(int); grid = {}
    for k, (bl, x, y, st) in site.items():
        if bl.name.startswith("smelter "):
            ids = {id(e): e for t, e in b.tile.items() if "furnace" in e["name"] and x + bl.box[0] <= t[0] <= x + bl.box[2] and y + bl.box[1] <= t[1] <= y + bl.box[3]}
            grid[k] = sorted(ids.values(), key=lambda e: (-(e["position"]["x"] // 4), e["position"]["y"], e["position"]["x"]))
    for s in range(1, n + 1):
        for k, r in demand(B, links, s).items():
            bl = site[k][0]; full = next(iter(bl.outs["out"][2].values())) / (2 if bl.up and s < bl.up else 1); f = grid[k]
            want = len(f) if s == n else min(len(f), 4 * math.ceil(len(f) * 1.1 * r / full / 4))
            for e in f[have[k]:want]: e["_s"] = max(s, site[k][3])
            have[k] = max(have[k], want)
    bl, mx, my, _ = site["mall"]; near = lambda t: [q for q in ((t[0], t[1] - 1), (t[0], t[1] + 1), (t[0] - 1, t[1]), (t[0] + 1, t[1]), (t[0], t[1] - 2), (t[0], t[1] + 2), (t[0] - 2, t[1]), (t[0] + 2, t[1]))]
    late = {id(e) for e in bl.bp.ents if e.get("recipe", "iron-chest") not in CORE or e["name"] == "stone-furnace"}; chests = defaultdict(list)
    for t, e in bl.bp.tile.items():                            # machines of the mall that can wait, with their inserters and chests
        if "inserter" in e["name"]:
            d = VEC[e.get("direction", 0)]; k = 2 if "long" in e["name"] else 1; ends = [bl.bp.tile.get((t[0] + s * k * d[0], t[1] + s * k * d[1])) for s in (1, -1)]
            if any(id(q) in late for q in ends if q): late.add(id(e))
            for q in ends:
                if q and q["name"] == "iron-chest": chests[id(q)].append(id(e))
    late |= {c for c, l in chests.items() if all(i in late for i in l)}
    for t, e in bl.bp.tile.items():
        if id(e) in late: b.tile[t[0] + mx, t[1] + my]["_s"] = FULL_MALL
    for (x, y), e in b.tile.items():
        if e["name"] == "inserter" and "_s" in e:
            for q in ((x, y - 1), (x, y + 1)):
                f = b.tile.get(q)
                if f and "furnace" in f["name"]: e["_s"] = max(e["_s"], f["_s"])


def upgrade(b):
    """Give the pieces of columns that grow the better version that replaces them: _up = (stage, name)."""
    B = {k: (v[0], v[3]) for k, v in b.site.items()}; flow = {}; todo = {}
    better = lambda e, st: e.update(name=FAST[e["name"]]) if e["_s"] >= st else e.update(_up=(st, FAST[e["name"]]))
    for s in range(1, len(STEPS) + 1):
        d = demand(B, b.links, s)
        for i, (p, c) in enumerate(b.net_users):
            if c.startswith("steel") and 5 * d.get(c, 0) > 880: todo.setdefault(i, s)
    own = {id(e): t for t, e in b.tile.items()}
    for e in b.ents:
        n = e["entity_number"]; k = b.part.get(n)
        if e["_s"] >= RING or k not in b.site and n not in b.net_of: continue
        if n in b.net_of:
            if b.net_of[n] in todo and e["name"] in FAST: better(e, todo[b.net_of[n]])
            continue
        bl, x, y, st = b.site[k]
        if not getattr(bl, "up", None): continue
        if e["name"] == "steel-furnace":
            if e["_s"] < bl.up: e.update(name="stone-furnace", _up=(bl.up, "steel-furnace"))
        elif bl.red and e["name"] in FAST:
            tx, ty = own[id(e)][0] - x + round(48 * bl.bp_size), own[id(e)][1] - y
            if not (-3 <= tx <= -1 and 1 <= ty <= 9): better(e, bl.up)      # those tiles carry only coal, which does not double


def pieces(b):
    """(stage, name) of everything that is ever placed."""
    return [q for e in b.ents for q in [(e["_s"], e["name"]), e.get("_up")] if q]


def build_base(lib, seed=0, steps=3000, cols=3, gap=7, corr=18, log=print, blocks=BLOCKS, late=99, start=None):
    t = time.time(); B, links, wall, steel = plan(lib, blocks, late); wall.sort(key=lambda w: w[2])
    one = lambda k: Item([(k, B[k][0], 0, 0, B[k][1])])
    S = stack(steel); head = S.parts[-1]; B[head[0]] = (head[1], head[4])
    done = {w[0] for w in wall} | {s[0] for s in steel} | {"labs", "ring", "mall", "boot", head[0]}
    items = [S] + [one(k) for k in B if k not in done] + [Item([("mall", B["mall"][0], 0, 0, 1), ("boot", B["boot"][0], -72, -14, 1)]), Item([("labs", lib["labs"], 0, 0, blocks["labs"][1]), ("labs+", lib["labs+"], 15, 0, blocks["blue"][1]), ("pad", lib["pad"], 0, 0, blocks["silo"][1])])]
    raws = []
    for j in ("coal", "stone", "iron-ore"):
        w = [(max(st, getattr(b, "start", {}).get(i, 0)), r, (k, i)) for k, (b, st) in B.items() for i, (_, _, r) in b.ins.items() if i == j]
        for i, (st, _, _, us) in enumerate(pack(w, [], lambda us: 1 if sum(u[1] for u in us) <= 900 else 1e6)):
            raws.append((f"raw {j}{i}", lib["raw:" + j], st)); links += [(j, f"raw {j}{i}", "out", c, r, jj) for _, r, (c, jj) in us]
    def raw(site):
        s = dict(site); y = min(y + b.box[1] for b, x, y, _ in site.values()) - 22; x0 = max(x + b.box[2] for k, (b, x, _, _) in site.items() if k.startswith("iron-plate")) + 6
        for i, (k, b, st) in enumerate(raws): s[k] = (b, x0 + 5 * i, y, st)
        s["ring"] = (lib["ring entry"], (min(x for _, x, _, _ in site.values()) + max(x for _, x, _, _ in site.values())) // 2, max(y + b.box[3] for b, x, y, _ in site.values()) + 12, 1)
        return s
    log(f"{len(wall)} plate columns with {sum(round(48 * w[1].bp_size) for w in wall)} furnaces, {len(steel)} of steel with {sum(round(48 * w[1].bp_size) for w in steel)}")
    fixed = [stack(wall[0::2], True), stack(wall[1::2], True)]
    c, columns, gaps, corrs = place(fixed, items, cols, seed, steps, gap, corr, raw, links, start); site = raw(put(columns, gaps, corrs))
    log(f"placed, cost {c:.0f}, {time.time() - t:.1f} s:", [[i.parts[0][0] for i in col] for col in columns])
    ends = lambda n: [(x if n % 2 == 0 else y) + b.box[n] for b, x, y, _ in site.values()]
    rx, ry = site["ring"][1:3]; ring = (min(ends(0)) - 3, min(ends(1)) - 3, max(ends(2)) + 12, ry + 3)       # the ammo belt around everything
    ox = site["fuel"][1] + 45; ox += 6 * (abs(ox - rx) < 6); low = ring[3] - 2
    while any(abs(ox + 1 - site[k][1]) < 5 for k, *_ in raws): ox += 6     # the raw belts come in here too
    ys = [v for b, x, y, _ in site.values() for v in (y + b.box[1], y + b.box[3])]; down = layout.south(ys, [y + t[1] for b, x, y, _ in site.values() for f in ("crude", "water") for t, _ in b.pipes.get(f, [])])
    wy, out, d = (low, 1, 8) if down else (ring[1] + 3, -1, 0)
    b = compose(site, links, wells=[("crude", (ox, wy), d), ("water", (ox + 3, wy), d)], box=(ring[0] + 3, ring[1] + 3, ring[2] - 3, low), log=log)
    b.ring, b.entry, b.wells = ring, rx, {"crude-oil": (ox, wy + out), "water": (ox + 3, wy + out)}
    b.site, b.links, b.cost, b.columns = site, links, c, [[i.parts[0][0] for i in col] for col in columns]; log(f"composed {time.time() - t:.1f} s, {len(b.ents)} pieces, box {getattr(b, 'box', None)}", "FAILED " + str(b.bad)[:300] if b.bad else "all connected")
    return b


def inputs(b):
    """{item: [tiles where its belts start]}."""
    out = defaultdict(list)
    for (x, y, lane), j in supplied(b).items():
        if not lane: out[j].append((x, y))
    return out


def missing(b):
    """Buildings that the base or its surroundings need and that neither the mall nor another block of the base makes."""
    made = {e["recipe"] for e in b.ents if e.get("recipe")}
    return sorted(({n for _, n in pieces(b)} | set(base.OUTSIDE)) - made - {"burner-mining-drill"})      # the first drills are made by hand


def wide(b):
    """Pipe networks that are too wide for the game: nothing flows in them."""
    d = defaultdict(list); out = {}
    for t, (n, _) in b.pipes.items(): d[n].append(t)
    for n, l in d.items():
        l = l + [b.outer_pipes[q] for q in b.outer_pipes if q.startswith(str(n))]; w = max(max(t[i] for t in l) - min(t[i] for t in l) + 1 for i in (0, 1))
        if w > layout.PIPE_SPAN - 2: out[n] = w
    return out


def finish(b, n=len(STEPS)):
    """Power, the mall's stock, then one blueprint per stage; each contains the stages before it. The ring and the wall come last."""
    from collections import Counter
    if not hasattr(b, "outer"):                                # once: a finished base only gets its blueprints again
        thin(b, b.site, b.links, n); upgrade(b)
        power(b, n, small=FULL_MALL); x0, y0, x1, y1 = b.ring; rx = b.entry
        b.outer, b.outer_pipes = nauvis.ring(b, b.ring, RING, ((rx, y1), (x0, y1), (x0, y0), (x1, y0), (x1, y1), (rx + 2, y1)), "nswe", inputs(b), b.wells)
        b.link("small-electric-pole", only=lambda e: e["_s"] in (1, RING)); b.tag = None
        for k, (bl, x, y, _) in b.site.items():                # ore belts that turn red are red under the ring too
            if getattr(bl, "red", False):
                for _, t in bl.west:
                    for q in range(x0 - 20, x + t[0]):
                        e = b.tile.get((q, y + t[1]))
                        if e and e["_s"] >= RING and e["name"] in FAST and e.get("direction", 0) == E: e["name"] = FAST[e["name"]]
        assert not missing(b), ("the mall does not make", missing(b))
        pad = b.site["pad"]; b.origin = tuple(v - 20 - (v - 20 - p) % 2 for v, p in ((x0, pad[1] + 34), (y0, pad[2] - 3)))      # the game only places the landing pad on even tiles of its grid
    assert not wide(b), ("pipes too wide", wide(b))
    out = []
    for e in b.ents:
        if e["name"] == "stone-wall": e["_s"] = WALL
    for k in (*range(1, n + 1), RING, WALL):
        s = b.stage(k, {RING: "Goal-down base: ammo ring and turrets", WALL: "Goal-down base: wall"}.get(k) or f"Goal-down base {k}: {STAGES[k]}", only=k >= RING); s.grid, s.origin, s.absolute = (32, 32), b.origin, True
        # chests of the mall hold what this stage and the next one add, plus what is needed around the base
        limit = base.limits(Counter(n for s, n in pieces(b) if s in (k, k + 1) or s >= RING and k == 1))
        for e in s.ents:
            c = e.get("control_behavior", {}).get("circuit_condition", {}); i = c.get("first_signal", {}).get("name")
            if k < RING and i in limit and c.get("comparator") == "<" and c["constant"] != 50: e["control_behavior"] = {"circuit_enabled": True, "circuit_condition": {**c, "constant": limit[i]}}
            if k <= BASIC and e.get("recipe") == "advanced-oil-processing": e["recipe"] = "basic-oil-processing"      # advanced oil needs blue science, which this stage starts
        out.append(s)
    return out


def supplied(b):
    """What comes in where, {(x, y, lane): item}, so that the check does not have to guess it."""
    out = {}
    for k, (bl, x, y, st) in b.site.items():
        ends = [(j, (x + t[0], y + t[1])) for j, t in bl.west]
        if k.startswith("raw "): ends.append((next(iter(bl.outs["out"][2])), (x, y)))
        for j, t in ends:
            for lane in (0, 1): out[(*t, lane)] = j
    return out


def rate_base(g, b, stages, rate=60, policies=None):
    """The real score of the finished blueprints, as score.py gives it."""
    import score as S, flow
    ox, oy = getattr(b, "origin", (0, 0)); sup = {(x - ox, y - oy, l): j for (x, y, l), j in supplied(b).items()}; S.trace = lambda g, e, w=None: flow.trace(g, e, w, sup)
    try: loaded = [S.load(g, s.obj()["blueprint"]) for s in stages if s.label[14] == " "]
    finally: S.trace = flow.trace
    return S.score(g, loaded, rate, True, False, policies=policies or S.POLICIES), loaded


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: type(d)(a[a.index(n) + 1]) if n in a else d
    b = build_base(library(), opt("--seed", 0), opt("--steps", 3000), opt("--cols", 3), opt("--gap", 7), opt("--corr", 18), late=opt("--late", 99))
    out = opt("--out", "")
    if out: os.makedirs(out, exist_ok=True); pickle.dump(b, open(os.path.join(out, "base.pkl"), "wb"))
    if not b.bad:
        import score as S
        t = time.time(); st = finish(b); print("power", round(time.time() - t, 1), [len(x.ents) for x in st]); g = S.Game(); r, _ = rate_base(g, b, st); print(S.report(r, 60)); print(round(time.time() - t, 1), "s")
        if out:
            for i, x in enumerate(st): open(os.path.join(out, f"goal-{i + 1}.txt"), "w").write(encode(x.obj()) + "\n")
