"""A mall that decides by circuit what to make, without requester chests (those need space science).
One mixed belt brings the materials: the arms that fill it work only while the mall is short of their item, so it never jams. Its end is emptied into three
chests; from there a small loop of belt gets a few of each. The assemblers around the loop take their recipe from the circuit network, put parts and
products back on the loop, and arms with filters collect the products in chests.

    wanted (constant) - on the loop and in the chests = missing        a latch looks at it every CLOCK ticks, so that recipes change at one moment
    missing x rank of the cell's own items, the highest one is the recipe of the cell
"""
import math, os
from automall import GAME, WET, FIXED, RED, GREEN, ORED, OGREEN, COPPER, EACH, C, R, G, signals
RAW = ("iron-plate", "copper-plate", "steel-plate", "stone", "stone-brick", "coal", "sulfur", "plastic-bar", "electronic-circuit", "advanced-circuit", "battery", "concrete")      # gears and engines are made here: the belts that carry them in the base are often empty
FIXED = {**FIXED, "iron-gear-wheel": ("assembling-machine-3", {"iron-plate": 2}, None)}
CLOCK, REST = 360, 100
N, E, S, W = 0, 4, 8, 12
FAR = {"iron-plate": 200, "copper-plate": 150, "steel-plate": 200, "concrete": 200, "electronic-circuit": 200, }      # on the way and in the chests of the mall together; 100 of the others


def wanted(products, stock=10):
    """({part: count on the loop}, {product: count in the chests}, products that are parts too), in the order in which they can be made."""
    need = {}; order = []
    def visit(i):
        if i in RAW or i not in GAME or i in ("lubricant", "water"): return
        r = FIXED[i][1] if i in FIXED else GAME[i]["i"]
        for j, m in r.items(): visit(j); need[j] = max(need.get(j, 0), m)
        if i not in order: order.append(i)
    for p in products: visit(p)
    many = lambda p: 1 if p == "nuclear-reactor" else 5 if p in ("centrifuge", "steam-turbine", "heat-exchanger", "train-stop") else 100 if p in ("rail", "gate", "express-transport-belt") else stock
    parts = {i: min(max(2, need[i]), 12) for i in order if i not in products and i not in FIXED}
    return parts, {p: many(p) for p in order if p in products}, {p: min(max(2, need[p]), 10) for p in order if p in products and p in need}


def build(products, makers=int(os.environ.get("MAKERS", 3)), partcells=int(os.environ.get("PARTCELLS", 3))):
    """(entities, wires, targets, ends of the pipes, tile where the mixed belt ends)."""
    ents, wires = [], []
    def add(name, x, y, **k): ents.append(dict(entity_number=len(ents) + 1, name=name, position=dict(x=x, y=y), **k)); return len(ents)
    def wire(a, i, b, j): wires.append([a, i, b, j])
    parts, stock, both = wanted(products); target = {**parts, **{p: n + both.get(p, 0) for p, n in stock.items()}}
    order = [*parts, *stock]; groups = [[] for _ in range(makers + partcells + 1)]
    for k, i in enumerate(parts): groups[k % partcells].append(i)
    for k, i in enumerate(i for i in stock if i not in WET): groups[partcells + k % makers].append(i)
    groups[-1] = [i for i in stock if i in WET]
    fast = lambda x, y, d, **k: add("fast-inserter", x + .5, y + .5, direction=d, **k)
    pole = lambda x, y: add("small-electric-pole", x + .5, y + .5)
    # the brain, west of the cells
    T = add("constant-combinator", .5, .5, control_behavior=signals(target)); K = add("constant-combinator", .5, 1.5, control_behavior=signals({"signal-C": 1}))
    A = add("arithmetic-combinator", 1.5, 1, direction=0, control_behavior={"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation="-", output_signal=EACH, first_signal_networks=G, second_signal_networks=R)})
    B = add("decider-combinator", .5, 4, direction=0, control_behavior={"decider_conditions": {"conditions": [dict(first_signal=C, constant=CLOCK, comparator="<")], "outputs": [dict(signal=C, copy_count_from_input=True)]}})
    L = add("decider-combinator", 1.5, 4, direction=0, control_behavior={"decider_conditions": {"conditions": [
        dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=R), dict(first_signal=C, constant=1, comparator="=", first_signal_networks=R, compare_type="and"),
        dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=G, compare_type="or"), dict(first_signal=C, constant=1, comparator="≠", first_signal_networks=R, compare_type="and")],
        "outputs": [dict(signal=EACH, copy_count_from_input=False)]}})
    wire(T, GREEN, A, GREEN); wire(A, ORED, L, RED); wire(L, RED, B, RED); wire(B, RED, B, ORED); wire(B, RED, K, RED); wire(L, GREEN, L, OGREEN)
    clock, lists = (L, RED), (L, ORED)
    def cell(west, y, items, recipe=None, machine="assembling-machine-3"):
        nonlocal clock, lists
        ax, mx, d = (7, 5.5, W) if west else (10, 12.5, E); back = (d + 8) % 16
        gate = dict(control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal=C, constant=CLOCK - REST, comparator="<")}) if not recipe else {}
        i = fast(ax, y, back, **gate); p = pole(ax, y + 1)
        if recipe:
            n = {"refined-concrete": 10, "iron-gear-wheel": 14}.get(recipe, 5); o = fast(ax, y + 2, d, control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal={"name": recipe}, constant=n, comparator="<")}); m = add(machine, mx, y + 1.5, direction=0, recipe=recipe); return o
        fast(ax, y + 2, d); m = add(machine, mx, y + 1.5, direction=0, control_behavior={"set_recipe": True, "input_networks": G}); bx = 2.5 if west else 14.5
        rank = {j: len(order) - order.index(j) for j in items}
        P = add("constant-combinator", bx + (0 if west else 1), y + .5 if not west else y + .5, control_behavior=signals(rank)) if not west else add("constant-combinator", 3.5, y + 2.5, control_behavior=signals(rank))
        M = add("arithmetic-combinator", 2.5 if west else 14.5, y + 1 + (1 if west else 0), direction=0, control_behavior={"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation="*", output_signal=EACH, first_signal_networks=R, second_signal_networks=G)})
        s = add("selector-combinator", 3.5 if west else 15.5, y + 1 if west else y + 2, direction=0, control_behavior={"operation": "select", "select_max": True, "index_constant": 0})
        wire(M, GREEN, P, GREEN); wire(M, OGREEN, s, GREEN); wire(s, OGREEN, m, GREEN); q = pole(1 if west else 14, y + 1 if west else y + 2)
        if west: wire(*lists, M, RED); lists = (M, RED); wire(*clock, i, RED); clock = (i, RED)
        else: far.append((M, i))
        return m
    far = []; top = 0; y = top + 1
    for g in groups[:-1]: cell(True, y, g); y += 3
    hub = y + 3; bottom = hub + 2
    # materials: the mixed belt x=3 comes up from the south, two arms empty its end into a chest, two more keep some of each on the loop, over a stub that joins the outer lane
    hubs = []; stub = {}; read = {"circuit_enabled": False, "circuit_read_hand_contents": True, "circuit_contents_read_mode": 2}; few = {i: 4 for i in RAW}; few.update({"iron-plate": 24, "iron-gear-wheel": 14, "electronic-circuit": 14, "steel-plate": 10, "copper-plate": 10, "advanced-circuit": 8, "stone-brick": 8, "concrete": 10, "plastic-bar": 5})
    fast(4, hub, W); ch = add("steel-chest", 5.5, hub + .5); fast(5, hub - 1, N); outs = [fast(6, hub, W), fast(5, hub + 1, N)]; pole(6, hub - 1); pole(4, hub + 1)
    for x, v, d in [(3, -1, N), (3, -2, E), (4, -2, E), (5, -2, E), (7, 0, S), (7, 1, S), (5, 2, E), (6, 2, E), (7, 2, E)]: stub[x, v] = add("fast-transport-belt", x + .5, hub + v + .5, direction=d)
    for t in ((7, 0), (6, 2)): ents[stub[t] - 1]["control_behavior"] = read      # what waits to join the loop counts as well
    # out: what the loop is short of and the chest has. Back into the chest: what the loop has too much of, or parts of an old recipe would fill it
    low_ = {**few, **parts}; each = lambda op: {"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation=op, output_signal=EACH, first_signal_networks=R, second_signal_networks=G)}
    q = add("constant-combinator", .5, hub - 1.5, control_behavior=signals(low_)); a = add("arithmetic-combinator", 1.5, hub - 1, direction=0, control_behavior=each("-")); d = add("decider-combinator", 2.5, hub - 1, direction=0, control_behavior={"decider_conditions": {"conditions": [
        dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=R), dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=G, compare_type="and")], "outputs": [dict(signal=EACH, copy_count_from_input=False)]}})
    wire(q, RED, a, RED); wire(a, ORED, d, RED); wire(ch, GREEN, d, GREEN); setf = {"circuit_set_filters": True, "circuit_enabled": False}
    for o in outs: ents[o - 1].update(use_filters=True, control_behavior=setf); wire(d, ORED, o, RED)
    q2 = add("constant-combinator", .5, hub + 1.5, control_behavior=signals({**{i: 1000 for i in [*target, *FIXED]}, **{i: n + 3 for i, n in low_.items()}})); a2 = add("arithmetic-combinator", 1.5, hub + 2, direction=0, control_behavior={"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation="-", output_signal=EACH, first_signal_networks=G, second_signal_networks=R)})
    back = add("long-handed-inserter", 7.5, hub - 1.5, direction=E, use_filters=True, control_behavior=setf); wire(q2, RED, a2, RED); wire(a2, ORED, back, RED); hubs = [(ch, a), (ch, a2)]
    pole(2, hub)
    # the other side: the cell with lubricant, explosives, refined concrete, then the product chests
    ends = {}; y = top + 2; cell(False, y, groups[-1]); ends["lubricant"] = (12, y - 1); y += 4
    fixed = []
    for i, (mach, _, fluid) in FIXED.items():
        fixed.append(cell(False, y, None, i, mach)); y += 4 if fluid else 3
        if fluid: ends[i] = (12 if mach[0] == "a" else 11, y - 5)
    y += 1
    alone = [i for i in stock if i not in both]; lots = [[i] for i in both] + [alone[k:k + 5] for k in range(0, len(alone), 5)]; chests = []
    r = y
    while lots:
        if (r - y) % 5 == 2: pole(10, r)
        else:
            g = lots.pop(0); c = {}
            if g[0] in both: c = dict(control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal={"name": g[0]}, constant=both[g[0]], comparator=">")})
            a = fast(10, r, W, filters=[{"index": j + 1, "name": i, "quality": "normal", "comparator": "="} for j, i in enumerate(g)], use_filters=True, **c); ch = add("steel-chest", 11.5, r + .5); chests.append((ch, a if c else None))
        r += 1
    low = max(r, bottom + 1)
    if (r - y) % 5 < 3: pole(10, r)
    # the loop: up on x=8, down on x=9
    ring = {}
    for v in range(top, low + 1): ring[8, v] = add("fast-transport-belt", 8.5, v + .5, direction=E if v == top else N); ring[9, v] = add("fast-transport-belt", 9.5, v + .5, direction=W if v == low else S)
    def look(t): ents[ring[t] - 1]["control_behavior"] = read; return ring[t]
    eye = look((8, 1)); wire(A, RED, eye, RED); last = eye      # everything on the loop and in the chests
    # long wires go along the belts of the loop: belts without a control only pass them on
    def carry(start, colour, goals, xs=(8,)):
        """Wire from a belt of the loop to entities further away, belt by belt."""
        at = start
        for g_, slot in sorted(goals, key=lambda q: ents[q[0] - 1]["position"]["y"]):
            p = ents[g_ - 1]["position"]
            while abs(p["y"] - ents[at - 1]["position"]["y"]) > 6: nxt = ring[8, int(ents[at - 1]["position"]["y"]) + 6]; wire(at, colour, nxt, colour); at = nxt
            wire(at, colour, g_, slot)
    carry(eye, RED, [(c, RED) for c, _ in chests]); carry(eye, GREEN, [(a, GREEN) for _, a in hubs] + [(a, GREEN) for _, a in chests if a] + [(o, GREEN) for o in fixed] + [(stub[7, 0], GREEN), (stub[6, 2], GREEN)])
    M, i = far[0]; at = lambda x, y: next(e["entity_number"] for e in ents if e["position"] == dict(x=x + .5, y=y + .5)); wire(at(7, 1), RED, i, RED); wire(L, ORED, at(7, 2), RED); wire(at(7, 2), RED, at(10, 3), RED); wire(at(10, 3), RED, M, RED)
    return ents, wires, target, ends, (3, hub), hubs[0][0], low


# ---- in a finished base, in place of the late mall
def belts(b, root, stops, extra=()):
    """Lay the mixed belt: a tree of belts that ends at the root tile, heading north. stops: {item: {belt tile: (arm tile, direction, arm)}}.
    Every time the item that costs the fewest new pieces is joined. Returns [(item, arm tile, direction, arm)] and the first tile of each branch."""
    import heapq
    from automall import VEC, put
    x0, y0, x1, y1 = b.ring; fed = set()
    for t, e in b.tile.items():
        if "belt" in e["name"] or "splitter" in e["name"]:
            if e["name"].endswith("underground-belt") and e.get("type") == "input": continue
            v = VEC[(e.get("direction", 0) or 0) % 16]; fed.add((t[0] + v[0], t[1] + v[1]))
    free = lambda t: t not in b.tile and t not in extra and x0 < t[0] < x1 and y0 < t[1] < y1
    ways = lambda t, v, i: b.tile.get((t[0] - v[0] * i, t[1] - v[1] * i), {})
    tree = {}; todo = {i: dict(l) for i, l in stops.items()}; done = []; heads = []; span = 7

    def join(t, d):                                             # tiles from which a belt can push onto this one from the side
        return [((t[0] - VEC[k][0], t[1] - VEC[k][1]), k) for k in ((d + 4) % 16, (d + 12) % 16)]
    while todo:
        heap, best, back = [], {}, {}
        start = [(root, N)] if not tree else [q for t, (d, kind) in tree.items() if kind == "belt" and (t[0] - VEC[d][0], t[1] - VEC[d][1]) in tree or t in heads for q in join(t, d) + ([((t[0] - VEC[d][0], t[1] - VEC[d][1]), d)] if t in heads else [])]
        hit = next(((i, t) for t, (d, kind) in tree.items() if kind == "belt" for i, l in todo.items() if t in l and l[t][0] not in b.tile), None)
        if hit: i, t = hit; done.append((i, *todo.pop(i)[t])); b.tile[done[-1][1]] = {"name": "reserved", "entity_number": 0}; continue
        for q in start: best[q] = 0; back[q] = None; heapq.heappush(heap, (0, q))
        found = None; seen = set()
        while heap:
            c, q = heapq.heappop(heap); t, d = q; v = VEC[d]
            if q in seen: continue
            seen.add(q)
            if not free(t): continue
            if t not in fed:
                for i, l in todo.items():
                    if t in l and l[t][0] not in b.tile and l[t][0] != t: found = q, i; break
                if found: break
            def go(n, e, l):
                if e < best.get(n, 1e9): best[n] = e; back[n] = (q, l); heapq.heappush(heap, (e, n))
            if t not in fed:
                for k in (d, (d + 4) % 16, (d + 12) % 16): go(((t[0] - VEC[k][0], t[1] - VEC[k][1]), k), c + 1, [(t, "belt", d)])
            for i in range(1, span + 1):
                z = (t[0] - v[0] * i, t[1] - v[1] * i); e = b.tile.get(z, {})
                if e.get("name") == "fast-underground-belt" and ((e.get("direction", 0) or 0) - d) % 8 == 0: break
                if free(z) and i > 1 and z not in fed: go(((z[0] - v[0], z[1] - v[1]), d), c + 2.2, [(t, "output", d), (z, "input", d)])
        assert found, ("no way for the mixed belt to", list(todo))
        q, i = found; t, d = q; tap = t; a = todo[i][t]; new = [(t, "belt", d)]
        while back[q]: q, l = back[q]; new += l
        if a[0] in {n[0] for n in new} or len({n[0] for n in new}) < len(new): del todo[i][tap]; continue      # the way would cross the arm or itself
        todo.pop(i); heads.append(tap)
        last = new[-1]; v = VEC[last[2]]; joined = (last[0][0] + v[0], last[0][1] + v[1])
        if joined in heads: heads.remove(joined)               # the branch goes on from its first belt
        for t, kind, d in new:
            tree[t] = (d, kind); put(b, dict(name="transport-belt" if kind == "belt" else "fast-underground-belt", position=dict(x=t[0] + .5, y=t[1] + .5), direction=d, **({"type": kind} if kind != "belt" else {})), "late mall")
        done.append((i, *a)); b.tile[a[0]] = {"name": "reserved", "entity_number": 0}
    for _, a, *_ in done: del b.tile[a]
    return done, heads, tree


def sources(b):
    """{item: {tile for the mixed belt: (tile of the arm, its direction, arm)}} for every belt or machine of the earlier stages that has the item."""
    import flow, score as Z, goalbase as Q
    from automall import VEC, STAGE
    now = [e for e in b.ents if e["_s"] < STAGE]; f = flow.trace(Z.Game(), [{**e, "entity_number": i + 1} for i, e in enumerate(now)], None, Q.supplied(b)); out = {}
    for item in RAW:
        bit = f.b(item); l = [parts[0][0] for k, parts in f.belt.items() if "transport-belt" in f.ents[k]["name"] and ((f.have[parts[0][1]] | f.have[parts[0][2]]) & bit if item not in ("coal", "stone") else f.have[parts[0][1]] == f.have[parts[0][2]] == bit)]      # coal or stone that shares a belt is only there while the furnaces take it
        makers = {e["entity_number"] for e in now if e.get("recipe") == item}; l += [t for t, e in b.tile.items() if e["entity_number"] in makers]; m = out[item] = {}
        for t in l:
            for d, v in VEC.items():
                for n, arm in ((2, "long-handed-inserter"), (1, "fast-inserter")):
                    a, z = (t[0] + v[0] * n, t[1] + v[1] * n), (t[0] + 2 * v[0] * n, t[1] + 2 * v[1] * n)
                    if a not in b.tile and z not in b.tile: m[z] = (a, (d + 8) % 16, arm)
    return out


def install(b, tries=int(os.environ.get("TRIES", 3))):
    import mallgen, robotnet, pickle
    from collections import defaultdict
    from automall import tiles, put, pipeline, at_, STAGE
    ents, wires, want, ends, line, hub, low = build(mallgen.products()); b.auto = want; shape = {t for e in ents for t in tiles(e)}; W_, H_ = max(x for x, _ in shape) + 1, max(y for _, y in shape) + 1; x0, y0, x1, y1 = b.ring
    src = sources(b); near = {f: [t for t, v in b.pipes.items() if v[0] == f and b.tile[t]["name"] == "pipe"] for f in ("water", "lubricant")}
    S_ = {(x, y0 - 1): 0 for x in range(x0 - 1, x1 + 1)}
    for y in range(y0, y1 + 1):
        r = 0; S_[x0 - 1, y] = 0
        for x in range(x0, x1 + 1): r += (x, y) in b.tile; S_[x, y] = S_[x, y - 1] + r
    spots = []; gap = lambda t, l: min(abs(t[0] - p) + abs(t[1] - q) for p, q in l); some = {i: list(l)[::max(1, len(l) // 60)] for i, l in src.items()}
    for x in range(x0 + 5, x1 - W_ - 5, 2):
        for y in range(y0 + 5, y1 - H_ - 5, 2):
            if S_[x + W_, y + H_] - S_[x - 2, y + H_] - S_[x + W_, y - 2] + S_[x - 2, y - 2]: continue
            spots.append((sum(gap((x + 11, y + 4), l) for l in near.values()) * .25 + sum(gap((x + 3, y + H_), l) for l in some.values()) * .15, x, y))
    assert spots, "no room"; spots.sort(); pick = []
    for s in spots:
        if all(abs(s[1] - p[1]) + abs(s[2] - p[2]) > 14 for p in pick): pick.append(s)
        if len(pick) >= tries: break
    best = None; raw = pickle.dumps(b)
    for _, x, y in pick:
        c = pickle.loads(raw)
        try: n = place(c, x, y, src)
        except AssertionError as e: print("  at", (x, y), str(e)[:150]); continue
        print("  at", (x, y), "pieces", n)
        if best is None or n < best[0]: best = n, c
    return best[1]


def place(b, x, y, src):
    import mallgen, robotnet
    from collections import defaultdict
    from automall import tiles, put, pipeline, at_, STAGE
    ents, wires, want, ends, line, hub, low = build(mallgen.products()); first = len(b.ents); red = {q for a, i, z, j in b.wires for q in (a, z) if i != COPPER and "pole" in b.ents[q - 1]["name"]}; assert not red, "poles carry signals already"
    for e in ents: put(b, {**e, "position": dict(x=e["position"]["x"] + x, y=e["position"]["y"] + y)}, "late mall")
    b.wires += [[a + first, i, z + first, j] for a, i, z, j in wires]; spot = {e["entity_number"]: at_(b, e["entity_number"]) for e in b.ents if "pole" in e["name"] and e["_s"] <= STAGE}; at = {n: p for n, p in spot.items() if n > first}; old = {n: p for n, p in spot.items() if n <= first}
    done = [min(at)]; left = set(at) - set(done)
    while left:
        d, a, z = min((math.dist(at[a], at[z]), a, z) for a in done for z in left); assert d <= 7.5, ("pole", d, at[z]); b.wires.append([a, COPPER, z, COPPER]); done.append(z); left.discard(z)
    taps, heads, tree = belts(b, (line[0] + x, line[1] + y), src, {(u + x + i, v + y) for u, v in ends.values() for i in range(-1, 2)})
    for k, (u, v) in ends.items(): pipeline(b, "lubricant" if k == "lubricant" else "water", (u + x, v + y), "late mall")

    def power(start, target=None):
        way, end = robotnet.chain(b.tile, old, b.ring, start, limit=20000); last = end
        for p in way: n = put(b, dict(name="small-electric-pole", position=dict(x=p[0] + .5, y=p[1] + .5)), "late mall"); b.wires.append([last, COPPER, n, COPPER]); last = n; old[n] = at_(b, n)
        if target: d, a = min((math.dist(at_(b, last), q), a) for a, q in target.items()); assert d <= 7.5; b.wires.append([last, COPPER, a, COPPER])
    W_, H_ = 17, low + 1; power([(x + i, y + j) for i in range(-3, W_ + 3) for j in range(-3, H_ + 3) if any(math.dist((x + i + .5, y + j + .5), q) <= 7.4 for q in at.values())], at); old.update(at)
    talk = [(hub + first, RED)]
    for i, a, d, arm in taps:
        n = put(b, dict(name=arm, position=dict(x=a[0] + .5, y=a[1] + .5), direction=d, filters=[{"index": 1, "name": i, "quality": "normal", "comparator": "="}], use_filters=True, control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal={"name": i}, constant=FAR.get(i, 100), comparator="<")}), "late mall"); talk.append((n, RED))
    for _, a, *_ in taps:
        if not any(abs(a[0] + .5 - q[0]) <= 2.5 and abs(a[1] + .5 - q[1]) <= 2.5 for q in old.values()): power([(a[0] + u, a[1] + v) for u in range(-2, 3) for v in range(-2, 3)])
    for t in heads: b.tile[t]["control_behavior"] = {"circuit_enabled": False, "circuit_read_hand_contents": True, "circuit_contents_read_mode": 2}; talk.append((b.tile[t]["entity_number"], RED))
    # the signal goes along the poles that stand anyway
    graph = defaultdict(set)
    for a, i, z, j in b.wires:
        if i == COPPER and a in old and z in old: graph[a].add(z); graph[z].add(a)
    dist = lambda n, p: math.dist(at_(b, n), old[p]); ports = {n: min(old, key=lambda p: dist(n, p)) for n, _ in talk}
    for n, p in ports.items(): assert dist(n, p) <= 7.5, ("signal", at_(b, n)); b.wires.append([n, RED, p, RED])
    have = {ports[talk[0][0]]}; goals = set(ports.values()) - have
    # poles that already pass signals inside the mall stay out
    own = {q for a, i, z, j in wires for q in (a + first, z + first) if i == RED and "pole" in b.ents[q - 1]["name"]}; assert not own & set(ports.values()), "mixed up signals"
    while goals:
        back = {p: None for p in have}; queue = list(have); end = None
        for p in queue:
            if p in goals: end = p; break
            for q in graph[p]:
                if q not in back and q not in own: back[q] = p; queue.append(q)
        assert end, "no poles for the signal"
        while back[end]: b.wires.append([end, RED, back[end], RED]); have.add(end); end = back[end]
        goals -= have
    b.tapped = {i: a for i, a, *_ in taps}; return len(b.ents) - first


if __name__ == "__main__":
    import pickle, sys, robotnet
    from automall import drop
    b = pickle.load(open(sys.argv[1], "rb")); drop(b)
    if "ports" not in sys.argv: robotnet.network(b)
    b = install(b); print(len(b.ents), "pieces;", b.tapped); pickle.dump(b, open(sys.argv[2], "wb"))
