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
