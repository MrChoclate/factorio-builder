"""Tiny Factorio 2.x blueprint library: placement, collision checks, pipe autorouter, pole placer."""
import base64, heapq, json, zlib
import numpy as np
N, E, S, W = 0, 4, 8, 12
VEC = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}
OPP = {N: S, S: N, E: W, W: E}
SIZE = {"assembling-machine-1": 3, "assembling-machine-2": 3, "assembling-machine-3": 3, "chemical-plant": 3, "oil-refinery": 5,
        "storage-tank": 3, "stone-furnace": 2, "burner-mining-drill": 2, "steel-furnace": 2, "beacon": 3, "gun-turret": 2, "roboport": 4, "lab": 3, "rocket-silo": 9, "cargo-landing-pad": 8}
CHEM = [((-1, -2), "in"), ((1, -2), "in"), ((-1, 2), "out"), ((1, 2), "out")]
PORTS = {"chemical-plant": CHEM,
         "oil-refinery": [((-1, 3), "in"), ((1, 3), "in"), ((-2, -3), "out"), ((0, -3), "out"), ((2, -3), "out")],
         "assembling-machine-2": [((0, -2), "in")], "assembling-machine-3": [((0, -2), "in")],
         "storage-tank": [((-1, -2), "any"), ((2, 1), "any"), ((1, 2), "any"), ((-2, -1), "any")]}
KW = {"assembling-machine-1": 75, "assembling-machine-2": 150, "assembling-machine-3": 375, "chemical-plant": 210, "oil-refinery": 420, "lab": 60, "rocket-silo": 250,
      "beacon": 480, "roboport": 100, "inserter": 13, "long-handed-inserter": 18, "fast-inserter": 46}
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
        self.powered = False
        self.tag = None       # stage written on every piece added from now on
        self.keepout = set()  # tiles belts must leave free
        self.bsegs = []  # underground belt spans
        self.absolute = False  # True: the grid is fixed to the map, so two blueprints of one base always line up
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
        if self.tag is not None: e["_s"] = self.tag
        self.ents.append(e)
        for t in tiles:
            self.tile[t] = e
        return e

    def machine(self, name, x, y, recipe, d=0, fluids=None, **kw):
        """fluids: {port index: net name}"""
        e = self.add(name, x, y, d, recipe=recipe, **kw)
        for i, (p, _) in enumerate(PORTS.get(name, [])):
            if name in ("assembling-machine-2", "assembling-machine-3") and not fluids:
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
        self.bsegs.append((d in (E, W), min(a, b), max(a, b)))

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

    def route(self, order, reach=10, pad=(3, 3)):
        xs, ys = [t[0] for t in self.tile], [t[1] for t in self.tile]
        left, top = pad[2:] or (0, 0)   # pad: right, bottom and optionally left, top
        x0, x1, y0, y1 = min(xs) - left, max(xs) + pad[0], min(ys) - top, max(ys) + pad[1]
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
            joined = {t0}  # tiles already connected in this call
            while terms:
                pq, seen, c = [], {}, 0
                for t, (n, o) in self.pipes.items():
                    if t in joined and len(o) == 4:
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
                        same = a in joined and len(self.pipes[a][1]) == 4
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
                    joined.add(s[1])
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

    # --- composition and belt routing --------------------------------------
    def paste(self, sub, dx, dy, tag=""):
        """Copy a finished blueprint into this one. Water and crude keep their net names so they can be joined."""
        n = len(self.ents)
        for e in sub.ents:
            p = e["position"]
            e2 = {**e, "entity_number": e["entity_number"] + n, "position": {"x": p["x"] + dx, "y": p["y"] + dy}}
            if self.tag is not None: e2["_s"] = self.tag
            self.ents.append(e2)
        for (x, y), e in sub.tile.items():
            assert (x + dx, y + dy) not in self.tile, (tag, "overlaps at", (x + dx, y + dy), self.tile[x + dx, y + dy]["name"])
            self.tile[x + dx, y + dy] = self.ents[n + e["entity_number"] - 1]
        self.wires += [[a + n, c, b + n, d] for a, c, b, d in sub.wires]
        mv = lambda t: (t[0] + dx, t[1] + dy)
        name = lambda k: k if k in ("water", "crude", None) else f"{tag}:{k}"
        self.pipes.update({mv(t): (name(k), o) for t, (k, o) in sub.pipes.items()})
        self.segs += [(a, mv(p), mv(q)) for a, p, q in sub.segs]
        for t, l in sub.ports.items():
            self.ports.setdefault(mv(t), []).extend((i, name(k)) for i, k in l)
        self.bsegs += [(a, mv(p), mv(q)) for a, p, q in sub.bsegs]

    def mirror(self):
        """Mirror left to right. Machines with fluids must have their ports in the middle of their north and south sides."""
        flip = {E: W, W: E}; side = {"left": "right", "right": "left"}; m = lambda t: (-t[0] - 1, t[1])
        for e in self.ents:
            e["position"]["x"] = -e["position"]["x"]
            if e.get("direction", 0) in flip:
                e["direction"] = flip[e["direction"]]
            for k in ("input_priority", "output_priority"):
                if e.get(k) in side: e[k] = side[e[k]]
        self.pipes = {m(t): (n, {flip.get(o, o) for o in d}) for t, (n, d) in self.pipes.items()}
        self.segs = [(a, *sorted((m(p), m(q)))) for a, p, q in self.segs]
        self.ports = {m(t): [(flip.get(i, i), n) for i, n in l] for t, l in self.ports.items()}
        if hasattr(self, "room"): self.room = {m(t) for t in self.room}
        self.tile = {(-x - 1, y): e for (x, y), e in self.tile.items()}
        self.bsegs = [(a, *sorted(((-p[0] - 1, p[1]), (-q[0] - 1, q[1])))) for a, p, q in self.bsegs]
        return self

    def upside(self):
        """Mirror top to bottom, for blocks without fluids."""
        flip = {N: S, S: N}; side = {"left": "right", "right": "left"}; m = lambda t: (t[0], -t[1] - 1)
        for e in self.ents:
            e["position"]["y"] = -e["position"]["y"]
            if "direction" in e and e["direction"] in flip or "belt" in e["name"] or "inserter" in e["name"] or e["name"].endswith("splitter"):
                e["direction"] = flip.get(e.get("direction", 0), e.get("direction", 0))
            for k in ("input_priority", "output_priority"):
                if e.get(k) in side: e[k] = side[e[k]]
        self.pipes = {m(t): (n, {flip.get(o, o) for o in d}) for t, (n, d) in self.pipes.items()}
        self.segs = [(a, *sorted((m(p), m(q)))) for a, p, q in self.segs]
        self.ports = {m(t): [(flip.get(i, i), n) for i, n in l] for t, l in self.ports.items()}
        if hasattr(self, "room"): self.room = {m(t) for t in self.room}
        self.tile = {(x, -y - 1): e for (x, y), e in self.tile.items()}
        self.bsegs = [(a, *sorted((m(p), m(q)))) for a, p, q in self.bsegs]
        return self

    def _fronts(self):
        """Tiles that a dead-end belt points at: another belt there would be fed by it."""
        out = {}
        for (x, y), e in self.tile.items():
            if e["name"].endswith(("transport-belt", "splitter")) or (e["name"] == "underground-belt" and e["type"] == "output"):
                v = VEC[e.get("direction", 0)]
                t = (x + v[0], y + v[1])
                if t not in self.tile:
                    out[t] = e["entity_number"]
        return out

    def run(self, nets, box, tries=1, seed=0):
        """Route belts. nets: [(first tile, heading into it, last tile, heading out of it)]. Shortest first, then shuffled."""
        import random
        rnd, order, state = random.Random(seed), sorted(range(len(nets)), key=lambda i: abs(nets[i][0][0] - nets[i][2][0]) + abs(nets[i][0][1] - nets[i][2][1])), None
        for k in range(tries):
            save = (len(self.ents), dict(self.tile), list(self.bsegs))
            fronts = self._fronts()
            ends = {t for n in nets for t in (n[0], n[2])}
            for pos, i in enumerate(order):
                if not self._run1(nets[i], box, fronts, ends):
                    break
            else:
                return True
            self.fail = nets[i]
            del self.ents[save[0]:]
            self.tile, self.bsegs = save[1], save[2]
            order.insert(max(0, rnd.randrange(pos + 1) // 2), order.pop(pos))  # give the blocked net an earlier turn
        return False

    def _run1(self, net, box, fronts, ends):
        s, din, g, dout = net[:4]
        if len(net) > 4: self.tag = net[4]
        x0, y0, x1, y1 = box
        free = lambda t: x0 <= t[0] <= x1 and y0 <= t[1] <= y1 and t not in self.tile and (t in (s, g) or (t not in fronts and t not in ends and t not in self.keepout))
        assert free(s) and free(g), ("blocked end", net, self.tile.get(s), self.tile.get(g))
        h = lambda t: abs(t[0] - g[0]) + abs(t[1] - g[1])
        pq, seen, c = [(h(s), 0, 0, s, din, None, None)], {}, 0
        while pq:
            _, _, cost, t, d, par, how = heapq.heappop(pq)
            if (t, d) in seen:
                continue
            seen[t, d] = (par, how)
            if t == g and d != OPP[dout]:
                path, k = [(t, dout, None)], (t, d)
                while seen[k][0]:
                    k, how = seen[k]
                    path.append((k[0],) + how)
                used = [p[0] for p in path] + [p[2] for p in path if p[2]]
                if len(set(used)) != len(used):
                    return False
                for a, dd, b in reversed(path):
                    if b:
                        self.add("underground-belt", *a, dd, type="input"); self.add("underground-belt", *b, dd, type="output")
                        self.bsegs.append((dd in (E, W), min(a, b), max(a, b)))
                    else:
                        self.add("transport-belt", *a, dd)
                return True
            for o in VEC:
                if o == OPP[d]:
                    continue
                n = (t[0] + VEC[o][0], t[1] + VEC[o][1])
                if t != g and free(n):
                    c += 1; k = cost + 1 + .3 * (o != d)
                    heapq.heappush(pq, (k + h(n), c, k, n, o, (t, d), (o, None)))
            for j in range(2, 6):
                b = (t[0] + VEC[d][0] * j, t[1] + VEC[d][1] * j)
                n = (b[0] + VEC[d][0], b[1] + VEC[d][1])
                if t != g and b != g and free(b) and free(n) and self._bseg_ok(t, b, d):
                    c += 1; k = cost + j + 4
                    heapq.heappush(pq, (k + h(n), c, k, n, d, (t, d), (d, b)))
        return False

    def _bseg_ok(self, a, b, d):
        ax, lo, hi = d in (E, W), min(a, b), max(a, b)
        k = 1 if ax else 0
        return not any(sax == ax and p[k] == a[k] and not (hi[1 - k] < p[1 - k] or lo[1 - k] > q[1 - k]) for sax, p, q in self.bsegs)

    def link(self, kind="small-electric-pole", only=lambda e: True):
        """Join all power networks (of the poles picked by `only`), adding poles where the gap is too wide."""
        poles = {(round(e["position"]["x"] - .5), round(e["position"]["y"] - .5)): e for e in self.ents if e["name"] in POLES and only(e)}
        root = {p: p for p in poles}
        def find(p):
            while root[p] != p: p = root[p]
            return p
        num = {e["entity_number"]: p for p, e in poles.items()}
        for a, ca, b, cb in self.wires:
            if ca == 5 and a in num and b in num: root[find(num[a])] = find(num[b])
        dist = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5
        reach = lambda a, b: min(POLES[poles[a]["name"]][1], POLES[poles[b]["name"]][1] if b in poles else POLES[kind][1])
        added = 0; blocked = set()                              # pairs with no free tile between them: another way round has to do
        while len({find(p) for p in poles}) > 1:
            pts = sorted(poles); xy = np.array(pts, float); names = {}
            comp = np.array([names.setdefault(find(p), len(names)) for p in pts])
            D = (xy[:, None, 0] - xy[None, :, 0]) ** 2 + (xy[:, None, 1] - xy[None, :, 1]) ** 2     # closest two poles of different networks
            D[comp[:, None] == comp[None, :]] = np.inf
            if blocked:
                at = {p: n for n, p in enumerate(pts)}
                for p, q in blocked: D[at[p], at[q]] = D[at[q], at[p]] = np.inf
            i, j = divmod(int(np.argmin(D)), len(pts)); assert D[i, j] < np.inf, ("no room for a pole near", pts[i], pts[j]); a, b = pts[i], pts[j]; d = dist(a, b)
            if d <= reach(a, b):
                self.wires.append([poles[a]["entity_number"], 5, poles[b]["entity_number"], 5]); root[find(a)] = find(b)
                continue
            R = reach(a, (None,)); r = int(R)
            t = min((dist((a[0] + i, a[1] + j), b), (a[0] + i, a[1] + j)) for i in range(-r, r + 1) for j in range(-r, r + 1)
                    if i * i + j * j <= R * R and (a[0] + i, a[1] + j) not in self.tile and (a[0] + i, a[1] + j) not in self.keepout)[1]
            if dist(t, b) >= d: blocked.add((a, b)); continue
            poles[t] = self.add(kind, *t); root[t] = t; added += 1
            self.wires.append([poles[a]["entity_number"], 5, poles[t]["entity_number"], 5]); root[t] = find(a)
        return added

    def stage(self, k, label=None, description=None, only=False):
        """The part of the blueprint tagged with stage k or earlier, or with stage k only."""
        out = BP(label or self.label, self.icons, description or self.description)
        num = {}
        for e in self.ents:
            if e["_s"] == k or (e["_s"] < k and not only):
                num[e["entity_number"]] = len(num) + 1; up = e.get("_up")      # _up: (stage, name) of the better piece that replaces this one
                out.ents.append({**{a: v for a, v in e.items() if a[0] != "_"}, "entity_number": len(num), "name": up[1] if up and up[0] <= k else e["name"]})
                if e.get("_ms", 0) > k: out.ents[-1].pop("items")                # _ms: stage that brings the modules
        out.tile = {t: out.ents[num[e["entity_number"]] - 1] for t, e in self.tile.items() if e["entity_number"] in num}
        out.wires = [[num[a], c, num[b], d] for a, c, b, d in self.wires if a in num and b in num]
        out.powered = True
        return out

    @classmethod
    def load(cls, string, label, icons, description=""):
        """A blueprint made in the game, with its pipes and underground belts registered so that routes stay clear of them."""
        d = json.loads(zlib.decompress(base64.b64decode(string.strip()[1:])))["blueprint"]
        b = cls(label, icons, description); num = {e["entity_number"]: i + 1 for i, e in enumerate(d["entities"])}
        for e in d["entities"]:
            e["entity_number"] = num[e["entity_number"]]; b.ents.append(e); n = SIZE.get(e["name"], 1); w = h = n
            if "splitter" in e["name"]: w, h = (1, 2) if e.get("direction", 0) in (E, W) else (2, 1)
            x, y = round(e["position"]["x"] - w / 2), round(e["position"]["y"] - h / 2)
            for t in ((x + i, y + j) for i in range(w) for j in range(h)): b.tile[t] = e
            if e["name"] == "pipe": b.pipes[x, y] = (label, set(VEC))
            if e["name"] == "pipe-to-ground": b.pipes[x, y] = (label, {e.get("direction", 0)})
        for (x, y), e in b.tile.items():
            under = e["name"].endswith("underground-belt") and e["type"] == "input"
            if not under and e["name"] != "pipe-to-ground": continue
            v = VEC[e.get("direction", 0)] if under else VEC[OPP[e.get("direction", 0)]]
            for k in range(1, 12):
                q = (x + v[0] * k, y + v[1] * k); o = b.tile.get(q, {})
                if o.get("name") == e["name"] and (o["type"] == "output" and o.get("direction", 0) == e.get("direction", 0) if under else OPP[o.get("direction", 0)] == e.get("direction", 0)):
                    (b.bsegs if under else b.segs).append((v[0] != 0, min((x, y), q), max((x, y), q))); break
        b.wires = [[num[a], c, num[z], k] for a, c, z, k in d.get("wires", [])]; b.powered = True
        return b

    # --- power -------------------------------------------------------------
    grouping = True                                          # off: inserters stay where the layout put them

    def group_arms(self, avoid=(), rounds=6):
        """Slide inserters along the side of their machine until those of one kind and direction stand side by side, across neighbouring machines too:
        whoever places them by hand draws them in one go, and the gaps are free for poles. An arm keeps its machine and its belt. Call it before power()."""
        name = lambda t: self.tile[t]["name"] if t in self.tile else ""
        fixed = set(avoid) | set(self.poles or ()) | set(self.keepout); wired = {n for a, ca, b, cb in self.wires for n in (a, b)}
        side, spots = {}, {}                                     # inserter -> (row, machine), tiles it may stand on
        for t, e in self.tile.items():
            if "inserter" not in e["name"] or e["entity_number"] in wired: continue
            v = VEC[e.get("direction", 0)]; k = 2 if e["name"].startswith("long") else 1; ax = (abs(v[1]), abs(v[0])); ends = [(t[0] + s * k * v[0], t[1] + s * k * v[1]) for s in (1, -1)]
            if any(q not in self.tile for q in ends): continue
            big = [self.tile[q]["entity_number"] for q in ends if SIZE.get(name(q), 1) > 1 and "splitter" not in name(q)]
            if not big: continue
            def fits(q, s):
                """Whether the arm still reaches the same thing at this end after a move by s tiles."""
                a, z = self.tile[q], self.tile.get((q[0] + s * ax[0], q[1] + s * ax[1]))
                if z is a: return True
                d = VEC[a.get("direction", 0)]
                if name(q) != "transport-belt" and name(q) != "fast-transport-belt" or (abs(d[0]), abs(d[1])) != ax: return False
                return all((e2 := self.tile.get((q[0] + i * ax[0], q[1] + i * ax[1]))) and e2["name"] == a["name"] and e2.get("direction", 0) == a.get("direction", 0) for i in range(min(s, 0), max(s, 0) + 1))
            n = e["entity_number"]; side[n] = (ax, t[0] * ax[1] + t[1] * ax[0], big[0])
            spots[n] = [q for s in range(-4, 5) for q in [(t[0] + s * ax[0], t[1] + s * ax[1])] if q not in fixed and (q not in self.tile or "inserter" in name(q)) and all(fits(p, s) for p in ends)]
        faces = {}
        for n, k in side.items(): faces.setdefault(k, []).append(n)
        ents = {e["entity_number"]: e for e in self.ents}; at = {n: next(t for t in spots[n] if self.tile.get(t) is ents[n]) for n in side}; key = {n: (ents[n]["name"], ents[n].get("direction", 0)) for n in side}
        other = {t: (e["name"], e.get("direction", 0)) for t, e in self.tile.items() if "inserter" in e["name"] and e["entity_number"] not in side}; busy = {t: n for n, t in at.items()}
        def score(ns, ax):
            """Pairs of equal neighbours around these inserters."""
            out = 0
            for n in ns:
                for s in (1, -1):
                    q = at[n][0] + s * ax[0], at[n][1] + s * ax[1]; z = busy.get(q); w = key[z] if z else other.get(q)
                    if w == key[n]: out += .5 if z in ns else 1
            return out
        order = sorted(faces, key=lambda k: (k[0], k[1], min(at[n] for n in faces[k]))); groups = [[k] for k in order] + [[a, b] for a, b in zip(order, order[1:]) if a[:2] == b[:2]]
        for _ in range(rounds):
            moved = False
            for g in groups:
                ns = [n for k in g for n in faces[k]]; ax = g[0][0]; old = [at[n] for n in ns]; best = (score(ns, ax), old); free = sorted({t for n in ns for t in spots[n] if t not in busy or busy[t] in ns} - set(other))
                for n in ns: del busy[at[n]]
                def tries(i, used):
                    if i == len(ns): yield list(used); return
                    for t in spots[ns[i]]:
                        if t in free and t not in used: yield from tries(i + 1, used + [t])
                for p in tries(0, []):
                    for n, t in zip(ns, p): at[n] = t; busy[t] = n
                    c = score(ns, ax)
                    if c > best[0]: best = (c, p)
                    for t in p: del busy[t]
                for n, t in zip(ns, best[1]): at[n] = t; busy[t] = n
                moved |= best[1] != old
            if not moved: break
        for t in [t for t, e in self.tile.items() if e["entity_number"] in side]: del self.tile[t]
        for n, t in at.items(): self.tile[t] = ents[n]; ents[n]["position"] = {"x": t[0] + .5, "y": t[1] + .5}

    def power(self, kind="medium-electric-pole", avoid=()):
        """Poles for everything that needs power. Inserters of one kind move together first, unless that leaves no room for the poles."""
        tile, spot, n = dict(self.tile), {e["entity_number"]: dict(e["position"]) for e in self.ents}, len(self.ents); wires = len(self.wires); held = set()
        def back():
            del self.ents[n:], self.wires[wires:]; self.tile = dict(tile)
            for e in self.ents: e["position"] = dict(spot[e["entity_number"]])
        for turn in range(3):
            if turn < 2 and self.grouping: self.group_arms(set(avoid) | held)
            try: return self._power(kind, avoid)
            except (RuntimeError, AssertionError):
                if turn == 2: raise
                back()
                if not turn:                                       # once more, with the spots kept free where the poles would stand otherwise
                    self._power(kind, avoid); held = {t for t, e in self.tile.items() if e["entity_number"] > n}; back()
                else: print("arms stay as they were:", self.label)

    def _power(self, kind, avoid):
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
            if self.absolute: b["absolute-snapping"] = True
        if self.wires:
            b["wires"] = self.wires
        return {"blueprint": b}


def encode(o):
    return "0" + base64.b64encode(zlib.compress(json.dumps(o, separators=(",", ":")).encode(), 9)).decode()
