#!/usr/bin/env python3
"""Goal-down optimiser, steps 1 and 2: what to build, and in which order.

  python3 scripts/goaldown.py [--rate 60] [--evals 2000] [--seeds 4] [--procs 4] [--out plan.json]

Step 1, need(): the cheapest whole number of machines for the target, exactly. Each recipe is made in one place, so the
problem splits into one small choice per recipe, and the best mix of machine types is found by trying all of them.
Step 2, improve(): a plan is a list of stages, each a set of machines. The score names what orders waited for in every
stage; the search builds more of that earlier, scores again and keeps what is better. Runs are bounded by a number of
scores, not by time, so the same seed always gives the same plan.
"""
import json, math, multiprocessing as mp, os, random, sys, time
from collections import Counter, defaultdict
from score import *

A1, A2, CH = "assembling-machine-1", "assembling-machine-2", "chemical-plant"
# belts, inserters and so on per machine, measured on the published blocks (whole blocks divided by their machines)
PIECES = {
    "smelt": {"transport-belt": 4.5, "inserter": 2, "small-electric-pole": .5, "splitter": .08, "underground-belt": .2},
    "lab": {"transport-belt": 1.5, "inserter": 1, "long-handed-inserter": .33, "small-electric-pole": .6},
    "oil": {"transport-belt": 5, "inserter": .3, "long-handed-inserter": .4, "fast-inserter": .15, "pipe": 7, "pipe-to-ground": 4, "medium-electric-pole": .6, "storage-tank": .1},
    "mall": {"transport-belt": 12, "inserter": 2.1, "long-handed-inserter": .9, "iron-chest": .8, "small-electric-pole": 1.5},
    "asm": {"transport-belt": 17, "inserter": 2, "long-handed-inserter": .8, "fast-inserter": .1, "splitter": .15, "underground-belt": .8, "small-electric-pole": 1.0}}
PLACE = {"smelt": (60., 1.2), "lab": (60., 1.5), "oil": (70., 3.), "mall": (5., 2.), "asm": (50., 2.)}      # distance from the mall, steps per machine
OILY = {"refinery", "heavy-oil-cracking", "light-oil-cracking", "plastic-bar", "sulfur", "sulfuric-acid", "battery", "lubricant", "solid-fuel-from-light-oil"}
BUILDINGS = ["transport-belt", "inserter", "long-handed-inserter", "fast-inserter", "underground-belt", "splitter", "assembling-machine-1", "assembling-machine-2", "stone-furnace", "steel-furnace",
             "electric-mining-drill", "steam-engine", "boiler", "pipe", "pipe-to-ground", "small-electric-pole", "medium-electric-pole", "lab", "chemical-plant", "oil-refinery", "pumpjack", "iron-stick"]


def kind(grp):
    return "smelt" if grp == "smelt" else "lab" if grp == "lab" else "oil" if grp in OILY else "mall" if grp in BUILDINGS and grp not in ("transport-belt", "inserter", "pipe", "iron-stick") else "asm"


def choices(g, grp):
    if grp == "smelt": return ["stone-furnace", "steel-furnace"]
    if grp == "lab": return ["lab"]
    if grp == "refinery": return ["oil-refinery"]
    cat = g.R[grp]["cat"]
    if any("chemistry" in c for c in cat): return [CH]
    fluid = any(i in ("lubricant", "sulfuric-acid", "water") or i in OIL for i in g.R[grp]["i"])
    return [A2] if fluid else [A1, A2]


def cost(g, name, years=2.0):
    """Machine-seconds of raw work in one building with its pieces and its share of miners and boilers."""
    v = g.flat(name); kw = g.M[name]["kw"]
    raw = lambda v: sum(n for r, n in v.items() if r in SOLID)
    power = kw / BOILER_KW * (raw(g.flat("boiler")) + 2 * raw(g.flat("steam-engine")) + .9 * raw(g.flat("electric-mining-drill")))
    return raw(v) + power


def need(g, rate, labs=30):
    """{group: {machine: count}} for the target at the lowest cost, exactly."""
    s = Sim(g, [], rate, PARAMS, True, (.5, .1, 1, 3))
    out = {}
    for grp, w in s.loads(s.target).items():
        if grp == "mine": continue
        ms = choices(g, grp); best = None
        top = math.ceil(w / g.M[ms[-1]]["speed"] - 1e-6)
        for b in range(top + 1):                                 # b of the fastest machine, the slower one fills the rest
            left = w - b * g.M[ms[-1]]["speed"]
            a = max(0, math.ceil(left / g.M[ms[0]]["speed"] - 1e-6))
            if len(ms) == 1 and a: continue
            c = b * cost(g, ms[-1]) + a * cost(g, ms[0]) + (a + b) * 60      # 60: belts, inserters and poles that come with a machine
            if best is None or c < best[0]: best = (c, {m: n for m, n in ((ms[0], a), (ms[-1], b)) if n})
        out[grp] = best[1]
    out["lab"] = {"lab": labs}
    return out


def stage(g, items, label):
    """A stage for the simulator from {(machine, group): count}."""
    build, extra = [], Counter()
    for (m, grp), n in sorted(items.items()):
        k = kind(grp); d, step = PLACE[k]
        build.append([m, grp, n, float(g.M[m]["speed"]), d, step])
        for i, c in PIECES[k].items(): extra[i] += c * n
    return dict(label=label, build=build, convert=[], extra=dict(extra), advanced=any(grp == "refinery" for _, grp in items))


def evaluate(g, plan, rate=60, policies=None, placing=True):
    st = [stage(g, s, f"stage {i + 1}") for i, s in enumerate(plan) if s]
    runs = [Sim(g, st, rate, PARAMS, placing, p).run() for p in (policies or POLICIES)]
    return min(runs, key=lambda r: (r["score"], r["base"], r["silo"]))


def first_plan(g, rate):
    """Everything the target needs, in five stages by science, plus one assembler for every building."""
    want = need(g, rate); plan = [Counter() for _ in range(5)]
    order = [["automation-science-pack", "logistic-science-pack"], ["chemical-science-pack"], ["military-science-pack"], ["production-science-pack", "utility-science-pack"]]
    s = Sim(g, [], rate, PARAMS, True, (.5, .1, 1, 3)); cum, prev = Counter(), {}
    for b in BUILDINGS: plan[0][A1, b] += 1
    plan[0]["lab", "lab"] = want["lab"]["lab"]
    done = Counter()
    for k, packs in enumerate(order):
        cum.update({p: rate / 60 for p in packs}); w = s.loads(g.vector(cum))
        for grp, ms in want.items():
            if grp == "lab": continue
            total = sum(n * g.M[m]["speed"] for m, n in ms.items()); share = 1 if k == 3 else min(1, w.get(grp, 0) / total)
            for m, n in ms.items():
                c = math.ceil(n * share - 1e-6) - done[m, grp]
                if c > 0: plan[k + 1 if k else 0][m, grp] += c; done[m, grp] += c
    return plan


def key(r):
    """Reached the target? Then time. Otherwise something to climb."""
    return r["score"] if r["score"] < math.inf else 1e6 + sum(1 - v for v in r["missing"].values()) * 1e4


def propose(rnd, g, plan, r, floor):
    """One change to the plan, mostly led by what the score says orders waited for."""
    p = [Counter(s) for s in plan]; n = len(p); u = rnd.random()
    def move(i, j, q, c):
        c = min(c, p[i][q])
        if c <= 0 or i == j: return False
        p[i][q] -= c; p[j][q] += c
        if not p[i][q]: del p[i][q]
        return True
    if u < .55:                                                    # the bottleneck: get it earlier, or more of it
        k = rnd.choices(range(len(r["stages"])), [max(1, (s["end"] or 0) - (s["start"] or 0)) for s in r["stages"]])[0]
        lim = [(a, c) for a, c in r["stages"][k]["limits"] + [(a, c * .5) for a, c in r["research_limits"]] if c > 0]
        a = rnd.choices([x[0] for x in lim], [x[1] for x in lim])[0]
        if a in ("walking and placing",): # put off what is not needed yet
            q = rnd.choice(sorted(p[k])) if k < n and p[k] else None
            if q and k + 1 < n: move(k, k + 1, q, rnd.choice([1, 2, 5, p[k][q]]))
            return p
        if a == "hand": a = rnd.choice(["iron-gear-wheel", "transport-belt", "inserter", "electronic-circuit", "copper-cable", "automation-science-pack"] + BUILDINGS)
        if a in ("mine",): a = "smelt"
        j = min(n - 1, max(0, k - rnd.choice([0, 0, 1])))
        src = [(i, q) for i in range(j + 1, n) for q in sorted(p[i]) if q[1] == a]
        if src and rnd.random() < .75:
            i, q = rnd.choice(src); move(i, j, q, max(1, round(p[i][q] * rnd.choice([.1, .25, .5, 1]))))
        else:
            try: m = rnd.choice(choices(g, a))
            except KeyError: return p
            p[j][m, a] += max(1, round(rnd.choice([.1, .3]) * sum(c for s in p for (mm, gg), c in s.items() if gg == a)))
    elif u < .8:                                                   # any move between stages
        i = rnd.choice([i for i in range(n) if p[i]]); q = rnd.choice(sorted(p[i]))
        move(i, min(n - 1, max(0, i + rnd.choice([-1, 1]))), q, max(1, round(p[i][q] * rnd.choice([.1, .25, .5, 1]))))
    elif u < .9:                                                   # drop what is more than the target needs
        i = rnd.choice([i for i in range(n) if p[i]]); q = rnd.choice(sorted(p[i])); c = rnd.choice([1, 2, p[i][q]]); c = min(c, p[i][q])
        have = sum(x * g.M[m]["speed"] for s in p for (m, gg), x in s.items() if gg == q[1])
        if have - c * g.M[q[0]]["speed"] >= floor.get(q[1], 0) - 1e-6:
            p[i][q] -= c
            if not p[i][q]: del p[i][q]
    elif u < .96:                                                  # a whole recipe one stage earlier or later
        i = rnd.choice([i for i in range(n) if p[i]]); a = rnd.choice(sorted(p[i]))[1]; j = min(n - 1, max(0, i + rnd.choice([-1, 1])))
        for q in [q for q in sorted(p[i]) if q[1] == a]: move(i, j, q, p[i][q])
    else:                                                          # other machine type, same speed
        i = rnd.choice([i for i in range(n) if p[i]]); q = rnd.choice(sorted(p[i])); o = [m for m in choices(g, q[1]) if m != q[0]]
        if o:
            c = p[i].pop(q); p[i][o[0], q[1]] += math.ceil(c * g.M[q[0]]["speed"] / g.M[o[0]]["speed"] - 1e-6)
    return p


def improve(g, plan, rate, evals, seed, log=None):
    rnd = random.Random(seed); s = Sim(g, [], rate, PARAMS, True, (.5, .1, 1, 3)); floor = dict(s.loads(s.target)); floor["lab"] = 30.0
    pol = POLICIES[seed % len(POLICIES)]
    r = evaluate(g, plan, rate, [pol]); cur = best = (key(r), plan, r, pol); used = 1
    while used < evals:
        q = propose(rnd, g, cur[1], cur[2], floor) if rnd.random() < .97 else cur[1]
        pol2 = cur[3] if q is not cur[1] else rnd.choice(POLICIES)
        if q == cur[1] and pol2 == cur[3]: continue
        x = evaluate(g, q, rate, [pol2]); used += 1; T = 60 * (1 - used / evals) + 1e-9
        if key(x) <= cur[0] or rnd.random() < math.exp((cur[0] - key(x)) / T):
            cur = (key(x), q, x, pol2)
            if cur[0] < best[0]:
                best = cur
                if log and used % 1 == 0: log(used, best[0])
    return best


def _job(a):
    g = Game(); return improve(g, a[0], a[1], a[2], a[3])


def main(a):
    opt = lambda n, d: type(d)(a[a.index(n) + 1]) if n in a else d
    rate, evals, seeds, procs = opt("--rate", 60.), opt("--evals", 2000), opt("--seeds", 4), opt("--procs", 4)
    g = Game(); plan = first_plan(g, rate); t0 = time.time()
    r = evaluate(g, plan, rate); print(report(r, rate)); print(sum(sum(s.values()) for s in plan), "machines\n")
    with mp.get_context("fork").Pool(procs) as p: res = p.map(_job, [(plan, rate, evals, k) for k in range(seeds)], chunksize=1)
    print("seeds:", ", ".join(hm(x[0]) for x in res), f"  {evals} scores each, {time.time() - t0:.0f} s")
    k, plan, r, pol = min(res, key=lambda x: x[0])
    print(report(r, rate)); print(pol)
    for i, s in enumerate(plan): print(f"stage {i + 1}:", ", ".join(f"{c}x {q[1]}{'' if q[0] != A2 else ' (2)'}" for q, c in sorted(s.items(), key=lambda x: -x[1])))
    if "--out" in a: json.dump(dict(rate=rate, score=k, policy=pol, stages=[[[*q, c] for q, c in sorted(s.items())] for s in plan]), open(a[a.index("--out") + 1], "w"), indent=0)


if __name__ == "__main__": main(sys.argv[1:])
