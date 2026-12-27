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
