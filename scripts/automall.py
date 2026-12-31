"""A mall that decides by circuit what to make. A few assemblers take their recipe from the circuit network, logistic robots bring the ingredients,
and every product ends in a provider chest. It replaces one machine per product with the belts between them.

    stock (roboport) - wanted (constant) = missing        every CLOCK ticks a latch keeps the list of what is missing, so that recipes change at one moment
    missing x rank (constant)                              ingredients rank above what is made from them
    selector n of each cell takes the n-th of the list     assembler: recipe from the selector, ingredients to the requester chest
"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__)); GAME = json.load(open(os.path.join(HERE, "score-data.json")))["recipes"]
RAW = ("iron-plate", "copper-plate", "steel-plate", "stone", "stone-brick", "coal", "sulfur", "plastic-bar", "iron-gear-wheel", "electronic-circuit", "advanced-circuit", "battery", "engine-unit", "concrete")      # taken from belts of the base
WET = ("express-transport-belt", "express-underground-belt", "express-splitter")      # need lubricant: a cell of their own
FIXED = {"explosives": ("chemical-plant", {"coal": 20, "sulfur": 20}, "water"), "refined-concrete": ("assembling-machine-3", {"concrete": 60, "iron-stick": 30, "steel-plate": 6}, "water")}
CLOCK, REST = 720, 120                                         # ticks between two looks at the list; the arms stop so long before it, or they get stuck with a part of the old recipe in hand
RED, GREEN, ORED, OGREEN, COPPER = 1, 2, 3, 4, 5


def wanted(products, stock=10):
    """{item: how many to keep}, in the order in which they can be made."""
    want = {}; order = []
    def visit(i, n):
        if i in RAW or i not in GAME or i in ("lubricant", "water"): return
        if i not in FIXED:
            for j, m in GAME[i]["i"].items(): visit(j, m)
            if i not in order: order.append(i)
            want[i] = max(want.get(i, 0), n)
        else:
            for j, m in FIXED[i][1].items(): visit(j, m)
    for p in products: visit(p, 0)
    for i in list(want):                                        # enough parts for three crafts of what needs the most
        n = max([6 * GAME[k]["i"].get(i, 0) for k in want] + [2 * f[1].get(i, 0) for f in FIXED.values()] + [0]); want[i] = max(n, 0)
    for p in products: want[p] = max(want[p], 1 if p in ("nuclear-reactor",) else 5 if p in ("centrifuge", "steam-turbine", "heat-exchanger", "train-stop") else 100 if p in ("rail", "gate", "express-transport-belt") else stock)
    return {i: want[i] for i in order if want[i] > 0}


def signals(d): return {"sections": {"sections": [{"index": 1, "filters": [{"index": k + 1, "name": i, "quality": "normal", "comparator": "=", "count": n, **({"type": "virtual"} if i.startswith("signal-") else {})} for k, (i, n) in enumerate(d.items())]}]}}
EACH = {"type": "virtual", "name": "signal-each"}; C = {"type": "virtual", "name": "signal-C"}; R, G = dict(red=True, green=False), dict(red=False, green=True)


def build(products, cells=4, ports=1):
    """Blueprint entities and wires. Rows of cells, each: requester, arm, assembler, arm, provider."""
    ents, wires = [], []
    def add(name, x, y, **k): ents.append(dict(entity_number=len(ents) + 1, name=name, position=dict(x=x, y=y), **k)); return len(ents)
    def wire(a, i, b, j): wires.append([a, i, b, j])
    want = wanted(products); rank = {i: len(want) - k for k, i in enumerate(want)}; wets = {i: n for i, n in rank.items() if i in WET}; rank = {i: n for i, n in rank.items() if i not in WET}
    port = add("roboport", 2, 2)
    T = add("constant-combinator", 5.5, .5, direction=0, control_behavior=signals(want)); P = add("constant-combinator", 5.5, 1.5, control_behavior=signals(rank)); K = add("constant-combinator", 5.5, 2.5, control_behavior=signals({"signal-C": 1}))
    A = add("arithmetic-combinator", 7.5, 1, direction=0, control_behavior={"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation="-", output_signal=EACH, first_signal_networks=G, second_signal_networks=R)})
    B = add("decider-combinator", 8.5, 1, direction=0, control_behavior={"decider_conditions": {"conditions": [dict(first_signal=C, constant=CLOCK, comparator="<")], "outputs": [dict(signal=C, copy_count_from_input=True)]}})
    L = add("decider-combinator", 9.5, 1, direction=0, control_behavior={"decider_conditions": {"conditions": [
        dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=R), dict(first_signal=C, constant=1, comparator="=", first_signal_networks=R, compare_type="and"),
        dict(first_signal=EACH, constant=0, comparator=">", first_signal_networks=G, compare_type="or"), dict(first_signal=C, constant=1, comparator="≠", first_signal_networks=R, compare_type="and")],
        "outputs": [dict(signal=EACH, copy_count_from_input=False)]}})
    M = add("arithmetic-combinator", 10.5, 1, direction=0, control_behavior={"arithmetic_conditions": dict(first_signal=EACH, second_signal=EACH, operation="*", output_signal=EACH, first_signal_networks=R, second_signal_networks=G)})
    wire(port, RED, A, RED); wire(T, GREEN, A, GREEN); wire(A, ORED, L, RED); wire(L, RED, B, RED); wire(B, RED, B, ORED); wire(B, RED, K, RED)
    wire(L, GREEN, L, OGREEN); wire(L, ORED, M, RED); wire(M, GREEN, P, GREEN); hang = add("small-electric-pole", 6.5, 3.5); wire(L, ORED, hang, RED)      # the list goes down along the poles to the last cell
    arm = lambda x, y, d, **k: add("fast-inserter", x, y, direction=d, **k)
    chest = lambda x, y, name, **k: add(name, x, y, **k)
    poles = []; pole = lambda x, y: poles.append(add("small-electric-pole", x, y))
    last, lastarm = (M, OGREEN), (L, RED); bot = 5
    for n in range(cells + 1):                                  # the last one is the cell with lubricant
        wet = n == cells; y = bot + 3 * n + (1 if wet else 0); cond = dict(control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal=C, constant=CLOCK - REST, comparator="<")})
        q = chest(.5, y + .5, "requester-chest", control_behavior={"set_requests": True, "read_contents": False}, request_filters={"sections": [{"index": 1}], "trash_not_requested": True})
        i = arm(1.5, y + .5, 12, **cond); m = add("assembling-machine-3", 3.5, y + .5, direction=0, control_behavior={"set_recipe": True, "read_ingredients": True, "input_networks": G, "output_networks": R})
        arm(5.5, y + .5, 12); chest(6.5, y + .5, "passive-provider-chest"); pole(1.5, y + 1.5)
        s = add("selector-combinator", 7.5, y, direction=0, control_behavior={"operation": "select", "select_max": True, "index_constant": 0 if wet else n})
        if wet:
            P2 = add("constant-combinator", 8.5, y + 2.5, control_behavior=signals(wets)); M2 = add("arithmetic-combinator", 8.5, y, direction=0, control_behavior=ents[M - 1]["control_behavior"]); wire(M2, GREEN, P2, GREEN); wire(hang, RED, M2, RED); last = (M2, OGREEN)
        wire(*last, s, GREEN); last = (s, GREEN); wire(s, OGREEN, m, GREEN); wire(m, RED, q, RED); wire(*lastarm, i, RED); lastarm = (i, RED); pole(5.5, y + 1.5); wire(hang, RED, poles[-1], RED); hang = poles[-1]
    ends = {"lubricant": (3, y - 2)}; y += 4
    for item, (mach, req, fluid) in FIXED.items():
        n = 100 if item == "refined-concrete" else 60
        chest(.5, y + .5, "requester-chest", request_filters={"sections": [{"index": 1, "filters": [{"index": k + 1, "name": j, "quality": "normal", "comparator": "=", "count": c} for k, (j, c) in enumerate(req.items())]}]})
        arm(1.5, y + .5, 12); m = add(mach, 3.5, y + 1.5 if False else y + .5, direction=0, recipe=item); o = arm(5.5, y + .5, 12, control_behavior={"circuit_enabled": True, "circuit_condition": dict(first_signal={"name": item}, constant=n, comparator="<")})
        z = chest(6.5, y + .5, "passive-provider-chest"); wire(o, RED, z, RED); pole(1.5, y + 1.5); pole(5.5, y + 1.5); ends[item] = (3, y - 2); y += 4
    chest(8.5, 3.5, "storage-chest"); chest(9.5, 3.5, "storage-chest")
    return ents, wires, want, ends



# ---- in place of the late mall of a finished base
STAGE, REACH = 10, 24.5                                        # half the width of the ground that a roboport serves with logistic robots
VEC = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}


def drop(b):
    """Take the old late mall away, with the belts, pipes and smelters' inputs that only it used."""
    gone = {"late mall"} | {k for k in b.site if k.startswith("raw ") and b.site[k][3] == STAGE}
    starts = [(x, y) for k in gone if k != "late mall" for _, x, y, _ in [b.site[k]]]; out = set()
    for e in b.ents:
        n = e["entity_number"]
        if e["_s"] == STAGE and b.part.get(n) in gone | {None}: out.add(n)
    for x, y in starts:                                        # their belts under the wall
        for q in range(y, y - 40, -1):
            e = b.tile.get((x, q))
            if e and e["_s"] >= 90 and "belt" in e["name"]: out.add(e["entity_number"])
    b.site = {k: v for k, v in b.site.items() if k not in gone}; b.links = [l for l in b.links if l[1] not in gone and l[3] not in gone]; remove(b, out)


def remove(b, out):
    b.ents = [e for e in b.ents if e["entity_number"] not in out]; b.tile = {t: e for t, e in b.tile.items() if e["entity_number"] not in out}; b.pipes = {t: v for t, v in b.pipes.items() if t in b.tile}; b.open_joints = [t for t in b.open_joints if t in b.tile]
    num = {e["entity_number"]: i + 1 for i, e in enumerate(b.ents)}; b.wires = [[num[a], c, num[z], d] for a, c, z, d in b.wires if a in num and z in num]
    for k in ("part", "net_of", "trunk"): setattr(b, k, {num[i]: v for i, v in getattr(b, k).items() if i in num})
    for e in b.ents: e["entity_number"] = num[e["entity_number"]]


def tiles(e):
    w, h = {"roboport": (4, 4), "assembling-machine-3": (3, 3), "chemical-plant": (3, 3), "arithmetic-combinator": (1, 2), "decider-combinator": (1, 2), "selector-combinator": (1, 2)}.get(e["name"], (1, 1))
    x, y = round(e["position"]["x"] - w / 2), round(e["position"]["y"] - h / 2); return [(x + i, y + j) for i in range(w) for j in range(h)]


def put(b, e, part):
    e = {**e, "entity_number": len(b.ents) + 1, "_s": STAGE}; b.ents.append(e); b.part[e["entity_number"]] = part
    for t in tiles(e): assert t not in b.tile, (t, e["name"], b.tile[t]["name"]); b.tile[t] = e
    return e["entity_number"]


def pipeline(b, fluid, goal, part, far=400):
    """Lay the cheapest pipe from the goal tile to a pipe that carries the fluid: pairs of underground pipes, plain pipes at the corners."""
    import heapq
    nets = {t: (b.tile[t]["name"], v[0]) for t, v in b.pipes.items()}; x0, y0, x1, y1 = b.ring; heads = {t for t, (n, _) in nets.items() if n == "pipe-to-ground"}
    wet = {t for t, e in b.tile.items() if e["name"] in ("chemical-plant", "oil-refinery", "assembling-machine-2", "assembling-machine-3", "storage-tank", "boiler", "steam-engine", "offshore-pump")}
    free = lambda t: t not in b.tile and x0 < t[0] < x1 and y0 < t[1] < y1
    lone = lambda t: free(t) and not any((t[0] + v[0], t[1] + v[1]) in nets or (t[0] + v[0], t[1] + v[1]) in wet for v in VEC.values())      # a plain pipe joins everything beside it
    start = [((goal[0] + v[0], goal[1] + v[1]), d) for d, v in VEC.items()]; best = {q: 1 for q in start}; back = {q: (None, [(goal, "pipe", 0)]) for q in start}; heap = [(1, q) for q in start]; heapq.heapify(heap); seen = set()      # (next tile, direction)
    while heap:
        c, q = heapq.heappop(heap); t, d = q; v = VEC[d]
        if q in seen: continue
        seen.add(q)
        if nets.get(t) == ("pipe", fluid):
            new = []
            while q: q, l = back[q]; new += l
            for t, name, d in new: put(b, dict(name=name, position=dict(x=t[0] + .5, y=t[1] + .5), **({"direction": d} if name != "pipe" else {})), part); b.pipes[t] = (fluid, set())
            return len(new)
        if not free(t) or c > far: continue
        def go(n, e, l):
            if e < best.get(n, 1e9): best[n] = e; back[n] = (q, l); heapq.heappush(heap, (e, n))
        if lone(t):
            for k, w in VEC.items():
                if (k - d) % 16 != 8: go(((t[0] + w[0], t[1] + w[1]), k), c + 1, [(t, "pipe", 0)])
        for i in range(1, 11):
            z = (t[0] + v[0] * i, t[1] + v[1] * i)
            if z in heads and (b.tile[z].get("direction", 0) - d) % 8 == 0: break
            if free(z): go(((z[0] + v[0], z[1] + v[1]), d), c + 2 + i * .001, [(t, "pipe-to-ground", (d + 8) % 16), (z, "pipe-to-ground", d)])
    raise AssertionError(("no way for", fluid, goal))


def install(b, cells=4):
    import mallgen, robotnet
    ents, wires, want, ends = build(mallgen.products(), cells); ports = [(e["position"]["x"], e["position"]["y"]) for e in b.ents if e["name"] == "roboport"]; b.auto = want
    shape = {t for e in ents for t in tiles(e)}; W, H = max(x for x, _ in shape) + 1, max(y for _, y in shape) + 1; x0, y0, x1, y1 = b.ring; near = {f: [t for t, v in b.pipes.items() if v[0] == f and b.tile[t]["name"] == "pipe"] for f in ("water", "lubricant")}
    from itertools import accumulate
    X, Y = range(x0, x1 + 1), range(y0, y1 + 1); S = {(x, y0 - 1): 0 for x in range(x0 - 1, x1 + 1)}
    for y in Y:
        r = 0; S[x0 - 1, y] = 0
        for x in X: r += (x, y) in b.tile; S[x, y] = S[x, y - 1] + r
    spots = []
    for x in range(x0 + 5, x1 - W - 5):
        for y in range(y0 + 5, y1 - H - 5):
            if S[x + W, y + H] - S[x - 2, y + H] - S[x + W, y - 2] + S[x - 2, y - 2]: continue
            if not any(max(abs(x + 2 - p), abs(y + 2 - q)) <= 50 for p, q in ports): continue
            spots.append((sum(min(abs(x + 3 - p) + abs(y + 20 - q) for p, q in near[f]) for f in near), x, y))
    assert spots, "no room"; _, x, y = min(spots); first = len(b.ents)
    for e in ents: put(b, {**e, "position": dict(x=e["position"]["x"] + x, y=e["position"]["y"] + y)}, "late mall")
    b.wires += [[a + first, i, z + first, j] for a, i, z, j in wires]
    at = {e["entity_number"]: (e["position"]["x"], e["position"]["y"]) for e in b.ents if "pole" in e["name"] and e["entity_number"] > first}; old = {e["entity_number"]: (e["position"]["x"], e["position"]["y"]) for e in b.ents[:first] if "pole" in e["name"] and e["_s"] < STAGE}
    import math
    done = [min(at)]; left = set(at) - set(done)
    while left:                                                 # shortest wires between its own poles
        d, a, z = min((math.dist(at[a], at[z]), a, z) for a in done for z in left); assert d <= 7.5, d; b.wires.append([a, COPPER, z, COPPER]); done.append(z); left.discard(z)
    pipes = {}
    for k, (u, v) in ends.items(): pipes[k] = pipeline(b, "lubricant" if k == "lubricant" else "water", (u + x, v + y), "late mall")
    def power(start, target):
        way, end = robotnet.chain(b.tile, old, b.ring, start); last = end; new = []
        for p in way: n = put(b, dict(name="small-electric-pole", position=dict(x=p[0] + .5, y=p[1] + .5)), "late mall"); b.wires.append([last, COPPER, n, COPPER]); last = n; new.append(n)
        for n in new: old[n] = at_(b, n)
        if target: d, a = min((math.dist(at_(b, last), q), a) for a, q in target.items()); assert d <= 7.5; b.wires.append([last, COPPER, a, COPPER])
        return len(way)
    n = power([(x + i, y + j) for i in range(-3, W + 3) for j in range(-3, H + 3) if any(math.dist((x + i + .5, y + j + .5), q) <= 7.4 for q in at.values())], at); old.update(at)
    print("circuit mall at", (x, y), len(ents), "pieces, pipes", pipes, "poles", n)
    ports.append((x + 2, y + 2)); taps(b, ports, old, power); return b


def at_(b, n): e = b.ents[n - 1]; return e["position"]["x"], e["position"]["y"]


def taps(b, ports, poles, power):
    """One filtered arm and one provider chest beside a belt that carries the item, in reach of the robots."""
    import flow, score as S, goalbase as G
    now = [e for e in b.ents if e["_s"] <= STAGE and b.part.get(e["entity_number"]) != "late mall"]; f = flow.trace(S.Game(), [{**e, "entity_number": i + 1} for i, e in enumerate(now)], None, G.supplied(b))
    miss = []; todo = list(RAW)
    for item in todo:
        bit = f.b(item); best = None
        places = [(parts[0][0], (f.have[parts[0][1]] | f.have[parts[0][2]]) != bit) for k, parts in f.belt.items() if "transport-belt" in f.ents[k]["name"] and f.beltinfo[k][0] == "belt" and (f.have[parts[0][1]] | f.have[parts[0][2]]) & bit]
        makers = {e["entity_number"] for e in now if e.get("recipe") == item}; places += [(t, 5) for t, e in b.tile.items() if e["entity_number"] in makers]      # or from the machine itself
        for t, dear in places:
            for d, w, l in [(d, w, l) for d, w in VEC.items() for l in (1, 2)]:      # a long arm reaches over one tile
                a, z = (t[0] + l * w[0], t[1] + l * w[1]), (t[0] + 2 * l * w[0], t[1] + 2 * l * w[1])
                if a in b.tile or z in b.tile or not any(abs(z[0] + .5 - p) < REACH and abs(z[1] + .5 - q) < REACH for p, q in ports): continue
                if any(b.tile.get((z[0] + VEC[c][0], z[1] + VEC[c][1]), {"name": ""})["name"].endswith("inserter") for c in VEC): continue
                live = any(abs(a[0] + .5 - q[0]) <= 2.5 and abs(a[1] + .5 - q[1]) <= 2.5 for q in poles.values()); c = (0 if live else 3) + dear + 2 * l
                if best is None or c < best[0]: best = c, t, a, z, d, live, l
        if not best:
            if item in todo[len(RAW):]: miss.append(item); continue
            todo.append(item); spot = None                      # one more roboport beside it, then look again
            for (x, y), _ in places:
                for i in range(-22, 19, 2):
                    for j in range(-22, 19, 2):
                        s = (x + i, y + j); own = {(s[0] + u, s[1] + v) for u in range(4) for v in range(4)}
                        if own & b.tile.keys() or not any(max(abs(s[0] + 2 - p), abs(s[1] + 2 - q)) <= 50 for p, q in ports): continue
                        if spot is None or max(abs(i + 2), abs(j + 2)) < spot[0]: spot = max(abs(i + 2), abs(j + 2)), s
            if spot:
                s = spot[1]; put(b, dict(name="roboport", position=dict(x=s[0] + 2, y=s[1] + 2)), "late mall"); ports.append((s[0] + 2, s[1] + 2)); print("roboport for", item, s, "poles", power([(s[0] + i, s[1] + j) for i in range(-1, 5) for j in range(-1, 5)], None))
            continue
        _, t, a, z, d, live, l = best
        put(b, dict(name="fast-inserter" if l == 1 else "long-handed-inserter", position=dict(x=a[0] + .5, y=a[1] + .5), direction=(d + 8) % 16, filters=[{"index": 1, "name": item, "quality": "normal", "comparator": "="}], use_filters=True), "late mall")
        put(b, dict(name="passive-provider-chest", position=dict(x=z[0] + .5, y=z[1] + .5), bar=8), "late mall"); n = 0
        if not live: n = power([(a[0] + i, a[1] + j) for i in range(-2, 3) for j in range(-2, 3)], None)
        print("tap", item, t, "poles", n)
    print("no tap for", miss)


if __name__ == "__main__" and len(__import__("sys").argv) > 2:
    import pickle, sys
    b = pickle.load(open(sys.argv[1], "rb")); drop(b); import robotnet; robotnet.network(b); install(b, int(os.environ.get("CELLS", 4))); pickle.dump(b, open(sys.argv[2], "wb")); sys.exit()


if __name__ == "__main__":
    import mallgen
    e, w, want, ends = build(mallgen.products()); print(len(e), "pieces", want, ends)
