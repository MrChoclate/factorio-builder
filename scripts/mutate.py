"""Change a blueprint at random and keep what is better.

  python3 scripts/mutate.py block.txt                         improve it for about 50 seconds
  python3 scripts/mutate.py old.txt new.txt --compare         say which of two versions is better

Options
  --with other.txt ...   the rest of the base, so that the time score sees the block in its place (else ideal blocks fill in)
  --seconds 50           how long to search            --jobs 4     processes that search side by side
  --tries 2000           instead of seconds: changes per process and round, so that the same seed gives the same result
  --seed 1               another seed searches elsewhere
  --rounds 4             after each round every process goes on from the best version so far
  --out new.txt          where the best version goes (default: <name>-mutated.txt here; the original is never overwritten)
  --game DIR             a Factorio folder: after each round the headless game measures up to six of the steps towards the best
                         version, and the search goes on from the cheapest one that makes as much as the original there

A change must leave the block working: the same things come in and go out at the same places, every item still gets where
it is needed, belts and inserters are fast enough, poles reach everything, nothing overlaps, and no product gets slower.
Then two numbers decide:
  time   the score of score.py, averaged over its build orders. It jumps by up to two minutes for no reason, so a difference below
         NOISE is a tie.
  cost   what the block takes to make and place: ore + seconds of crafting + 3 per piece + 0.1 per kW. It breaks ties.
"""
import json, math, multiprocessing, os, random, sys, time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import score as S
from flow import trace, VEC, N, E, W
from bplib import encode

NOISE = 180.0                                                 # seconds
SLOWER = {"fast-inserter": "inserter", "fast-transport-belt": "transport-belt", "fast-underground-belt": "underground-belt", "fast-splitter": "splitter",
          "express-transport-belt": "fast-transport-belt", "express-underground-belt": "fast-underground-belt", "express-splitter": "fast-splitter",
          "assembling-machine-3": "assembling-machine-2", "assembling-machine-2": "assembling-machine-1", "steel-furnace": "stone-furnace",
          "electric-furnace": "steel-furnace", "medium-electric-pole": "small-electric-pole", "bulk-inserter": "fast-inserter"}
FASTER = {b: a for a, b in SLOWER.items()}
BELTS = ("transport-belt", "underground-belt", "splitter")


class Block:
    """A blueprint's entities and the places where things enter and leave it."""
    def __init__(s, ents, wires, supply, exits, poles_moved=False):
        s.ents, s.wires, s.supply, s.exits, s.poles_moved = ents, wires, supply, exits, poles_moved

    def copy(s): return Block(list(s.ents), s.wires, s.supply, s.exits, s.poles_moved)


class Judge:
    def __init__(s, g, bp, others=()):
        s.g, s.bp, s.others = g, bp, list(others)
        f = trace(g, bp["entities"], bp.get("wires"), busy=True)
        s.first = Block(bp["entities"], bp.get("wires"), f.supplied(), {p: m for p, m in s.exits(f).items()})
        s.faults = len(f.issues); s.kinds = Counter(k for k, _ in f.issues); s.short = len(f.shortages)
        eaten = {i for m in f.mach if m["ok"] for i in m["need"]}; gone = {i for l in s.first.exits.values() for i in l}
        s.goal = {i: f.made(i) for i in sorted({i for m in f.mach if m["ok"] and m["kind"] != "lab" for i in m["out"] if i in gone or i not in eaten or m.get("stock")})}
        s.mixed = s.mixes(f); s.blends = {tuple(f.names(m)) for m in s.blend(f)}
        s.base = s.time(s.first)

    def exits(s, f):
        out = defaultdict(set)
        for v in f.exits: out[f.where[v]] |= set(f.names(f.have[v]))
        return {p: frozenset(l) for p, l in out.items() if l}

    def mixes(s, f):
        """Arms that bring one machine several items from a belt. Such an arm can end up holding an item the machine is full of,
        and then the others wait for ever. Whether that happens depends on the arms beside it, so these arms stay as they were."""
        out = Counter()
        for m in f.mach:
            for rate, src, mask, _ in m["src"]:
                all_ = 0
                for u in src or (): all_ |= f.have[u] & mask
                if all_.bit_count() > 1: out[m["recipe"], tuple(sorted(f.names(all_))), rate] += 1
        return out

    def blend(s, f):
        """Which items share one lane. A new mix is refused: the item that arrives first can fill the lane and keep the other out."""
        return {m for m, c in zip(f.have, f.cap) if c < math.inf and m.bit_count() > 1}

    def trace(s, b): return trace(s.g, b.ents, None if b.poles_moved else b.wires, b.supply, busy=True)   # busy: everything that leaves is made at full speed

    def works(s, b):
        """The trace of a version that still does its job, or None."""
        try: f = s.trace(b)
        except (KeyError, StopIteration, IndexError): return None
        if len(f.issues) > s.faults or len(f.shortages) > s.short: return None
        if any(c > s.kinds[k] for k, c in Counter(k for k, _ in f.issues).items()): return None
        if f.supplied() != b.supply or s.exits(f) != b.exits: return None
        if s.mixes(f) != s.mixed or any(tuple(f.names(m)) not in s.blends for m in s.blend(f)) or any(f.made(i) < .995 * r for i, r in s.goal.items()): return None
        return f

    def clear(s, b):
        """Does the check also read it well without being told what comes in where? Loose belts near the border would look like inputs."""
        f = trace(s.g, b.ents, None if b.poles_moved else b.wires)
        return len(f.issues) <= s.faults and len(f.shortages) <= s.short and f.supplied() == b.supply

    def cost(s, b):
        c, kw = Counter(e["name"] for e in b.ents), 0.0
        total = 3.0 * len(b.ents)
        for n, k in c.items():
            if n in s.g.M: kw += s.g.M[n]["kw"] * k
            try: w = s.g.flat(n)
            except ValueError: continue
            total += k * sum(a if r in S.SOLID else 0 if r in S.OIL else a * s.g.R[r]["t"] for r, a in w.items())
        return total + .1 * kw

    def time(s, b):
        L = S.load(s.g, dict(s.bp, entities=b.ents, wires=None if b.poles_moved else b.wires), traced=trace(s.g, b.ents, None if b.poles_moved else b.wires, b.supply))
        l = [S.score(s.g, [*s.others, L], fill=not s.others, policies=(p,))["score"] for p in S.POLICIES]
        return min(l) if math.inf in l else sum(l) / len(l)


# ---- changes
def size(g, e):
    w, h = g.size.get(e["name"], (1, 1)); return (h, w) if e.get("direction", 0) // 4 * 4 % 16 in (E, W) else (w, h)

def tiles(g, e):
    w, h = size(g, e); x, y = e["position"]["x"], e["position"]["y"]; x0, y0 = math.floor(x - w / 2 + .51), math.floor(y - h / 2 + .51)
    return [(a, b) for a in range(x0, x0 + w) for b in range(y0, y0 + h)]

def kind(g, e): return "machine" if e["name"] in g.M else g.E.get(e["name"])

def family(g, b, e, rnd):
    """This piece alone, or every piece like it in the same row or column: blocks repeat themselves."""
    q = rnd.random()
    if q < .4: return [e]
    a = "y" if q < .75 else "x"
    return [o for o in b.ents if o["name"] == e["name"] and o["position"][a] == e["position"][a] and o.get("direction", 0) == e.get("direction", 0) and o.get("recipe") == e.get("recipe")]

def without(b, gone):
    ids = {id(e) for e in gone}; b.ents = [e for e in b.ents if id(e) not in ids]

def delete(g, b, rnd):
    l = [e for e in b.ents if kind(g, e) in ("transport-belt", "underground-belt", "splitter", "inserter", "electric-pole", "pipe", "pipe-to-ground")]
    if not l: return False
    k = rnd.choice(sorted({kind(g, e) for e in l})); e = rnd.choice([e for e in l if kind(g, e) == k]); gone = family(g, b, e, rnd)
    without(b, gone); b.poles_moved |= k == "electric-pole"; return True

def drop_machine(g, b, rnd):
    l = [e for e in b.ents if kind(g, e) == "machine"]
    if not l: return False
    e = rnd.choice(l); t = set(tiles(g, e)); gone = [e]
    for o in b.ents:
        if kind(g, o) == "inserter":
            v = VEC[o.get("direction", 0) // 4 * 4 % 16]; r = g.arm[o["name"]]; x, y = math.floor(o["position"]["x"]), math.floor(o["position"]["y"])
            if (x + v[0] * r, y + v[1] * r) in t or (x - v[0] * r, y - v[1] * r) in t: gone.append(o)
    without(b, gone); return True

def tier(g, b, rnd):
    table = SLOWER if rnd.random() < .85 else FASTER
    l = [e for e in b.ents if e["name"] in table and g.size.get(e["name"]) == g.size.get(table[e["name"]])]
    if not l: return False
    e = rnd.choice(l); new = table[e["name"]]
    if kind(g, e) in BELTS and rnd.random() < .6:             # belts change all together
        new = {o: table[o] for o in {o["name"] for o in l} if kind(g, {"name": o}) in BELTS}; ids = {id(o) for o in l if o["name"] in new}
    else: ids = {id(o) for o in family(g, b, e, rnd)}; new = {e["name"]: new}
    b.ents = [dict(o, name=new[o["name"]]) if id(o) in ids else o for o in b.ents]
    b.poles_moved |= kind(g, e) == "electric-pole"; return True

def move(g, b, rnd):
    l = [e for e in b.ents if kind(g, e) in ("electric-pole", "inserter")]
    if not l: return False
    k = rnd.choice(("electric-pole", "electric-pole", "inserter")); l = [e for e in l if kind(g, e) == k] or l
    e = rnd.choice(l); far = rnd.choice((1, 1, 2, 3)); dx, dy = rnd.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
    ids = {id(o) for o in family(g, b, e, rnd)}; used = {t for o in b.ents if id(o) not in ids for t in tiles(g, o)}; new = []
    for o in b.ents:
        if id(o) in ids:
            o = dict(o, position={"x": o["position"]["x"] + dx * far, "y": o["position"]["y"] + dy * far})
            if any(t in used for t in tiles(g, o)): return False
        new.append(o)
    b.ents = new; b.poles_moved |= k == "electric-pole"; return True

def squeeze(g, b, rnd):
    """Take out a whole row or column that only belts and pipes cross."""
    a = rnd.choice((0, 1)); axis = "xy"[a]; along = (E, W) if a == 0 else (0, 8)
    bad = {p[a] for p in b.supply} | {math.floor(p[a]) for p in b.exits}; lo, hi = math.inf, -math.inf
    for e in b.ents:
        l = [t[a] for t in tiles(g, e)]; lo, hi = min(lo, *l), max(hi, *l)
        n = e["name"]; straight = kind(g, e) == "transport-belt" and e.get("direction", 0) in along or kind(g, e) == "pipe"
        if not straight and not (kind(g, e) == "electric-pole" and len(l) == 1 and rnd.random() < .5): bad.update(l)
    ok = [c for c in range(lo + 1, hi) if c not in bad]
    if not ok: return False
    c = rnd.choice(ok); new = []; poles = False
    for e in b.ents:
        l = [t[a] for t in tiles(g, e)]
        if c in l: poles |= kind(g, e) == "electric-pole"; continue
        if l[0] > c: e = dict(e, position={**e["position"], axis: e["position"][axis] - 1})
        new.append(e)
    def shift(p): return tuple(q - 1 if i == a and q > c else q for i, q in enumerate(p[:2])) + tuple(p[2:])
    b.ents = new; b.supply = {shift(p): i for p, i in b.supply.items()}; b.exits = {shift(p): i for p, i in b.exits.items()}
    b.poles_moved |= poles; return True

def surface(g, b, rnd):
    """An underground pair with free ground between it becomes plain belts."""
    at = {t: e for e in b.ents for t in tiles(g, e)}
    l = [e for e in b.ents if kind(g, e) == "underground-belt" and e.get("type", "input") == "input"]
    if not l: return False
    pairs = []
    for e in l:
        d = e.get("direction", 0); v = VEC[d // 4 * 4 % 16]; x, y = math.floor(e["position"]["x"]), math.floor(e["position"]["y"])
        for i in range(1, g.under[e["name"]] + 1):
            o = at.get((x + v[0] * i, y + v[1] * i))
            if o is None: continue
            if o["name"] == e["name"] and o.get("direction", 0) == d and o.get("type") == "output": pairs.append((e, o, i))
            break
    if not pairs: return False
    e, _, n = rnd.choice(pairs)
    todo = [p for p in pairs if p[0] is e or rnd.random() < .7 and p[2] == n and (p[0]["position"]["y"] == e["position"]["y"] or p[0]["position"]["x"] == e["position"]["x"])]
    without(b, [q for p in todo for q in p[:2]]); num = max(e.get("entity_number", 0) for e in b.ents) + 1
    for a, _, n in todo:
        d = a.get("direction", 0); v = VEC[d // 4 * 4 % 16]; belt = a["name"].replace("underground", "transport")
        for i in range(n + 1):
            b.ents.append({"entity_number": num, "name": belt, "position": {"x": a["position"]["x"] + v[0] * i, "y": a["position"]["y"] + v[1] * i}, "direction": d}); num += 1
    return True

OPS = [(delete, 5), (tier, 2), (move, 3), (squeeze, 3), (surface, 1), (drop_machine, 1)]


def climb(job):
    """One process: change, check, keep. Changes that cost the same are kept too, so that the search can wander."""
    b, seed, tries, end = job; j = JUDGE; rnd = random.Random(seed); ops, weights = zip(*OPS)
    cur, steps, count = j.cost(b), [], Counter(); low = cur; n = 0
    while (n < tries if tries else time.time() < end):
        n += 1; c = b.copy(); names = []
        for _ in range(rnd.choice((1, 1, 1, 2, 2, 3))):
            op = rnd.choices(ops, weights)[0]
            if op(j.g, c, rnd): names.append(op.__name__)
        if not names: continue
        cost = j.cost(c)
        if cost > cur + 1e-6: count["dearer"] += 1; continue
        f = j.works(c)
        if f is None: count["broken"] += 1; continue
        count["works"] += 1
        if cost < low - 1e-6:
            if not j.clear(c) or j.time(c) > j.base + NOISE: count["unclear"] += 1; continue
            low = cost; steps.append((cost, c)); count["kept"] += 1
        b, cur = c, cost
    return steps, n, count

def finish(j, b):
    """The version as a blueprint, with new numbers and wires."""
    bp = {k: v for k, v in j.bp.items() if k != "wires"}; ids = {}
    bp["entities"] = [dict(e, entity_number=i) for i, e in enumerate(b.ents, 1)]
    for e, o in zip(bp["entities"], b.ents): ids[o.get("entity_number")] = e["entity_number"]
    wires = [[ids[a], p, ids[c], q] for a, p, c, q in b.wires or [] if a in ids and c in ids and not (b.poles_moved and p == 5)]
    if b.poles_moved:                                        # join the poles again, nearest first
        P = [e for e in bp["entities"] if kind(j.g, e) == "electric-pole"]; root = {e["entity_number"]: e["entity_number"] for e in P}
        def find(k):
            while root[k] != k: k = root[k]
            return k
        l = sorted((math.dist(a["position"].values(), c["position"].values()), a["entity_number"], c["entity_number"], min(j.g.pole[a["name"]][1], j.g.pole[c["name"]][1])) for i, a in enumerate(P) for c in P[:i])
        for d, a, c, r in l:
            if d <= r and find(a) != find(c): root[find(a)] = find(c); wires.append([a, 5, c, 5])
    if wires: bp["wires"] = wires
    return bp

def pieces(g, b): return Counter(e["name"] for e in b.ents)

def verdict(t0, c0, t1, c1):
    if t1 < t0 - NOISE: return "BETTER: the target is reached sooner"
    if t1 > t0 + NOISE: return "WORSE: the target is reached later"
    if abs(c1 - c0) < .001 * c0: return "TIE"
    return "BETTER: same time, cheaper" if c1 < c0 else "WORSE: same time, dearer"

def compare(g, a, b, others):
    j = Judge(g, a, others); k = Judge(g, b, others); c0, c1 = j.cost(j.first), k.cost(k.first)
    slow = [f"{i} {k.goal.get(i, 0):.0f} instead of {r:.0f}" for i, r in j.goal.items() if k.goal.get(i, 0) < .995 * r]
    print(f"time {S.hm(j.base)} -> {S.hm(k.base)}   cost {c0:.0f} -> {c1:.0f}   pieces {len(a['entities'])} -> {len(b['entities'])}")
    if k.faults > j.faults: print(f"The second has {k.faults} faults, the first {j.faults}.")
    print("WORSE: it makes less (" + ", ".join(slow) + " a minute)" if slow else verdict(j.base, c0, k.base, c1))

def main(a):
    global JUDGE
    opt = dict(seconds=50.0, jobs=min(4, os.cpu_count()), tries=0, seed=1, rounds=4, out=None, game=None); files, others, i, to = [], [], 0, None
    while i < len(a):
        k = a[i][2:]
        if a[i] == "--with": to = others
        elif a[i] == "--compare": pass
        elif a[i].startswith("--"):
            assert k in opt, a[i]; opt[k] = a[i + 1] if k in ("out", "game") else type(opt[k])(float(a[i + 1])); i += 1; to = None
        else: (others if to is others else files).append(a[i])
        i += 1
    if not files: return print(__doc__)
    g = S.Game(); read = lambda f: S.decode(open(f).read()); rest = [S.load(g, b) for f in others for b in read(f)]
    if "--compare" in a: return compare(g, read(files[0])[0], read(files[1])[0], rest)
    out = opt["out"] or os.path.splitext(os.path.basename(files[0]))[0] + "-mutated.txt"
    assert os.path.abspath(out) != os.path.abspath(files[0]), "the original stays as it is: choose another --out"
    bp = read(files[0])[0]; JUDGE = j = Judge(g, bp, rest); b = j.first; c0 = cost = j.cost(b); tried, count = 0, Counter()
    print(f"{bp.get('label', files[0])}: {len(b.ents)} pieces, time {S.hm(j.base)}, cost {c0:.0f}, makes " + ", ".join(f"{r:.0f} {i}" for i, r in j.goal.items()))
    start = time.time()
    with multiprocessing.get_context("fork").Pool(opt["jobs"]) as pool:
        for r in range(opt["rounds"]):
            end = time.time() + opt["seconds"] / opt["rounds"]
            res = pool.map(climb, [(b, opt["seed"] * 1000 + r * 100 + k, opt["tries"], end) for k in range(opt["jobs"])], chunksize=1)
            for _, n, w in res: tried += n; count += w
            steps = min((l for l, _, _ in res if l), key=lambda l: l[-1][0], default=None)
            if steps and opt["game"]:
                pick = sorted({round(i * (len(steps) - 1) / 5) for i in range(6)}); good = play(j, opt["game"], [steps[i][1] for i in pick])
                print("  the game accepts", sum(good), "of", len(good), "steps"); steps = [steps[i] for i, ok in zip(pick, good) if ok]
            if steps: cost, b = steps[-1]
            print(f"  round {r + 1}: {tried} changes, cost {cost:.0f}, {len(b.ents)} pieces")
    t = j.time(b); new = finish(j, b)
    print(f"{tried} changes in {time.time() - start:.0f} s: {count['broken']} broke the block, {count['dearer']} cost more, {count['works']} worked")
    print(f"time {S.hm(j.base)} -> {S.hm(t)}   cost {c0:.0f} -> {cost:.0f} ({cost / c0 - 1:+.1%})   pieces {len(j.first.ents)} -> {len(b.ents)}")
    print(verdict(j.base, c0, t, cost)); p, q = pieces(g, j.first), pieces(g, b)
    print("  " + ", ".join(f"{q[n] - p[n]:+d} {n}" for n in sorted(p | q) if q[n] != p[n]))
    if cost >= c0 - 1e-6: return
    open(out, "w").write(encode({"blueprint": new}) + "\n"); print("written to", out)


def play(j, game, blocks, minutes=20):
    """Which versions make as much in the real game as the original does beside them?"""
    from ingame import measure
    names = ["original", *(f"v{i}" for i in range(len(blocks)))]; V, T = {}, {}
    for n, b in zip(names, [j.first, *blocks]):
        V[n] = bp = finish(j, b) if b is not j.first else j.bp; T[n] = trace(j.g, bp["entities"], bp.get("wires"), b.supply)
    res, notes = measure(game, T, V, minutes, list(j.goal)); want = res["original"]
    print("  in the game:", "; ".join(n + " " + ", ".join(f"{res[n].get(i, 0):.1f} {i}" for i in j.goal if j.goal[i] >= 1) for n in ("original", names[-1])))
    return [not notes[n] and all(res[n].get(i, 0) >= .97 * want.get(i, 0) - .3 for i in j.goal) for n in names[1:]]


if __name__ == "__main__": main(sys.argv[1:])
