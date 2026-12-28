"""Goal-down optimiser, step 4: put finished blocks on the map and join them with belts and pipes.

A site is a list of blocks with a position and a stage. Every input has one producer (see plan() in goalbase.py), splitters hand out the branches, and beltroute.c draws all belts at once.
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
    b.net_of = {}                                             # entity number: the net it belongs to
    i = 0; tl = lambda v: (v % w + x0, v // w + y0)
    for k in range(K):
        b.tag = nets[k][4]; n0 = len(b.ents)
        for _ in range(ln[k]):
            t, d, u = out[i:i + 3]; i += 3; d = DIRS[d]
            if u < 0: b.add("transport-belt", *tl(t), d)
            else:
                b.add("underground-belt", *tl(t), d, type="input"); b.add("underground-belt", *tl(u), d, type="output")
                b.bsegs.append((d in (E, W), min(tl(t), tl(u)), max(tl(t), tl(u))))
        for e in b.ents[n0:]: b.net_of[e["entity_number"]] = k
    return None


def route_pipes(b, net, box, weight=1.6, when=None):
    """Join all ports of one fluid. Like bplib.route, but aims at the next port, which matters on a map-sized area.
    when: {tile: stage}; the ports of early stages are joined first, so that later stages only add pipes."""
    x0, y0, x1, y1 = box; keep = {}
    for n, ts in b.nets.items():
        for t, into in ts:
            keep.setdefault(t, set()).add(n); out = (t[0] + VEC[into][0], t[1] + VEC[into][1])
            if out not in b.tile: keep.setdefault(out, set()).add(n + " outside")
            for k in range(1, 4):                                 # the way to a port stays free for its own fluid
                q = (t[0] - k * VEC[into][0], t[1] - k * VEC[into][1])
                if q not in b.tile and q not in b.pipes: keep.setdefault(q, set()).add(n)
    terms = list(b.nets[net]); when = when or {}; terms.sort(key=lambda t: when.get(t[0], 0)); t0, _ = terms.pop(0); b.tag = when.get(t0, b.tag)
    if not b._put(net, t0, set(VEC), keep): return False
    joined = {t0}; H = .34 * weight
    while terms:
        k = min(range(len(terms)), key=lambda i: (when.get(terms[i][0], 0), min(abs(terms[i][0][0] - q[0]) + abs(terms[i][0][1] - q[1]) for q in joined))); goal, into = terms.pop(k); b.tag = when.get(goal, b.tag)
        h = lambda t: H * (abs(t[0] - goal[0]) + abs(t[1] - goal[1])); others = {t for t, _ in terms}
        pq, G, par, c, end = [], {}, {}, 0, None
        for t in joined:
            if len(b.pipes[t][1]) == 4: G["P", t, 0] = 0; par["P", t, 0] = None; heapq.heappush(pq, (h(t), c, 0, ("P", t, 0))); c += 1
        done = set()
        while pq:
            _, _, g, s = heapq.heappop(pq)
            if s in done: continue
            done.add(s); t = s[1]; mine = set(); p = (s, None)
            for _ in range(8):                                    # a path must not use its own last tiles again
                if not p: break
                mine.add(p[0][1]); mine |= set(p[1][:2]) if p[1] else set(); p = par[p[0]]
            if t == goal and (s[0] == "P" or s[2] == into): end = s; break
            for d in (VEC if s[0] == "P" else (s[2],)):
                v = VEC[d]; a = (t[0] + v[0], t[1] + v[1])
                if not (x0 <= a[0] <= x1 and y0 <= a[1] <= y1) or a in others or a in mine: continue
                q = ("P", a, 0)
                if q not in done and g + 1 < G.get(q, 1e9) and b._ok(a, set(VEC), net, keep):
                    G[q] = g + 1; par[q] = (s, None); c += 1; heapq.heappush(pq, (g + 1 + h(a), c, g + 1, q))
                if a == goal or not b._ok(a, {OPP[d]}, net, keep): continue
                for j in range(10, 1, -1):
                    u = (a[0] + v[0] * j, a[1] + v[1] * j); q = ("U", u, d); g2 = g + 3 + j * .05
                    if q in done or g2 >= G.get(q, 1e9) or u in others or u in mine or (u == goal and d != into) or not (x0 <= u[0] <= x1 and y0 <= u[1] <= y1): continue
                    if b._ok(u, {d}, net, keep) and b._ug_ok(a, u, d):
                        G[q] = g2; par[q] = (s, (a, u, d)); c += 1; heapq.heappush(pq, (g2 + h(u), c, g2, q))
        if end is None: b.fail = (net, goal); return False
        while end:
            p = par[end]; joined.add(end[1])
            if p and p[1]:
                a, u, d = p[1]
                if not (b._put(net, a, {OPP[d]}, keep) and b._put(net, u, {d}, keep)): return False
                b.segs.append((d in (E, W), min(a, u), max(a, u)))
            elif end[1] not in b.pipes and not b._put(net, end[1], set(VEC), keep): return False
            end = p[0] if p else None
    return True


class Block:
    """bp with its connections. ins: {item: (tile where the net ends, heading, items a minute)}.
    outs: {name: (first tile of the net, heading, {item: items a minute})}. pipes: {fluid: [(tile, side it opens to)]}."""
    def __init__(s, name, bp, ins=None, outs=None, pipes=None, side=None):
        s.name, s.bp, s.ins, s.outs, s.pipes, s.west = name, bp, ins or {}, outs or {}, pipes or {}, []   # west: (item, tile) that the map edge supplies
        xs, ys = [t[0] for t in bp.tile], [t[1] for t in bp.tile]
        s.box = (min(xs), min(ys), max(xs), max(ys))

    w = property(lambda s: s.box[2] - s.box[0] + 1)
    h = property(lambda s: s.box[3] - s.box[1] + 1)


def compose(site, links, label="Goal-down base", margin=14, iters=80, pipe_order=None, wells=(), box=None, log=lambda *a: None):
    """site: {key: (Block, x, y, stage)}. Returns the blueprint with every piece tagged by stage."""
    b = BP(label, ["automation-science-pack", "chemical-science-pack"], ""); b.tag = 1
    own = {}
    for k, (bl, x, y, st) in site.items(): b.tag = st; n0 = len(b.ents); b.paste(bl.bp, x, y, k); own.update({i: k for i in range(n0 + 1, len(b.ents) + 1)})
    for bl, x, y, _ in site.values(): b.keepout |= {(x + t[0], y + t[1]) for t in getattr(bl.bp, "room", ())}
    b.nets, b.ports, nets, b.net_users, b.net_rate, b.trunk = {}, {}, [], [], [], {}; b.part = own      # part: entity number: key of the block it belongs to
    def mine(k): b.part.update({i: k for i in range(b_n[0] + 1, len(b.ents) + 1)}); b_n[0] = len(b.ents)
    b_n = [len(b.ents)]
    users = defaultdict(list); feeds = defaultdict(list)
    for _, p, o, c, r, j in links: users[p, o].append((j, c, r)); feeds[c, j].append((p, o, r))
    start = {}; busy = set()                                    # tiles in front of inputs and outputs, which splitters must leave free
    for k, (bl, x, y, _) in site.items():
        for (t, d, _) in bl.ins.values(): busy |= {(x + t[0] - VEC[d][0] * i, y + t[1] - VEC[d][1] * i) for i in range(4)}
        for (t, d, _) in bl.outs.values(): busy |= {(x + t[0] + VEC[d][0] * i, y + t[1] + VEC[d][1] * i) for i in range(2)}
    for (p, o), us in users.items():                             # splitter chain behind every output
        bl, x, y, st = site[p]; (tx, ty), d, _ = bl.outs[o]; tx += x; ty += y
        (dx, dy), (sx, sy) = VEC[d], ((0, 1) if d in (E, W) else (1, 0)); b.tag = st      # s: across the belt
        us.sort(key=lambda u: (site[u[1]][3], len(feeds[u[1], u[0]]) > 1, site[u[1]][2]))
        n = len(us); n0 = len(b.ents); left = sum(u[2] for u in us)
        def mark(rate): b.trunk.update({e['entity_number']: rate for e in b.ents[n0:] if e['entity_number'] not in b.trunk})      # items a minute on the belt behind the output
        for i, (j, c, r) in enumerate(us):
            if i == n - 1: start[p, o, c, j] = ((tx, ty), d); break
            free = lambda up: all((tx + dx * q + sx * m, ty + dy * q + sy * m) not in busy and (tx + dx * q + sx * m, ty + dy * q + sy * m) not in b.tile for q in (0, 1, 2) for m in ([-1] if up else [1]))
            for _ in range(12):                                  # branches leave on alternating sides where there is room
                up = next((u for u in (i % 2 == 0, i % 2 == 1) if free(u)), None)
                if up is not None: break
                b.add("transport-belt", tx, ty, d); tx += dx; ty += dy
            assert up is not None, ("no room to split", p, o)
            b.splitter(tx - sx * up, ty - sy * up, d); mark(left); left -= r
            if len(feeds[c, j]) == 1 and len(feeds[us[-1][1], us[-1][0]]) > 1: b.ents[-1]["output_priority"] = "left" if up == (d in (E, N)) else "right"
            tx += dx; ty += dy; m = -1 if up else 1; start[p, o, c, j] = ((tx + sx * m, ty + sy * m), d)
            b.add("transport-belt", tx, ty, d); mark(left); tx += dx; ty += dy
        mine(p)
    for (c, j), fs in feeds.items():
        bl, x, y, st = site[c]; (tx, ty), d, _ = bl.ins[j]; tx += x; ty += y; goals = [((tx, ty), d)]
        if len(fs) == 2:                                         # two sources meet in a splitter in front of the input
            b.tag = st; dx, dy = VEC[d]
            if d in (E, W): b.add("transport-belt", tx, ty, d); b.splitter(tx - dx, ty, d); goals = [((tx - 2 * dx, ty), d), ((tx - 2 * dx, ty + 1), d)]
            else: b.add("transport-belt", tx, ty, d); b.splitter(tx, ty - dy, d); goals = [((tx, ty - 2 * dy), d), ((tx + 1, ty - 2 * dy), d)]
            mine(c); fs = sorted(fs, key=lambda f: start[f[0], f[1], c, j][0][1])
        for (p, o, r), (g, gd) in zip(fs, goals):
            s, sd = start[p, o, c, j]; b.net_users.append((p, c)); b.net_rate.append(r); nets.append((s, sd, g, gd, max(st, site[p][3], 0 if p == "boot" else getattr(bl, "start", {}).get(j, 0), getattr(site[p][0], "first", {}).get(o, 0))))
    xs, ys = [t[0] for t in b.tile], [t[1] for t in b.tile]
    box = box or (min(xs), min(ys), max(xs) + margin, max(ys) + margin)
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
        import itertools
        orders = [pipe_order] if pipe_order else sorted(itertools.permutations(sorted(pn)), key=lambda o: [len(pn[f]) for f in o])
        for order in orders:                                     # another order when a fluid finds no way
            save = (len(b.ents), dict(b.tile), dict(b.pipes), list(b.segs)); b.bad = None
            for f in order:
                b.tag = min(st for *_, st in pn[f])
                if not route_pipes(b, f, box, when={t: st for t, _, st in pn[f]}): b.bad = ("pipes", b.fail); log("no way for", f, b.fail); break
            if not b.bad: break
            del b.ents[save[0]:]; b.tile, b.pipes, b.segs = save[1:]
    for t in hold: del b.tile[t]
    if b.bad: return b
    log(len(nets), "belts to draw")
    r = route_belts(b, nets, box, iters)
    if r: b.bad = ("belts", r); return b
    b.tag = max(v[3] for v in site.values()); b.nroute = len(nets); b.box = box
    return b


def power(b, stages, small=0):
    """small: up to this stage only small poles, because medium ones need steel and a technology."""
    for k in range(1, stages + 1): b.tag = k; b.link(*["small-electric-pole"] * (k <= small), only=lambda e: e["_s"] <= k)
    b.tag = None; b.powered = True
