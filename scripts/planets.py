#!/usr/bin/env python3
"""Starter bases for the other planets, 60 science per minute each. Bulk ore arrives by belt, robots carry the rest.
Usage: python3 scripts/planets.py [vulcanus ...]   (choices to change are the constants below)"""
import math, sys
from bplib import BP, N, E, S, W, rot, VEC, OPP
from space import only, write
BUFFER = 3          # stacks kept in each output chest
TURBINES = 4        # Vulcanus: 5.8 MW each
SIZES = {"foundry": 5, "electromagnetic-plant": 4, "biochamber": 3, "cryogenic-plant": 5, "chemical-plant": 3, "assembling-machine-2": 3,
         "assembling-machine-3": 3, "substation": 2, "roboport": 4, "solar-panel": 3, "electric-furnace": 3}
# fluid ports in recipe order: position from the centre, direction out of the machine
FLUID = {
    "foundry": ([((-1, 2), S), ((1, 2), S)], [((-1, -2), N), ((1, -2), N)]),
    "electromagnetic-plant": ([((-1.5, .5), W), ((1.5, -.5), E)], [((.5, 1.5), S), ((-.5, -1.5), N)]),
    "biochamber": ([((-1, -1), N), ((1, -1), N)], [((1, 1), S), ((-1, 1), S)]),
    "cryogenic-plant": ([((-2, 2), S), ((0, 2), S), ((2, 2), S)], [((-2, -2), N), ((0, -2), N), ((2, -2), N)]),
    "chemical-plant": ([((-1, -1), N), ((1, -1), N)], [((-1, 1), S), ((1, 1), S)]),
    "assembling-machine-2": ([((0, -1), N)], [((0, 1), S)]),
    "assembling-machine-3": ([((0, -1), N)], [((0, 1), S)]),
}
CHEST = {"in": "requester-chest", "out": "passive-provider-chest"}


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
            self.box("requester-chest", cx, cy, request_filters={"sections": [{"index": 1, "filters": [
                {"index": i + 1, "name": n, "quality": "normal", "comparator": "=", "count": c} for i, (n, c) in enumerate(items.items())]}]})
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

    def finish(self, order):
        assert self.route(order) is not None, (self.label, "pipes", self.fail)
        free = {"pipe", "pipe-to-ground", "requester-chest", "passive-provider-chest", "active-provider-chest", "storage-chest", "substation", "heat-pipe"}
        for t, e in self.tile.items():
            if e["name"] in free or "belt" in e["name"] or "splitter" in e["name"]: continue
            tiles = [u for u, f in self.tile.items() if f is e]
            assert any(sx - 8 <= x <= sx + 9 and sy - 8 <= y <= sy + 9 for x, y in tiles for sx, sy, _ in self.subs), (self.label, "no power", e)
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


ALL = {"vulcanus-base": vulcanus}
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
}
if __name__ == "__main__":
    for i in sys.argv[1:] or ALL:
        write(i, ALL[i](), META[i])
