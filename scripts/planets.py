#!/usr/bin/env python3
"""Starter bases for the other planets, 60 science per minute each. Bulk ore arrives by belt, robots carry the rest.
Usage: python3 scripts/planets.py [vulcanus ...]   (choices to change are the constants below)"""
import math, sys
from bplib import BP, N, E, S, W, rot, VEC, OPP
from space import only, write
BUFFER = 3          # stacks kept in each output chest
TURBINES = 4        # Vulcanus: 5.8 MW each
RING_FILL = 320     # Fulgora: scrap stops while the sorting ring holds more items than this. One lane holds 345; if it ever fills up the ring jams
EGGS = 4            # Gleba: egg biochambers
TOWER_HEAT = 600    # Gleba: jellynuts are burned below this temperature
COLS = 0, 16, 38    # Aquilo: left edge of the three pairs of cryogenic plants in a row
SUBS = (5, 7), (21, 7), (35, 7), (51, 7), (5, 17), (21, 17), (35, 17), (51, 17), (59, 12), (61, 7), (57, 18), (68, 29)
SPARE_ICE = 150     # Aquilo: more ice than this in its chest is recycled
SPARE_AMMONIA = 2000  # Aquilo: ammonia kept for the lithium before solid fuel is made
SPARE_WATER = 2000  # Fulgora: water kept for the sorting before the science gets any power
SPARE = {"holmium-ore": 20, "battery": 15, "electronic-circuit": 15, "plastic-bar": 8}  # Fulgora: recycled only above this many on the ring
BOILERS = 3, 2      # Fulgora: for the sorting ring and for the science, 1.8 MW each, burning solid fuel from the scrap
SIZES = {"foundry": 5, "electromagnetic-plant": 4, "biochamber": 3, "cryogenic-plant": 5, "chemical-plant": 3, "assembling-machine-2": 3,
         "assembling-machine-3": 3, "boiler": 3, "substation": 2, "roboport": 4, "solar-panel": 3, "electric-furnace": 3}
# fluid ports in recipe order: position from the centre, direction out of the machine
FLUID = {
    "foundry": ([((-1, 2), S), ((1, 2), S)], [((-1, -2), N), ((1, -2), N)]),
    "electromagnetic-plant": ([((-1.5, .5), W), ((1.5, -.5), E)], [((.5, 1.5), S), ((-.5, -1.5), N)]),
    "biochamber": ([((-1, -1), N), ((1, -1), N)], [((1, 1), S), ((-1, 1), S)]),
    "cryogenic-plant": ([((-2, 2), S), ((2, 2), S), ((0, 2), S)], [((-2, -2), N), ((0, -2), N), ((2, -2), N)]),
    "chemical-plant": ([((-1, -1), N), ((1, -1), N)], [((-1, 1), S), ((1, 1), S)]),
    "assembling-machine-2": ([((0, -1), N)], [((0, 1), S)]),
    "boiler": ([((-1, .5), W), ((1, .5), E)], [((0, -.5), N)]),
    "assembling-machine-3": ([((0, -1), N)], [((0, 1), S)]),
}
CHEST = {"in": "requester-chest", "out": "passive-provider-chest"}


def wants(items):
    return {"sections": [{"index": 1, "filters": [{"index": i + 1, "name": n, "quality": "normal", "comparator": "=", "count": c} for i, (n, c) in enumerate(items.items())]}]}


class Base(BP):
    def __init__(self, *a):
        super().__init__(*a)
        self.subs = []

    def box(self, name, x, y, w=None, h=None, d=0, **kw):
        w = w or SIZES.get(name, 1); h = h or w
        return self.add(name, 0, 0, d, tiles=[(x + i, y + j) for i in range(w) for j in range(h)], **kw)

    def make(self, name, x, y, recipe, d=0, fin=(), fout=()):
        """x, y = top-left tile; fin and fout are the fluid nets in recipe order."""
        n = SIZES[name]
        e = self.box(name, x, y, d=d, recipe=recipe)
        for nets, ports in zip((fin, fout), FLUID[name]):
            for net, (p, out) in zip(nets, ports):
                px, py = rot(p, d); out = (out + d) % 16
                t = (math.floor(x + n / 2 + px + VEC[out][0]), math.floor(y + n / 2 + py + VEC[out][1]))
                self.port(t, OPP[out], net)
        return e

    def end(self, net, x, y, out):
        """Pipe end where the player connects a fluid."""
        self.nets.setdefault(net, []).insert(0, ((x, y), out))

    def chest(self, x, y, d, items=None, kind="fast-inserter", bar=BUFFER):
        """Inserter at x, y with its chest on side d. items: {name: amount} to request, or None for an output chest."""
        k = 2 if kind.startswith("long") else 1
        cx, cy = x + VEC[d][0] * k, y + VEC[d][1] * k
        if items:
            self.box("requester-chest", cx, cy, request_filters=wants(items))
            self.box(kind, x, y, d=d)
        else:
            self.box("passive-provider-chest", cx, cy, bar=bar)
            self.box(kind, x, y, d=OPP[d])

    def sub(self, *spots):
        """Substations, each wired to the closest earlier one."""
        for x, y in spots:
            e = self.box("substation", x, y)
            if self.subs:
                near = min(self.subs, key=lambda s: (s[0] - x) ** 2 + (s[1] - y) ** 2)
                assert (near[0] - x) ** 2 + (near[1] - y) ** 2 <= 18 ** 2, ("substation too far", x, y)
                self.wires.append([near[2]["entity_number"], 5, e["entity_number"], 5])
            self.subs.append((x, y, e))

    def finish(self, order, margin=0, reserve=()):
        """margin: free tiles that pipes may also use on the north and west side. reserve: tiles that pipes must leave free."""
        corner = (min(t[0] for t in self.tile) - margin, min(t[1] for t in self.tile) - margin)
        if margin: self.tile[corner] = {"name": "corner"}
        reserve = [t for t in reserve if t not in self.tile]
        self.tile.update(dict.fromkeys(reserve, {"name": "reserved"}))
        assert self.route(order) is not None, (self.label, "pipes", self.fail)
        if margin: del self.tile[corner]
        for t in reserve: del self.tile[t]
        free = {"pipe", "pipe-to-ground", "requester-chest", "passive-provider-chest", "active-provider-chest", "storage-chest", "boiler", "lightning-rod", "substation", "heat-pipe"}
        for t, e in self.tile.items():
            if e["name"] in free or "belt" in e["name"] or "splitter" in e["name"]: continue
            tiles = [u for u, f in self.tile.items() if f is e]
            assert any(sx - 8 <= x <= sx + 9 and sy - 8 <= y <= sy + 9 for x, y in tiles for sx, sy, _ in self.subs), (self.label, "no power", e)
        return self


    def heat(self, root, apart=(), avoid=()):
        """Aquilo: grow a heat pipe tree from the tower until everything that freezes has a heat pipe next to it.
        apart: heat pipes of another tower, which the tree must not touch."""
        warm = {"requester-chest", "passive-provider-chest", "substation", "heat-pipe", "heating-tower", "heat-exchanger", "solar-panel"}
        around = lambda t: [(t[0] + i, t[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        left = {e["entity_number"] for e in self.ents if e["name"] not in warm}
        near = lambda t: {self.tile[u]["entity_number"] for u in around(t) if u in self.tile}
        self.box("heat-pipe", *root); tree = {root}
        avoid = {*avoid, *((x + i, y + j) for x, y in apart for i, j in VEC.values())}
        for t in [root, *apart]: left -= near(t)
        xs, ys = [t[0] for t in self.tile], [t[1] for t in self.tile]
        ok = lambda t: t not in self.tile and t not in avoid and min(xs) - 1 <= t[0] <= max(xs) + 1 and min(ys) - 1 <= t[1] <= max(ys) + 1
        self.ents.pop(); del self.tile[root]
        need = set(left)
        while left:  # add the branch that warms the most new things for its length
            dist, prev, order = {t: 0 for t in tree}, {}, sorted(tree)
            for t in order:
                for v in VEC.values():
                    n = (t[0] + v[0], t[1] + v[1])
                    if ok(n) and n not in dist: dist[n] = dist[t] + 1; prev[n] = t; order.append(n)
            gain, best = {t: set() for t in tree}, None
            for t in order:
                if t in tree: continue
                gain[t] = gain[prev[t]] | (near(t) & left)
                score = len(gain[t]) / (dist[t] + 1)
                if gain[t] and (not best or score > best[0]): best = (score, t)
            if not best:
                raise AssertionError((self.label, "cannot heat", [(self.ents[i - 1]["name"], self.ents[i - 1]["position"]) for i in left]))
            t = best[1]; left -= gain[t]
            while t not in tree: tree.add(t); t = prev[t]
        count = {}
        for t in tree:
            for i in near(t) & need: count[i] = count.get(i, 0) + 1
        joined = lambda t: [n for v in VEC.values() if (n := (t[0] + v[0], t[1] + v[1])) in tree]
        def whole(t):  # still one piece without t?
            seen, todo = {root}, [root]
            while todo:
                for n in joined(todo.pop()):
                    if n != t and n not in seen: seen.add(n); todo.append(n)
            return len(seen) == len(tree) - 1
        cut = True
        while cut:  # drop every pipe that is neither needed for warmth nor for the connection
            cut = False
            for t in sorted(tree - {root}, key=lambda t: -abs(t[0] - root[0]) - abs(t[1] - root[1])):
                if all(count[i] > 1 for i in near(t) & need) and whole(t):
                    tree.remove(t); cut = True
                    for i in near(t) & need: count[i] -= 1
        for t in sorted(tree): self.box("heat-pipe", *t)
        return self


def vulcanus():
    b = Base("Vulcanus base", ["metallurgic-science-pack"], "60 metallurgic science per minute with its own power plant.")
    belt = "fast-transport-belt"
    b.belt((-3, 4), (29, 4), kind=belt)
    acid, iron, copper, lava, steam = "sulfuric-acid", "molten-iron", "molten-copper", "lava", "steam"
    for x in (0, 4, 11):
        b.make("assembling-machine-2", x, 0, "tungsten-carbide", fin=[acid])
        b.box("fast-inserter", x + 1, 3, d=S)
        b.chest(x, -1, N, {"carbon": 20}); b.chest(x + 2, -1, N)
    for x in (15, 19):
        b.make("chemical-plant", x, 0, "carbon", fin=[acid])
        b.box("fast-inserter", x + 1, 3, d=S); b.chest(x + 1, -1, N)
    b.box("roboport", 13, -8)
    for x in (0, 6, 12):
        b.make("foundry", x, 6, "tungsten-plate", fin=[iron])
        b.box("fast-inserter", x + 2, 5, d=N); b.chest(x + 4, 11, S)
    for x in (18, 24):
        b.make("foundry", x, 6, "metallurgic-science-pack", fin=[copper])
        b.chest(x, 11, S, {"tungsten-carbide": 20, "tungsten-plate": 15}); b.chest(x + 4, 11, S)
    b.belt((19, 22), (-4, 22), kind=belt)  # stone: all inserters fill one lane, more than a yellow lane carries
    for x, m in ((0, iron), (9, copper), (15, copper)):
        b.make("foundry", x, 16, m + "-from-lava", fin=[lava], fout=[m])
        b.box("long-handed-inserter", x, 21, d=S)
        for i in ((2,) if m == iron else (2, 4)):
            b.box("fast-inserter", x + i, 21, d=N)
    b.belt((-4, 23), (24, 23), (24, 24))  # calcite: lava foundries, then the power plant
    for i in range(TURBINES):
        x = 23 + 3 * i
        b.box("steam-turbine", x, 16, 3, 5)
        b.port((x + 1, 21), N, steam)
    b.make("chemical-plant", 26, 23, "acid-neutralisation", S, fin=["acid for power"], fout=[steam])
    b.box("inserter", 25, 24, d=W)
    b.sub((8, 0), (23, 0), (6, 16), (21, 16), (36, 16))
    # a small separate grid keeps the steam running, so the base restarts by itself after a blackout
    b.box("solar-panel", 31, 26); b.box("solar-panel", 34, 26); b.box("accumulator", 37, 26, 2, 2)
    b.subs.append((33, 23, b.box("substation", 33, 23)))
    b.end(acid, -3, -4, W); b.end("acid for power", 24, 28, S); b.end(lava, -3, 25, W)
    return b.finish([steam, copper, iron, lava, acid, "acid for power"])


def few(*items):
    return {"use_filters": True, "filters": [{"index": i + 1, "name": n, "quality": "normal", "comparator": "="} for i, n in enumerate(items)]}


def modules(name, count):
    """Modules in a machine: robots bring them."""
    return {"items": [{"id": {"name": name}, "items": {"in_inventory": [{"inventory": 4, "stack": i} for i in range(count)]}}]}


def fulgora():
    b = Base("Fulgora scrap block", ["electromagnetic-science-pack"], "One belt of scrap in, about 15 electromagnetic science per minute out. Paste it four times for 60.")
    belt, W1, H1 = "fast-transport-belt", 31, 12  # the ring runs clockwise along x 0..31 and y 0..12
    ug = lambda a, z, d: (b.box("fast-underground-belt", *a, d=d, type="input"), b.box("fast-underground-belt", *z, d=d, type="output"))
    b.belt((0, 0), (W1, 0), (W1, H1), (0, H1), (0, 1), kind=belt)
    ring = b.tile[0, 5]
    ring["control_behavior"] = {"circuit_read_hand_contents": True, "circuit_contents_read_mode": 2}
    # scrap comes in through the ring and feeds 12 recyclers, 6 per side, which drop on the inner lane
    b.belt((-7, 6), (-2, 6), kind=belt); ug((-1, 6), (1, 6), E); b.belt((2, 6), (13, 6), kind=belt)
    gate = b.tile[-6, 6]
    gate["control_behavior"] = {"circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "virtual", "name": "signal-A"}, "constant": RING_FILL, "comparator": "<"}}
    total = b.box("arithmetic-combinator", -6, 7, 2, 1, W, control_behavior={"arithmetic_conditions": {
        "first_signal": {"type": "virtual", "name": "signal-each"}, "second_constant": 0, "operation": "+", "output_signal": {"type": "virtual", "name": "signal-A"}}})
    b.wires += [[ring["entity_number"], 1, total["entity_number"], 1], [total["entity_number"], 4, gate["entity_number"], 2]]
    for x in range(2, 14, 2):
        b.box("recycler", x, 1, 2, 4); b.box("fast-inserter", x, 5, d=S)
        b.box("recycler", x, 8, 2, 4, d=S); b.box("fast-inserter", x, 7, d=N)
    # outside, recyclers take whatever passes and drop what is left of it back on the outer lane
    spare = {**few(*SPARE), "filter_mode": "blacklist"}
    for x in range(1, 27, 5):
        b.belt((x, -2), (x, -1), kind=belt); b.box("recycler", x + 1, -3, 4, 2, d=W)
        for i in (2, 3): b.box("fast-inserter", x + i, -1, d=S, **spare)
    for x in (1, 6, 11, 16, 21, 26):
        b.belt((x + 4, 14), (x + 4, 13), kind=belt); b.box("recycler", x, 14, 4, 2, d=E)
        for i in (1, 2): b.box("fast-inserter", x + i, 13, d=N, **spare)
    # what the science needs is only recycled when it piles up, otherwise it would block the ring
    for x, item in zip((4, 9, 14, 19), SPARE):
        see, dump = b.tile[x, 0], b.tile[x, -1]
        see["control_behavior"] = ring["control_behavior"]
        dump.pop("filter_mode"); dump.update(only(item), name="bulk-inserter", control_behavior={"circuit_enabled": True, "circuit_condition": {
            "first_signal": {"name": item}, "constant": SPARE[item], "comparator": ">"}})
        b.wires.append([see["entity_number"], 1, dump["entity_number"], 1])
        if item == "electronic-circuit":  # processing units give so many that they get a recycler of their own
            b.tile[x - 1, -1].pop("filter_mode"); b.tile[x - 1, -1].update({k: dump[k] for k in ("name", "filters", "control_behavior")})
            b.wires.append([see["entity_number"], 1, b.tile[x - 1, -1]["entity_number"], 1])
    keep = lambda x, y, out, item, bar: (b.box("fast-inserter", x, y, d=OPP[out], **only(item)), b.box("passive-provider-chest", x + VEC[out][0], y + VEC[out][1], bar=bar))
    for y, item in zip((3, 7, 8, 9, 10, 11, 12), ("processing-unit", "low-density-structure", "concrete", "steel-plate", "advanced-circuit", "iron-gear-wheel", "battery")):
        keep(-1, y, W, item, 10 if y < 11 else BUFFER)
    for y, item in zip((3, 6, 7, 8, 9), ("iron-plate", "copper-plate", "electronic-circuit", "plastic-bar", "stone")):
        keep(W1 + 1, y, E, item, BUFFER)
    water, sol, heavy, light, elec, steam = "water", "solution", "heavy-oil", "light-oil", "electrolyte", "steam"
    for x in (18, 22):
        b.make("chemical-plant", x, 2, "ice-melting", fout=[water]); b.box("fast-inserter", x + 1, 1, d=N, **only("ice"))
        b.make("chemical-plant", x, 8, "holmium-solution", fin=[water], fout=[sol]); b.box("fast-inserter", x + 1, 11, d=S, **few("holmium-ore", "stone"))
    # steel takes 2 seconds to recycle, but 8 steel as a chest take none
    b.box("assembling-machine-2", 26, 2, recipe="steel-chest"); b.box("fast-inserter", 26, 1, d=N, **only("steel-plate")); b.box("fast-inserter", 28, 1, d=S)
    # power: solid fuel straight from the ring
    b.box("fast-inserter", W1 + 1, 11, d=W, **only("solid-fuel"))
    n1, n2 = BOILERS
    b.belt((W1 + 2, 11), (W1 + 2, 12), (W1 + 5 + 3 * (n1 + n2), 12), kind="transport-belt")
    for i in range(n1 + n2):
        x = W1 + 4 + 3 * i + (i >= n1)
        b.box("burner-inserter", x + 1, 11, d=S); b.box("boiler", x, 9, 3, 2)
        b.box("steam-engine", x, 4, 3, 5); b.box("steam-engine", x, -1, 3, 5)
    b.port((W1 + 3, 10), E, water); b.port((W1 + 5 + 3 * (n1 + n2), 10), W, "spare water")
    # the science boilers only get water that the sorting does not need
    tank = b.box("storage-tank", 25, 8, 3, 3); b.port((25, 7), S, water)
    pump = b.box("pump", 28, 10, 2, 1, E, control_behavior={"circuit_enabled": True, "circuit_condition": {
        "first_signal": {"type": "fluid", "name": "water"}, "constant": SPARE_WATER, "comparator": ">"}})
    b.port((30, 10), W, "spare water"); b.wires.append([tank["entity_number"], 1, pump["entity_number"], 1])
    # science row, fed by robots
    eff = modules("efficiency-module", 3)
    def emp(x, recipe, items, fin=(), fout=()):
        b.make("electromagnetic-plant", x, 20, recipe, fin=fin, fout=fout).update(eff)
        if items: b.chest(x, 24, S, items)
        if recipe != "electrolyte": b.chest(x + 3, 24, S, bar=BUFFER if "science" in recipe else 1)
    emp(1, "accumulator", {"iron-plate": 20, "battery": 50})
    emp(7, "superconductor", {"holmium-plate": 10, "copper-plate": 10, "plastic-bar": 10}, [light])
    emp(14, "supercapacitor", {"holmium-plate": 10, "superconductor": 10, "electronic-circuit": 20, "battery": 10}, [elec])
    emp(21, "electrolyte", {"stone": 10}, [heavy, sol], [elec])
    emp(28, "electromagnetic-science-pack", {"supercapacitor": 5, "accumulator": 5}, [elec, sol])
    b.make("assembling-machine-2", 34, 20, "holmium-plate", fin=[sol]); b.chest(35, 23, S, bar=1)
    b.make("chemical-plant", -5, 20, "heavy-oil-cracking", fin=[water, heavy], fout=[light])
    b.box("roboport", 14, 26)
    # two grids: sorting (which makes the fuel and water) keeps its own engines, so the science can never black it out
    b.sub((14, 6), (28, 6), (-3, 4), (33, 4), (-4, 10)); ringed = b.subs; b.subs = []
    b.sub((4, 26), (20, 26), (36, 26), (46, 17), (52, 6)); b.subs += ringed
    for x, y in ((-7, -3), (15, 1), (33, 0), (53, 1), (-7, 14), (10, 17), (33, 17), (53, 15), (-3, 28), (12, 28), (33, 28)): b.box("lightning-rod", x, y)
    b.end(heavy, -8, 18, W)
    return b.finish([water, "spare water", elec, sol, light, heavy])


def gleba():
    b = Base("Gleba base", ["agricultural-science-pack"], "60 agricultural science per minute. Everything that spoils ends up in the heating tower, which powers the base.")
    f, l = "fast-inserter", "long-handed-inserter"
    bad = lambda *more: few("spoilage", *more)
    red = "fast-transport-belt"
    # belts: fruit, nutrients for the upper row, bioflux, seeds and spoilage, nutrients for the lower row, eggs
    b.belt((-9, -3), (33, -3), (33, 2), (35, 2))
    b.belt((-3, 2), (-5, 2), (-5, -2), (20, -2), (20, 3))
    b.belt((14, 4), (-1, 4), (-1, 6), (31, 6))
    b.belt((0, 5), (31, 5))
    b.belt((1, 12), (33, 12), (33, 8), kind=red); b.belt((4, 8), (4, 11), kind=red)
    b.belt((6, 13), (34, 13), (34, 8))
    # upper row: fruit to bioflux, handed from machine to machine
    for x, r in ((0, "yumako"), (4, None), (8, "jellynut"), (12, None), (16, "yumako")):
        b.make("biochamber", x, 0, r + "-processing" if r else "bioflux")
        b.box(f, x + 1, -1, d=N)
        if r:
            b.box(l, x, -1, d=N); b.box(l, x + 1, 3, d=N, **bad(r + "-seed"))
        else:
            b.box(f, x, 3, d=N, **only("bioflux")); b.box(l, x + 1, 3, d=N, **bad())
    for x, d in ((3, W), (7, E), (11, W), (15, E)): b.box(f, x, 1, d=d)
    b.make("biochamber", -5, 4, "nutrients-from-bioflux")
    b.box(f, -2, 5, d=E); b.box(f, -3, 3, d=S); b.box(f, -5, 3, d=N)
    # lower row: nutrients, eggs, science
    b.make("biochamber", 0, 8, "nutrients-from-bioflux")
    b.box(f, 1, 7, d=N); b.box("bulk-inserter", 2, 11, d=N); b.box("bulk-inserter", 3, 8, d=W); b.box("bulk-inserter", 3, 9, d=W); b.box(f, 3, 10, d=E)
    for x in range(6, 6 + 3 * EGGS, 3):
        b.make("biochamber", x, 8, "pentapod-egg", fin=["water"])
        b.box(l, x, 11, d=N); b.box(f, x + 1, 11, d=S); b.box(l, x + 2, 11, d=S)
    for x in (22, 28):
        b.make("biochamber", x, 8, "agricultural-science-pack")
        b.box(f, x + 1, 7, d=N); b.box(f, x, 11, d=S); b.box(l, x + 1, 11, d=S)
    b.box(f, 25, 10, d=W); b.box(f, 27, 10, d=E); b.box("passive-provider-chest", 26, 10); b.box(f, 26, 11, d=N, **bad())
    # spoilage makes the first nutrients again after a stop
    for x, y, out, back in ((-9, 1, (-6, 2, W), (-8, 0, N)), (0, 14, (1, 13, S), (-1, 15, W))):
        b.make("assembling-machine-2", x, y, "nutrients-from-spoilage"); b.box(f, *out[:2], d=out[2]); b.chest(*back, {"spoilage": 100})
    # belt ends: only spoilage leaves, except eggs, which must never lie around
    b.box(f, 20, 4, d=N, **bad())
    for x, i in ((23, "yumako-seed"), (25, "jellynut-seed"), (27, "spoilage")):
        b.box(f, x, 4, d=S, **only(i)); b.box("passive-provider-chest", x, 3, bar=5)
    b.box(f, 32, 5, d=W); b.box(f, 32, 6, d=W, **bad()); b.box(f, 33, 7, d=S, **bad()); b.box(f, 34, 7, d=S); b.box(f, 35, 3, d=N, **bad())
    tower = b.box("heating-tower", 33, 4, 3, 3, control_behavior={"read_temperature": True, "temperature_signal": {"type": "virtual", "name": "signal-T"}})
    feed = b.box(f, 34, 3, d=N, **only("jellynut"), control_behavior={"circuit_enabled": True, "circuit_condition": {
        "first_signal": {"type": "virtual", "name": "signal-T"}, "constant": TOWER_HEAT, "comparator": "<"}})
    b.wires.append([tower["entity_number"], 1, feed["entity_number"], 1])
    b.box("heat-pipe", 36, 5); b.box("heat-exchanger", 37, 4, 2, 3, E); b.box("steam-turbine", 39, 4, 5, 3, E)
    b.port((37, 7), N, "water"); b.box("roboport", 14, 16)
    b.sub((4, -6), (18, -6), (28, 0), (24, 15), (8, 15), (38, 9), (-8, 6))
    b.end("water", -3, 7, W)
    return b.finish(["water"])


def aquilo():
    b = Base("Aquilo base", ["cryogenic-science-pack"], "About 53 cryogenic science per minute, heated and powered by its own solid fuel.")
    f, eff = "fast-inserter", modules("efficiency-module", 3)
    cold, hot, nh3, gas = "cold fluoroketone", "hot fluoroketone", "ammonia", "spare ammonia"
    free = []  # ways for the heat pipes to the chests between the plants
    def pair(x, y, recipe, want=None, out=True, d=N, **kw):
        """Two cryogenic plants that share the chests between them."""
        for i in (0, 8): b.make("cryogenic-plant", x + i, y, recipe, d, **kw).update(eff)
        for row, items in ((1, want), (3, None)):
            if row == 1 and not want or row == 3 and not out: continue
            free.extend((x + 6, y + k) for k in ((-3, -2, -1, 0) if row == 1 else (4, 5, 6, 7))); free.extend((x + k, y + (0 if row == 1 else 4)) for k in (5, 7))
            b.box(f, x + 5, y + row, d=E if items else W); b.box(f, x + 7, y + row, d=W if items else E)
            if items: b.box("requester-chest", x + 6, y + row, request_filters=wants(items))
            else: b.box("passive-provider-chest", x + 6, y + row, bar=BUFFER)
    sci = dict(want={"ice": 100, "lithium-plate": 25}, fin=[cold], fout=[hot])
    for x in COLS: pair(x, 0, "cryogenic-science-pack", **sci)
    for x in COLS[:2]: pair(x, 10, "cryogenic-science-pack", d=S, **sci)
    pair(COLS[2], 10, "fluoroketone-cooling", out=False, fin=[hot], fout=[cold])
    lith = dict(want={"holmium-plate": 20}, fin=["lithium-brine", nh3])
    pair(COLS[0], 20, "lithium", **lith)
    x = COLS[1]
    b.make("cryogenic-plant", x, 20, "lithium", fin=["lithium-brine", nh3]).update(eff)
    b.chest(x + 5, 21, E, {"holmium-plate": 20}); b.chest(x + 5, 23, E)
    b.make("cryogenic-plant", x + 9, 20, "fluoroketone", fin=["fluorine", nh3], fout=[hot]).update(eff)
    b.chest(x + 14, 21, E, {"solid-fuel": 5, "lithium": 5})
    for i in range(4):
        x = COLS[2] + 4 * i
        b.box("electric-furnace", x, 20); b.chest(x, 23, S, {"lithium": 40}); b.chest(x + 2, 23, S)
    # ammonia and ice; what the lithium leaves becomes solid fuel, and all of it is burned
    X = COLS[2] + 17
    C = COLS[2] - 8  # in the middle, because robots carry the ice
    b.make("chemical-plant", C, 0, "ammoniacal-solution-separation", fin=["ammoniacal-solution"], fout=[nh3]); b.chest(C + 3, 0, E, bar=8)
    # ice that nobody needs is recycled to nothing, or the ammonia would stop with it and the base would freeze
    ice, drop = b.tile[C + 4, 0], b.box(f, C + 3, 2, d=W, control_behavior={"circuit_enabled": True, "circuit_condition": {
        "first_signal": {"name": "ice"}, "constant": SPARE_ICE, "comparator": ">"}})
    b.wires.append([ice["entity_number"], 1, drop["entity_number"], 1])
    b.box("recycler", C + 6, 2, 2, 4); b.belt((C + 6, 1), (C + 4, 1), (C + 4, 3)); b.box(f, C + 5, 3, d=W)
    tank = b.box("storage-tank", X, 7, 3, 3); b.port((X, 6), S, nh3)
    pump = b.box("pump", X + 3, 9, 2, 1, E, control_behavior={"circuit_enabled": True, "circuit_condition": {
        "first_signal": {"type": "fluid", "name": "ammonia"}, "constant": SPARE_AMMONIA, "comparator": ">"}})
    b.port((X + 5, 9), W, gas); b.wires.append([tank["entity_number"], 1, pump["entity_number"], 1])
    # two heating towers that do not touch: the upper one makes steam, the lower one keeps the base warm
    T = X + 10
    for y in (14, 22):
        b.make("chemical-plant", X + 6, y, "solid-fuel-from-ammonia", fin=[gas, "crude-oil"])
        b.box(f, T - 1, y + 1, d=W); b.box("heating-tower", T, y, 3, 3)
    b.chest(X + 7, 17, S, bar=1)
    b.box("heat-exchanger", T, 11, 3, 2); b.box("steam-turbine", T, 6, 3, 5); b.box("steam-turbine", T, 1, 3, 5)
    b.box("heat-exchanger", T + 4, 14, 2, 3, E); b.box("steam-turbine", T + 6, 14, 5, 3, E)
    # steam that the ice melter's turbine leaves goes on to a third turbine for the base
    b.box("steam-turbine", T + 11, 22, 3, 5); b.port((T + 11, 15), W, "steam"); b.port((T + 12, 21), S, "steam")
    # the ice melter sits right at the second heat exchanger and is warmed by the steam tower, so these two start first
    b.make("chemical-plant", T + 2, 18, "ice-melting", S, fout=["water"]); b.chest(T + 5, 19, E, {"ice": 100})
    b.port((T - 1, 12), E, "water through"); b.port((T + 4, 13), S, "water through"); b.port((T + 4, 17), N, "water")
    steam = [(T + 1, 13), (T + 2, 13), (T + 3, 13), (T + 3, 12), (T + 4, 12), (T + 5, 12), (T + 5, 13), (T + 3, 15), (T + 1, 17), (T + 2, 17), (T + 3, 17), (T, 17), (T - 1, 17), (T - 1, 16)]
    for t in steam: b.box("heat-pipe", *t)
    b.box("roboport", COLS[0] - 5, 10); b.box("roboport", COLS[2] - 8, 10); b.box("roboport", X, 0); b.box("roboport", X + 1, 20)
    # the ice melter has its own turbine and four solar panels, so the steam always comes back after a blackout
    b.box("substation", T + 11, 11); b.subs = [(T + 11, 11, b.ents[-1])]
    for x in (T + 11, T + 14):
        for y in (5, 8): b.box("solar-panel", x, y)
    own, b.subs = b.subs, []
    b.sub(*SUBS); b.subs += own
    b.end("ammoniacal-solution", C, -3, N); b.end("crude-oil", X + 9, 27, S)
    b.end("lithium-brine", 0, 27, W); b.end("fluorine", COLS[1] + 9, 27, S)
    b.finish([hot, cold, "fluorine", nh3, "lithium-brine", gas, "crude-oil", "water", "water through", "steam", "ammoniacal-solution"], margin=3, reserve=free + [(C + k, y) for k in (5, 6) for y in (-1, 0)] + [(C + 3, y) for y in (3, 4, 5)] + [(c + 13, y) for c in COLS[:2] for y in range(-1, 20)] + [(28, 5), (28, 6)])
    return b.heat((T + 1, 21), steam)


ALL = {"vulcanus-base": vulcanus, "fulgora-base": fulgora, "gleba-base": gleba, "aquilo-base": aquilo}
BOTS = "About 60 logistic robots do the carrying; put them in the roboport."
META = {
    "vulcanus-base": {"title": "Vulcanus base", "stage": "planets", "order": 10,
        "summary": "60 metallurgic science per minute, with its own steam power plant.",
        "inputs": [{"item": "tungsten-ore", "per_min": 453, "where": "west side, top belt, north lane"}, {"item": "coal", "per_min": 240, "where": "west side, top belt, south lane"},
                   {"item": "calcite", "per_min": 33, "where": "west side, lowest belt"}, {"item": "lava", "per_min": 11500, "where": "south-west pipe"},
                   {"item": "sulfuric-acid", "per_min": 4600, "where": "north-west pipe, and the pipe at the south for the power plant"}],
        "outputs": [{"item": "metallurgic-science-pack", "per_min": 60, "where": "two chests in the middle row, on the right"},
                    {"item": "stone", "per_min": 505, "where": "west side, belt just above the calcite"}],
        "requires": ["metallurgic-science-pack", "logistic-system", "worker-robots-speed-2", "worker-robots-storage-1", "inserter-capacity-bonus-2"],
        "steps": ["Make tungsten carbide in the three assemblers first: 8 foundries need 400. Foundries can be made in an assembling machine 2.", BOTS,
                  "Send the stone belt into lava with an inserter, otherwise the lava foundries stop when it fills up.",
                  "The base powers itself (about 20 MW) and restarts by itself after a blackout."],
        "expansion": "Foundries have 4 module slots and the rows leave room for beacons above the top row. The science waits in the chests for a rocket silo's requests."},
    "fulgora-base": {"title": "Fulgora scrap block", "stage": "planets", "order": 20,
        "summary": "Turns one belt of scrap into about 15 electromagnetic science per minute. Paste it four times for 60.",
        "inputs": [{"item": "scrap", "per_min": 1800, "where": "west side, middle belt"}, {"item": "heavy-oil", "per_min": 260, "where": "west pipe"}],
        "outputs": [{"item": "electromagnetic-science-pack", "per_min": 15, "where": "chest under the right plant"}],
        "requires": ["electromagnetic-science-pack", "logistic-system", "efficiency-module", "inserter-capacity-bonus-2"],
        "steps": ["Build the recyclers, the power and the west chests first: the chests fill with circuits, steel and concrete for the rest. The five electromagnetic plants need 750 holmium plates.",
                  "To start it, craft scrap by hand and put 50 ice in each of the two top chemical plants and 20 solid fuel in each boiler. It powers itself from then on.",
                  "Put about 30 logistic robots in the roboport; they also bring the 15 efficiency modules.",
                  "Build it where the west pipe reaches an offshore pump on the oil ocean. The lightning rods protect everything inside."],
        "expansion": "Paste it again for more science; the roboports link up. Later, make the holmium plates in a foundry and put productivity modules in the science plants."},
    "gleba-base": {"title": "Gleba base", "stage": "planets", "order": 30,
        "summary": "60 agricultural science per minute. Everything that spoils is burned for power.",
        "inputs": [{"item": "yumako", "per_min": 120, "where": "west side, top belt, north lane"}, {"item": "jellynut", "per_min": 55, "where": "west side, top belt, south lane"},
                   {"item": "water", "per_min": 2000, "where": "west pipe"}],
        "outputs": [{"item": "agricultural-science-pack", "per_min": 60, "where": "chest between the two right biochambers"}],
        "requires": ["agricultural-science-pack", "logistic-system", "heating-tower", "inserter-capacity-bonus-2"],
        "steps": ["Plant about 12 yumako trees and 6 jellystems (one agricultural tower each) and bring the fruit on one belt, yumako on the north lane. Take the seeds back from the two seed chests.",
                  "To start it, put 10 nutrients in every biochamber, 2 pentapod eggs in each of the four egg biochambers and 20 rocket fuel in the heating tower. It powers itself from then on.",
                  "Put about 20 logistic robots in the roboport.",
                  "Eggs that are not used are burned. If the fruit stops for long, eggs can hatch inside the machines, so keep a few turrets nearby."],
        "expansion": "Bioflux, nutrients and eggs pass along belts with room on the south side for more biochambers. The turbine has 5 MW to spare."},
    "aquilo-base": {"title": "Aquilo base", "stage": "planets", "order": 40,
        "summary": "About 53 cryogenic science per minute, heated and powered by its own solid fuel.",
        "inputs": [{"item": "ammoniacal-solution", "per_min": 2800, "where": "north pipe"}, {"item": "crude-oil", "per_min": 980, "where": "south pipe, right"},
                   {"item": "lithium-brine", "per_min": 650, "where": "south-west pipe"}, {"item": "fluorine", "per_min": 180, "where": "south pipe, middle"},
                   {"item": "holmium-plate", "per_min": 13, "where": "by robot, from the landing pad or a provider chest"}],
        "outputs": [{"item": "cryogenic-science-pack", "per_min": 53, "where": "five chests between the plants of the two upper rows"}],
        "requires": ["cryogenic-science-pack", "logistic-system", "efficiency-module", "worker-robots-speed-4", "worker-robots-storage-2", "inserter-capacity-bonus-2"],
        "steps": ["Bring 200 rocket fuel and 400 ice for the start, 48 efficiency modules, about 250 logistic robots and holmium plates.",
                  "Put 60 rocket fuel in the upper heating tower (keep it topped up, it holds 40) and the ice in the chemical plant below it and its chest: the power starts after about 5 minutes.",
                  "Put 140 rocket fuel in the lower heating tower. It warms the whole base, which takes about 45 minutes; then both towers live on the solid fuel made here.",
                  "Keep the heat pipes of the two towers apart, or the power has to wait for the warm-up."],
        "expansion": "Cryogenic plants have 8 module slots, 3 of them used. Ice and solid fuel are in surplus for more science."},
}
if __name__ == "__main__":
    for i in sys.argv[1:] or ALL:
        write(i, ALL[i](), META[i])
