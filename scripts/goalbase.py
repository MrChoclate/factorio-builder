#!/usr/bin/env python3
"""Goal-down optimiser: one whole base from the block library, placed, connected and scored.
  python3 scripts/goalbase.py [--seed 0] [--steps 3000] [--cols 3] [--gap 7] [--corr 18] [--out folder]"""
import json, math, os, pickle, random, sys, time
from collections import defaultdict
from blocks import *
from compose import *
from layout import *
import layout

MADE = {"iron-plate": 1, "copper-plate": 1, "stone-brick": .5}     # smelted next to the west edge: plates per ore
# key: (library block, stage). Everything the target needs apart from smelters, which plan() sizes to fit.
BLOCKS = {"mall": ("mall", 1), "rg": ("red-green", 1), "labs": ("labs", 1), "blue": ("blue", 2), "mil": ("military", 2), "oil1": ("oil", 2), "oil2": ("oil", 3), "pl1": ("plastic", 3), "pl2": ("plastic", 3),
          "lds1": ("lds", 3), "lds2": ("lds", 3), "pu1": ("processing", 3), "pu2": ("processing", 3), "frames": ("frames", 3), "yellow": ("yellow", 3), "modules": ("modules", 3), "furnaces": ("furnaces", 3),
          "rails1": ("rails", 3), "rails2": ("rails", 3), "purple1": ("purple", 3), "purple2": ("purple", 3)}


def pack(want, bins, new=None, tries=3000, seed=0, full=900):
    """Give every consumer one source. want: [(stage, rate, key)]; bins: [[stage, capacity, name]] that exist.
    new(stage, rate): cost of a source made to measure, for smelters. Returns [(bin, [consumers])] with the least cost."""
    rnd = random.Random(seed); best = None; want = sorted(want, key=lambda w: (w[0], -w[1]))
    for t in range(tries):
        B = [[st, cap, name, []] for st, cap, name in bins]; ok = True
        W = want if not t else sorted(want, key=lambda w: (w[0], -w[1] * rnd.uniform(.4, 1)))
        for st, r, k in W:
            fit = [b for b in B if b[0] <= st and b[1] - sum(x[1] for x in b[3]) >= r - .5]
            if fit and (not new or rnd.random() < .97): min(fit, key=lambda b: b[1] - sum(x[1] for x in b[3]) + (rnd.random() * 300 if t else 0))[3].append((st, r, k))
            elif new: B.append([st, max(full, r), None, [(st, r, k)]])
            else: ok = False; break
        if not ok: continue
        c = sum(new(sum(x[1] for x in b[3])) for b in B) if new else 0
        if best is None or c < best[0]: best = (c, B)
        if not new: break
    if not best: raise ValueError(f"cannot share {want} over {bins}")
    return best[1]


def plan(lib, blocks=BLOCKS, late=4, start=None):
    """Goal down: from the science blocks to plastic, steel, plates and ore. Returns (blocks with stage, links, smelters).
    late: from this stage on, plates and steel use steel furnaces, so half as many."""
    furnace = lambda item, st: "steel-furnace" if st >= late and item != "stone-brick" else "stone-furnace"      # one inserter is too slow for bricks in a steel furnace
    B = {k: (lib[n], st) for k, (n, st) in blocks.items()}; links, wall = [], []
    def wants(item): return [(max(st, 3 if b.name == "labs" and j in ("production-science-pack", "utility-science-pack") else 2 if b.name == "labs" and j != "red+green" else st), r, (k, j)) for k, (b, st) in B.items() for j, (t, d, r) in b.ins.items() if j.split("#")[0] == item]
    def serve(item, bins, new=None):
        got = pack(wants(item), bins, new)
        return got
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
        else: w = wants(j)
        for st, cap, name, us in pack(w, bins): links += [(j, *name, k, r, jj) for _, r, (k, jj) in us]
    # steel: one stack of columns; two of them are joined for a group of users that needs more than one column makes
    size = lambda rate, st=0: 6 * math.ceil(1.05 * rate / (90 if st >= late else 45) - .01); steel = []
    half = lambda rate: [rate] if rate <= 171.5 else [rate / 2] * 2
    for i, (st, _, _, us) in enumerate(pack(wants("steel-plate"), [], lambda rate: sum(size(r) + 1 for r in half(rate)) + 4 * (rate > 171.5), full=343)):
        rate = sum(u[1] for u in us); src = []
        for r in half(rate):
            k = f"steel{len(steel)}"; steel.append((k, smelter_block("steel-plate", size(r, st), furnace("steel-plate", st)), st)); B[k] = (steel[-1][1], st); src.append((k, steel[-1][1].outs["out"][2]["steel-plate"]))
        out = src[0][0]
        if len(src) > 1:
            out = f"hub steel{i}"; B[out] = (hub("steel-plate", 2, [r for _, r in src]), st); links += [("steel-plate", k, "out", out, r, f"steel-plate#{n}") for n, (k, r) in enumerate(src)]
        links += [("steel-plate", out, "out", c, r, j) for _, r, (c, j) in us]
    steel.sort(key=lambda q: (q[2], q[0]))
    # plates and bricks: columns made to measure; a full belt keeps 5 % free, because machines at full speed ask for a bit more than the plan
    for item, y in MADE.items():
        size = lambda rate, st=0: 6 * math.ceil(min(900 * y, 1.05 * rate) / (37.5 * 6 * y * (2 if "steel" in furnace(item, st) else 1)) - .01)
        for i, (st, _, _, us) in enumerate(pack([w for w in wants(item) if not w[2][1].startswith("#")], [], lambda rate: size(rate) + 2, full=850 * y)):
            k = f"{item}{i}"; b = smelter_block(item, size(sum(u[1] for u in us), st), furnace(item, st), True); wall.append((k, b, st)); B[k] = (b, st)
            links += [(item, k, "out", c, r, j) for _, r, (c, j) in us]
    # coal and stone that do not go to the west wall come from the north
    coal = Item([]) if 0 else None
    return B, links, wall, steel


def build_base(lib, seed=0, steps=3000, cols=3, gap=7, corr=18, log=print, blocks=BLOCKS, late=4, start=None):
    t = time.time(); B, links, wall, steel = plan(lib, blocks, late); wall.sort(key=lambda w: w[2])
    one = lambda k: Item([(k, B[k][0], 0, 0, B[k][1])])
    S = stack(steel); head = S.parts[-1]; B[head[0]] = (head[1], head[4])
    done = {w[0] for w in wall} | {s[0] for s in steel} | {"labs", head[0]}
    items = [S] + [one(k) for k in B if k not in done] + [Item([("labs", lib["labs"], 0, 0, 1), ("labs+", lib["labs+"], 15, 0, 1)])]
    raws = []
    for j in ("coal", "stone"):
        w = [(st, r, (k, i)) for k, (b, st) in B.items() for i, (_, _, r) in b.ins.items() if i == j]
        for i, (st, _, _, us) in enumerate(pack(w, [], lambda r: 1 if r <= 900 else 1e6)):
            raws.append((f"raw {j}{i}", lib["raw:" + j], st)); links += [(j, f"raw {j}{i}", "out", c, r, jj) for _, r, (c, jj) in us]
    def raw(site):
        s = dict(site); y = min(y + b.box[1] for b, x, y, _ in site.values()) - 22; x0 = max(x + b.box[2] for k, (b, x, _, _) in site.items() if k.startswith("iron-plate")) + 6
        for i, (k, b, st) in enumerate(raws): s[k] = (b, x0 + 5 * i, y, st)
        return s
    log(f"{len(wall)} plate columns with {sum(round(48 * w[1].bp_size) for w in wall)} furnaces, {len(steel)} of steel with {sum(round(48 * w[1].bp_size) for w in steel)}")
    fixed = [stack(wall[0::2], True), stack(wall[1::2], True)]
    c, columns, gaps, corrs = place(fixed, items, cols, seed, steps, gap, corr, raw, links, start); site = raw(put(columns, gaps, corrs))
    log(f"placed, cost {c:.0f}, {time.time() - t:.1f} s:", [[i.parts[0][0] for i in col] for col in columns])
    top = min(y + b.box[1] for b, x, y, _ in site.values()); ox = site["oil1"][1] + 34
    b = compose(site, links, wells=[("crude", (ox, top), N), ("water", (ox + 3, top), N)], log=log)
    b.site, b.links, b.cost, b.columns = site, links, c, [[i.parts[0][0] for i in col] for col in columns]; log(f"composed {time.time() - t:.1f} s, {len(b.ents)} pieces, box {getattr(b, 'box', None)}", "FAILED " + str(b.bad)[:300] if b.bad else "all connected")
    return b


def finish(b, n=3):
    """Power, then one blueprint per stage; each contains the stages before it."""
    power(b, n)
    return [b.stage(k, f"Goal-down base {k}") for k in range(1, n + 1)]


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
    sup = supplied(b); S.trace = lambda g, e, w=None: flow.trace(g, e, w, sup)
    try: loaded = [S.load(g, s.obj()["blueprint"]) for s in stages]
    finally: S.trace = flow.trace
    return S.score(g, loaded, rate, True, False, policies=policies or S.POLICIES), loaded


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: type(d)(a[a.index(n) + 1]) if n in a else d
    b = build_base(library(), opt("--seed", 0), opt("--steps", 3000), opt("--cols", 3), opt("--gap", 7), opt("--corr", 18), late=opt("--late", 4))
    out = opt("--out", "")
    if out: os.makedirs(out, exist_ok=True); pickle.dump(b, open(os.path.join(out, "base.pkl"), "wb"))
    if not b.bad:
        import score as S
        t = time.time(); st = finish(b); print("power", round(time.time() - t, 1), [len(x.ents) for x in st]); g = S.Game(); r, _ = rate_base(g, b, st); print(S.report(r, 60)); print(round(time.time() - t, 1), "s")
        if out:
            for i, x in enumerate(st): open(os.path.join(out, f"goal-{i + 1}.txt"), "w").write(encode(x.obj()) + "\n")
