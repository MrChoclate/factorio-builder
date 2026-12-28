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
LANE = 425            # items per minute to plan on one lane of a yellow belt (the limit is 450)
A3 = "assembling-machine-3"
SPEED = {"assembling-machine-1": .5, "assembling-machine-2": .75, A3: 2.25, "chemical-plant": 1, "oil-refinery": 1, "stone-furnace": 1}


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
        s.reach = length - 2 if item in LIMITED else length   # end of the last machine
        s.lead = 6 if item == "electronic-circuit" else 3   # tiles from the end of the group to where its product is on the belt


class Layout:
    """State: row and order of each group, belt pair per (group, input), direction of each pair."""
    def __init__(s, groups, external, sinks, R, rnd):
        s.g, s.ext, s.sinks, s.R, s.rnd = groups, external, sinks, R, rnd
        s.rows = [[] for _ in range(R)]
        for i in range(len(groups)): rnd.choice(s.rows).append(i)
        s.side = {(i, j): rnd.random() < .5 for i, g in enumerate(groups) for j in g.ins}
        s.oside = {i: rnd.random() < .5 for i in range(len(groups))}
        s.dir = [1] * (R + 1); s.stage = "purple" if "production-science-pack" in s.sinks else "yellow" if "utility-science-pack" in s.sinks else None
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
                home = min(homes, key=lambda p: (-s.dir[p], p)); links.append((home, None, j))
                if len(homes) > 1: bad += 1; why.append(("two exits", j))
                for p in missing: links.append((home, p, j)); incoming[p].add(j)
            elif missing or silent:
                src = [p for p in homes if any(i in silent for i in direct[p, j])] or homes[:1]
                # producers that reach no user send everything to the users that lack it
                tgt = missing or ps
                if missing:
                    for q in src:
                        for p in missing: links.append((q, p, j)); incoming[p].add(j)
                    if len(src) > 1: bad += 1; why.append(("two sources", j))
                else: bad += 2; why.append(("idle makers", j))
            # enough machines for every set of belts that depends on them? (a maker between two belts counts once)
            eff = {p: need[p][j] for p in ps if p not in missing}
            for q, t, i in links:
                if i == j and t is not None: eff[q] = eff.get(q, 0) + need[t][j]
            for p, q in eff.items():                                 # a row of makers writes one lane
                d = [min(1.06 * lane(), sum(G[i].rate for i in direct[p, j] if row[i] == r)) for r in {row[i] for i in direct.get((p, j), ())}]
                if d and q > sum(d) * 1.03: bad += .5 + q / sum(d); why.append(("lane", p, j))
            keys = list(eff)
            for m in range(1, 1 << len(keys)):
                S = [keys[b] for b in range(len(keys)) if m >> b & 1]
                cap = sum(G[i].rate for i in {i for p in S for i in direct.get((p, j), ())})
                want = sum(eff[p] for p in S)
                if cap and want > cap * 1.03: bad += 1.5 * (want / cap - 1) + .5; why.append(("short", S, j))
        # lanes
        lanes = []
        for p in range(R + 1):
            north, south, free = [], [], []
            for j in sorted(set(need[p]) | {j for (q, j) in direct if q == p}):
                d = [row[i] for i in direct.get((p, j), ())]
                if j in incoming[p]:
                    if d: bad += 2; why.append(("mixed", p, j))
                    k = math.ceil(need[p][j] / lane() - .01)
                    free += [j] * max(1, k)
                else:
                    if any(r == p for r in d): north.append(j)        # row below writes the north lane
                    if any(r == p - 1 for r in d): south.append(j)
            z = max(0, len(north) - 2) + max(0, len(south) - 2) + max(0, len(north) + len(south) + len(free) - 4)
            if z: bad += z; why.append(("lanes", p))
            lanes.append((north, south, free))
        for i, r in row.items():                                # at most three inserters fit on one side of a machine, two beside a pipe
            for sd in (0, 1):
                k = sum(1 for j in G[i].ins if s.side[i, j] == sd) + (i in direct.get((r + sd, G[i].out), ()))
                room = 3 if not G[i].fluid or (sd == 0) != (r == 0) else 2
                if k > 2 and G[i].n > 2 and s.stage: bad += 1; why.append(("poles", G[i].name))   # three on every machine leave no spot for a pole
                if k > room: bad += k - room; why.append(("inserters", G[i].name))
        for i, r in row.items():                                # pipes come from outside, so only the first and last row can have them
            if G[i].fluid and r not in (0, R - 1): bad += 1; why.append(("pipe", G[i].name))
        leaving = {(a, j) for a, b, j in links}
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
                    e = min(start[i] + G[i].lead for i in d)     # behind the first inserter that puts it on the belt
                    f = max(start[i] + G[i].len for i in d)
                    us = users.get((p, j), ())
                    if len(us) > 1 and (p, j) not in leaving:            # the last maker needs a user after it
                        u = max(us, key=lambda u: start[u] + G[u].reach)
                        if start[u] + G[u].reach < f + 2: start[u] = f + 2 - G[u].reach; ch = True
                    for u in us:
                        lo = max(e, (f + 2 - G[u].reach) if len(us) == 1 and (p, j) not in leaving else e)
                        if start[u] < lo: start[u] = lo; ch = True
            if not ch: break
        else: bad += 1; why.append("order")
        W = max(start[i] + G[i].len for i in row)
        for (p, j), d in direct.items():                         # belts running west: users must sit west of the makers
            if s.dir[p] < 0:
                f = max(start[i] + G[i].len - G[i].lead for i in d)
                us = users.get((p, j), ())
                if us and (p, j) not in leaving and min(start[u] for u in us) + 3 > min(start[i] for i in d): bad += .5; why.append(("no user after", p, j))
                for u in users.get((p, j), ()):
                    if start[u] + G[u].len > f: bad += .3 + (start[u] + G[u].len - f) / 40; why.append(("downstream", p, j, G[u].name))
        if s.stage in ("purple", "yellow"):                      # users near the start of a belt get only what is made before them
            for (p, j), d in direct.items():
                sg = s.dir[p]; at = lambda i, f: sg * (start[i] + f * G[i].len)
                us = sorted(users.get((p, j), ()), key=lambda u: at(u, .5)); took = 0
                for u in us:
                    took += G[u].ins[j]; made = sum(G[i].rate for i in d if at(i, .5) <= at(u, .5) + 3)
                    if took > made * 1.03: bad += .5 + (took - made) / 400; why.append(("upstream", p, j)); break
        link = 0
        for a, b, j in links:
            if b is None: link += 25 if s.dir[a] < 0 else 25 + W; continue
            xa, xb = (W if s.dir[a] > 0 else 0), (0 if s.dir[b] > 0 else W)
            link += 20 + abs(xa - xb) + 7 * abs(a - b)
        for p in range(R + 1):
            if s.dir[p] < 0: link += sum(1 for j in incoming[p] if j in s.ext) * W
        fluid = sum(6 * row[i] + max(0, W - start[i]) * .5 for i in row if G[i].fluid)  # near the oil corner
        area = W * (7 * R + 2)
        total = area + 25 * feeds + 3 * link + fluid + 900 * bad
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
EXTERNAL = {"rocket-fuel", "iron-ore", "stone", "iron-plate", "copper-plate", "steel-plate", "coal", "stone-brick", "plastic-bar", "sulfur", "battery"}  # the last three come from the oil site
FLUIDS = {"petroleum-gas", "sulfuric-acid", "lubricant", "water", "heavy-oil"}
CHEMISTRY = ("plastic-bar", "sulfur", "sulfuric-acid", "battery")
STAGES = {  # assembler, targets per minute, items that leave the block
    "start": (A1, {"automation-science-pack": 60, "logistic-science-pack": 60}, ("automation-science-pack", "logistic-science-pack")),
    "blue": (A2, {"chemical-science-pack": 60}, ("chemical-science-pack",)),
    "robots": (A2, {"military-science-pack": 60, "piercing-rounds-magazine": 15, "construction-robot": 5.5, "logistic-robot": 5.5},
               ("military-science-pack", "piercing-rounds-magazine")),
    # parts for one rocket every 5 minutes, plus the silo itself, the landing pad and platform starter packs from spare capacity
    "rocket": (A2, {"low-density-structure": 10, "processing-unit": 10, "rocket-silo": .003, "cargo-landing-pad": .003, "space-platform-starter-pack": .003}, ("low-density-structure", "processing-unit")),
}
STAGES.update({
    "lds": (A2, {"low-density-structure": 60}, ("low-density-structure",)),
    "purple": (A2, {"production-science-pack": 60}, ("production-science-pack",)),
    "yellow": (A2, {"utility-science-pack": 60}, ("utility-science-pack",)),
})
LIMITED = {"construction-robot": 2, "logistic-robot": 2, "rocket-silo": 1, "cargo-landing-pad": 1, "space-platform-starter-pack": 1}  # goes into a chest; stacks to keep
RED = set()   # stages on red belts: twice as much on every lane
CURRENT = [None]                                                # stage that is laid out now
lane = lambda: LANE * (1 + (CURRENT[0] in RED))
KIND = {}      # (stage, item): machine that makes it, if it is not the one of the stage; A3 stands with four speed modules
EXTRA = {"yellow": {"low-density-structure"}}   # made in another block of the same stage
CIRCUIT_SPARE = {"purple": 1.07, "yellow": 1.2}   # spare circuit assemblers
SPREAD = {"purple": 130, "yellow": 130}   # most items per minute that one machine may put out
CELL = {A1: 3, A2: 5, A3: 5}   # assemblers in one circuit cell: cable, circuit, cable (, circuit, cable)


def groups(stage, part=8):
    """Shared machine groups for a stage. Big groups are cut into parts of at most `part` machines so they can sit on both sides of a belt."""
    CURRENT[0] = stage; asm, targets, _ = STAGES[stage]
    need, order = demand(targets, EXTERNAL | FLUIDS | EXTRA.get(stage, set()))
    out, count = [], {}
    for i in order:
        kind = CH if i in CHEMISTRY else KIND.get((stage, i), asm)
        rate = need[i] - (3 * need.get("electronic-circuit", 0) if i == "copper-cable" and "electronic-circuit" in order else 0)  # circuits have their own cable assemblers beside them
        if rate < 1e-6: continue
        rec = RECIPES[i]; each = rec["out"] * 60 * SPEED[kind] / rec["time"]
        n = max(1, math.ceil(rate * (CIRCUIT_SPARE.get(stage, 1) if i == "electronic-circuit" else 1) / each - 1e-6))   # circuits need some spare
        if stage in SPREAD: n = max(n, math.ceil(rate / SPREAD[stage] - 1e-6))   # fast recipes: more machines, so that one fast inserter empties each
        solid = {j: a for j, a in rec["in"].items() if j not in FLUIDS}
        fluid = len(solid) < len(rec["in"]) or i in FLUIDS
        if i == "electronic-circuit":
            cell = 3 if rate <= .9 * each else CELL[kind]; g = cell // 2
            for k in range(math.ceil(n / g)):
                f = min(1, rate / (math.ceil(n / g) * g * each) * 1.02)
                if stage == "yellow": f = max(f, .92)            # the cells that feed the processing units run flat out
                out.append(Group(f"circuits {k + 1}", i, kind, cell, {"iron-plate": g * each * f, "copper-plate": 1.5 * g * each * f}, i, 4 * cell - 1, g * each))
            count[i] = (math.ceil(n / g) * g, kind, rate / each); count["cable for circuits"] = (math.ceil(n / g) * (g + 1), kind, rate / each * 1.5)
            continue
        if i == "piercing-rounds-magazine": n = 3
        count[i] = (n, kind, rate / each)
        m = math.ceil(n / part)
        if stage in ("purple", "yellow"): m = max(m, math.ceil(rate / lane() - .01))   # one group fills one lane
        for k in range(m):
            c = n // m + (k < n % m); r = min(c * each, rate * c / n * 1.02)
            robot = i in LIMITED
            out.append(Group(i + (f" {k + 1}" if m > 1 else ""), i, kind, c, {j: a * r / rec["out"] for j, a in solid.items()},
                             None if robot or i in FLUIDS else i, 3 * c + (2 if robot else 0), c * each, fluid))
    if stage == "robots" and (stage, "roboport") not in KIND:  # one roboport assembler; its gears wait in a buffer chest
        out.append(Group("roboport", "roboport", A2, 1, {"iron-gear-wheel": 5, "steel-plate": 5, "advanced-circuit": 1}, None, 7, 0))
        count["roboport"] = (1, A2, 0)
    return out, count, need


def solve(stage, rows, seconds, seeds=8, procs=4):
    """Best layouts first."""
    import multiprocessing as mp
    gs, count, need = groups(stage)
    global _job
    def _job(a):
        s = anneal(lambda rnd: Layout(gs, EXTERNAL | EXTRA.get(stage, set()), STAGES[stage][2], a[0], rnd), seconds, a[1])
        return s.score(True)["total"], a[0], s.copy()
    with mp.get_context("fork").Pool(procs) as p:
        res = sorted(p.map(_job, [(R, k) for R in rows for k in range(seeds)], chunksize=1), key=lambda r: r[0])
    return gs, count, res


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "start"
    sec = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    rows = [int(r) for r in sys.argv[3].split(",")] if len(sys.argv) > 3 else {"start": [2, 3, 4], "blue": [4, 5, 6], "robots": [3, 4, 5, 6], "rocket": [4, 5, 6], "lds": [1, 2], "purple": [5, 6, 7], "yellow": [6, 7, 8]}[stage]
    gs, count, res = solve(stage, rows, sec)
    for k, (n, kind, exact) in count.items(): print(f"{k:28} {n:3} x {kind:22} needs {exact:.2f}")
    print(sum(c[0] for c in count.values()), "machines")
    out = []
    for total, R, st in res[:12]:
        s = Layout(gs, EXTERNAL | EXTRA.get(stage, set()), STAGES[stage][2], R, random.Random(0)); s.restore(st); f = s.score(True)
        print(R, total, "area", f["area"], "width", f["width"], "feeds", f["feeds"], "links", len(f["links"]), "broken rules", f["why"])
        out.append(dict(R=R, rows=st[0], side=[[i, j, v] for (i, j), v in st[1].items()], oside=list(st[2].items()), dir=st[3], total=total))
    json.dump(out, open(os.path.join(HERE, f"plan-{stage}.json"), "w"))
