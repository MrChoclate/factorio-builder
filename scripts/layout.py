"""Goal-down optimiser, step 4: where every block stands. Blocks sit in columns; simulated annealing swaps and moves them
to keep belts short and everything near the mall."""
import math, random
import numpy as np
from collections import defaultdict
from compose import *


class Item:
    """Blocks that move together, such as a stack of smelters: [(key, block, dx, dy, stage)]."""
    def __init__(s, parts):
        s.parts = parts
        s.x0 = min(dx + b.box[0] for _, b, dx, dy, _ in parts); s.x1 = max(dx + b.box[2] for _, b, dx, dy, _ in parts)
        s.y0 = min(dy + b.box[1] for _, b, dx, dy, _ in parts); s.y1 = max(dy + b.box[3] for _, b, dx, dy, _ in parts)


def stack(items, west=False):
    """Smelters on top of each other. The coal line enters at the top: from the west edge, or as a normal input.
    items: [(key, block, stage)]; coal runs from top to bottom, so stages must not go down."""
    parts, y = [], 0
    for k, bl, st in items: parts.append((k, bl, 0, y, st)); y += bl.box[3] + 1
    left = min(p[1].box[0] for p in parts); parts = [(k, b, left - b.box[0], y, st) for k, b, _, y, st in parts]
    cx = left + (7 if west else 4); b = BP("coal line", []); b.add("underground-belt", cx, -2, S, type="input"); rate = sum(65 * p[1].bp_size for p in parts)
    if west: b.belt((left, -3), (cx, -3), last=S)
    head = Block("coal line", b, {} if west else {"coal": ((cx, -3), S, rate)}); head.west = [("coal", (left, -3))] if west else []
    return Item(parts + [(items[0][0] + " coal", head, 0, 0, items[0][2])])


def turn(item, east, B):
    """A stack for the east half: mirrored, blocks included. B gets the mirrored blocks."""
    if not east: return item
    from blocks import flipped
    parts = [(k, flipped(b), -dx, dy, st) for k, b, dx, dy, st in item.parts]
    for k, b, _, _, st in parts:
        b.half = "east"
        if k in B: b.__dict__.update({a: v for a, v in B[k][0].__dict__.items() if a not in b.__dict__}); B[k] = (b, st)
    return Item(parts)


_over = {}


def upend(item):
    """A stack that starts at the bottom, beside the mall: its coal line enters below and the later rows stand on top."""
    from blocks import upside
    for _, b, _, _, _ in item.parts:
        if id(b) not in _over: _over[id(b)] = (upside(b), b)
    r = Item([(k, _over[id(b)][0], dx, -dy, st) for k, b, dx, dy, st in item.parts]); r.plain = item; return r


def put(cols, gaps, corr, offs=()):
    """{key: (block, x, y, stage)} for columns of items."""
    site, x = {}, 0
    for c, col in enumerate(cols):
        if not col: continue
        w = max(i.x1 - i.x0 + 1 for i in col); H = sum(i.y1 - i.y0 + 1 for i in col) + sum(gaps[c] for _ in col[1:]); y = -H // 2 + (offs[c] if offs else 0)
        for i in col:
            for k, b, dx, dy, st in i.parts: site[k] = (b, x - i.x0 + dx, y - i.y0 + dy, st)
            y += i.y1 - i.y0 + 1 + gaps[c]
        x += w + corr[c]
    return site


WEST = int(__import__("os").environ.get("WE", 6))            # extra room between the smelters of the west side and the rest
PIPE_SPAN = 320     # the game lets a fluid flow only inside an area of this width and height
WALK = 1.5          # belt tiles that cost as much time as one tile further from the mall, per trip

EARLY = 5           # belts of the first stage cost this much more, because little makes them yet


def kinds(b):
    """{(machine, recipe): (count, sum of x, sum of y)} of a block."""
    if "kinds" not in b.__dict__:
        out = {}
        for e in b.bp.ents:
            if not (e.get("recipe") or "furnace" in e["name"] or e["name"] == "lab"): continue
            q = e["name"], e.get("recipe") or b.name; n, x, y = out.get(q, (0, 0, 0)); out[q] = n + 1, x + e["position"]["x"], y + e["position"]["y"]
        b.kinds = out
    return b.kinds


def trips(n): return n if n < 4 else 4 + math.log(n / 4) / math.log(1.3)


def south(ys, wet):
    """Whether oil and water should come from the south side."""
    return max(ys) + 16 - min(wet) <= max(wet) - min(ys) + 28


SMALL = .3           # tiles of belt that one tile of ground until robots is worth
CROSS = 25           # tiles that one crossing of two belts is worth
CORE = 5             # up to this stage, which brings the robots, everything is placed by hand


def crossings(P, Q):
    """How many pairs of the straight lines from P to Q cross."""
    d = Q - P; side = lambda a, v, p: v[:, None, 0] * (p[None, :, 1] - a[:, None, 1]) - v[:, None, 1] * (p[None, :, 0] - a[:, None, 0])
    s1, s2 = side(P, d, P), side(P, d, Q); m = s1 * s2 < 0; return int((m & m.T).sum()) // 2


def cost(site, links):
    """Belt tiles, crossings, area and walking to the mall, in tiles."""
    L = 0.0; ends = []
    for _, p, o, c, r, j in links:
        (pb, px, py, ps), (cb, cx, cy, cs) = site[p], site[c]; (a, d, _), (z, g, _) = pb.outs[o], cb.ins[j]
        x0, y0, x1, y1 = px + a[0], py + a[1], cx + z[0], cy + z[1]; dx, dy = x1 - x0, y1 - y0; ends.append((x0, y0, x1, y1))
        early = 1 + EARLY / max(ps, cs) ** 2 + (max(ps, cs) <= CORE); back = 30 * ((dx * VEC[d][0] + dy * VEC[d][1] < 0) + (dx * VEC[g][0] + dy * VEC[g][1] < 0)); L += early * (abs(dx) + abs(dy) + back)      # against the way a belt leaves or enters means a loop
    q = np.array(ends, float); X = crossings(q[:, :2], q[:, 2:])
    mx, my = next(((x + 40, y + 5) for k, (b, x, y, _) in site.items() if k == "mall"), (0, 0))
    seen = defaultdict(lambda: [0, 0, 0])                          # machines of one kind that a stage adds: the player goes there from the mall in a few trips
    for b, x, y, st in site.values():
        for q, (n, sx, sy) in kinds(b).items(): v = seen[q, st]; v[0] += n; v[1] += sx + n * x; v[2] += sy + n * y
    far = sum(trips(n) * max(0, math.hypot(sx / n - mx, sy / n - my) - 10) for n, sx, sy in seen.values())
    def box(l): return [f(v) for f, v in ((min, [x + b.box[0] for b, x, _, _ in l]), (min, [y + b.box[1] for b, _, y, _ in l]), (max, [x + b.box[2] for b, x, _, _ in l]), (max, [y + b.box[3] for b, _, y, _ in l]))]
    a, e = box(site.values()), box([v for v in site.values() if v[3] <= CORE]); area = lambda q: (q[2] - q[0]) * (q[3] - q[1])
    P = defaultdict(list)
    for b, x, y, _ in site.values():
        for f, ts in b.pipes.items(): P[f].append((x + ts[0][0][0], y + ts[0][0][1]))
    pipe = 0
    for f, ts in P.items():                                     # pipes wider than PIPE_SPAN stand still in the game
        u = [t[0] for t in ts]; v = [t[1] for t in ts] + [a[1] - 14] * (f in ("crude", "water")); w, h = max(u) - min(u), max(v) - min(v); pipe += 2 * (w + h); over = max(w, h) - PIPE_SPAN + 12
        if over > 0: pipe += 600 + 40 * over
    return L + CROSS * X + WALK * far + pipe + .1 * area(a) + SMALL * area(e)


def shuffled(item, rnd):
    """A stack with two rows of the same stage swapped: the coal line runs from early to late rows."""
    if hasattr(item, "plain"): return upend(shuffled(item.plain, rnd))
    p = list(item.parts); pairs = [(i, j) for i in range(len(p) - 1) for j in range(i) if p[i][4] == p[j][4]]
    if not pairs: return item
    i, j = rnd.choice(pairs); (a, b, x, y, s), (c, d, u, v, t) = p[i], p[j]; p[i], p[j] = (c, d, u, y, t), (a, b, x, v, s); y = 0
    rows = [q for q in p if not q[0].endswith(" coal")]; out = []
    for k, b, x, _, s in rows: out.append((k, b, x, y, s)); y += b.box[3] + 1      # steel columns are one tile higher
    return Item(out + [q for q in p if q[0].endswith(" coal")])


def place(fixed, items, ncols, seed=0, steps=6000, gap=6, corr=16, raw=None, links=(), start=None, last=()):
    """fixed: items of the first column, last: of the last one. items: the rest. raw: function that adds the outside sources and the mall to a site.
    start: columns of an earlier layout, as names, to change a little instead of starting afresh."""
    rnd = random.Random(seed); cols = [list(fixed)] + [[] for _ in range(ncols)] + [list(last)]
    zone = {id(i): i.parts[0][4] <= CORE for i in items}; first = min(2, ncols - 1)      # what stands before the robots keeps to the first columns
    allowed = lambda i, c: (c <= first) == zone[id(i)]
    for i in items: min((c for n, c in enumerate(cols[1:-1], 1) if allowed(i, n)), key=lambda c: sum(j.y1 - j.y0 for j in c)).append(i)
    if start:
        by = {p[0]: i for c in cols for i in c for p in i.parts}; cols = [[by[k] for k in c] for c in start]; ncols = len(cols) - 2
    hot = 60 if start else 600
    gaps, corrs = [gap if c else 0 for c in range(ncols + 2)], [corr] * (ncols + 2); gaps[-1] = 0; corrs[0] += WEST; corrs[-2] += WEST
    f = lambda c, o: cost(raw(put(c, gaps, corrs, o)), links); offs = [0] * (ncols + 2)
    cur = f(cols, offs); best = (cur, [list(c) for c in cols], offs)
    for k in range(steps):
        T = hot * (1 - k / steps) ** 2 + 1; q, o = [list(c) for c in cols], list(offs); u = rnd.random(); mid = q[1:-1]
        if u < .12: e = rnd.choice((q[0], q[-1])); e[0] = shuffled(e[0], rnd)
        elif u < .3: o[rnd.randrange(len(o))] += rnd.choice((-30, -11, -4, 4, 11, 30))
        elif u < .6:
            a = rnd.choice([c for c in mid if c]); i = a.pop(rnd.randrange(len(a))); b = rnd.choice(mid); b.insert(rnd.randint(0, len(b)), i)
        else:
            a, b = rnd.choice([c for c in mid if c]), rnd.choice([c for c in mid if c]); i, j = rnd.randrange(len(a)), rnd.randrange(len(b)); a[i], b[j] = b[j], a[i]
        if u >= .3 and any(not allowed(i, n) for n, l in enumerate(q[1:-1], 1) for i in l): continue
        c = f(q, o)
        if c <= cur or rnd.random() < math.exp((cur - c) / T):
            cols, offs, cur = q, o, c
            if c < best[0]: best = (c, [list(x) for x in q], o)
    return best[0], best[1], gaps, corrs, best[2]
