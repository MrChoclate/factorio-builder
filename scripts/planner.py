#!/usr/bin/env python3
"""Layout optimiser: from target rates to machine counts, then the smallest stack of rows that shares every intermediate.

A layout is a stack of machine rows with two belts (four lanes) between neighbouring rows. A row can take from and
put onto the belts above and below it, so one group of machines can feed many products. Simulated annealing decides
which row each group sits in, which belts it uses and which way each pair of belts runs. The score is
size + feeds + return belts, in tiles.
Usage: python3 scripts/planner.py [seconds]
"""
import json, math, os, random, sys, time
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
RECIPES = json.load(open(os.path.join(HERE, "recipes.json")))["recipes"]
COST = json.load(open(os.path.join(HERE, "recipes.json")))["raw"]
LANE = 450            # items per minute on one lane of a yellow belt
SPEED = {"assembling-machine-1": .5, "assembling-machine-2": .75, "chemical-plant": 1, "oil-refinery": 1, "stone-furnace": 1}


def demand(targets, external):
    """Total rate per item; everything not external is made once, in one shared place."""
    need, order = defaultdict(float), []
    def visit(i, seen=()):
        if i in order or i in external or i not in RECIPES: return
        for j in RECIPES[i]["in"]: visit(j)
        order.append(i)
    for t in targets: visit(t)
    for t, r in targets.items(): need[t] += r
    for i in reversed(order):
        r = RECIPES[i]
        for j, n in r["in"].items(): need[j] += need[i] / r["out"] * n
    return dict(need), order


def machines(rate, item, kind):
    r = RECIPES[item]
    return rate / r["out"] * r["time"] / 60 / SPEED[kind]


def raw_cost(counts):
    """Raw plates, stone and so on in a list of buildings."""
    out = defaultdict(float)
    for n, c in counts.items():
        for k, v in COST.get(n, {}).items(): out[k] += v * c
    return {k: round(v) for k, v in out.items()}


class Group:
    def __init__(s, name, item, kind, n, ins, out, length, rate, fluid=False):
        s.name, s.item, s.kind, s.n, s.ins, s.out, s.len, s.rate, s.fluid = name, item, kind, n, ins, out, length, rate, fluid


class Layout:
    """State: row and order of each group, belt pair per (group, input), direction of each pair."""
    def __init__(s, groups, external, sinks, R, rnd):
        s.g, s.ext, s.sinks, s.R, s.rnd = groups, external, sinks, R, rnd
        s.rows = [[] for _ in range(R)]
        for i in range(len(groups)): rnd.choice(s.rows).append(i)
        s.side = {(i, j): rnd.random() < .5 for i, g in enumerate(groups) for j in g.ins}
        s.oside = {i: rnd.random() < .5 for i in range(len(groups))}
        s.dir = [1] * (R + 1)
        s.prod = defaultdict(list)
        for i, g in enumerate(groups):
            if g.out: s.prod[g.out].append(i)

    def move(s):
        r = s.rnd; k = r.random()
        if k < .35:
            a = r.choice([x for x in s.rows if x]); i = a.pop(r.randrange(len(a))); b = r.choice(s.rows); b.insert(r.randint(0, len(b)), i)
        elif k < .5:
            a, b = r.choice([x for x in s.rows if x]), r.choice([x for x in s.rows if x])
            i, j = r.randrange(len(a)), r.randrange(len(b)); a[i], b[j] = b[j], a[i]
        elif k < .85:
            q = r.choice(list(s.side)); s.side[q] = not s.side[q]
        elif k < .95:
            q = r.choice(list(s.oside)); s.oside[q] = not s.oside[q]
        else:
            p = r.randrange(s.R + 1); s.dir[p] = -s.dir[p]

    def copy(s): return ([list(x) for x in s.rows], dict(s.side), dict(s.oside), list(s.dir))
    def restore(s, c): s.rows, s.side, s.oside, s.dir = [list(x) for x in c[0]], dict(c[1]), dict(c[2]), list(c[3])

    def score(s, full=False):
        G, R = s.g, s.R
        row = {i: r for r, l in enumerate(s.rows) for i in l}
        need = [defaultdict(float) for _ in range(R + 1)]      # pair -> item -> rate taken
        users = defaultdict(list)
        for (i, j), sd in s.side.items():
            p = row[i] + sd; need[p][j] += G[i].ins[j]; users[p, j].append(i)
        links, feeds, bad, why = [], 0, 0., []
        direct = defaultdict(list)                              # (pair, item) -> producers writing there
        incoming = [set() for _ in range(R + 1)]
        for p in range(R + 1):
            for j in need[p]:
                if j in s.ext: incoming[p].add(j); feeds += 1; continue
                for i in s.prod[j]:
                    if row[i] in (p - 1, p): direct[p, j].append(i)
        for j, prods in s.prod.items():
            ps = [p for p in range(R + 1) if need[p].get(j)]
            silent = [i for i in prods if not any(i in direct.get((p, j), ()) for p in ps)]
            missing = [p for p in ps if not direct.get((p, j))]
            for i in silent: direct[row[i] + s.oside[i], j].append(i)
            homes = [p for p in range(R + 1) if direct.get((p, j))]
            if j in s.sinks:
                links.append((min(homes, key=lambda p: (s.dir[p], p)), None, j))
            elif missing or silent:
                src = [p for p in homes if any(i in silent for i in direct[p, j])] or homes[:1]
                # producers that reach no user send everything to the users that lack it
                tgt = missing or ps
                if missing:
                    for q in src:
                        for p in missing: links.append((q, p, j)); incoming[p].add(j)
                    if len(src) > 1: bad += 1; why.append(("two sources", j))
                else: bad += 2; why.append(("idle makers", j))
            for p in ps:   # enough machines beside each pair?
                d = direct.get((p, j))
                if d and p not in missing:
                    cap = sum(G[i].rate for i in d)
                    if need[p][j] > cap * 1.001: bad += 1.5 * (need[p][j] / cap - 1) + .5; why.append(("short", p, j))
        # lanes
        lanes = []
        for p in range(R + 1):
            north, south, free = [], [], []
            for j in set(need[p]) | {j for (q, j) in direct if q == p}:
                d = [row[i] for i in direct.get((p, j), ())]
                if j in incoming[p]:
                    if d: bad += 2; why.append(("mixed", p, j))
                    k = math.ceil(need[p][j] / LANE - .01)
                    free += [j] * max(1, k)
                else:
                    if any(r == p for r in d): north.append(j)        # row below writes the north lane
                    if any(r == p - 1 for r in d): south.append(j)
            z = max(0, len(north) - 2) + max(0, len(south) - 2) + max(0, len(north) + len(south) + len(free) - 4)
            if z: bad += z; why.append(("lanes", p))
            lanes.append((north, south, free))
        # positions along x: users stay downstream of makers
        pos = {}
        W = 0
        start = {i: 0 for i in row}
        for it in range(12):
            ch = False
            for l in s.rows:
                x = 0
                for i in l:
                    st = max(x, start[i])
                    if st != start[i]: start[i] = st; ch = True
                    x = st + G[i].len + 1
            for (p, j), d in direct.items():
                if s.dir[p] > 0:
                    e = min(start[i] for i in d)
                    f = max(start[i] + G[i].len for i in d)
                    us = users.get((p, j), ())
                    for u in us:
                        lo = max(e + 1, (f - G[u].len + 1) if len(us) == 1 else e + 1)
                        if start[u] < lo: start[u] = lo; ch = True
            if not ch: break
        else: bad += 1; why.append("order")
        W = max(start[i] + G[i].len for i in row)
        for (p, j), d in direct.items():                         # belts running west: users must sit west of the makers
            if s.dir[p] < 0:
                f = max(start[i] + G[i].len for i in d)
                for u in users.get((p, j), ()):
                    if start[u] + G[u].len > f - 1: bad += .3 + (start[u] + G[u].len - f) / 40; why.append(("downstream", p, j, G[u].name))
        link = 0
        for a, b, j in links:
            if b is None: link += 25 if s.dir[a] < 0 else 25 + W; continue
            xa, xb = (W if s.dir[a] > 0 else 0), (0 if s.dir[b] > 0 else W)
            link += 20 + abs(xa - xb) + 7 * abs(a - b)
        for p in range(R + 1):
            if s.dir[p] < 0: link += sum(1 for j in incoming[p] if j in s.ext) * W
        fluid = sum(6 * row[i] + max(0, W - start[i]) * .5 for i in row if G[i].fluid)  # near the oil corner
        area = W * (7 * R + 2)
        total = area + 18 * feeds + 2 * link + fluid + 900 * bad
        if not full: return total
        return dict(total=round(total), area=area, width=W, rows=[[(G[i].name, start[i]) for i in l] for l in s.rows], lanes=lanes, links=links,
                    dirs=s.dir, bad=bad, why=why, feeds=feeds, incoming=incoming, start=start, row=row, direct=dict(direct), users=dict(users), need=need)


def anneal(make, seconds, seed):
    rnd = random.Random(seed); s = make(rnd); c = s.score(); best = (c, s.copy()); t0 = time.time(); n = 0
    while True:
        f = (time.time() - t0) / seconds
        if f >= 1: break
        T = 900 * (1 - f) ** 2 + 2
        for _ in range(100):
            old = s.copy(); s.move()
            if rnd.random() < .3: s.move()
            d = s.score(); n += 1
            if d <= c or rnd.random() < math.exp((c - d) / T): c = d
            else: s.restore(old)
            if c < best[0]: best = (c, s.copy())
    s.restore(best[1]); s.n = n
    return s


A1, A2, CH = "assembling-machine-1", "assembling-machine-2", "chemical-plant"
EXTERNAL = {"iron-plate", "copper-plate", "steel-plate", "coal"}
SCIENCE = ("automation-science-pack", "logistic-science-pack", "chemical-science-pack")
TARGETS = {**{s: 60 for s in SCIENCE}, "construction-robot": 5.5, "logistic-robot": 5.5}
FLUIDS = {"petroleum-gas", "sulfuric-acid", "lubricant", "water", "heavy-oil"}
# machine per product: assembler 1 for what red and green science need (it exists first and is cheapest per item), assembler 2 after that
KIND = {**{i: A1 for i in ("iron-gear-wheel", "electronic-circuit", "transport-belt", "inserter") + SCIENCE[:2]},
        **{i: CH for i in ("plastic-bar", "sulfur", "sulfuric-acid", "battery")}}


def groups(targets=TARGETS, part=8):
    """Shared machine groups for the targets. Big groups are cut into parts of at most `part` machines so they can sit on both sides of a belt."""
    need, order = demand(targets, EXTERNAL | FLUIDS - {"sulfuric-acid"})
    out, count = [], {}
    for i in order:
        kind = KIND.get(i, A2)
        if i == "copper-cable":  # circuits get their cable straight from neighbouring assemblers; this is the rest
            rate = need[i] - 3 * need["electronic-circuit"]
        else: rate = need[i]
        rec = RECIPES[i]; each = rec["out"] * 60 * SPEED[kind] / rec["time"]
        n = math.ceil(rate / each - 1e-6)
        solid = {j: a for j, a in rec["in"].items() if j not in FLUIDS}
        fluid = len(solid) < len(rec["in"]) or i in FLUIDS
        if i == "electronic-circuit":  # cells of cable, circuit, cable, circuit, cable
            for k in range(math.ceil(n / 2)):
                out.append(Group(f"circuits {k + 1}", i, kind, 5, {"iron-plate": 2 * each, "copper-plate": 3 * each}, i, 19, 2 * each))
            count[i] = (math.ceil(n / 2) * 2, kind); count["cable for circuits"] = (math.ceil(n / 2) * 3, kind)
            continue
        if i == "inserter": n = max(n, 2)
        count[i] = (n, kind)
        m = math.ceil(n / part)
        for k in range(m):
            c = n // m + (k < n % m); r = min(c * each, rate * c / n * 1.02)
            out.append(Group(i + (f" {k + 1}" if m > 1 else ""), i, kind, c, {j: a * r / rec["out"] for j, a in solid.items()},
                             None if i.endswith("-robot") or i in FLUIDS else i, 3 * c + (2 if i.endswith("-robot") else 0), c * each, fluid))
    # ammo and roboports only run until their chests are full
    out.append(Group("magazines", "firearm-magazine", A2, 2, {"iron-plate": 30, "steel-plate": 5, "copper-plate": 10}, None, 11, 0))
    out.append(Group("roboport", "roboport", A2, 1, {"iron-gear-wheel": 5, "steel-plate": 5, "advanced-circuit": 1}, None, 5, 0))
    count["ammo and roboport"] = (3, A2)
    return out, count, need


if __name__ == "__main__":
    import multiprocessing as mp
    sec = float(sys.argv[1]) if len(sys.argv) > 1 else 20
    gs, count, need = groups()
    print(count)
    def job(a):
        R, seed = a
        s = anneal(lambda rnd: Layout(gs, EXTERNAL, SCIENCE, R, rnd), sec, seed)
        return s.score(True), s.copy(), R, s.n
    with mp.get_context("fork").Pool(4) as p:
        res = sorted(p.imap_unordered(job, [(R, k) for R in (6, 7, 8) for k in range(8)]), key=lambda r: r[0]["total"])
    for r in res: print(r[2], r[3], r[0]["total"], "area", r[0]["area"], "w", r[0]["width"], "bad", round(r[0]["bad"], 2), "feeds", r[0]["feeds"], "links", len(r[0]["links"]))
    b = res[0][0]
    for r in b["rows"]: print(r)
    print(b["why"]); print(b["dirs"]); print(b["links"])
    for l in b["lanes"]: print(l)
    json.dump({"rows": res[0][1][0], "side": [[i, j, v] for (i, j), v in res[0][1][1].items()], "oside": list(res[0][1][2].items()), "dir": res[0][1][3], "R": res[0][2]}, open("/tmp/plan.json", "w"))
