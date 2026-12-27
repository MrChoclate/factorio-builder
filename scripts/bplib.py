"""Tiny Factorio 2.x blueprint library: placement, collision checks, pipe autorouter, pole placer."""
import base64, heapq, json, zlib
N, E, S, W = 0, 4, 8, 12
VEC = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}
OPP = {N: S, S: N, E: W, W: E}
SIZE = {"assembling-machine-1": 3, "assembling-machine-2": 3, "chemical-plant": 3, "oil-refinery": 5,
        "storage-tank": 3, "stone-furnace": 2, "gun-turret": 2, "roboport": 4, "lab": 3}
CHEM = [((-1, -2), "in"), ((1, -2), "in"), ((-1, 2), "out"), ((1, 2), "out")]
PORTS = {"chemical-plant": CHEM,
         "oil-refinery": [((-1, 3), "in"), ((1, 3), "in"), ((-2, -3), "out"), ((0, -3), "out"), ((2, -3), "out")],
         "assembling-machine-2": [((0, -2), "in")],
         "storage-tank": [((-1, -2), "any"), ((2, 1), "any"), ((1, 2), "any"), ((-2, -1), "any")]}
KW = {"assembling-machine-1": 75, "assembling-machine-2": 150, "chemical-plant": 210, "oil-refinery": 420, "lab": 60,
      "inserter": 13, "long-handed-inserter": 18, "fast-inserter": 46}
POLES = {"medium-electric-pole": (3, 9.0), "small-electric-pole": (2, 7.5)}


def rot(p, d):
    x, y = p
    for _ in range(d // 4):
        x, y = -y, x
    return x, y


class BP:
    def __init__(self, label, icons, description=""):
        self.label, self.icons, self.description = label, icons, description
        self.ents, self.tile, self.wires = [], {}, []
        self.grid = self.origin = self.poles = None
        self.nets, self.ports, self.pipes, self.segs = {}, {}, {}, []

    def add(self, name, x, y, d=0, tiles=None, **kw):
        """x, y is the centre tile for odd sizes and the top-left tile for even sizes."""
        n = SIZE.get(name, 1)
        if tiles is None:
            o = n // 2 if n % 2 else 0
            tiles = [(x - o + i, y - o + j) for i in range(n) for j in range(n)]
        for t in tiles:
            assert t not in self.tile, f"{self.label}: {name} at {t} overlaps {self.tile[t]['name']}"
        xs, ys = [t[0] for t in tiles], [t[1] for t in tiles]
        e = {"entity_number": len(self.ents) + 1, "name": name,
             "position": {"x": (min(xs) + max(xs) + 1) / 2, "y": (min(ys) + max(ys) + 1) / 2}}
        if d:
            e["direction"] = d
        e.update(kw)
        self.ents.append(e)
        for t in tiles:
            self.tile[t] = e
        return e

    def machine(self, name, x, y, recipe, d=0, fluids=None, **kw):
        """fluids: {port index: net name}"""
        e = self.add(name, x, y, d, recipe=recipe, **kw)
        for i, (p, _) in enumerate(PORTS.get(name, [])):
            if name == "assembling-machine-2" and not fluids:
                break
            dx, dy = rot(p, d)
            t = (x + dx, y + dy)
            h = max(abs(dx), abs(dy))
            into = W if dx == h else E if dx == -h else N if dy == h else S
            self.port(t, into, (fluids or {}).get(i))
        return e

    def port(self, t, into, net):
        self.ports.setdefault(t, []).append((into, net))
        if net:
            self.nets.setdefault(net, []).append((t, into))

    def ins(self, x, y, src, kind="inserter", **kw):
        """src = side the inserter picks up from."""
        return self.add(kind, x, y, src, **kw)

    def belt(self, *pts, kind="transport-belt", last=None):
        """Lay belts through corner points; `last` is the direction of the final tile."""
        for i in range(len(pts) - 1):
            (x, y), (x2, y2) = pts[i], pts[i + 1]
            d = E if x2 > x else W if x2 < x else S if y2 > y else N
            while (x, y) != (x2, y2):
                self.add(kind, x, y, d)
                x, y = x + VEC[d][0], y + VEC[d][1]
        self.add(kind, *pts[-1], last if last is not None else d)

    def ug(self, a, b, d):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) <= 5
        self.add("underground-belt", *a, d, type="input")
        self.add("underground-belt", *b, d, type="output")

    def splitter(self, x, y, d):
        """x, y = top-left tile"""
        self.add("splitter", x, y, d, tiles=[(x, y), (x, y + 1) if d in (E, W) else (x + 1, y)])

    # --- pipes -------------------------------------------------------------
    def _ok(self, t, opens, net, keep):
        if t in self.tile or (t in keep and net not in keep[t]):
            return False
        for d in opens:
            u = (t[0] + VEC[d][0], t[1] + VEC[d][1])
            o = self.pipes.get(u)
            if o and OPP[d] in o[1] and o[0] != net:
                return False
            if not o and u in keep and net not in keep[u] and net + " outside" not in keep[u] and u not in self.tile:
                return False  # leave room for the other net's own port
        return all(not (into in opens and n and n != net) for into, n in self.ports.get(t, []))

    def _ug_ok(self, a, b, d):
        ax = d in (E, W)
        lo, hi = min(a, b), max(a, b)
        for sax, p, q in self.segs:
            if sax != ax:
                continue
            k = 1 if ax else 0
            if p[k] == a[k] and not (hi[1 - k] < p[1 - k] or lo[1 - k] > q[1 - k]):
                return False
        return True

    def route(self, order, reach=10):
        xs, ys = [t[0] for t in self.tile], [t[1] for t in self.tile]
        x0, x1, y0, y1 = min(xs), max(xs) + 3, min(ys), max(ys) + 3
        keep = {}
        for n, ts in self.nets.items():
            for t, into in ts:
                keep.setdefault(t, set()).add(n)
                out = (t[0] + VEC[into][0], t[1] + VEC[into][1])
                if out not in self.tile:  # port for the player: keep the tile outside it free
                    keep.setdefault(out, set()).add(n + " outside")
        total = 0
        for net in order:
            terms = list(self.nets[net])
            t0, _ = terms.pop(0)
            if not self._put(net, t0, set(VEC), keep):
                return None
            while terms:
                pq, seen, c = [], {}, 0
                for t, (n, o) in self.pipes.items():
                    if n == net and len(o) == 4:
                        heapq.heappush(pq, (0, c, ("P", t), None)); c += 1
                goal, own = None, dict(terms)
                while pq:
                    g, _, s, par = heapq.heappop(pq)
                    if s in seen:
                        continue
                    seen[s] = par
                    hit = [i for i, (t, into) in enumerate(terms) if t == s[1] and (s[0] == "P" or s[2] == into)]
                    if hit:
                        goal = (s, hit[0]); break
                    t, used, q = s[1], set(), s
                    while q:  # tiles already on this path
                        used.add(q[1])
                        if seen[q] and seen[q][1]:
                            used.update(seen[q][1][:2])
                        q = seen[q][0] if seen[q] else None
                    for d in (VEC if s[0] == "P" else [s[2]]):
                        a = (t[0] + VEC[d][0], t[1] + VEC[d][1])
                        if a in used:
                            continue
                        if not (x0 <= a[0] <= x1 and y0 <= a[1] <= y1):
                            continue
                        same = self.pipes.get(a, (None,))[0] == net and len(self.pipes[a][1]) == 4
                        if same or self._ok(a, set(VEC), net, keep):
                            c += 1; heapq.heappush(pq, (g + 1, c, ("P", a), (s, None)))
                        if a in own or not self._ok(a, {OPP[d]}, net, keep):
                            continue
                        for k in range(2, reach + 1):
                            b = (a[0] + VEC[d][0] * k, a[1] + VEC[d][1] * k)
                            if b not in used and own.get(b, d) == d and x0 <= b[0] <= x1 and y0 <= b[1] <= y1 and self._ok(b, {d}, net, keep) and self._ug_ok(a, b, d):
                                c += 1; heapq.heappush(pq, (g + 3 + k * .05, c, ("U", b, d), (s, (a, b, d))))
                if not goal:
                    self.fail = (net, terms)
                    return None
                s = goal[0]; total += 1
                terms.pop(goal[1])
                while s:
                    par = seen[s]
                    if s[0] == "P":
                        if s[1] not in self.pipes and not self._put(net, s[1], set(VEC), keep):
                            return None
                    else:
                        a, b, d = par[1]
                        if not (self._put(net, a, {OPP[d]}, keep) and self._put(net, b, {d}, keep) and self._ug_ok(a, b, d)):
                            return None
                        self.segs.append((d in (E, W), min(a, b), max(a, b)))
                    s = par[0] if par else None
        return sum(n["name"].startswith("pipe") for n in self.ents)

    def _put(self, net, t, opens, keep):
        if not self._ok(t, opens, net, keep):
            self.fail = (net, t)
            return False
        self.pipes[t] = (net, opens)
        self.add("pipe" if len(opens) == 4 else "pipe-to-ground", *t, 0 if len(opens) == 4 else next(iter(opens)))
        return True

    # --- power -------------------------------------------------------------
    def power(self, kind="medium-electric-pole", avoid=()):
        r, reach = POLES[kind]
        need = {e["entity_number"] for e in self.ents if e["name"] in KW}
        cover = {}
        ex = [t for t in self.tile]
        X = range(min(t[0] for t in ex), max(t[0] for t in ex) + 1)
        Y = range(min(t[1] for t in ex), max(t[1] for t in ex) + 1)
        for x in X:
            for y in Y:
                if (x, y) in self.tile or (x, y) in avoid:
                    continue
                cover[x, y] = {self.tile[u]["entity_number"] for u in
                               ((x + i, y + j) for i in range(-r, r + 1) for j in range(-r, r + 1)) if u in self.tile} & need
        dist = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5
        poles, left = [], set(need)
        if self.poles:
            poles = list(self.poles)
            left -= set().union(*(cover[p] if p in cover else self._near(p, r) for p in poles))
            assert not left, (self.label, [self.ents[i - 1] for i in left])
        while left:  # grow a connected network, best new coverage first
            rows, cols = {q[1] for q in poles}, {q[0] for q in poles}
            # a pole that lines up with earlier ones is worth a few extra covered machines
            line = lambda p, n: n + 2.5 * (p[1] in rows) + 2.5 * (p[0] in cols) if n else 0
            cand = [(line(p, len(c & left)), -min((dist(p, q) for q in poles), default=0), p) for p, c in cover.items()
                    if p not in poles and (not poles or any(dist(p, q) <= reach for q in poles))]
            n, _, p = max(cand)
            if n == 0:  # bridge: step toward the closest useful spot
                goal = [q for q, c in cover.items() if c & left]
                if not goal:
                    raise RuntimeError(f"unpowerable: {[self.ents[i-1] for i in left]}")
                p = min((c[2] for c in cand), key=lambda a: min(dist(a, g) for g in goal))
            poles.append(p); left -= cover[p]
        es = {p: self.add(kind, *p) for p in poles}
        done, todo = [poles[0]], poles[1:]
        while todo:
            d, a, b = min((dist(a, b), a, b) for a in done for b in todo)
            assert d <= reach
            self.wires.append([es[a]["entity_number"], 5, es[b]["entity_number"], 5])
            done.append(b); todo.remove(b)
        return len(poles)

    def _near(self, p, r):
        return {self.tile[u]["entity_number"] for u in ((p[0] + i, p[1] + j) for i in range(-r, r + 1) for j in range(-r, r + 1)) if u in self.tile}

    def kw(self):
        return round(sum(KW.get(e["name"], 0) for e in self.ents))

    def check(self):
        """Every inserter must pick up from and drop on something."""
        for e in self.ents:
            if "inserter" in e["name"]:
                k = 2 if e["name"].startswith("long") else 1
                x, y = int(e["position"]["x"] - .5), int(e["position"]["y"] - .5)
                v = VEC[e.get("direction", 0)]
                for s in (k, -k):
                    t = (x + v[0] * s, y + v[1] * s)
                    assert t in self.tile and "pole" not in self.tile[t]["name"] and "inserter" not in self.tile[t]["name"], (self.label, e, t)

    def obj(self):
        b = {"item": "blueprint", "label": self.label, "description": self.description,
             "icons": [{"signal": {"name": i}, "index": k + 1} for k, i in enumerate(self.icons)],
             "entities": self.ents, "version": 562954249764864}
        if self.grid:  # dragging the blueprint repeats it on this grid
            ox, oy = self.origin
            b["entities"] = [{**e, "position": {"x": e["position"]["x"] - ox, "y": e["position"]["y"] - oy}} for e in self.ents]
            b["snap-to-grid"] = {"x": self.grid[0], "y": self.grid[1]}
        if self.wires:
            b["wires"] = self.wires
        return {"blueprint": b}


def encode(o):
    return "0" + base64.b64encode(zlib.compress(json.dumps(o, separators=(",", ":")).encode(), 9)).decode()
