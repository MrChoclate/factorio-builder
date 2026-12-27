#!/usr/bin/env python3
"""Space platform stages. The ship is the science platform plus more parts, so pasting it on top removes nothing.
Usage: python3 scripts/space.py   (choices to change are the constants below)"""
import json, os
from bplib import BP, N, E, S, W, encode, VEC
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
ASSEMBLER = "assembling-machine-2"   # 4 of them make exactly 60 space science per minute
EXTRA_FURNACES = 3                   # for ammo, at the back of the ship
ORE_FOR_ENGINES = 60                 # the ammo furnaces only take ore above this stock
CHUNKS_KEPT = 6                      # chunks of each kind kept in the hub (each uses a slot)
STOCK = {"iron-ore": 200, "carbon": 200, "ice": 200, "iron-plate": 200, "firearm-magazine": 1000, "space-science-pack": 2000,
         "oxide-asteroid-chunk": 12}
SHIP_SCIENCE = 100                   # the ship stops making science at this stock, so its ice goes to the engines
TURRETS_FRONT = [-10, -6, -3, 1, 4, 8]  # x of each front turret
PANELS_FIRST = 8                     # solar panels on the science platform; the ship fills both rows (12)
PANEL_SPOTS = [(-9 + 3 * i, -11) for i in range(6)] + [(-9 + 3 * i, -14) for i in (2, 3, 1, 4, 0, 5)]
RED, GREEN, OUT_GREEN = 1, 2, 4
F = "space-platform-foundation"


def only(item):
    return {"use_filters": True, "filters": [{"index": 1, "name": item, "quality": "normal", "comparator": "="}]}


class Platform(BP):
    def __init__(self, *a):
        super().__init__(*a)
        self.floor = {(x, y) for x in range(-5, 5) for y in range(-5, 5)}
        self.hub = self.box("space-platform-hub", -4, -4, 8, 8, control_behavior={"read_contents": True})
        self.last_red = self.hub

    def box(self, name, x, y, w, h, d=0, floor=True, **kw):
        t = [(x + i, y + j) for i in range(w) for j in range(h)]
        if floor:
            self.floor.update(t)
        return self.add(name, 0, 0, d, tiles=t, **kw)

    def red(self, e, conn=RED):
        """Join an entity to the hub's red wire."""
        self.wires.append([self.hub["entity_number"], RED, e["entity_number"], conn])

    def arm(self, x, y, src, below=None):
        """Inserter; with `below`, it only runs while the hub holds less than the stock limit of that item."""
        self.floor.add((x, y))
        kw = {}
        if below:
            kw["control_behavior"] = {"circuit_enabled": True, "circuit_condition":
                {"first_signal": {"name": below}, "comparator": "<", "constant": self.stock[below]}}
        e = self.ins(x, y, src, **kw)
        if below:
            self.red(e)
        return e

    def obj(self):
        o = super().obj()
        for e in self.ents:  # the game refuses the whole blueprint if a collector mouth is covered
            if e["name"] == "asteroid-collector":
                x, y = int(e["position"]["x"] - .5), int(e["position"]["y"] - .5)
                s = VEC[e["direction"]][0]
                bad = {(x + s * i, y + j) for i in range(1, 5) for j in (-1, 0, 1)} & self.floor
                assert not bad, ("floor in front of a collector", bad)
        # the hub already brings its own floor, but the game skips tiles that exist
        o["blueprint"]["tiles"] = [{"name": F, "position": {"x": x, "y": y}} for x, y in sorted(self.floor)]
        return o


def science(p, ammo=False):
    p.stock = {**STOCK, "space-science-pack": SHIP_SCIENCE} if ammo else STOCK
    for i, (chunk, item) in enumerate([("metallic", "iron-ore"), ("carbonic", "carbon"), ("oxide", "ice")]):
        x = -4 + 2 * i
        p.box("crusher", x, -8, 2, 3, recipe=f"{chunk}-asteroid-crushing")
        p.arm(x, -5, S, item); p.arm(x + 1, -5, N)
    p.box("electric-furnace", 2, -8, 3, 3)
    p.arm(2, -5, S, "iron-plate")
    p.ents[-1].update(only("iron-ore"))
    p.arm(3, -5, N)
    for x, ring, out, inn in ((-8, -5, W, E), (5, 4, E, W)):  # out: direction away from the hub
        for y in (-5, -2):
            r = "firearm-magazine" if ammo and x < 0 and y == -5 else "space-science-pack"
            p.box(ASSEMBLER, x, y, 3, 3, recipe=r)
            a = y + (1 if y == -5 else 0)
            p.arm(ring, a, inn, r); p.arm(ring, a + 1, out)
        c = p.box("asteroid-collector", x, 2, 3, 3, out, control_behavior={"circuit_set_filters": True})
        p.floor -= {(x if x < 0 else x + 2, 2 + j) for j in range(3)}  # the mouth must hang over open space
        # the inserter follows the same list as the collector: a hub full of spare chunks would stop everything
        i = p.box("inserter", ring, 3, 1, 1, out, use_filters=True, control_behavior={"circuit_set_filters": True})
        p.collectors = getattr(p, "collectors", []) + [i, c]
    # wanted chunks = limit - stock, sent to the collectors as filters
    # third collector, further out and only for ice, the scarcest chunk around Nauvis; it feeds a short belt
    p.box("asteroid-collector", 10, -1, 3, 3, E, **{"chunk-filter": [{"index": 1, "name": "oxide-asteroid-chunk"}]})
    p.floor -= {(12, y) for y in (-1, 0, 1)}
    p.arm(9, 1, E); p.belt((8, 1), (5, 1)); p.arm(4, 1, E, "oxide-asteroid-chunk")
    p.floor |= {(x, 1) for x in range(5, 10)}
    a = p.box("arithmetic-combinator", 5, -8, 2, 1, E, control_behavior={"arithmetic_conditions": {
        "first_signal": {"type": "virtual", "name": "signal-each"}, "second_constant": -1, "operation": "*",
        "output_signal": {"type": "virtual", "name": "signal-each"}}})
    k = p.box("constant-combinator", 4, 0, 1, 1, control_behavior={"sections": {"sections": [{"index": 1, "filters": [
        {"index": i + 1, "name": f"{c}-asteroid-chunk", "quality": "normal", "comparator": "=", "count": CHUNKS_KEPT}
        for i, c in enumerate(("metallic", "carbonic", "oxide"))]}]}})
    near = p.tile[2, -5]  # the hub itself is too far for one wire
    p.wires.append([near["entity_number"], RED, a["entity_number"], RED])
    n = [k["entity_number"]] + [c["entity_number"] for c in p.collectors]
    p.wires.append([a["entity_number"], OUT_GREEN, n[0], GREEN])
    p.wires += [[a, GREEN, b, GREEN] for a, b in zip([n[0], n[1], n[0], n[3]], n[1:])]
    p.subs = [p.box("substation", x, -7, 2, 2) for x in (-6, 5)]
    p.wires.append([p.subs[0]["entity_number"], 5, p.subs[1]["entity_number"], 5])
    for x, y in PANEL_SPOTS[:PANELS_FIRST]:
        p.box("solar-panel", x, y, 3, 3)


def pipes(p, *pts):
    (x, y), rest = pts[0], pts[1:]
    line = [(x, y)]
    for x2, y2 in rest:
        while (x, y) != (x2, y2):
            x += (x2 > x) - (x2 < x); y += (y2 > y) - (y2 < y); line.append((x, y))
    for t in line:
        if t not in p.tile:
            p.floor.add(t); p.add("pipe", *t)


def ship(p):
    for x, y in PANEL_SPOTS[PANELS_FIRST:]:
        p.box("solar-panel", x, y, 3, 3)
    # ammo belt: up the west side, across the front, down the east side
    p.box("fast-inserter", -5, 1, 1, 1, E, **only("firearm-magazine"))
    p.belt((-6, 1), (-10, 1), (-10, -15), (9, -15), (9, -4))
    for x in range(-10, 10): p.floor.add((x, -15))
    p.floor |= {(9, y) for y in range(-15, -3)} | {(-10, y) for y in range(-15, 2)} | {(x, 1) for x in range(-10, -5)}
    for x in TURRETS_FRONT:
        p.arm(x, -16, S); p.box("gun-turret", x if x < 8 else 8, -18, 2, 2, N)
    p.arm(-11, -7, E); p.box("gun-turret", -13, -7, 2, 2, W)
    for y in (-7, -4):
        p.arm(10, y, W); p.box("gun-turret", 11, y, 2, 2, E)
    poles = [p.add("medium-electric-pole", *t) for t in ((-11, -9), (-8, -16), (-1, -16), (6, -16))]
    p.floor |= {(-11, -9), (-8, -16), (-1, -16), (6, -16)}
    chain = [p.subs[0]] + poles
    # fuel, water and oxidiser plants on the south side, thrusters behind them
    p.box("chemical-plant", -6, 5, 3, 3, E, recipe="thruster-fuel"); p.arm(-4, 4, N)
    p.box("chemical-plant", -1, 5, 3, 3, N, recipe="ice-melting"); p.arm(0, 4, N)
    p.box("chemical-plant", 3, 5, 3, 3, W, recipe="thruster-oxidizer"); p.arm(3, 4, N)
    pipes(p, (-3, 5), (-3, 8), (2, 8), (2, 7))
    # the second thruster sits 2 tiles lower: fuel passes through the first one, the oxidiser reaches both from the east
    p.box("thruster", -4, 10, 4, 5); p.box("thruster", 0, 12, 4, 5)
    pipes(p, (-7, 5), (-7, 10), (-5, 10))
    pipes(p, (6, 7), (6, 12), (4, 12))
    p.box("pipe-to-ground", 5, 10, 1, 1, E); p.box("pipe-to-ground", 0, 10, 1, 1, W)
    # extra iron for ammo: ore leaves the hub at x = 2, furnaces at the back right, plates return at x = -2
    p.arm(2, 4, N)
    p.ents[-1].update(only("iron-ore"), control_behavior={"circuit_enabled": True, "circuit_condition":
        {"first_signal": {"name": "iron-ore"}, "comparator": ">", "constant": ORE_FOR_ENGINES}})
    p.red(p.ents[-1])
    last = 6 + 3 * EXTRA_FURNACES + 2
    p.belt((2, 5), (2, 5), last=S); p.ug((2, 6), (2, 9), S); p.belt((2, 10), (3, 10)); p.ug((4, 10), (7, 10), E); p.belt((8, 10), (last, 10))
    for x in range(9, last, 3):
        p.box("electric-furnace", x, 6, 3, 3); p.arm(x, 9, S); p.box("long-handed-inserter", x + 1, 9, 1, 1, N)
    p.belt((last, 11), (8, 11)); p.ug((7, 11), (5, 11), W); p.belt((4, 11), (1, 11), (1, 9), (-1, 9))
    p.ug((-2, 9), (-2, 7), N); p.belt((-2, 6), (-2, 5)); p.arm(-2, 4, S, "iron-plate")
    p.floor |= {(x, y) for x in range(0, last + 1) for y in (9, 10, 11)} | {(-2, y) for y in range(5, 10)} | {(2, y) for y in range(5, 10)}
    p.floor |= {(x, 9) for x in range(-7, 7)}
    # the iron path is upgraded in place, everything else keeps the plain inserter
    for (x, y), kind in {(-3, -5): "bulk-inserter", (-5, 1): "bulk-inserter", (2, 4): "fast-inserter", (-2, 4): "fast-inserter", (-5, -4): "fast-inserter",
                         (2, -5): "fast-inserter"}.items():
        p.tile[x, y]["name"] = kind
    sw, se = [p.box("substation", x, 6, 2, 2) for x in (-9, 7)]
    p.floor |= {(x, y) for x in range(-7, 7) for y in range(4, 6)}
    p.wires += [[a["entity_number"], 5, b["entity_number"], 5] for a, b in list(zip(chain, chain[1:])) + [(p.subs[0], sw), (p.subs[1], se)]]


def build():
    a = Platform("Space science platform", ["space-science-pack"], "60 space science per minute, dropped to Nauvis. Paste it on the hub of a new platform.")
    science(a)
    b = Platform("Inner planets ship", ["thruster"], "The science platform plus engines, ammo and turrets. Paste it on a new hub or on the science platform.")
    science(b, ammo=True); ship(b)
    return {"space-science": a, "inner-ship": b}


META = {
    "space-science": {"title": "Space science platform", "stage": "space", "order": 10,
        "summary": "60 space science per minute from asteroids alone. It is also the front half of the inner planets ship.",
        "inputs": [],
        "outputs": [{"item": "space-science-pack", "per_min": 60, "where": "in the hub; stops at 2,000 in stock"}],
        "requires": ["space-platform", "space-science-pack", "electric-energy-distribution-2"],
        "steps": ["Launch a space platform starter pack, then paste this on the new platform with the two hubs exactly on top of each other.",
                  "It needs about 170 more platform foundations (4 rockets) and the buildings; the hub asks for them by itself.",
                  "On Nauvis, set the cargo landing pad to request space science packs."],
        "expansion": "Paste the inner planets ship on top to turn it into a ship. Nothing has to be removed."},
    "inner-ship": {"title": "Inner planets ship", "stage": "space", "order": 20,
        "summary": "Flies cargo between Nauvis, Vulcanus, Fulgora and Gleba, and makes its own fuel and ammo.",
        "inputs": [],
        "outputs": [{"item": "firearm-magazine", "per_min": 37, "where": "for its own turrets; stops at 1,000 in the hub"},
                    {"item": "space-science-pack", "per_min": 45, "where": "in the hub; stops at 100 in stock"}],
        "requires": ["space-platform-thruster", "physical-projectile-damage-5", "weapon-shooting-speed-5", "inserter-capacity-bonus-2"],
        "steps": ["Paste it on a new platform or on the science platform, with the hubs on top of each other.",
                  "Add a schedule that returns to Nauvis after each planet. At Nauvis, wait until the hub holds 900 firearm magazines; the first fill takes about 35 minutes.",
                  "Don't leave it parked at Vulcanus, Fulgora or Gleba: asteroids there use up the ammo."],
        "expansion": "Space is free on both sides for more turrets, and behind the furnaces for cargo bays. It is not strong enough for Aquilo."},
}


def write(i, p, meta):
    """Save a blueprint with its details; it counts as tested only if this exact string passed in the game."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.json")
    done = json.load(open(path)) if os.path.exists(path) else {}
    s = encode(p.obj())
    open(os.path.join(OUT, i + ".txt"), "w").write(s + "\n")
    m = {"id": i, **meta, "tested": "in-game" if done.get(i) == s else "calculated"}
    json.dump(m, open(os.path.join(OUT, i + ".json"), "w"), indent=1)
    print(i, len(p.ents), "entities", m["tested"])


if __name__ == "__main__":
    for i, p in build().items():
        write(i, p, META[i])
