#!/usr/bin/env python3
"""Goal-down optimiser: roboports for construction robots that help to build everything after the robots.
Usage: robotnet.py base.pkl out.pkl
Works on a finished base and moves nothing: the ports stand on free ground, and the chests of the first mall become provider chests, so that robots can take from them."""
import math, os, pickle, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G


PLAN = {"steel": 0, "at": 1, "first": 150, "more": [50], "speed": [1, 2]}     # stage before which the first steel smelter gets better furnaces; steps of the stage before the ports; robots with the ports and with the steps after them; steps after the ports that wait for faster robots
STAGE = int(os.environ.get("STAGE", 10))                                                      # the second mall: 5,500 pieces in one spot. From stage 6 on, robots cost more than they gave: the mall sets the pace there
PORTS, LEAST = int(os.environ.get("PORTS", 18)), 250            # ports at most; pieces that one more port must bring in reach
CHEST = "passive-provider-chest"


def chain(used, poles, ring, start, avoid=(), limit=9000):
    """Shortest chain of new small poles from one of the start tiles to a pole that stands: ([tiles], number of that pole)."""
    x0, y0, x1, y1 = ring; back = {p: None for p in start if p not in used and p not in avoid}; queue = list(back)
    for p in queue:
        end = next((n for n, q in poles.items() if math.dist((p[0] + .5, p[1] + .5), q) <= 7.4), None)
        if end is not None:
            way = [p]
            while back[way[-1]]: way.append(back[way[-1]])
            return way, end
        if len(queue) > limit: return None
        for i in range(-7, 8):
            for j in range(-7, 8):
                q = (p[0] + i, p[1] + j)
                if abs(i) + abs(j) >= 6 and math.hypot(i, j) <= 7.4 and q not in back and q not in used and x0 < q[0] < x1 and y0 < q[1] < y1 and q not in avoid: back[q] = p; queue.append(q)
    return None


def network(b):
    assert not any(e["name"] == "roboport" for e in b.ents), "has its roboports already"
    used = set(b.tile); x0, y0, x1, y1 = b.ring; mall = [e for e in b.ents if e["name"] in ("iron-chest", "steel-chest") and b.part.get(e["entity_number"]) in ("mall", "rg") and e["_s"] <= STAGE]
    at = lambda e: (e["position"]["x"], e["position"]["y"]); free = lambda x, y, w: all((x + i, y + j) not in used for i in range(w) for j in range(w))
    todo = [at(e) for e in b.ents if STAGE <= e["_s"] < G.RING]; count = defaultdict(int)
    for x, y in todo: count[x // 5, y // 5] += 1
    spots = [(x, y) for x in range(x0 + 6, x1 - 9, 2) for y in range(y0 + 6, y1 - 9, 2) if free(x, y, 4)]; ports = []; covered = set(); held = set()
    poles = {e["entity_number"]: at(e) for e in b.ents if "pole" in e["name"] and e["_s"] < STAGE}
    def gain(s):
        c = (s[0] + 2, s[1] + 2); chests = sum(abs(at(e)[0] - c[0]) < 24.5 and abs(at(e)[1] - c[1]) < 24.5 and e["entity_number"] not in held for e in mall)
        return 1000 * chests + sum(n for (i, j), n in count.items() if (i, j) not in covered and abs(5 * i + 2.5 - c[0]) < 52 and abs(5 * j + 2.5 - c[1]) < 52)
    def wired(s): return chain(used, poles, b.ring, [(x, y) for x in range(s[0] - 1, s[0] + 5) for y in range(s[1] - 1, s[1] + 5)], {(s[0] + i, s[1] + j) for i in range(4) for j in range(4)})
    def put(name, x, y, w):
        n = len(b.ents) + 1; e = {"entity_number": n, "name": name, "position": {"x": x + w / 2, "y": y + w / 2}, "_s": STAGE}; b.ents.append(e); b.part[n] = "network"
        for i in range(w):
            for j in range(w): used.add((x + i, y + j)); b.tile[x + i, y + j] = e
        return n
    def toward(s):                                             # how far this port still is from the middle of the pieces that no port reaches
        l = [(q, n) for q, n in count.items() if q not in covered]; m = sum(n for _, n in l) or 1
        return max(abs(s[0] - 5 * sum(q[0] * n for q, n in l) / m), abs(s[1] - 5 * sum(q[1] * n for q, n in l) / m))
    while len(ports) < PORTS:
        near = [s for s in spots if free(*s, 4) and (not ports or any(max(abs(s[0] - p[0]), abs(s[1] - p[1])) <= 50 for p in ports))]
        best = None
        for s in sorted(near, key=gain, reverse=True)[:12]:
            w = wired(s)
            if w: best = s, w; break
        if ports and (not best or gain(best[0]) < LEAST):       # nothing much in reach: one more link of the chain
            best = next(((s, w) for s in sorted(near, key=toward)[:12] for w in [wired(s)] if w and toward(s) < min(map(toward, ports)) - 5), None)
        if not best or sum(n for q, n in count.items() if q not in covered) < LEAST: break
        s, (way, end) = best; got = gain(s); c = (s[0] + 2, s[1] + 2); ports.append(s); put("roboport", *s, 4); last = end
        for p in way: n = put("small-electric-pole", *p, 1); b.wires.append([last, 5, n, 5]); poles[n] = (p[0] + .5, p[1] + .5); last = n
        covered |= {q for q in count if abs(5 * q[0] + 2.5 - c[0]) < 52 and abs(5 * q[1] + 2.5 - c[1]) < 52}; held |= {e["entity_number"] for e in mall if abs(at(e)[0] - c[0]) < 24.5 and abs(at(e)[1] - c[1]) < 24.5}
        print("roboport", s, "gain", got, "poles", len(way))
    for e in mall:
        if e["entity_number"] in held and e["_s"] < STAGE: e["_up"] = (STAGE, CHEST)
        elif e["entity_number"] in held: e["name"] = CHEST
    print(len(ports), "ports,", len(held), "of", len(mall), "chests,", sum(n for q, n in count.items() if q in covered), "of", len(todo), "later pieces in reach")
    return b


if __name__ == "__main__": b = pickle.load(open(sys.argv[1], "rb")); pickle.dump(network(b), open(sys.argv[2], "wb"))
