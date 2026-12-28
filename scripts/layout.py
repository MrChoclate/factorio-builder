"""Goal-down optimiser, step 4: where every block stands. Blocks sit in columns; simulated annealing swaps and moves them
to keep belts short and everything near the mall."""
import math, random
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
    parts = [(k, bl, 0, 11 * i, st) for i, (k, bl, st) in enumerate(items)]
    left = min(p[1].box[0] for p in parts); parts = [(k, b, left - b.box[0], y, st) for k, b, _, y, st in parts]
    cx = left + (7 if west else 4); b = BP("coal line", []); b.add("underground-belt", cx, -2, S, type="input"); rate = sum(65 * p[1].bp_size for p in parts)
    if west: b.belt((left, -3), (cx, -3), last=S)
    head = Block("coal line", b, {} if west else {"coal": ((cx, -3), S, rate)}); head.west = [("coal", (left, -3))] if west else []
    return Item(parts + [(items[0][0] + " coal", head, 0, 0, items[0][2])])


def put(cols, gaps, corr):
    """{key: (block, x, y, stage)} for columns of items."""
    site, x = {}, 0
    for c, col in enumerate(cols):
        if not col: continue
        w = max(i.x1 - i.x0 + 1 for i in col); H = sum(i.y1 - i.y0 + 1 for i in col) + sum(gaps[c] for _ in col[1:]); y = -H // 2
        for i in col:
            for k, b, dx, dy, st in i.parts: site[k] = (b, x - i.x0 + dx, y - i.y0 + dy, st)
            y += i.y1 - i.y0 + 1 + gaps[c]
        x += w + corr[c]
    return site


WEST = 6            # extra room between the smelters of the west side and the rest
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


def cost(site, links):
    """Belt tiles plus walking to the mall, in tiles."""
    L = 0.0; load = defaultdict(int)
    for _, p, o, c, r, j in links:
        (pb, px, py, _), (cb, cx, cy, _) = site[p], site[c]; a, z = pb.outs[o][0], cb.ins[j][0]
        early = 1 + EARLY / max(site[p][3], site[c][3]) ** 2; dx, dy = cx + z[0] - px - a[0], abs(cy + z[1] - py - a[1]); L += early * ( dy + (dx if dx >= 0 else -dx + 30))      # going back west means a loop around both blocks
    mx, my = next(((x + 40, y + 5) for k, (b, x, y, _) in site.items() if k == "mall"), (0, 0))
    seen = defaultdict(lambda: [0, 0, 0])                          # machines of one kind that a stage adds: the player goes there from the mall in a few trips
    for b, x, y, st in site.values():
        for q, (n, sx, sy) in kinds(b).items(): v = seen[q, st]; v[0] += n; v[1] += sx + n * x; v[2] += sy + n * y
    far = sum(trips(n) * max(0, math.hypot(sx / n - mx, sy / n - my) - 10) for n, sx, sy in seen.values())
    xs = [x + b.box[0] for b, x, y, _ in site.values()] + [x + b.box[2] for b, x, y, _ in site.values()]; ys = [y + b.box[1] for b, x, y, _ in site.values()] + [y + b.box[3] for b, x, y, _ in site.values()]
    P = defaultdict(list)
    for b, x, y, _ in site.values():
        for f, ts in b.pipes.items(): P[f].append((x + ts[0][0][0], y + ts[0][0][1]))
    pipe = sum(2 * (max(t[0] for t in ts) - min(t[0] for t in ts) + max(t[1] for t in ts) - min(t[1] for t in ts)) for ts in P.values())
    wet = [t[1] for f in ("crude", "water") for t in P.get(f, ())]; edge = [max(ys) + 16] if wet and south(ys, wet) else [min(ys) - 28]      # crude and water come from the nearer side
    for f, ts in P.items():                                     # pipes wider than PIPE_SPAN stand still in the game
        u = [t[0] for t in ts]; v = [t[1] for t in ts] + edge * (f in ("crude", "water")); over = max(max(u) - min(u), max(v) - min(v)) - PIPE_SPAN + 12
        if over > 0: pipe += 600 + 40 * over
    return L + WALK * far + pipe + .02 * (max(xs) - min(xs)) * (max(ys) - min(ys)) + 2 * (max(ys) - min(ys))


def place(fixed, items, ncols, seed=0, steps=6000, gap=6, corr=16, raw=None, links=(), start=None):
    """fixed: items of the first column. items: the rest. raw: function that adds the outside sources to a site.
    start: columns of an earlier layout, as names, to change a little instead of starting afresh."""
    rnd = random.Random(seed); cols = [list(fixed)] + [[] for _ in range(ncols)]
    wide = [i for i in items if i.parts[0][0] == "mall"]          # the mall is so long that it only fits at the east end
    for i in wide: cols[-1].append(i)
    for i in items:
        if i not in wide: min(cols[1:], key=lambda c: sum(j.y1 - j.y0 for j in c)).append(i)
    if start:
        by = {i.parts[0][0]: i for c in cols for i in c}; cols = [[by[k] for k in c] for c in start]; ncols = len(cols) - 1
    hot = 25 if start else 150
    gaps, corrs = [gap if c else 0 for c in range(ncols + 1)], [corr] * (ncols + 1); corrs[0] = corr + 6 + WEST
    f = lambda c: cost(raw(put(c, gaps, corrs)) if raw else put(c, gaps, corrs), links)
    cur = f(cols); best = (cur, [list(c) for c in cols])
    for k in range(steps):
        T = hot * (1 - k / steps) ** 2 + 1; q = [list(c) for c in cols]; u = rnd.random()
        if u < .15 and len(q[0]) > 1: a, b = rnd.sample(range(len(q[0])), 2); q[0][a], q[0][b] = q[0][b], q[0][a]
        elif u < .55:
            a = rnd.choice([c for c in q[1:] if c]); i = a.pop(rnd.randrange(len(a))); b = rnd.choice(q[1:]); b.insert(rnd.randint(0, len(b)), i)
        else:
            a, b = rnd.choice([c for c in q[1:] if c]), rnd.choice([c for c in q[1:] if c]); i, j = rnd.randrange(len(a)), rnd.randrange(len(b)); a[i], b[j] = b[j], a[i]
        if any(i not in q[-1] for i in wide): continue
        c = f(q)
        if c <= cur or rnd.random() < math.exp((cur - c) / T):
            cols, cur = q, c
            if c < best[0]: best = (c, [list(x) for x in q])
    return best[0], best[1], gaps, corrs
