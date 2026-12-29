#!/usr/bin/env python3
"""Space platform stages: the science platform and the ship. They are separate blueprints, each for its own hub.
Usage: python3 scripts/space.py   (choices to change are the constants below)"""
import json, os
from bplib import BP, N, E, S, W, encode, VEC
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
ASSEMBLER = "assembling-machine-2"   # 4 of them make exactly 60 space science per minute
CHUNKS_KEPT = 6                      # chunks of each kind kept in the hub (each uses a slot)
STOCK = {"iron-ore": 200, "carbon": 200, "ice": 200, "iron-plate": 200, "firearm-magazine": 1000, "space-science-pack": 2000,
         "oxide-asteroid-chunk": 12}
PANELS_FIRST = 8                     # solar panels on the science platform
PANEL_SPOTS = [(-9 + 3 * i, -11) for i in range(6)] + [(-9 + 3 * i, -14) for i in (2, 3, 1, 4, 0, 5)]
# the ship
SHIP_STOCK = {"iron-ore": 200, "carbon": 200, "ice": 200, "firearm-magazine": 500}
SHIP_CHUNKS = {"metallic": 6, "carbonic": 2, "oxide": 3}  # kept in the hub, where each takes a slot
BAYS = [(4, 0), (4, 4)]              # 20 more slots each; more can touch these, always on even tiles
PUMP_EVERY = 600                     # the fuel pumps open once in this many ticks,
AMMO_PER_STEP = 50                   # for one tick, plus one for each of these many magazines in the hub
SHIP_PANELS = [(-14, -7), (-11, -7), (-8, -7), (5, -8), (4, 8), (-4, 9), (-1, 9), (0, 13), (3, 13), (-9, -10), (-6, -10)]
OUTER_FURNACES = [-3, 0, 3, 6, 9, 12]  # y of the furnaces of the ammo line; each adds 9 magazines per minute, up to 90 for the two assemblers
INNER_FURNACES = [5, 8]
COLLECTORS = [-3, 0]                 # x of the collectors
GUNS = [(-3, -3), (1, 1), (-5, -4), (3, 3)]  # x of the front turrets fed by the hub, and of their inserters
REAR = (-8, 11)                      # small assembler that turns plates of the ammo line into magazines for the turret at the back
RED, GREEN, OUT_RED, OUT_GREEN = 1, 2, 3, 4
F = "space-platform-foundation"


def only(item):
    return {"use_filters": True, "filters": [{"index": 1, "name": item, "quality": "normal", "comparator": "="}]}


class Platform(BP):
    def __init__(self, *a):
        super().__init__(*a)
        self.floor = {(x, y) for x in range(-5, 5) for y in range(-5, 5)}
        self.hub = self.box("space-platform-hub", -4, -4, 8, 8, control_behavior={"read_contents": True}, request_missing_construction_materials=True)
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

    def close_gaps(self):
        """The hub never places floor that would close in a gap, so a platform with holes stays unfinished: fill them."""
        xs, ys = [x for x, _ in self.floor], [y for _, y in self.floor]
        box = {(x, y) for x in range(min(xs) - 1, max(xs) + 2) for y in range(min(ys) - 1, max(ys) + 2)} - self.floor
        todo = [(min(xs) - 1, min(ys) - 1)]
        while todo:
            x, y = todo.pop()
            if (x, y) in box:
                box.discard((x, y)); todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        self.floor |= box

    def obj(self):
        self.close_gaps()
        o = super().obj()
        for e in self.ents:  # the game refuses the whole blueprint if a collector mouth is covered
            if e["name"] == "asteroid-collector":
                x, y = int(e["position"]["x"] - .5), int(e["position"]["y"] - .5)
                dx, dy = VEC[e.get("direction", 0)]
                bad = {(x + dx * i + dy * j, y + dy * i + dx * j) for i in range(1, 5) for j in (-1, 0, 1)} & self.floor
                assert not bad, ("floor in front of a collector", bad)
        # the hub already brings its own floor, but the game skips tiles that exist
        o["blueprint"]["tiles"] = [{"name": F, "position": {"x": x, "y": y}} for x, y in sorted(self.floor)]
        return o


def science(p):
    p.stock = STOCK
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
            r = "space-science-pack"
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
    """Everything sits against the hub: no poles are needed (the floor carries the power) and hardly any belt."""
    p.stock = SHIP_STOCK
    eff = lambda n: modules("efficiency-module", n)
    # front: guns fed by the hub
    for x, arm in GUNS:
        p.box("gun-turret", x, -7, 2, 2, N); p.box("fast-inserter", arm, -5, 1, 1, S, **only("firearm-magazine"))
    # the collectors stand in front of the guns; a long inserter reaches from each one to the hub
    coll = [p.box("asteroid-collector", x, -10, 3, 3, N, control_behavior={"circuit_set_filters": True}) for x in COLLECTORS]
    p.floor -= {(x + i, -10) for x in COLLECTORS for i in range(3)}
    arms = [p.box("long-handed-inserter", x, -6, 1, 1, N, use_filters=True, control_behavior={"circuit_set_filters": True}) for x in (-1, 0)]
    # wanted chunks = limit - hub, sent as filters to the collectors and their inserters: chunks do not stack, so each takes a slot
    a = p.box("arithmetic-combinator", -2, -5, 2, 1, E, control_behavior={"arithmetic_conditions": {
        "first_signal": {"type": "virtual", "name": "signal-each"}, "second_constant": -1, "operation": "*",
        "output_signal": {"type": "virtual", "name": "signal-each"}}})
    constant = lambda x, y, counts: p.box("constant-combinator", x, y, 1, 1, control_behavior={"sections": {"sections": [{"index": 1, "filters": [
        {"index": i + 1, "name": c, "quality": "normal", "comparator": "=", "count": n} for i, (c, n) in enumerate(counts.items())]}]}})
    k = constant(0, -5, {f"{c}-asteroid-chunk": n for c, n in SHIP_CHUNKS.items()})
    wire = lambda u, i, v, j: p.wires.append([u["entity_number"], i, v["entity_number"], j])
    p.red(a)
    wire(a, OUT_GREEN, k, GREEN); wire(k, GREEN, coll[1], GREEN); wire(coll[1], GREEN, coll[0], GREEN)
    for u, v in zip(arms, coll): wire(v, GREEN, u, GREEN)
    # each crusher is as tall as its two inserters: one takes from the hub, one gives back
    for y, chunk, item in ((-4, "carbonic", "carbon"), (-2, "oxide", "ice")):
        p.box("crusher", 5, y, 3, 2, E, recipe=f"{chunk}-asteroid-crushing", items=eff(2)); p.arm(4, y, W); p.arm(4, y + 1, E, item)
    # west: the ammo line. Ore goes straight to a belt that runs past the furnaces and back up to the assemblers;
    # ore keeps to the lane next to the furnaces, plates to the other one
    p.box("crusher", -8, -4, 3, 2, E, recipe="metallic-asteroid-crushing", items=eff(2)); p.arm(-5, -4, E)
    # what goes back to the hub: always the spare chunks, and ore for the oxidiser while it is short
    back = p.box("inserter", -5, -3, 1, 1, W, use_filters=True, control_behavior={"circuit_set_filters": True})
    more = constant(-5, -5, {"metallic-asteroid-chunk": 1000, "iron-ore": SHIP_STOCK["iron-ore"]})
    wire(a, OUT_RED, more, RED); wire(more, RED, back, RED)
    for y in (-4, -3): p.box("fast-inserter", -9, y, 1, 1, E, **only("iron-ore"))
    bottom = max(OUTER_FURNACES[-1], INNER_FURNACES[-1]) + 2
    p.belt((-10, -4), (-10, -3), (-11, -3), (-11, bottom), (-10, bottom), (-10, -1))
    p.floor |= {(x, y) for x in (-11, -10) for y in range(-4, bottom + 1)} - {(-11, -4), (-10, -2)}
    for x, arm, ys, belt, away in ((-15, -12, OUTER_FURNACES, E, W), (-8, -9, INNER_FURNACES, W, E)):
        for y in ys:
            p.box("electric-furnace", x, y, 3, 3, items=eff(2)); p.box("inserter", arm, y, 1, 1, belt, **only("iron-ore")); p.box("inserter", arm, y + 2, 1, 1, away)
    # without the filter above, the furnaces would also turn plates into steel
    for y in (-2, 1):
        p.box(ASSEMBLER, -8, y, 3, 3, recipe="firearm-magazine", items=eff(2))
        p.box("fast-inserter", -9, y + 1, 1, 1, W, **only("iron-plate")); p.arm(-5, y + 1, W, "firearm-magazine")
    if REAR:
        x, y = REAR
        p.box(ASSEMBLER, x, y, 3, 3, recipe="firearm-magazine", items=eff(2)); p.box("inserter", x - 1, y, 1, 1, W, **only("iron-plate"))
        p.box("inserter", x + 1, y + 3, 1, 1, N); p.box("gun-turret", x + 1, y + 4, 2, 2, S)
    for x, y in BAYS: p.box("cargo-bay", x, y, 4, 4)
    for x, y in SHIP_PANELS: p.box("solar-panel", x, y, 3, 3)
    # south: long inserters reach over the water pipe; fuel and oxidiser leave on the far side
    for x, d, r, ax, m in ((-5, N, "thruster-fuel", -4, {}), (-2, S, "ice-melting", -1, {}), (1, N, "thruster-oxidizer", 2, {"mirror": True})):
        p.box("chemical-plant", x, 6, 3, 3, d, recipe=r, items=eff(3), **m); p.box("long-handed-inserter", ax, 4, 1, 1, N)
    pipes(p, (-5, 5), (3, 5))
    # the thruster gets more push out of the fuel when its tanks are nearly empty, so the pumps only let a little through
    t = {"type": "virtual", "name": "signal-T"}
    clock = p.box("decider-combinator", -3, 4, 2, 1, E, control_behavior={"decider_conditions": {
        "conditions": [{"first_signal": t, "constant": PUMP_EVERY - 1, "comparator": "<"}],
        "outputs": [{"signal": t}, {"signal": t, "copy_count_from_input": False}]}})
    wire(clock, OUT_GREEN, clock, GREEN)
    # the more ammo in the hub, the longer the pumps stay open: the ship slows down before it runs out
    more_fuel = {"type": "virtual", "name": "signal-F"}
    speed = p.box("arithmetic-combinator", 0, 4, 2, 1, E, control_behavior={"arithmetic_conditions": {
        "first_signal": {"name": "firearm-magazine"}, "second_constant": AMMO_PER_STEP, "operation": "/", "output_signal": more_fuel}})
    p.red(speed)
    for x in (-5, 3):
        pump = p.box("pump", x, 9, 1, 2, S, control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": t, "second_signal": more_fuel, "comparator": "≤"}})
        wire(clock, OUT_GREEN, pump, GREEN); wire(speed, OUT_RED, pump, RED)
    p.box("thruster", -4, 12, 4, 5)
    pipes(p, (-5, 11), (-5, 12)); pipes(p, (3, 11), (3, 12), (0, 12))


def modules(name, count):
    return [{"id": {"name": name}, "items": {"in_inventory": [{"inventory": 4, "stack": i} for i in range(count)]}}]


def build():
    a = Platform("Space science platform", ["space-science-pack"], "60 space science per minute, dropped to Nauvis. Paste it on the hub of a new platform.")
    science(a)
    b = Platform("Inner planets ship", ["thruster"], "Carries cargo between Nauvis, Vulcanus, Fulgora and Gleba. Paste it on the hub of a new platform.")
    ship(b)
    return {"space-science": a, "inner-ship": b}


META = {
    "space-science": {"title": "Space science platform", "stage": "space", "order": 10,
        "summary": "60 space science per minute from asteroids alone.",
        "inputs": [],
        "outputs": [{"item": "space-science-pack", "per_min": 60, "where": "in the hub; stops at 2,000 in stock"}],
        "requires": ["space-platform", "space-science-pack", "electric-energy-distribution-2"],
        "steps": ["Launch a space platform starter pack, then paste this on the new platform with the two hubs exactly on top of each other.",
                  "It needs about 170 more platform foundations and the buildings, 5 rockets in all; the hub asks for them by itself.",
                  "On Nauvis, set the cargo landing pad to request space science packs."],
        "expansion": "The inner planets ship is a separate platform, so this one keeps making science all the time."},
    "inner-ship": {"title": "Inner planets ship", "stage": "space", "order": 20,
        "summary": "Flies cargo between Nauvis, Vulcanus, Fulgora and Gleba, and makes its own fuel and ammo. It never has to wait between trips, and can stay parked at any of them. Two cargo bays give 99 slots, about 70 of them free for cargo.",
        "inputs": [],
        "outputs": [{"item": "firearm-magazine", "per_min": 75, "where": "for its own turrets; stops at 500 in the hub"}],
        "requires": ["space-platform-thruster", "efficiency-module", "circuit-network", "physical-projectile-damage-5", "weapon-shooting-speed-5", "inserter-capacity-bonus-2"],
        "steps": ["Launch a space platform starter pack, then paste this on the new platform with the two hubs exactly on top of each other. The hub asks for the parts by itself: 13 rockets.",
                  "Let the hub reach 450 firearm magazines before the first flight: about 30 minutes.",
                  "Add a schedule that returns to Nauvis after each planet. It needs no wait for ammo or fuel: a round trip takes about 10 minutes to Vulcanus or Gleba and 12 to Fulgora.",
                  "It can stay parked at Vulcanus, Fulgora or Gleba: turrets cover the front and the back, and it makes more ammo than it uses there.",
                  "The ammo stock sets the speed: the ship flies fast with a full stock and slows down when it runs low, so it does not run dry. More physical damage research makes it faster by itself."],
        "expansion": "For more cargo, move the solar panels below the cargo bays further down and add bays there: each one must touch the hub or another bay. It is not strong enough for Aquilo."},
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
