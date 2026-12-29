#!/usr/bin/env python3
"""Arrange the makers of the first mall by script and write the best table to plan-mall.json, which mall.py builds.

  python3 scripts/mallsearch.py [--seeds 8] [--moves 30000] [--keep 12]

Rows A and B stand back to back over a corridor with chests; a maker that needs another building takes it out of the chest that the maker on
the other side fills. Row C stands alone. The search swaps, moves and flips makers, and picks for every arm the column where it stands. Cost of an
arrangement: the seconds of work by hand of score.py (turning, inserters that stand alone, machines out of line, placing) and the length of the belts.
The best ones are built with their belts and poles; those where a maker is not fed, or is slower than in the mall that exists, are thrown away.
"""
from collections import defaultdict
import functools, json, math, os, random, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow, mall as M, score as S
from base import USES
from bplib import N, S as SOUTH

# product -> (chests that it fills, more front arms than kinds); the number behind # tells makers of one product apart
TOP = {"assembling-machine-1": (3, 1), "assembling-machine-2": (1, 0), "assembling-machine-2#2": (1, 0), "gun-turret": (1, 0), "storage-tank": (1, 0), "iron-chest": (1, 0), "steel-chest": (1, 0),
       "electric-mining-drill": (1, 1), "electric-mining-drill#2": (1, 1), "copper-cable": (2, 0), "small-electric-pole": (1, 0), "wooden-chest": (1, 0)}
FROM = {"assembling-machine-2": ["assembling-machine-1"], "assembling-machine-2#2": ["assembling-machine-1"], "small-electric-pole": ["copper-cable", "wood"], "wooden-chest": ["wood"]}
LOW = {"oil-refinery": 1, "steel-furnace": 1, "steel-furnace#2": 1, "chemical-plant": 0, "pumpjack": 0, "pipe-to-ground": 1, "steam-engine": 0, "offshore-pump": 0}     # row C; the boilers stay beside the stone furnaces
base = lambda n: n.split("#")[0]
NAMES = list(TOP)


@functools.lru_cache(None)
def kinds(item, row, more):
    """Front arms of a maker: one kind for each belt that it takes from, some of them twice. None if the row does not have what it needs."""
    arms = M.ROWS[row][5]; need = [i for i in USES.get(item, ()) if i in arms or i in (M.PIPE, M.BRICK)]
    if len(need) < len([i for i in USES.get(item, ())]) or row != "C" and any(i in (M.PIPE, M.BRICK) for i in need): return None
    k = list(dict.fromkeys(arms[i] for i in need if i in arms))
    if row != "C": k += (["inserter"] if item == "electric-mining-drill" else [M.LONG] if item == "assembling-machine-1" else k[-1:]) * more
    return ["fast-inserter" if item in M.QUICK and x != M.LONG else x for x in k]


class State:
    """Row and first column of every maker; makers of one row must not overlap."""
    def __init__(s, rnd):
        s.r = rnd; s.low = sorted(LOW); rnd.shuffle(s.low); s.perm = {n: rnd.randrange(6) for n in (*TOP, *LOW)}; s.pick = {n: rnd.randrange(6) for n in TOP}; s.at, s.side = {}, {}
        s.wood = 20
        for n in TOP: s.at[n] = 0; s.side[n] = "A"; s.settle(n)

    def settle(s, n):
        """Put a maker anew: over the corridor from the one that it takes from, or anywhere."""
        f = [q for q in FROM.get(n, ())]; rows = [r for r in "AB" if kinds(base(n), r, 0) is not None]; f = s.r.choice(f) if f else None
        if f == "wood": s.at[n] = max(0, s.wood - s.r.randrange(3))
        elif f: s.at[n] = max(0, s.at[f] + s.r.randint(-2, 2)); rows = [r for r in rows if r != s.side[f]] or rows
        else: s.at[n] = s.r.randrange(24)
        s.side[n] = s.r.choice(rows)

    def copy(s): return dict(s.at), dict(s.side), list(s.low), dict(s.perm), dict(s.pick), s.wood
    def restore(s, c): s.at, s.side, s.low, s.perm, s.pick, s.wood = dict(c[0]), dict(c[1]), list(c[2]), dict(c[3]), dict(c[4]), c[5]

    def move(s):
        r = s.r; k = r.random(); n = r.choice(NAMES)
        if k < .2: s.settle(n)
        elif k < .4: s.at[n] = max(0, s.at[n] + r.choice((-3, -2, -1, 1, 2, 3)))
        elif k < .5: m = r.choice(NAMES); s.at[n], s.at[m] = s.at[m], s.at[n]; s.side[n], s.side[m] = s.side[m], s.side[n]
        elif k < .6:                                            # a maker with everything that hangs on it
            d = r.choice((-6, -3, -1, 1, 3, 6)); todo = [n]
            for q in todo: todo += [m for m, l in FROM.items() if q in l and m not in todo]
            for q in todo: s.at[q] = max(0, s.at[q] + d)
        elif k < .65:                                           # close a gap: all makers from a column on
            x, d = r.randrange(40), r.choice((-1, -2, -3, 1, 3))
            for q in NAMES: s.at[q] = max(0, s.at[q] + d * (s.at[q] >= x))
            s.wood += d * (s.wood >= x)
        elif k < .8: s.perm[r.choice(list(s.perm))] = r.randrange(6)
        elif k < .9: s.pick[n] = r.randrange(6)
        elif k < .95: i, j = r.randrange(len(s.low)), r.randrange(len(s.low)); s.low[i], s.low[j] = s.low[j], s.low[i]
        else: s.wood = max(0, s.wood + r.choice((-2, -1, 1, 2)))

    def table(s):
        """(number of broken rules, makers as mall.py wants them, width)"""
        at, side, bad = s.at, s.side, 0; cells = {}
        for n in TOP:
            for c in range(at[n], at[n] + 3): bad += (side[n], c) in cells; cells[side[n], c] = n
        wide = max(3 * len(LOW) + 3, max(at.values()) + 3); wood = min(s.wood, wide - 1); busy = {wood: "wood"}; out = {n: [] for n in TOP}; take = {n: [] for n in TOP}
        for n, l in FROM.items():
            for f in l:
                if f == "wood":
                    if wood - at[n] in (0, 1, 2): take[n].append(wood)
                    else: bad += 1 + abs(wood - at[n]) / 20
                    continue
                q = [c for c in range(at[n], at[n] + 3) if at[f] <= c < at[f] + 3 and c not in busy and c not in take[n]] if side[n] != side[f] else []
                if q: c = q[s.pick[n] % len(q)]; busy[c] = f; out[f].append(c); take[n].append(c)
                else: bad += 1 + abs(at[n] - at[f]) / 20
        if len({side[n] for n in TOP if "wood" in FROM.get(n, ())}) > 1 and wood in [c for n in TOP for c in take[n] if base(n) == "small-electric-pole"] and side["wooden-chest"] == side["small-electric-pole"]: bad += 1
        for n, (want, _) in TOP.items():
            free = [c for c in range(at[n], at[n] + 3) if c not in busy and c not in take[n]]
            while len(out[n]) < want and free: c = free.pop(s.pick[n] % len(free)); busy[c] = n; out[n].append(c)
            bad += max(0, want - len(out[n]))
        makers = []
        def front(n, row, c, more):
            k = kinds(base(n), row, more)
            if k is None or len(k) > 3: return None
            p = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)][s.perm[n]]; return {c + q: x for q, x in zip(p, k)}
        for n, (_, more) in TOP.items():
            f = front(n, side[n], at[n], more)
            if f is None: bad += 1
            else: makers.append((side[n], at[n], base(n), sorted(out[n]), take[n], f))
        x = 3; makers.append(("C", 0, "boiler", [2], [0], {q: k for q, k in zip((0, 2, 1), kinds("boiler", "C", 0))}))
        for n in s.low: makers.append(("C", x, base(n), [x], [], front(n, "C", x, LOW[n]))); x += 3
        return bad, makers, wide, wood

    def cost(s, g):
        bad, makers, wide, wood = s.table(); ents = []
        for row, c, item, out, take, front in makers:
            y, f, side, back, chest, _ = M.ROWS[row]; away = N if side == SOUTH else SOUTH; quick = item in M.QUICK
            ents.append(dict(name=M.A1, position=dict(x=c + 1, y=y), recipe=item))
            ents += [dict(name=k, position=dict(x=q, y=f), direction=side) for q, k in front.items()]
            ents += [dict(name="fast-inserter" if quick else "inserter", position=dict(x=q, y=back), direction=away) for q in take]
            ents += [dict(name="fast-inserter" if item == "fast-transport-belt" else "inserter", position=dict(x=q, y=back), direction=side) for q in out]
        late = sum(wide - 3 - c for r, c, n, *_ in makers if n == "electric-mining-drill") / 8      # the ends of the belts get all the gears that are left
        col = defaultdict(list)
        for r, c, n, *_ in makers: col[n].append(c)
        hog = min(col["assembling-machine-2"] + col["steel-furnace"], default=99)      # these two empty the steel belt for hours; what is needed in small numbers stands before them
        bad += sum(max(0, c - hog + 1) / 20 + (c >= hog) for n in ("steel-chest", "storage-tank") for c in col[n])
        first = min(col["assembling-machine-2"], default=99); bad += sum(max(0, c - first + 1) / 20 + (c >= first) for c in col["steel-furnace"])      # steps waited half an hour for steel furnaces that stood last
        for r in "ABC":                                         # a small pole reaches two tiles: every front arm needs a free tile that near
            arms = {q for m in makers if m[0] == r for q in m[5]}; bad += sum(all(q + d in arms for d in (-2, -1, 1, 2)) for q in arms) / 2
        spots = {(r, c) for r, c, *_ in makers}; alone = sum((r, c - 3) not in spots for r, c in spots); P = S.PARAMS
        return S.rotations(g, ents) * P["rotate"] + S.inserter_rows(g, ents) * P["aim"] + alone * (P["place_click"] - P["beside"]) + 1.2 * wide + late + 40 * bad, bad


def anneal(a):
    seed, moves = a; g = S.Game(); rnd = random.Random(seed); s = State(rnd); c, bad = s.cost(g); found = {}
    for i in range(moves):
        T = 60 * (1 - i / moves) ** 2 + .3; old = s.copy(); s.move()
        if rnd.random() < .3: s.move()
        d, bad = s.cost(g)
        if d <= c or rnd.random() < math.exp((c - d) / T):
            c = d
            if not bad: found[round(c, 1)] = s.table()[1:]
        else: s.restore(old)
    return [(k, seed, *found[k]) for k in sorted(found)[:6]]


def test(q):
    """Build it: seconds by hand of the whole mall, slowest maker of each product, pieces. None if something is not fed."""
    c, seed, makers, wide, wood = q; g = S.Game(); plan = dict(makers=makers, wide=wide, wood=wood)
    try: b = M.mall(plan=plan)
    except (AssertionError, RuntimeError, ValueError, KeyError) as e: return None, repr(e)[:150], plan
    f, speed = check(g, b); dead = [m["recipe"] for m in f.mach if not m["ok"]]
    if dead or f.issues: return None, (dead[:4], [t for _, t in f.issues][:2]), plan
    return round(sum(S.handwork(g, b.ents, S.PARAMS).values())), speed, plan, len(b.ents)


def check(g, b):
    name = {"gear iron": "iron-plate", "iron": "iron-plate", "copper": "copper-plate", "steel": "steel-plate", "brick": "stone-brick"}
    f = flow.trace(g, b.ents, b.wires, {(x + 1, y, i): name.get(k, k) for k, (x, y) in b.ends.items() for i in (0, 1)}); speed = {}
    for m in f.mach: speed[m["recipe"]] = round(speed.get(m["recipe"], 0) + min(1, m.get("speedlimit", 1)) * m.get("fed", 1), 2)
    return f, speed


if __name__ == "__main__":
    a = sys.argv; opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d; t = time.time()
    with Pool(4) as p:
        found = sorted((q for l in p.imap_unordered(anneal, [(k, opt("--moves", 30000)) for k in range(opt("--seeds", 8))]) for q in l), key=lambda q: q[:2]); print(len(found), "arrangements,", [q[:2] for q in found[:8]], round(time.time() - t), "s")
        tried = p.map(test, found[:opt("--keep", 12)])
    for r in tried: print(r[0], r[1] if r[0] is None else {k: v for k, v in r[1].items() if v < 1}, r[3:])
    good = sorted((r for r in tried if r[0] is not None), key=lambda r: r[0])
    if good: json.dump(good[0][2], open(M.PLAN, "w"), separators=(",", ":")); print("written:", good[0][0], "s by hand,", good[0][3], "pieces")
