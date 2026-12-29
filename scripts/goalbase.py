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
STEPS = [("bootstrap and mall", {"mall": "mall", "rg": "red-green"}),
         ("red and green science", {"labs": "labs"}),
         ("ammo", {"military": "military", "ring": "ring entry"}),
         ("blue science", {"circuits": "circuits", "advanced": "advanced", "blue": "blue", "oil": "oil"}),
         ("robots", {"frames": "frames", "robots": "robots"}),
         ("purple and military science, workshop", {"purple": "purple", "workshop": "workshop", "circuits2": "circuits2"}),
         ("fastest assemblers and modules", {}),
         ("yellow science", {"processing": "processing", "lds": "lds", "yellow": "yellow", "space": "space"}),
         ("one rocket a minute", {"silo": "silo"}),
         ("every other building", {"late mall": "late mall"})]
STAGES = {i + 1: name for i, (name, _) in enumerate(STEPS)}
BLOCKS = {k: (n, i + 1) for i, (_, d) in enumerate(STEPS) for k, n in d.items()}
MALL_X = int(os.environ.get("MX", 35))            # how far east of the west edge the mall starts
FIRST = {"iron": .15, "copper": .5, "stone": 1}            # part of the mall's plates that its first smelters make; the player builds them with parts from the bootstrap
FULL_MALL = 3          # stage that adds the machines of the mall that need steel or bricks, or that no earlier stage uses
CORE = {"transport-belt", "underground-belt", "splitter", "inserter", "long-handed-inserter", "assembling-machine-1", "electric-mining-drill", "steam-engine", "boiler", "offshore-pump",
        "stone-furnace", "lab", "iron-chest", "small-electric-pole", "copper-cable", "electronic-circuit", "iron-gear-wheel", "pipe"}
FAST = {"transport-belt": "fast-transport-belt", "underground-belt": "fast-underground-belt", "splitter": "fast-splitter"}
ROCKET = 9             # stage of the silo
EAST = {"purple", "processing", "lds", "yellow", "space", "silo"} | ({"circuits2"} if os.environ.get("EAST2") else set())      # sites of the right half, whose plates come from the east edge
SLOW = {"circuits": .6, "advanced": .37}      # share of their full rate that these sites work at before that
FASTER = 7             # stage that turns assemblers into the fastest ones and brings modules and beacons to the early sites
ITERS = 200            # rounds of the belt router
load = lambda s: 0.55 if s < 6 else 0.8      # share of their full power that the machines take in a stage, with some spare: 0.47 and 0.70 were measured in the game. Drills take all of theirs
RED = True             # whether smelters may also get red belts, which saves columns
BASIC = 4              # up to this stage the refineries run on the basic recipe
RING, WALL = 90, 91  # tags of the ammo ring with its turrets and of the wall around it, blueprints of their own: the wall costs most and can wait for stage 2


def later(bl, key, e):
    """Stage of a piece of a site that waits for a later stage, or None."""
    if e["entity_number"] in getattr(bl, "wait", ()): return bl.wait[e["entity_number"]] if isinstance(bl.wait, dict) else getattr(bl, "wait_stage", FASTER - 1)
    if key != "oil": return None
    part = bl.bp.part_of.get(e["entity_number"], "base"); k = part.split()[-1]
    if part.startswith("refinery"): return None if int(k) < 5 else 6
    if part.startswith("heavy"): return None if int(k) < 2 else 6
    if part.startswith("light"): return None if int(k) < 3 else 6
    if part.startswith("plastic"): return {"0": None, "1": 5, "2": 6}[k[0]]
    return {"beacons": FASTER, "rocket": ROCKET}.get(part)


def staged(b):
    """Parts of early sites that come later, and the machines and modules that later stages bring to them: _up = (stage, name), _ms = stage of the modules."""
    first = {}
    for n, k in b.part.items(): first[k] = min(n, first.get(k, n))
    for e in b.ents:
        k = b.part.get(e["entity_number"])
        if k not in b.site: continue
        bl, _, _, st = b.site[k]; own = bl.bp.ents[e["entity_number"] - first[k]] if e["entity_number"] - first[k] < len(bl.bp.ents) else None
        if own is None or own["name"] != e["name"]: continue
        e["_s"] = max(e["_s"], later(bl, k, own) or 0)
        if own.get("_red"): e.update(_up=(FASTER, FAST[e["name"]]))
        if e["_s"] <= FASTER + 1:                              # yellow science too: the step waited half an hour for 19 of the fastest assemblers; they come with the upgrade right after it
            if e["name"] == A3: e.update(name=A2, _up=(FASTER, A3))
            if "items" in e: e["_ms"] = FASTER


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
        # the red belts come at stage FASTER: until then nothing big may drink from the belts of the makers (mine), or they starve while they make those belts
        c.load = lambda s: sum(grow[k][1] if k in grow and s < grow[k][0] else r for st, r, k in us if st <= s)
        stages = range(min(u[0] for u in us), len(STEPS) + 1); mine = any(u[2][0] in ("mall", "rg") for u in us) and not steel; early = max([c.load(s) for s in stages if s < (FASTER if mine else red)], default=0); can = item != "stone-brick"      # one inserter is too slow for bricks in a steel furnace
        size = lambda rate, f: 6 * math.ceil(min(24 * per * f, 1.05 * rate) / (6 * per * f) - .01)
        c.n = max(6, size(early, 1), size(c.total, 2)) if can else size(c.total, 1)
        c.ok = early <= belt + .5 and c.total <= belt * (2 if can and RED else 1) + .5
        c.up = next((s for s in stages if s >= red and can and (stages[0] >= red or 1.05 * c.load(s) > per * c.n + .5 or c.load(s) > belt)), None); c.red = c.total > belt + .5
        c.grow = (c.up, early) if c.up and c.up > stages[0] else None
        c.cost = c.n + 4 + 3 * c.red


def column(item, c, west):
    b = copy.copy(smelter_block(item, c.n, "steel-furnace" if c.up else "stone-furnace", west)); b.half = "west"; b.up, b.red = c.up, c.red
    return b


def eastern(b):
    r = flipped(b); r.half = "east"; return r


def tangle(B, links, wall, top, tries=25):
    """About how many belts must cross others, whatever the layout, up to a stage: sites are the nodes of a graph, belts its edges, and
    everything that touches the edge of the map hangs on one more node. Counts the edges that have to go until the graph can be drawn without crossings."""
    import networkx as nx
    edges = {tuple(sorted((p, c))) for _, p, _, c, _, _ in links if p != "boot" and max(B[p][1] if p in B else 0, B[c][1]) <= top}; nodes = {k for e in edges for k in e}
    rim = {("", k) for k in [w[0] for w in wall] + ["ring"] if k in nodes}; best = 99
    for t in range(tries):
        l = sorted(edges); random.Random(t).shuffle(l); g = nx.Graph(rim); out = 0
        for e in l:
            g.add_edge(*e)
            if not nx.check_planarity(g)[0]: g.remove_edge(*e); out += 1
        best = min(best, out)
        if not best: break
    return best


def plan(lib, blocks=BLOCKS, late=6, start=None, mix=0):
    """Goal down: from the science blocks to plastic, steel, plates and ore. Returns (blocks with stage, links, smelters).
    late: from this stage on, smelters may be upgraded in place to steel furnaces and red belts."""
    B = {k: (lib[n], st) for k, (n, st) in blocks.items()}; links, wall = [], []
    lib["mall"].late = {"steel-plate": FULL_MALL, "stone-brick": FULL_MALL, "iron-plate": 1, "iron-plate#gears": 1, "copper-plate": 1, "stone": 1}
    def late_in(k, j):
        l = getattr(B[k][0], "late", {}).get(j)
        if k in ("mall", "military", "advanced") and l: return l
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
            w = wants(j); joined = 0
            while w:                                           # users that need more than any single maker has: join makers for the first one that finds no room
                def fits(w, bins):
                    try: return bool(pack(w, bins))
                    except ValueError: return False
                if fits(w, bins): break
                w.sort(key=lambda u: (u[0], -u[1])); u = next(u for n, u in enumerate(w) if not fits(w[:n + 1], bins)); bigs = sorted((b for b in bins if b[0] <= u[0]), key=lambda b: -b[0])
                assert sum(b[1] for b in bigs) >= u[1], ("too little", j, u, w, bins)
                n = next(n for n in range(2, len(bigs) + 1) if sum(b[1] for b in bigs[:n]) >= u[1]); joined += 1; key = f"hub {j}" + (f" {joined}" if joined > 1 else "")
                w = [x for x in w if x is not u]
                for n in range(n, len(bigs) + 1):              # more makers when the others would go short
                    got = bigs[:n]; rest = sum(b[1] for b in got) - u[1]; left = [b for b in bins if b not in got] + ([[u[0], rest, (key, "out")]] if rest > 20 else [])
                    if fits(w, left): break
                else: got = bigs[:next(n for n in range(2, len(bigs) + 1) if sum(b[1] for b in bigs[:n]) >= u[1])]; left = [b for b in bins if b not in got]
                B[key] = (hub(j, len(got), [b[1] for b in got]), u[0]); links += [(j, *b[2], key, b[1], f"{j}#{i}") for i, b in enumerate(got)]
                bins = left; links.append((j, key, "out", u[2][0], u[1], u[2][1]))
        for st, cap, name, us in pack(w, bins): links += [(j, *name, k, r, jj) for _, r, (k, jj) in us]
    # steel: one stack of columns; two of them are joined for a group of users that needs more than one column makes
    side = {}; east = lambda k: k in EAST or side.get(k, False)
    steel = []; grow = {(k, j): (FASTER, r * SLOW[k]) for k in SLOW if k in B for j, (_, _, r) in B[k][0].ins.items()}; col = lambda us: Column("steel-plate", us, late)
    share = lambda want, **kw: [b for part in (False, True) for b in pack([w for w in want if east(w[2][0]) == part], [], **{"seed": mix, **kw})]      # each half of the base has smelters of its own
    for i, (st, _, _, us) in enumerate(share(wants("steel-plate"), new=lambda us: col(us).cost if col(us).ok else 60 + sum(u[1] for u in us) / 3, fits=lambda us: col(us).ok)):
        half = 1 if col(us).ok else 2; src = []                 # two columns for a user that needs more than one column makes
        for i2 in range(half):
            part = [(u[0], u[1] / half, u[2]) for u in us]; c = col(part); assert c.ok, us; k = f"steel{len(steel)}"
            if i2: st = next(t for t in sorted({u[0] for u in us}) if sum(u[1] for u in us if u[0] <= t) > 164)      # the second column waits until the first one is not enough
            b = column("steel-plate", c, True); (j, (t, d, _)), = b.ins.items(); b.ins = {j: (t, d, 5.1 * c.total)}
            if east(us[0][2][0]): b = eastern(b); side[k] = True
            if c.grow: grow[k, j] = (c.grow[0], 5.1 * c.grow[1])
            steel.append((k, b, st)); B[k] = (b, st); src.append((k, c.total))
        out = src[0][0]; st = us and min(u[0] for u in us)
        if len(src) > 1:
            out = f"hub steel{i}"; B[out] = (hub("steel-plate", 2, [r for _, r in src]), st); B[out] = (flipped(B[out][0]) if east(us[0][2][0]) else B[out][0], st); links += [("steel-plate", k, "out", out, r, f"steel-plate#{n}") for n, (k, r) in enumerate(src)]
        links += [("steel-plate", out, "out", c, r, j) for _, r, (c, j) in us]
    steel.sort(key=lambda q: (q[2], q[0]))
    # bootstrap: burner drills and furnaces outside the base; the player carries what they make
    B["boot"] = (bootstrap(), 1)
    # plates and bricks: columns made to measure; a full belt keeps 5 % free, because machines at full speed ask for a bit more than the plan
    for item in MADE:
        col = lambda us: Column(item, us, late, grow)
        for i, (st, _, _, us) in enumerate(share([w for w in wants(item) if not w[2][1].startswith("#")], new=lambda us: col(us).cost, tries=1500, fits=lambda us: col(us).ok)):
            c = col(us); assert c.ok, (item, us); k = f"{item}{i}"; b = column(item, c, True); b = eastern(b) if east(us[0][2][0]) else b; wall.append((k, b, st)); B[k] = (b, st)
            links += [(item, k, "out", c, r, j) for _, r, (c, j) in us]
    # coal and stone that do not go to the west wall come from the north
    coal = Item([]) if 0 else None
    return B, links, wall, steel


def demand(B, links, stage):
    """Items a minute that every smelter column has to make once the blocks up to a stage run: {column: rate}."""
    out = {}; use = defaultdict(list); ore = {k: next(iter(b.outs["out"][2].items())) for k, (b, _) in B.items() if b.name.startswith("smelter ")}
    for _, k, o, c, r, j in links: use[k].append((c, r, getattr(B[c][0], "start", {}).get(j, 0)))
    def rate(k):
        """What block k passes on: smelters and hubs only as much as their users take, everything else its full rate."""
        if k not in out: out[k] = sum(part(k, c, r) for c, r, st in use[k] if st <= stage)
        return out[k]
    def part(k, c, r):
        if B[c][1] > stage: return 0
        if c.startswith("steel"): return 5 * rate(c)
        if c.startswith("hub"): n = sum(1 for _, k, o, q, _, _ in links if q == c and B[k][1] <= stage); return rate(c) / n
        return r * (FIRST[k.split("-")[0]] if c in ("mall", "rg") and stage == 1 else 1)
    return {k: rate(k) for k in ore if B[k][1] <= stage}


def thin(b, site, links, n):
    """Tag the furnaces of every column with the stage that needs them, so that no stage places furnaces ahead of time."""
    B = {k: (v[0], v[3]) for k, v in site.items()}; have = defaultdict(int); grid = {}
    for k, (bl, x, y, st) in site.items():
        if bl.name.startswith("smelter "):
            ids = {id(e): e for t, e in b.tile.items() if "furnace" in e["name"] and x + bl.box[0] <= t[0] <= x + bl.box[2] and y + bl.box[1] <= t[1] <= y + bl.box[3]}
            grid[k] = sorted(ids.values(), key=lambda e, m=1 if bl.half == "east" else -1: (m * (e["position"]["x"] // 4), e["position"]["y"], e["position"]["x"]))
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
            elif not c.startswith("steel") and b.net_rate[i] > 880 and s >= (FASTER if c in SLOW else B[c][1]): todo.setdefault(i, s)
    own = {id(e): t for t, e in b.tile.items()}
    for e in b.ents:
        n = e["entity_number"]; k = b.part.get(n)
        if e["_s"] >= RING or k not in b.site and n not in b.net_of: continue
        if n in b.net_of:
            if b.net_of[n] in todo and e["name"] in FAST: better(e, todo[b.net_of[n]])
            continue
        bl, x, y, st = b.site[k]
        if b.trunk.get(n, 0) > 880 and e["name"] in FAST and not bl.name.startswith("smelter"): better(e, max(st, FASTER if k in SLOW else st)); continue
        if not getattr(bl, "up", None): continue
        if e["name"] == "steel-furnace":
            if e["_s"] < bl.up: e.update(name="stone-furnace", _up=(bl.up, "steel-furnace"))
        elif bl.red and e["name"] in FAST:
            tx, ty = own[id(e)][0] - x, own[id(e)][1] - y; tx = (tx if bl.half == "west" else -tx - 1) + round(48 * bl.bp_size)
            ty = -ty - 1 if hasattr(bl, "over") else ty
            if not (-3 <= tx <= -1 and 1 <= ty <= 9): better(e, bl.up)      # those tiles carry only coal, which does not double


def pieces(b):
    """(stage, name) of everything that is ever placed."""
    return [q for e in b.ents for q in [(e["_s"], e["name"]), e.get("_up")] if q]


def build_base(lib, seed=0, steps=3000, cols=3, gap=5, corr=14, mix=0, log=print, blocks=BLOCKS, late=6, start=None):
    t = time.time(); B, links, wall, steel = plan(lib, blocks, late, mix=mix); wall.sort(key=lambda w: w[2]); half = lambda l, h: [w for w in l if w[1].half == h]
    one = lambda k: Item([(k, B[k][0], 0, 0, B[k][1])]); wall = sorted(wall + steel, key=lambda w: w[2]); fixed, items = {}, []      # all smelting stands in two lines, one at each edge
    for h in ("west", "east"):
        fixed[h] = [turn(stack([(k, flipped(b) if h == "east" else b, st) for k, b, st in half(wall, h)], True), h == "east", B)]
    if not os.environ.get("DOWN"): fixed["west"] = [upend(i) for i in fixed["west"]]
    raws = []
    for j in ("coal", "stone", "iron-ore"):
        w = [(max(st, getattr(b, "start", {}).get(i, 0)), r, (k, i)) for k, (b, st) in B.items() for i, (_, _, r) in b.ins.items() if i == j]
        edge = lambda x: "east" if getattr(B[x[2][0]][0], "half", "") == "east" or x[2][0] in EAST else "west" if x[0] < 4 else "north"      # what the mall and the first steel need comes in beside the mall
        for part in ("north", "west", "east"):
            for st, _, _, us in pack([x for x in w if edge(x) == part], [], lambda us: 1 if sum(u[1] for u in us) <= 900 else 1e6):
                n = f"raw {j}{sum(r[0].startswith('raw ' + j) for r in raws)}"; raws.append((n, lib[("raw west:" if part == "west" else "raw:") + j], st, part)); links += [(j, n, "out", c, r, jj) for _, r, (c, jj) in us]
    done = {w[0] for w in wall} | {i.parts[-1][0] for i in items} | {"labs", "ring", "mall", "boot"}
    items += [one(k) for k in B if k not in done] + [Item([("labs", lib["labs"], 0, 0, blocks["labs"][1]), ("labs+", lib["labs+"], 15, 0, blocks["blue"][1]), ("pad", lib["pad"], 0, 0, blocks["silo"][1])])]
    def raw(site):
        s = dict(site); all_ = list(s.values()); x0, x1 = min(x + b.box[0] for b, x, _, _ in all_), max(x + b.box[2] for b, x, _, _ in all_); low = max(y + b.box[3] for b, x, y, _ in all_)
        top = low + 6 + 5 * sum(r[3] == "west" for r in raws); mx = x0 + MALL_X - lib["mall"].box[0]; my = top + 2 - lib["mall"].box[1]; s["mall"] = (B["mall"][0], mx, my, 1); s["boot"] = (B["boot"][0], x0 - 3 - B["boot"][0].bp.ring, top + 3, 1)      # the bootstrap stands outside the ring, beside the ore
        s["plant"] = (lib["plant"], mx + lib["mall"].box[2] + 14 + 105, low + 26, 1)
        y = min(y + b.box[1] for b, x, y, _ in all_) - 14; a = x0 + fixed["west"][0].x1 - fixed["west"][0].x0 + 8; z = x1 - (fixed["east"][0].x1 - fixed["east"][0].x0) - 8; i = k = q = 0
        for n, b, st, part in raws:
            if part == "west": s[n] = (b, x0, low + 4 + 5 * q, st); q += 1
            elif part == "east": s[n] = (b, z - 5 * k, y, st); k += 1
            else: s[n] = (b, a + 5 * i, y, st); i += 1
        all_ = [v for k, v in s.items() if k not in ("plant", "boot")]; s["ring"] = (lib["ring entry"], mx + 20, max(y + b.box[3] for b, x, y, _ in all_) + 12, 1)
        return s
    log(f"{len(wall)} plate columns with {sum(round(48 * w[1].bp_size) for w in wall)} furnaces, {len(steel)} of steel with {sum(round(48 * w[1].bp_size) for w in steel)}")
    c, columns, gaps, corrs, offs = place(fixed["west"], items, cols, seed, steps, gap, corr, raw, links, start, fixed["east"]); site = raw(put(columns, gaps, corrs, offs))
    log(f"placed, cost {c:.0f}, {time.time() - t:.1f} s:", [[i.parts[0][0] for i in col] for col in columns])
    ends = lambda n: [(x if n % 2 == 0 else y) + b.box[n] for k, (b, x, y, _) in site.items() if k != "boot"]; px, py = (site["plant"][i + 1] + lib["plant"].water[i] for i in (0, 1))
    rx, ry = site["ring"][1:3]; ring = (min(ends(0)) - 3, min(ends(1)) - 3, max(max(ends(2)) + 12, px + 12), max(ry, max(ends(3)) + 6) + 3); site["ring"] = (site["ring"][0], rx, ring[3] - 3, 1); boot = site["boot"]; site["boot"] = (boot[0], ring[0] - boot[0].bp.ring, boot[2], 1)
    ox = site["oil"][1] - 8; low = ring[3] - 2
    while any(abs(ox + 1 - site[k][1]) < 5 for k, *_ in raws): ox -= 1     # the raw belts come in here too
    w = BP("Water line", []); w.powered = True                 # water for the power plant comes in from the south, underground past its rows; the oil's own water is far away
    for q in range(3): w.add("pipe", q, 0)
    q = 1
    while py + q + 10 < ring[3] - 2: w.add("pipe-to-ground", 2, q, N); w.add("pipe-to-ground", 2, q + 10, S); q += 11
    for q in range(q, ring[3] - 2 - py): w.add("pipe", 2, q)
    b = compose({**site, "water line": (Block("water line", w), px, py, 1)}, links, wells=[("crude", (ox, ring[1] + 3), 0), ("water", (ox + 3, ring[1] + 3), 0)], box=(ring[0] + 3, ring[1] + 3, ring[2] - 3, low), iters=ITERS, log=log)
    b.ring, b.entry, b.wells = ring, rx, {"crude-oil": (ox, ring[1] + 2), "water": (ox + 3, ring[1] + 2)}
    if not b.bad: b.part = {i: "plant" if k == "water line" else k for i, k in b.part.items()}; b.wells["water#plant"] = (px + 2, ring[3] - 2)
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
        l = l + [getattr(b, "outer_pipes", {})[q] for q in getattr(b, "outer_pipes", {}) if q.startswith(str(n)) and "#" not in q]; w = max(max(t[i] for t in l) - min(t[i] for t in l) + 1 for i in (0, 1))
        if w > layout.PIPE_SPAN - 2: out[n] = w
    return out


def power_need(b, s, drills=True):
    """kW that the base and its drills take at full speed up to a stage."""
    import goalsteps
    def kw(e):
        up = e.get("_up"); k = KW.get(up[1] if up and up[0] <= s else e["name"], 0)
        if k and e.get("_ms", 0) <= s and e["name"] != "beacon": k *= 1 + sum({"speed-module": .5, "productivity-module": .4}[q["id"]["name"]] * len(q["items"]["in_inventory"]) for q in e.get("items", ()))
        return k
    kw = sum(kw(e) for e in b.ents if e["_s"] <= s)
    return kw * load(s) + 90 * sum(math.ceil(r / goalsteps.PER_DRILL) for r in goalsteps.ores(b, s, False).values()) if drills else kw * load(s)


def energize(b, n):
    """Give the pieces of the power plant to the stages that need them. A row burns one yellow belt of coal first; red belts later feed twice as many boilers."""
    bp = b.site["plant"][0].bp; n0 = min(i for i, k in b.part.items() if k == "plant") - 1; at = lambda l: [b.ents[n0 + i - 1] for i in l]; half = len(bp.rows[0]["units"]) // 4 * 2
    order = [(r, u) for part in (0, 1) for r in range(len(bp.rows)) for u in (bp.rows[r]["units"][:half] if not part else bp.rows[r]["units"][half:])]
    b.engines = [(r, u, p) for r, u in order for p in ("one", "two")]; b.boilers = {}; k = 0; seen = set(); b.redrows = {}
    for s in range(1, n + 1):
        need = math.ceil(power_need(b, s) / 900); need += need % 2
        while k < need:
            r, u, p = b.engines[k]; k += 1; row = bp.rows[r]; l = list(u[p])
            if p == "one":
                l += u["arm"]
                if r not in seen: l += row["base"]; seen.add(r)
                if (r, u["col"]) not in seen: l += row["belts"][u["col"]]; seen.add((r, u["col"]))
                if row["units"].index(u) >= half: b.redrows.setdefault(r, s)
            for e in at(l): e["_s"] = s; e["_k"] = k
        b.boilers[s] = k // 2
    keep = {e["entity_number"] for r in bp.rows for e in at([i for u in r["units"] for q in ("one", "two", "arm") for i in u[q]] + r["base"] + [i for l in r["belts"] for i in l]) if "_k" not in e}
    b.ents, gone = [e for e in b.ents if e["entity_number"] not in keep], keep
    b.tile = {t: e for t, e in b.tile.items() if e["entity_number"] not in gone}; num = {e["entity_number"]: i + 1 for i, e in enumerate(b.ents)}
    b.wires = [[num[a], c, num[z], d] for a, c, z, d in b.wires if a in num and z in num]; b.part = {num[i]: k for i, k in b.part.items() if i in num}; b.net_of = {num[i]: k for i, k in b.net_of.items() if i in num}
    for e in b.ents: e["entity_number"] = num[e["entity_number"]]
    for e in b.ents:                                           # pipes that lead the water to the plant come with its first engine
        if b.part.get(e["entity_number"]) == "plant" and "_k" not in e: e["_s"] = e["_k"] = 1
    for r, s in b.redrows.items():
        y = b.site["plant"][2] + 30 * r
        for (_, q), e in b.tile.items():
            if q == y and b.part.get(e["entity_number"]) == "plant" and e["name"] == "transport-belt" and "_up" not in e and e["_s"] < s: e["_up"] = (s, "fast-transport-belt")
            elif q == y and b.part.get(e["entity_number"]) == "plant" and e["name"] == "transport-belt" and e["_s"] >= s: e["name"] = "fast-transport-belt"


def stubs(b):
    """One belt behind every place where two belts meet head on. Without it the first side to be built makes a bend there, fills both lanes with its item, and the other item never gets through.
    Returns the places without room for one, see finish()."""
    flow = {}; left = []
    for t, e in b.tile.items():
        if "belt" in e["name"] or "splitter" in e["name"]: flow[t] = e.get("direction", 0) or 0
    into = lambda t, d: (lambda q: q in flow and flow[q] == d and b.tile[q].get("type") != "input")((t[0] - VEC[d][0], t[1] - VEC[d][1]))
    for t, d in list(flow.items()):
        e = b.tile[t]
        if not e["name"].endswith("transport-belt"): continue
        if not (into(t, (d + 4) % 16) and into(t, (d - 4) % 16)) or into(t, d): continue
        q = (t[0] - VEC[d][0], t[1] - VEC[d][1])
        if q in b.tile or any(into(q, k) for k in VEC): left.append(t); continue
        n = len(b.ents); b.add("transport-belt", *q, d); b.ents[n]["_s"] = e["_s"]
        if e["entity_number"] in b.part: b.part[b.ents[n]["entity_number"]] = b.part[e["entity_number"]]
    return left


def finish(b, n=len(STEPS)):
    """Power, the mall's stock, then one blueprint per stage; each contains the stages before it. The ring and the wall come last."""
    from collections import Counter
    if not hasattr(b, "outer"):                                # once: a finished base only gets its blueprints again
        staged(b); thin(b, b.site, b.links, n); upgrade(b); energize(b, n); b.open_joints = stubs(b)
        power(b, n, small=FULL_MALL); x0, y0, x1, y1 = b.ring; rx = b.entry
        b.outer, b.outer_pipes = nauvis.ring(b, b.ring, RING, ((rx, y1), (x0, y1), (x0, y0), (x1, y0), (x1, y1), (rx + 2, y1)), "nswe", inputs(b), b.wells)
        b.link("small-electric-pole", only=lambda e: e["_s"] in (1, RING)); b.tag = None
        for k, (bl, x, y, _) in b.site.items():                # ore belts that turn red are red under the ring too
            if getattr(bl, "red", False):
                for _, t in bl.west:
                    for q in range(x0 - 20, x + t[0]) if bl.half == "west" else range(x + t[0] + 1, x1 + 22):
                        e = b.tile.get((q, y + t[1]))
                        if e and e["_s"] >= RING and e["name"] in FAST and e.get("direction", 0) in (E, W): e["name"] = FAST[e["name"]]
        for i, (_, t) in enumerate(b.site["plant"][0].west):
            if i in b.redrows:
                for q in range(b.site["plant"][1] + t[0], x1 + 22):
                    e = b.tile.get((q, b.site["plant"][2] + t[1]))
                    if e and e["_s"] >= RING and e["name"] in FAST and e.get("direction", 0) == W: e["name"] = FAST[e["name"]]
        assert not missing(b), ("the mall does not make", missing(b))
        pad = b.site["pad"]; b.origin = tuple(v - 20 - (v - 20 - p) % 2 for v, p in ((min(x0, b.site["boot"][1]), pad[1] + 34), (y0, pad[2] - 3)))      # the game only places the landing pad on even tiles of its grid
    for t in getattr(b, "open_joints", ()):                    # no room behind the joint: the last belt of both sides comes in the same step as the joint, so that it is never a bend
        e = b.tile[t]; d = e.get("direction", 0) or 0
        for k in ((d + 4) % 16, (d - 4) % 16):
            q = b.tile[t[0] - VEC[k][0], t[1] - VEC[k][1]]
            if "splitter" in q["name"]: continue
            if q["_s"] > e["_s"]: q["_s"] = e["_s"]
            if b.part.get(e["entity_number"]) != b.part.get(q["entity_number"]) and e["entity_number"] in b.part and q["entity_number"] > min(i for i, j in b.part.items() if j == b.part[e["entity_number"]]): b.part[q["entity_number"]] = b.part[e["entity_number"]]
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
