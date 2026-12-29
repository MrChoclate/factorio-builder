"""One oil site for the whole base: everything made from crude, on the recipe that gets the most out of it."""
from bplib import *
CH, REF, LONG, FAST = "chemical-plant", "oil-refinery", "long-handed-inserter", "fast-inserter"


def oil_site(advanced=True, refineries=3, light=3, heavy_kept=5000, gap=2, rx=(2, 9, 16), dx=0):
    """advanced=False gives the same site on the basic recipe: only the refinery recipe differs, so it switches in place."""
    b = BP("Oil site", ["crude-oil", "plastic-bar", "sulfur", "battery"],
           "Crude and water from the south. West side: coal in, plastic and sulfur out. East side: iron and copper in, batteries out, lubricant pipe.")
    # solids: plastic and sulfur share the belt that leaves west; batteries leave east
    b.belt((-3, 0), (5, 0)); b.belt((7, 1), (-3, 1))
    for x in (1, 4):
        b.machine(CH, x, 4, "plastic-bar", S, {0: "petroleum"}); b.ins(x - 1, 2, N, LONG); b.ins(x, 2, S, FAST)
    b.belt((6, 4), (6, 2)); b.ins(7, 4, E)
    b.machine(CH, 9, 4, "sulfur", S, {0: "water", 1: "petroleum"}); b.ins(11, 4, W)
    b.machine(CH, 13, 4, "sulfuric-acid", N, {0: "water", 2: "acid"}); b.ins(13, 2, N, LONG)
    b.belt((21, 0), (13, 0)); b.belt((15, 1), (21, 1))
    for x in (17, 20):
        b.machine(CH, x, 4, "battery", S, {1: "acid"}); b.ins(x - 1, 2, N, LONG); b.ins(x, 2, S)
    # crackers and lubricant: from the refineries below to the plants above
    y = 9 + gap
    c = b.machine(CH, 0 + dx, y, "heavy-oil-cracking", S, {0: "water", 1: "heavy", 2: "light"},
                  control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "fluid", "name": "heavy-oil"}, "constant": heavy_kept, "comparator": ">"}})
    for k in range(light): b.machine(CH, 5 + 4 * k + dx, y, "light-oil-cracking", S, {0: "water", 1: "light", 2: "petroleum"})
    b.machine(CH, 5 + 4 * light + dx, y, "lubricant", S, {0: "heavy", 2: "lubricant"})
    yr = y + 6 + gap + 1
    for k in range(refineries):
        b.machine(REF, rx[k], yr, "advanced-oil-processing" if advanced else "basic-oil-processing", fluids={0: "water", 1: "crude", 2: "heavy", 3: "light", 4: "petroleum"})
    t = b.add("storage-tank", -4, y); b.port((-5, y - 2), N, None); b.port((-2, y + 1), W, "heavy"); b.port((-3, y + 2), N, None); b.port((-6, y - 1), E, None)
    b.wires.append([t["entity_number"], 1, c["entity_number"], 1])
    b.port((22, yr + 3), E, "crude"); b.port((22, yr + 5), E, "water"); b.port((23, 7), E, "lubricant")
    return b


def fuel_site(advanced=True, refineries=3, light=1, light_kept=5000, heavy_kept=5000, gap=2, rx=(2, 9, 16)):
    """Second oil site: rocket fuel first, plastic and sulfuric acid from the petroleum that comes with it."""
    b = BP("Rocket fuel site", ["rocket-fuel", "plastic-bar", "crude-oil"],
           "Crude and water from the south-east. West side: coal and iron on one belt in, plastic out. East side: rocket fuel out, acid and lubricant pipes.")
    A2 = "assembling-machine-2"
    b.belt((-3, 0), (9, 0)); b.belt((3, 1), (-3, 1))
    b.machine(CH, 1, 4, "plastic-bar", S, {0: "petroleum"}); b.ins(0, 2, N, LONG); b.ins(1, 2, S, FAST)
    b.machine(CH, 5, 4, "sulfur", S, {0: "water", 1: "petroleum"}); b.ins(7, 4, W, FAST)
    b.machine(CH, 9, 4, "sulfuric-acid", N, {0: "water", 2: "acid"}); b.ins(9, 2, N, LONG)
    # solid fuel on the near belt, rocket fuel leaves on the far one
    b.belt((13, 1), (32, 1)); b.belt((20, 0), (35, 0))
    for x, r, f in ((14, "solid-fuel-from-petroleum-gas", "petroleum"), (17, "solid-fuel-from-light-oil", "light")):   # both, so neither gas backs up
        b.machine(CH, x, 4, r, S, {0: f}); b.ins(x, 2, S, FAST)
    for x in (22, 25, 28, 31):
        b.machine(A2, x, 4, "rocket-fuel", S, {0: "light"}); b.ins(x - 1, 2, N); b.ins(x, 2, S, LONG)
    y = 9 + gap; b.y = y
    c = b.machine(CH, 0, y, "heavy-oil-cracking", S, {0: "water", 1: "heavy", 2: "light"},
                  control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "fluid", "name": "heavy-oil"}, "constant": heavy_kept, "comparator": ">"}})
    cr = [b.machine(CH, 5 + 4 * k, y, "light-oil-cracking", S, {0: "water", 1: "light", 2: "petroleum"},
                    control_behavior={"circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "fluid", "name": "light-oil"}, "constant": light_kept, "comparator": ">"}}) for k in range(light)]
    b.machine(CH, 9 + 4 * light, y, "lubricant", S, {0: "heavy", 2: "lubricant"})
    yr = y + 6 + gap + 1
    for k in range(refineries):
        b.machine(REF, rx[k], yr, "advanced-oil-processing" if advanced else "basic-oil-processing", fluids={0: "water", 1: "crude", 2: "heavy", 3: "light", 4: "petroleum"})
    def tank(x, y, fluid, ports):
        t = b.add("storage-tank", x, y)
        for i, (p, d) in enumerate([((x - 1, y - 2), N), ((x + 2, y + 1), W), ((x + 1, y + 2), N), ((x - 2, y - 1), E)]): b.port(p, d, fluid if i in ports else None)
        return t["entity_number"]
    h = tank(-4, y, "heavy", {1}); l = tank(22, y, "light", {3}); p = tank(27, y, "petroleum", {3})   # light oil waits for rocket fuel; the petroleum tank smooths the rest
    b.wires.append([h, 1, c["entity_number"], 1])
    for q in cr: b.wires.append([l, 1, q["entity_number"], 1])
    b.port((37, yr + 3), E, "crude"); b.port((37, yr + 5), E, "water"); b.port((37, 7), E, "lubricant"); b.port((37, 9), E, "acid")
    return b


def oil_wing(refineries=8, heavy=3, light=8):
    """Only refineries and crackers: crude and water in from the east, all of it leaves as petroleum. It makes the first oil site bigger;
    pipes run in straight rows, so it is laid by hand and any number of refineries works."""
    b = BP("More oil", ["petroleum-gas", "crude-oil"], "Crude and water pipes enter on the east side, petroleum leaves on the east side.")
    def row(net, x0, x1, y):
        for x in range(x0, x1 + 1):
            if (x, y) not in b.pipes: b.pipes[x, y] = (net, set(VEC)); b.add("pipe", x, y)
    def col(net, x, y0, y1):
        for y in range(y0, y1 + 1): row(net, x, x, y)
    def hop(net, x, y0, y1):
        """Under the rows between y0 (north end) and y1."""
        for y, d in ((y0, N), (y1, S)): b.pipes[x, y] = (net, {d}); b.add("pipe-to-ground", x, y, d)
        b.segs.append((False, (x, y0), (x, y1)))
    yr, yc = 15, 5                                              # middle rows of refineries and crackers
    rx = [3 * heavy + 3 + 7 * k for k in range(refineries)]     # east of the heavy oil crackers, whose light oil leaves on the petroleum row
    for x in rx:
        b.machine(REF, x, yr, "advanced-oil-processing")
        row("water", x - 1, x - 1, yr + 3); hop("crude", x + 1, yr + 3, yr + 5)
        row("heavy", x - 2, x - 2, yr - 3); hop("light", x, yr - 5, yr - 3); hop("petroleum", x + 2, yr - 7, yr - 3)
    r = rx[-1] + 5                                              # column that takes water up to the crackers
    row("water", rx[0] - 1, r, yr + 4); row("crude", rx[0] + 1, r + 1, yr + 6)
    h = 0
    row("heavy", h, rx[-1] - 2, yr - 4); row("light", h + 2, rx[-1], yr - 6)
    hx = [h + 3 + 3 * k for k in range(heavy)]; g = hx[-1] + 3; lx = [g + 2 + 3 * k for k in range(light)]
    for x in hx: b.machine(CH, x, yc, "heavy-oil-cracking")
    for x in lx: b.machine(CH, x, yc, "light-oil-cracking")
    for x in hx + lx:
        row("heavy" if x in hx else "light", x + 1, x + 1, yc - 2); hop("water", x - 1, yc - 4, yc - 2)
    row("water", hx[0] - 1, r, yc - 5); col("water", r, yc - 5, yr + 4)
    col("heavy", h, yc - 3, yr - 4); row("heavy", h, hx[-1] + 1, yc - 3)
    row("light", h + 2, g, yc + 2); col("light", g, yc - 3, yr - 6); row("light", g, lx[-1] + 1, yc - 3)
    row("petroleum", g + 2, rx[-1] + 3, yr - 8)
    b.outlet = (rx[-1] + 3, yr - 8); b.inlets = {"water": (r, yr + 4), "crude": (r + 1, yr + 6)}
    for x in rx:
        for y in (yr, yr - 5): b.add("medium-electric-pole", x + 3, y)
    for x in (hx + lx)[1::2]: b.add("medium-electric-pole", x, yc - 4)
    b.link(); b.powered = True
    return b


def oil_one(refineries=9, heavy=4, light=9, plastic=(4, 4, 5), solid=5, rocket=5, fill=lambda *a: None):
    """Everything made from crude in one place, laid by hand in straight rows. Crude and water come in from the west; the site grows to the east.
    Refineries stand between beacons; north of them the crackers, acid, sulfur and plastic; north of those rocket fuel and lubricant.
    b.part_of: entity number -> name of the part it belongs to, so that a stage can leave a part for later. b.grow: x of the first refinery that waits."""
    b = BP("Oil site", ["crude-oil", "plastic-bar", "rocket-fuel"]); b.part_of = {}; b.now = "base"; A3 = "assembling-machine-3"; b.out = {}
    add0 = b.add
    def add(*a, **k): e = add0(*a, **k); b.part_of[e["entity_number"]] = b.now; return e
    b.add = add; speed = lambda n: fill("speed-module", n, 4)
    def row(net, x0, x1, y):
        for x in range(x0, x1 + 1):
            if (x, y) not in b.pipes: b.pipes[x, y] = (net, set(VEC)); b.add("pipe", x, y)
    def col(net, x, y0, y1):
        for y in range(y0, y1 + 1): row(net, x, x, y)
    def hop(net, a, z):
        """Underground from a to z (west to east, or north to south)."""
        for t, d in ((a, W if a[1] == z[1] else N), (z, E if a[1] == z[1] else S)): b.pipes[t] = (net, {d}); b.add("pipe-to-ground", *t, d)
        b.segs.append((a[1] == z[1], a, z))
    yr, yc = 15, 5; g = 3 * heavy + 3; rx = [g + 8 * k for k in range(refineries)]; b.rx = rx
    hx = [3 + 3 * k for k in range(heavy)]; lx = [g + 3 + 3 * k for k in range(light)]
    for k, x in enumerate(rx):
        b.now = f"refinery {k}"; b.machine("oil-refinery", x, yr, "advanced-oil-processing", items=speed(3))
        row("water", x - 1, x - 1, yr + 3); hop("crude", (x + 1, yr + 3), (x + 1, yr + 5))
        row("heavy", x - 2, x - 2, yr - 3); hop("light", (x, yr - 5), (x, yr - 3)); hop("petroleum", (x + 2, yr - 7), (x + 2, yr - 3))
        p = rx[k - 1] if k else None
        row("water", p if k else -2, x - 1, yr + 4); row("crude", p + 2 if k else -2, x + 1, yr + 6); row("heavy", p - 1 if k else 0, x - 2, yr - 4); row("light", p + 1 if k else 2, x, yr - 6)
        b.now = "beacons"; b.add("beacon", x + 4, yr, items=fill("speed-module", 2, 1))
        if not k: b.add("beacon", x - 4, yr, items=fill("speed-module", 2, 1))
    b.now = "base"; col("water", -2, yc - 5, yr + 4); col("heavy", 0, yc - 3, yr - 4)
    # crackers: water from the row north of them, products to the row south of them
    crack = []
    for k, x in enumerate(hx + lx):
        h = k < heavy; b.now = f"heavy {k}" if h else f"light {k - heavy}"
        e = b.machine(CH, x, yc, "heavy-oil-cracking" if h else "light-oil-cracking", items=speed(3)); crack.append(e)
        if h: e["control_behavior"] = {"circuit_enabled": True, "circuit_condition": {"first_signal": {"type": "fluid", "name": "heavy-oil"}, "constant": 5000, "comparator": ">"}}
        row("heavy" if h else "light", x + 1, x + 1, yc - 2); hop("water", (x - 1, yc - 4), (x - 1, yc - 2))
    b.now = "base"; t = b.add("storage-tank", 5, yr - 2)            # heavy oil waits here for the lubricant plant
    for a, z in zip([t] + [crack[1], crack[0]], [crack[1], crack[0], crack[2]]): b.wires.append([a["entity_number"], 1, z["entity_number"], 1])
    for a, z in zip(crack[2:heavy - 1], crack[3:heavy]): b.wires.append([a["entity_number"], 1, z["entity_number"], 1])
    ax = next(x for x in range(lx[-1] + 4, lx[-1] + 14) if any(r + 4 <= x - 1 <= r + 5 for r in rx)); sx = ax + 4; px = sx + 7      # the acid pipe leaves between two refineries
    row("water", -2, sx - 1, yc - 5); row("heavy", 0, hx[-1] + 1, yc - 3)
    row("light", 2, g, yc + 2); col("light", g, yc - 3, yr - 6); row("light", g, lx[-1] + 1, yc - 3)
    row("petroleum", g + 2, lx[-1] + 1, yc + 2); row("petroleum", lx[-1] + 2, ax - 3, yc + 2); hop("petroleum", (ax - 2, yc + 2), (ax + 2, yc + 2)); row("petroleum", ax + 3, sx + 5, yc + 2)      # only below the acid plant: the refineries on both sides join the row
    b.now = "acid"; b.machine(CH, ax, yc, "sulfuric-acid"); hop("water", (ax - 1, yc - 4), (ax - 1, yc - 2)); b.ins(ax, yc - 2, N); b.belt((ax, yc - 3), (ax, yc - 3), last=S)
    b.ug((ax, yc - 6), (ax, yc - 4), S); b.belt((ax + 4, yc - 8), (ax, yc - 8), (ax, yc - 7), last=S)
    hop("acid", (ax - 1, yc + 2), (ax - 1, yr + 2)); hop("acid", (ax - 1, yr + 3), (ax - 1, yr + 8)); b.out["acid"] = (ax - 1, yr + 9)
    b.machine(CH, sx, yc, "sulfur", items=speed(3)); hop("water", (sx - 1, yc - 4), (sx - 1, yc - 2)); b.ins(ax + 2, yc, E, FAST)
    row("petroleum", sx + 1, sx + 3, yc - 2); col("petroleum", sx + 3, yc - 2, yc + 2)
    b.ins(sx, yc - 2, S); b.belt((sx, yc - 3), (sx, yc - 3), last=N); b.ug((sx, yc - 4), (sx, yc - 6), N)
    b.belt((sx, yc - 7), (sx + 4, yc - 7)); b.sulfur = (sx + 5, yc - 7); b.iron = (ax + 5, yc - 8)
    # plastic: coal on the near belt, plastic on the far one, which leaves north
    # Each group drops on two belts that meet, so that the belt leaving north is full on both lanes.
    x = px; b.plastic = []; end = px + 4 * sum(plastic) - 2; row("petroleum", sx + 5, end - 1, yc + 2)
    for k, n in enumerate(plastic):
        m = n - n // 2; mid = x + 4 * m - 2
        for i in range(n):
            b.now = f"plastic {k}.{i}"; b.machine(CH, x, yc, "plastic-bar", S); b.ins(x - 1, yc - 2, N, FAST); b.ins(x, yc - 2, S, LONG); b.ins(x + 1, yc - 2, S, LONG); x += 4      # a tile between them for a small pole: three arms fill the whole side
        b.now = f"plastic {k}.0"; b.belt((mid - 4 * m + 2, yc - 4), (mid - 1, yc - 4))
        if n > 1: b.belt((x - 3, yc - 4), (mid + 1, yc - 4))
        b.add("transport-belt", mid, yc - 4, N); b.plastic.append((mid, yc - 5))
    b.now = "base"; b.belt((end, yc - 3), (px - 1, yc - 3)); b.coal = (end + 1, yc - 3)
    # rocket fuel: both gases are cracked elsewhere, so light oil alone feeds it
    b.now = "rocket"; yn = yc - 13; hop("light", (g, yc - 6), (g, yc - 4)); col("light", g, yn + 2, yc - 7); x = g + 3; last = x + 3 * (solid + rocket) - 2
    row("light", g, last, yn + 2)
    for k in range(solid + rocket):
        if k < solid: b.machine(CH, x, yn, "solid-fuel-from-light-oil", S, items=speed(3)); b.ins(x, yn - 2, S, FAST)
        else: b.machine(A3, x, yn, "rocket-fuel", S, {0: "light"}, items=speed(4)); b.ins(x - 1, yn - 2, N, FAST); b.ins(x, yn - 2, S, LONG)
        x += 3
    b.belt((g + 3, yn - 3), (last, yn - 3)); b.belt((g + 3 + 3 * solid, yn - 4), (last + 1, yn - 4)); b.fuel = (last + 2, yn - 4)
    b.now = "acid"; hop("heavy", (0, yc - 6), (0, yc - 4)); row("heavy", 0, 0, yc - 7); b.machine(CH, 1, yc - 9, "lubricant", S); b.out["lubricant"] = (2, yc - 11)
    for x in rx: assert any(b.pipes.get((x + 2, y), (0, ()))[0] == "petroleum" and (N in b.pipes[x + 2, y][1] or len(b.pipes[x + 2, y][1]) == 4) for y in (yc + 2,)) and S in b.pipes[x + 2, yc + 2][1], f"petroleum of the refinery at {x} goes nowhere"
    b.ports, b.nets = {}, {}
    b.power("small-electric-pole"); b.powered = True; del b.add
    return b
