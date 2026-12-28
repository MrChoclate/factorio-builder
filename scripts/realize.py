"""Turn a plan from planner.py into a blueprint: machines, inserters sized from measured speeds, belts and lane merges."""
from collections import Counter
import itertools, json, os, random
from bplib import *
from planner import *
from lint import lint

SPEEDS = json.load(open(os.path.join(HERE, "inserters.json")))
YELLOW, LONG, FAST = "inserter", "long-handed-inserter", "fast-inserter"
PRICE = {k: sum(COST[k].values()) for k in (YELLOW, LONG, FAST)}
PITCH = 7
PIPE_NAME = {"sulfuric-acid": "acid", "petroleum-gas": "petroleum"}


def inserters(rate, far, out=False, room=3):
    """Cheapest set of equal inserters that moves `rate` items a minute with 8% to spare. far = the second belt away."""
    best = None
    for kind in ([LONG] if far else [YELLOW, FAST]):
        n = max(1, math.ceil(rate / (.92 * SPEEDS[kind]["chest-belt" if out else "belt-chest"]) - 1e-6))
        if n <= room and (best is None or n * PRICE[kind] < best[2]): best = (kind, n, n * PRICE[kind])
    return best and best[:2]


class Real:
    def __init__(s, stage, plan, label, icons, text="", loose=False):
        """loose: a free tile between machines whose arms fill a whole side, so that small poles reach them."""
        gs, s.count, _ = groups(stage)
        s.stage, s.sinks = stage, STAGES[stage][2]
        s.ext = EXTERNAL | EXTRA.get(stage, set())
        lay = Layout(gs, s.ext, s.sinks, plan["R"], random.Random(0))
        lay.restore((plan["rows"], {(i, j): v for i, j, v in plan["side"]}, {i: v for i, v in plan["oside"]}, plan["dir"]))
        s.g, s.R, s.f = gs, plan["R"], lay.score(True)
        s.lay, s.b = lay, BP(label, icons, text)
        s.W = s.f["width"]
        s.pipes = {}     # fluid -> tile where it enters
        s.assign(); s.step = {}
        if loose:
            full = lambda i, r: any(sum(q[1] for q in s.plan_side(i, p, {j: q for (pp, j), q in s.lane.items() if pp == p})) == 3 for p in (r, r + 1) if s.takes(i, p) or s.gives(i, p))
            for r in range(s.R):
                more = 0
                for i in sorted((i for i, q in s.f["row"].items() if q == r), key=lambda i: s.f["start"][i]):
                    s.f["start"][i] += more
                    if s.g[i].item not in ("electronic-circuit", "roboport") and full(i, r): s.step[i] = 4; more += s.g[i].n
                s.W = max(s.W, s.f["width"] + more)

    # which item goes on which belt and lane of each pair: (pair, item) -> [(belt 0/1, lane "N"/"S")]
    def assign(s):
        f, s.lane = s.f, {}
        out_of = {p: {j for a, b_, j in f["links"] if a == p} for p in range(s.R + 1)}
        for p, (north, south, free) in enumerate(f["lanes"]):
            best = None
            slots = [(b, l) for b in (0, 1) for l in "NS"]
            items = [(j, "N") for j in north] + [(j, "S") for j in south] + [(j, None) for j in free]
            for perm in itertools.permutations(slots, len(items)):
                if any(l and l != q[1] for (j, l), q in zip(items, perm)): continue
                m = {}
                for (j, _), q in zip(items, perm): m.setdefault(j, []).append(q)
                c = s.pair_cost(p, m)
                if c is None: continue
                for b in (0, 1):  # fewer lane merges and filter splitters
                    on = [j for j in m if any(q[0] == b for q in m[j])]
                    c += 6 * (len(on) - 1 if on else -1) + 8 * (len(on) > 1 and any(j in out_of[p] for j in on))
                if best is None or c < best[0]: best = (c, m)
            if best is None: raise ValueError(f"pair {p}: no room for the inserters")
            s.lane.update({(p, j): q for j, q in best[1].items()})

    def takes(s, i, p):
        g = s.g[i]
        return [j for j in g.ins if s.f["row"][i] + s.lay.side[i, j] == p]

    def source(s, i, p, j, m):
        """Belt a group takes item j from. When both belts carry it, the groups take turns, biggest first."""
        belts = sorted({q[0] for q in m[j]})
        if len(belts) == 1: return belts[0]
        f = s.f; made = f["direct"].get((p, j), ())
        def reached(k):                                              # belts whose makers sit upstream of group k
            ok = [b for b in belts for q in made if (b, "N" if f["row"][q] == p else "S") in m[j]
                  and (f["start"][q] - f["start"][k]) * f["dirs"][p] <= 0]
            return sorted(set(ok)) or belts
        load = {b: 0 for b in belts}
        for k in sorted((k for k in s.f["row"] if j in s.takes(k, p)), key=lambda k: (-s.g[k].ins[j], k)):
            b = min(reached(k), key=lambda b: load[b] / sum(1 for q in m[j] if q[0] == b)); load[b] += s.g[k].ins[j]
            if k == i: return b

    def gives(s, i, p):
        return s.g[i].out if i in s.f["direct"].get((p, s.g[i].out), ()) else None

    def plan_side(s, i, p, m, role=None):
        """Inserters one machine needs toward pair p: [(kind, count, src belt or None, out?)]"""
        g, r = s.g[i], s.f["row"][i]
        far = lambda b: (b == 0) if r == p else (b == 1)           # the row above the pair has belt 0 beside it
        far = (lambda b: b == 1) if r == p - 1 else (lambda b: b == 0)
        n = g.n
        res, room = [], 3
        if g.fluid: room = 1 if s.fluid_side(i) == p else 3
        if g.kind != CH and s.fluid_side(i) == p: room = 2
        per = {}
        for j in s.takes(i, p):
            k = n
            if g.item == "electronic-circuit": k = (n // 2) if j == "iron-plate" else (n + 1) // 2
            if role and g.item == "electronic-circuit" and (j == "iron-plate") != (role == "circuit"): continue
            b = s.source(i, p, j, m)
            per[b] = per.get(b, 0) + g.ins[j] / k
        for b, rate in per.items():
            q = inserters(rate, far(b), room=room - sum(x[1] for x in res))
            if not q: return None
            res.append((*q, b, False))
        o = s.gives(i, p)
        if o and role != "cable":
            k = n // 2 if g.item == "electronic-circuit" else n
            made = min(g.rate, sum(s.f["need"][q].get(o, 0) for q in range(s.R + 1)) or g.rate) / k
            if s.stage in ("purple", "yellow"):                       # groups that make the same item share the work
                want = demand(STAGES[s.stage][1], s.ext | FLUIDS)[0]
                made = min(g.rate, 1.05 * (want[o] - (3 * want["electronic-circuit"] if o == "copper-cable" else 0)) * g.rate / sum(q.rate for q in s.g if q.item == o)) / k
            elif o in s.sinks: made = g.rate / k
            q = inserters(min(made, g.rate / k), far(m[o][0][0] if len(m[o]) == 1 else [x for x in m[o] if x[1] == ("N" if r == p else "S")][0][0]), True, room - sum(x[1] for x in res))
            if not q: return None
            res.append((*q, (m[o][0] if len(m[o]) == 1 else [x for x in m[o] if x[1] == ("N" if r == p else "S")][0])[0], True))
        return res

    def fluid_side(s, i):
        """Pipes go on the side with less to carry: 0-based pair index, or None."""
        g, r = s.g[i], s.f["row"][i]
        if not g.fluid: return None
        return r if r == 0 else r + 1

    def pair_cost(s, p, m):
        c = 0
        for i, r in s.f["row"].items():
            if r not in (p - 1, p): continue
            for role in (("cable", "circuit") if s.g[i].item == "electronic-circuit" else (None,)):
                q = s.plan_side(i, p, m, role)
                if q is None: return None
                c += sum(PRICE[k] * n for k, n, _, _ in q) * (s.g[i].n if not role else s.g[i].n / 2)
        return c

    def build(s):
        b, f = s.b, s.f
        s.span = {}                                                # (pair, belt) -> x range used
        def use(p, belt, x):
            a = s.span.setdefault((p, belt), [x, x]); a[0] = min(a[0], x); a[1] = max(a[1], x)
        def side(i, p, x, role=None):
            r = f["row"][i]; below = r == p - 1                      # pair is below this row
            y = PITCH * p + (-1 if below else 2)
            m = {j: q for (pp, j), q in s.lane.items() if pp == p}
            fs = s.fluid_side(i) == p
            xs = [x - 1, x, x + 1]
            if fs: xs = [x] if s.g[i].kind == CH else [x - 1, x + 1]
            for kind, n, belt, out in s.plan_side(i, p, m, role):
                for _ in range(n):
                    xx = xs.pop(0)
                    b.ins(xx, y, (S if below else N) if not out else (N if below else S), kind)
                    use(p, belt, xx)
        for i, r in f["row"].items():
            g, x, cy = s.g[i], f["start"][i] + 1, PITCH * r + 4
            sides = [p for p in (r, r + 1) if s.takes(i, p) or s.gives(i, p)]
            if g.item == "electronic-circuit":
                made = g.rate / (g.n // 2); full = min(3 * made, 240 * SPEED[g.kind])
                for k in range(g.n):
                    cx = x + 4 * k; cable = k % 2 == 0
                    b.machine(g.kind, cx, cy, "copper-cable" if cable else g.item)
                    for p in sides: side(i, p, cx, "cable" if cable else "circuit")
                    if k:
                        end = (k == 1 or k == g.n - 1) and g.n > 3        # the outer cable assemblers serve one circuit assembler only
                        kind, n = inserters(1.5 * made if g.n == 3 else full if end else 3 * made - full, False, True)
                        for q in range(n): b.ins(cx - 2, cy + (q if n < 3 else q - 1), W if not cable else E, kind)
                continue
            if g.item == "roboport":
                s.roboport(i, r, x, use); continue
            for k in range(g.n):
                cx, d = x + s.step.get(i, 3) * k, 0
                fl = None
                if g.fluid:
                    up = s.fluid_side(i) == r
                    d = N if up else S
                    fl = {0: PIPE_NAME.get(j, j) for j in RECIPES[g.item]["in"] if j in FLUIDS}
                b.machine(g.kind, cx, cy, g.item.split(":")[-1], d=d, fluids=fl)
                for p in sides: side(i, p, cx)
            if g.item in LIMITED:
                b.ins(x + 2, cy, W); b.add("passive-provider-chest", x + 3, cy, bar=LIMITED[g.item])
        s.belts()
        return b

    def roboport(s, i, r, x, use):
        """Gears and steel for a roboport come in bursts of 45, so they pile up in buffer chests first. x is the first column + 1."""
        b, cy = s.b, PITCH * r + 4
        cx = x + 2
        b.machine(A2, cx, cy, "roboport")
        c = b.add("passive-provider-chest", cx + 3, cy, bar=1)["entity_number"]
        i1 = b.ins(cx + 2, cy, W, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": "roboport"}, "constant": 2, "comparator": "<"}})
        b.wires.append([c, 1, i1["entity_number"], 1])
        slot = {r: cx - 1, r + 1: cx - 1}
        for j in s.g[i].ins:
            p = r + s.lay.side[i, j]; belt = s.lane[p, j][0][0]; below = p == r + 1
            far = belt == (1 if below else 0)
            y = cy + 2 if below else cy - 2
            flt = dict(use_filters=True, filters=[{"index": 1, "name": j, "quality": "normal", "comparator": "="}])
            if j == "iron-gear-wheel":   # belt, inserter, chest, inserter, machine
                xx, yy = cx - 3, cy + (1 if below else -1)
                ch = b.add("iron-chest", xx, yy if not far else yy)
                q = b.ins(xx, y, S if below else N, LONG if far else YELLOW, **flt)
                if far:  # a long arm drops two tiles in
                    b.ents[ch["entity_number"] - 1]["position"]["y"] += -1 if below else 1
                    del b.tile[xx, yy]; yy += -1 if below else 1; b.tile[xx, yy] = ch
                q.setdefault("control_behavior", {"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": j}, "constant": 100, "comparator": "<"}})
                b.wires.append([ch["entity_number"], 1, q["entity_number"], 1])
                b.ins(xx + 1, yy, W)
            else:
                xx = slot[p]; slot[p] += 1
                b.ins(xx, y, S if below else N, LONG if far else YELLOW, **flt)
            use(p, belt, xx)

    def belts(s):
        """Lay the belts between the rows and list what has to be brought to them."""
        b, f = s.b, s.f
        leaves = {}
        for a, t, j in f["links"]: leaves.setdefault((a, j), []).append(t)
        s.feeds, s.outs = [], []
        for p in range(s.R + 1):
            for belt in (0, 1):
                on = {q[1]: j for (pp, j), l in s.lane.items() if pp == p for q in l if q[0] == belt}
                if not on: continue
                y, east = PITCH * p + belt, f["dirs"][p] > 0
                come = {l: j for l, j in on.items() if j in f["incoming"][p]}
                go = {j for j in on.values() if (p, j) in leaves}
                lo, hi = s.span.get((p, belt), (0, 0))
                if come: lo, hi = (0, hi) if east else (lo, s.W - 1)
                if go: lo, hi = (lo, s.W - 1) if east else (0, hi)
                b.belt((lo, y), (hi, y)) if east else b.belt((hi, y), (lo, y))
                d = E if east else W
                if come: s.feeds.append(dict(pair=p, belt=belt, at=((-1, y) if east else (s.W, y)), dir=d, lanes=come, full=len(set(come.values())) == 1 and set(on) == set(come)))
                if go: s.outs.append(dict(pair=p, at=((s.W, y) if east else (-1, y)), dir=d, items=sorted(go), alone=len(set(on.values())) == 1, to={j: leaves[p, j] for j in go}))


    # --- what surrounds the rows ---
    def fan(s, x, y, d, k):
        """Split a belt k ways with a chain of splitters; returns the k tiles where the branches start."""
        b, (dx, dy) = s.b, VEC[d]
        starts, beside = [], b.tile.get((x - dx, y + 1 if dx else y))
        if k > 1 and dx and beside and beside["name"] in ("transport-belt", "splitter") and beside.get("direction", 0) == d:
            b.add("transport-belt", x, y, d); x += dx                       # keep the splitter clear of the belt next door
        for _ in range(k - 1):
            b.splitter(x, y, d)
            x, y = x + dx, y + dy
            starts.append(((x, y + 1) if dy == 0 else (x + 1, y), d))
            if len(starts) < k - 1: b.add("transport-belt", x, y, d); x, y = x + dx, y + dy
        return starts + [((x, y), d)]

    def surround(s, goals=(), margin=12, tries=200, order=None, seed=0):
        """Bring every outside item to its lanes and every product to `goals` [(items for the north and south lane, y)] on the east edge."""
        b, src, want = s.b, {}, []
        def head(x, y, d, lanes, full, p=None):
            """A belt start whose lanes are filled from the sides. Returns nothing; adds (item, tile, heading) to want."""
            load = lambda j: s.f["need"][p][j] / sum(1 for q in s.lane[p, j]) if p is not None else 0
            if full: want.append((lanes[min(lanes)], (x, y), d, load(lanes[min(lanes)]) * len(lanes))); return
            back = (x - VEC[d][0], y); b.add("transport-belt", x, y, d)
            if len(lanes) == 1: b.add("transport-belt", *back, d)
            for l, j in lanes.items():
                t = (x, y - 1) if l == "N" else (x, y + 1)
                want.append((j, t, S if l == "N" else N, load(j)))
        by = {}
        for z in s.feeds: by.setdefault(z["pair"], []).append(z)
        for p, zs in by.items():
            zs.sort(key=lambda z: z["belt"])
            for z in zs:
                (x, y), d, o = z["at"], z["dir"], -VEC[z["dir"]][0]     # o points away from the rows
                if len(zs) == 1 or z["full"]:
                    head(x, y, d, z["lanes"], z["full"], p); continue
                other = zs[1 - z["belt"]]
                if z["belt"] == 1:                                       # stays; its north input passes between belt 0's tunnel ends
                    b.belt((x + o, y), (x, y)); head(x + 2 * o, y, d, z["lanes"], False, p)
                elif "N" in other["lanes"] and not other["full"]:
                    b.ug((x + 4 * o, y), (x, y), d); head(x + 5 * o, y, d, z["lanes"], False, p)
                else:
                    b.belt((x + 3 * o, y), (x, y)); head(x + 4 * o, y, d, z["lanes"], False, p)
        n_out, n_end = defaultdict(int), defaultdict(int)                # an item may leave on several belts: share the branches out
        both = Counter((z["pair"], j) for z in s.outs for j in z["items"])
        for (p, j), n in both.items(): n_out[j] += 1
        for w in want: n_end[w[0]] += 1
        for lanes, _ in goals:
            for j in lanes.values(): n_end[j] += 1
        half = {}
        for z in s.outs:
            (x, y), d = z["at"], z["dir"]; dx = VEC[d][0]
            north = b.tile[x - dx, y - 1]["name"] != "transport-belt" if (x - dx, y - 1) in b.tile else True
            for j in z["items"]:
                sx, sy = x, y
                if not z["alone"]:
                    b.splitter(x, y - 1 if north else y, d)
                    b.ents[-1].update(filter={"name": j, "quality": "normal", "comparator": "="}, output_priority="left" if north == (d == E) else "right")
                    sx, sy = x + dx, y - 1 if north else y + 1
                    if len(z["items"]) == 2: x, y = x + dx, y; z = {**z, "alone": True}
                if both[z["pair"], j] == 2:                               # both belts of the pair carry it: join them, one lane each
                    if (z["pair"], j) not in half: half[z["pair"], j] = (sx, sy, y); continue
                    ax, ay, y0 = half[z["pair"], j]; X = max(dx * ax, dx * sx) * dx + 2 * dx
                    if y != y0 + 1: raise ValueError("belts to join are not neighbours")
                    b.belt((ax, ay), (ax, y0 - 1), (X, y0 - 1), (X, y0 - 1), last=S); b.belt((sx, sy), (sx, y0 + 2), (X, y0 + 2), (X, y0 + 1), last=N)
                    b.belt((X - dx, y0), (X, y0), last=d); sx, sy = X + dx, y0
                k = max(1, math.ceil(n_end[j] / n_out[j])); n_end[j] -= k; n_out[j] -= 1
                src.setdefault(j, []).extend(s.fan(sx, sy, d, k))
        xs = [t[0] for t in b.tile]; s.x0, s.x1 = min(-1, min(xs)) - margin, max(s.W, max(xs)) + margin
        s.exits = [(s.x1, y) for _, y in goals]
        for lanes, y in goals:
            x = s.x1 - 3; b.belt((x + 1, y), (s.x1, y)); head(x, y, E, lanes, False)
        ext = {}
        for w in want:
            if w[0] in s.ext: ext.setdefault(w[0], []).append(w)
        for j in list(ext):                                              # more than one belt of an item: share the lanes out between belts
            k = math.ceil(sum(w[3] for w in ext[j]) / (2.02 * lane()))
            if k > 1:
                while True:
                    bins = [[0, []] for _ in range(k)]
                    for w in sorted(ext[j], key=lambda w: -w[3]): q = min(bins, key=lambda q: q[0]); q[0] += w[3]; q[1].append(w)
                    if max(r for r, _ in bins) < 2.12 * lane(): break
                    k += 1
                    assert k <= len(ext[j]), ("too much for one belt", j)
                del ext[j]
                for i, (r, l) in enumerate(bins):
                    name = j + (f"#{i + 1}" if i else "")
                    ext[name] = [(name, *w[1:]) for w in l]; want = [w for w in want if w[0] != j]
        want = [w for w in want if w[0] not in ext and w[0] not in s.ext] + [w for l in ext.values() for w in l]
        ys, last = {}, -9
        for j in order or sorted(ext, key=lambda j: sum(w[1][1] + (w[1][0] > 0) * 20 for w in ext[j]) / len(ext[j])):
            y = max(last + 3, round(sum(w[1][1] for w in ext[j]) / len(ext[j])) - 1)
            last = ys[j] = y
        s.inputs, s.loads = {}, {j: sum(w[3] for w in l) for j, l in ext.items()}
        for j, y in ys.items():
            b.add("transport-belt", s.x0, y, E); s.inputs[j] = (s.x0, y)
            src[j] = s.fan(s.x0 + 1, y, E, len(ext[j]))
        nets = []
        for j, starts in src.items():
            ends = [w for w in want if w[0] == j]
            assert len(ends) == len(starts), (j, len(ends), len(starts))
            starts = sorted(starts, key=lambda q: q[0][1]); ends.sort(key=lambda w: w[1][1])
            nets += [(a, da, w[1], w[2]) for (a, da), w in zip(starts, ends)]
        ok = b.run(nets, (s.x0, -5, s.x1, PITCH * s.R + 6), tries, seed)
        return ok


def load(stage, k=0):
    return json.load(open(os.path.join(HERE, f"plan-{stage}.json")))[k]


def block(stage, label, icons, text, goals, pole="medium-electric-pole", fluids=(), tries=60, margins=(8, 10, 12), keep=1, plans=12):
    """Build every saved plan of a stage and return the cheapest one that can be wired up (size plus building cost)."""
    best, why = None, []
    for k in range(min(plans, count_plans(stage))):
        for loose in ((False, True) if pole.startswith("small") else (False,)):
          for m, poles_first in [(m, False) for m in margins] + [(margins[0], True)] * bool(fluids):
            try:
                r = Real(stage, load(stage, k), label, icons, text, loose)
                if [w for w in r.f["why"] if stage != "purple" or w[0] not in ("upstream", "poles", "lane")]: break   # purple reached 60 a minute in the game in spite of it
                b = r.build()
                if not r.surround(goals, m, tries): why.append((k, m, "belts", b.fail)); continue
                if fluids:   # the pipes enter at the west edge, above or below the rows
                    ys = [t[1] for t in b.tile]
                    edge = {True: min(ys) - 2, False: max(ys) + 2}
                    for n in fluids:
                        top = all(t[1] < PITCH for t, _ in b.nets[n]); y = edge[top]; edge[top] += -2 if top else 2
                        b.port((r.x0, y), W, n); r.pipes[n] = (r.x0, y); b.nets[n].insert(0, b.nets[n].pop())   # start from the open side
                    if poles_first: b.power(pole, avoid={t for t, l in b.ports.items() if any(n for _, n in l)}); b.powered = True   # when pipes would take the last spots for poles
                    if b.route(list(fluids), pad=(0, 6, 1, 6)) is None: r.why = ("pipes", b.fail); why.append((k, m, r.why)); continue
                if not b.powered: b.power(pole); b.powered = True
                b.check()
                if stage in RED:
                    for e in b.ents:
                        if e["name"] in ("transport-belt", "underground-belt", "splitter"): e["name"] = "fast-" + e["name"]
                found = lint(b.ents, b.wires, {t: j.split("#")[0] for j, t in r.inputs.items()}, {j.split(":")[-1]: STAGES[stage][1][j] for j in r.sinks if j in STAGES[stage][1]})
                if found: why.append((k, m, found[0])); break
            except (ValueError, AssertionError, RuntimeError) as e:
                why.append((k, m, repr(e)[:160])); continue
            xs, ys = [t[0] for t in b.tile], [t[1] for t in b.tile]
            size = (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1)
            n = defaultdict(int)
            for e in b.ents: n[e["name"]] += 1
            c = size + sum(raw_cost(n).values()) / 10
            if best is None or c < best[0]: best = (c, r, k, m, size, len(b.ents))
            break
    assert best, f"{stage}: no plan could be built {why}"
    r = best[1]; r.info = best[2:]
    return r


def count_plans(stage):
    return len(json.load(open(os.path.join(HERE, f"plan-{stage}.json"))))
