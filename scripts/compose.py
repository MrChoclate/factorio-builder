"""Goal-down optimiser, step 4: put finished blocks on the map and join them with belts and pipes.

A site is a list of blocks with a position and a stage. Producers are assigned to consumers (at most one belt each, a
consumer may draw on two), splitters hand out the branches, and beltroute.c draws all belts at once.
"""
import ctypes, math, os, subprocess, tempfile
from collections import defaultdict
from bplib import *

HERE = os.path.dirname(os.path.abspath(__file__))
BELT = 880          # items a minute to plan on one yellow belt (the limit is 900)
DIRS = [N, E, S, W]


def _lib():
    so = os.path.join(tempfile.gettempdir(), "beltroute-%d.so" % int(os.path.getmtime(os.path.join(HERE, "beltroute.c"))))
    if not os.path.exists(so):
        tmp = so + ".%d" % os.getpid(); subprocess.check_call(["cc", "-O2", "-w", "-shared", "-fPIC", "-o", tmp, os.path.join(HERE, "beltroute.c")]); os.replace(tmp, so)
    return ctypes.CDLL(so)


def route_belts(b, nets, box, iters=60):
    """nets: (start tile, heading in, goal tile, heading out, stage). Adds the belts, or returns the place that stays blocked."""
    x0, y0, x1, y1 = box; w, h = x1 - x0 + 1, y1 - y0 + 1; at = lambda t: (t[1] - y0) * w + t[0] - x0
    block, under, own = bytearray(w * h), bytearray(w * h), (ctypes.c_int * (w * h))()
    ins = lambda t: x0 <= t[0] <= x1 and y0 <= t[1] <= y1
    for t in list(b.tile) + list(b.keepout) + list(b._fronts()):
        if ins(t): block[at(t)] = 1
    for ax, p, q in b.bsegs:
        for x in range(p[0], q[0] + 1):
            for y in range(p[1], q[1] + 1):
                if ins((x, y)): under[at((x, y))] |= 1 if ax else 2
    flat = []
    for k, (s, di, g, do, _) in enumerate(nets):
        for t in (s, g):
            assert t not in b.tile, ("net end is taken", nets[k], b.tile[t]["name"])
            assert own[at(t)] in (0, k + 1), ("two nets share an end", nets[k], nets[own[at(t)] - 1])
            block[at(t)] = 0; own[at(t)] = k + 1
        flat += [s[0] - x0, s[1] - y0, DIRS.index(di), g[0] - x0, g[1] - y0, DIRS.index(do)]
    K = len(nets); cap = 3 * 4000 * K; out, ln, bad = (ctypes.c_int * cap)(), (ctypes.c_int * K)(), (ctypes.c_int * 2)()
    r = _lib().route(w, h, bytes(block), bytes(under), own, K, (ctypes.c_int * len(flat))(*flat), iters, out, ln, cap, bad)
    if r: return dict(net=nets[bad[0]], left=r, at=(bad[1] % w + x0, bad[1] // w + y0))
    i = 0; tl = lambda v: (v % w + x0, v // w + y0)
    for k in range(K):
        b.tag = nets[k][4]
        for _ in range(ln[k]):
            t, d, u = out[i:i + 3]; i += 3; d = DIRS[d]
            if u < 0: b.add("transport-belt", *tl(t), d)
            else:
                b.add("underground-belt", *tl(t), d, type="input"); b.add("underground-belt", *tl(u), d, type="output")
                b.bsegs.append((d in (E, W), min(tl(t), tl(u)), max(tl(t), tl(u))))
    return None


class Block:
    """bp with its connections. ins: {item: (tile where the net ends, heading, items a minute)}.
    outs: {name: (first tile of the net, heading, {item: items a minute})}. pipes: {fluid: [(tile, side it opens to)]}."""
    def __init__(s, name, bp, ins=None, outs=None, pipes=None, side=None):
        s.name, s.bp, s.ins, s.outs, s.pipes, s.west = name, bp, ins or {}, outs or {}, pipes or {}, []   # west: (item, tile) that the map edge supplies
        xs, ys = [t[0] for t in bp.tile], [t[1] for t in bp.tile]
        s.box = (min(xs), min(ys), max(xs), max(ys))

    w = property(lambda s: s.box[2] - s.box[0] + 1)
    h = property(lambda s: s.box[3] - s.box[1] + 1)


def assign(site, cap=BELT):
    """[(item, producer, output, consumer, rate)]: every consumer gets its rate, from the nearest producers that have some left.
    Big consumers choose first; a consumer is split over two producers only when no single one can serve it."""
    made = defaultdict(dict); links = []
    for k, (bl, x, y, st) in site.items():
        for o, (t, d, items) in bl.outs.items():
            for j, r in items.items(): made[j][k, o] = [min(r, cap), x + t[0], y + t[1], st]
    want = sorted(((-r, k, j, x + t[0], y + t[1], st) for k, (bl, x, y, st) in site.items() for j, (t, d, r) in bl.ins.items()))
    for r, k, j, x, y, st in want:
        r = -r
        P = [(q, v) for q, v in made[j].items() if v[0] > .5]
        far = lambda v: abs(v[1] - x) + abs(v[2] - y) + (1000 if v[3] > st else 0)
        one = [p for p in P if p[1][0] >= r - .5]
        if one: q, v = min(one, key=lambda p: (far(p[1]), p[0])); v[0] -= r; links.append((j, *q, k, r)); continue
        two = min(((far(a[1]) + far(c[1]), a, c) for a in P for c in P if a[0] < c[0] and a[1][0] + c[1][0] >= r - 1), key=lambda z: z[0], default=None)
        if not two: raise ValueError(f"not enough {j} for {k}: wants {r:.0f}, left {[round(p[1][0]) for p in P]}")
        a, c = sorted(two[1:], key=lambda p: p[1][0])            # empty the smaller one
        n = min(a[1][0], r); a[1][0] -= n; c[1][0] -= r - n; links += [(j, *a[0], k, n), (j, *c[0], k, r - n)]
    return links


def compose(site, links, label="Goal-down base", margin=14, iters=80, pipe_order=None, wells=(), log=lambda *a: None):
    """site: {key: (Block, x, y, stage)}. Returns the blueprint with every piece tagged by stage."""
    b = BP(label, ["automation-science-pack", "chemical-science-pack"], ""); b.tag = 1
    for k, (bl, x, y, st) in site.items(): b.tag = st; b.paste(bl.bp, x, y, k)
    b.nets, b.ports, nets = {}, {}, []
    users = defaultdict(list); feeds = defaultdict(list)
    for j, p, o, c, r in links: users[p, o].append((j, c, r)); feeds[c, j].append((p, o, r))
    start = {}
    for (p, o), us in users.items():                             # splitter chain behind every output
        bl, x, y, st = site[p]; (tx, ty), d, _ = bl.outs[o]; tx += x; ty += y
        (dx, dy), (sx, sy) = VEC[d], ((0, 1) if d in (E, W) else (1, 0)); b.tag = st      # s: across the belt
        us.sort(key=lambda u: (site[u[1]][3], len(feeds[u[1], u[0]]) > 1, site[u[1]][2]))
        n = len(us)
        for i, (j, c, r) in enumerate(us):
            if i == n - 1: start[p, o, c, j] = ((tx, ty), d); break
            up = i % 2 == 0                                      # branches leave on alternating sides
            b.splitter(tx - sx * up, ty - sy * up, d); pass
            if len(feeds[c, j]) == 1 and len(feeds[us[-1][1], us[-1][0]]) > 1: b.ents[-1]["output_priority"] = "left" if up == (d in (E, N)) else "right"
            tx += dx; ty += dy; m = -1 if up else 1; start[p, o, c, j] = ((tx + sx * m, ty + sy * m), d)
            b.add("transport-belt", tx, ty, d); tx += dx; ty += dy
    for (c, j), fs in feeds.items():
        bl, x, y, st = site[c]; (tx, ty), d, _ = bl.ins[j]; tx += x; ty += y; goals = [((tx, ty), d)]
        if len(fs) == 2:                                         # two sources meet in a splitter in front of the input
            b.tag = st; dx, dy = VEC[d]
            if d in (E, W): b.add("transport-belt", tx, ty, d); b.splitter(tx - dx, ty, d); goals = [((tx - 2 * dx, ty), d), ((tx - 2 * dx, ty + 1), d)]
            else: b.add("transport-belt", tx, ty, d); b.splitter(tx, ty - dy, d); goals = [((tx, ty - 2 * dy), d), ((tx + 1, ty - 2 * dy), d)]
            fs = sorted(fs, key=lambda f: start[f[0], f[1], c, j][0][1])
        for (p, o, r), (g, gd) in zip(fs, goals):
            s, sd = start[p, o, c, j]; nets.append((s, sd, g, gd, max(st, site[p][3])))
    xs, ys = [t[0] for t in b.tile], [t[1] for t in b.tile]
    box = (min(xs) - 3, min(ys) - margin, max(xs) + margin, max(ys) + margin)
    # pipes first; belts pass under them. Tiles in front of belt ends stay free.
    pn = defaultdict(list)
    for k, (bl, x, y, st) in site.items():
        for f, ts in bl.pipes.items():
            for t, o in ts: pn[f].append(((x + t[0], y + t[1]), o, st))
    for f, t, o in wells: pn[f].insert(0, (t, o, min(q[2] for q in pn[f])))
    b.pipes = {t: ({"lubricant": "lubricant", "acid": "acid"}.get(str(n).split(":")[-1], n), o) for t, (n, o) in b.pipes.items()}
    ends = {(n[a][0] + s * VEC[n[a + 1]][0] * i, n[a][1] + s * VEC[n[a + 1]][1] * i) for n in nets for a, s in ((0, 1), (2, -1)) for i in range(3)}
    hold = {t for t in ends if t not in b.tile}
    for t in hold: b.tile[t] = {"name": "reserved for a belt"}
    b.bad = None
    if pn:
        for f, ts in pn.items():
            for t, o, st in ts: b.port(t, o, f)
            b.tag = min(st for *_, st in ts)
        order = pipe_order or sorted(pn, key=lambda f: len(pn[f]))
        for f in order:
            b.tag = min(st for *_, st in pn[f])
            if b.route([f], pad=(6, 6, 6, 6)) is None: b.bad = ("pipes", b.fail); break
    for t in hold: del b.tile[t]
    if b.bad: return b
    log(len(nets), "belts to draw")
    r = route_belts(b, nets, box, iters)
    if r: b.bad = ("belts", r); return b
    b.tag = max(v[3] for v in site.values()); b.nroute = len(nets); b.box = box
    return b


def power(b, stages):
    for k in range(1, stages + 1): b.tag = k; b.link(only=lambda e: e["_s"] <= k)
    b.tag = None; b.powered = True
