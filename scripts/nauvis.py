"""The whole Nauvis base in stages. Every piece carries the stage that adds it, and stage k is published as everything up to k,
so pasting a later stage over an earlier one only adds pieces or changes recipes."""
from bplib import *

FIRST, ROBOTS, LONG = 1, 2, "long-handed-inserter"
# --- choices that are easy to change: where each block stands (offset of its own origin)
AT = {"copper": (53, 0), "iron1": (53, 11), "steel": (53, 24), "iron2": (53, 35), "iron3": (53, 46), "brick": (53, 57),    # smelters, mirrored: ore from the west
      "mall": (102, 4), "science-red-green": (94, 25), "science-blue": (94, 46), "oil": (85, 82), "robots": (137, 81), "labs": (169, 52), "ammo": (36, 126), "oil-wing": (51, 112)}
STAGE = {"iron2": 2, "iron3": 2, "brick": 2, "oil": 2, "robots": 2, "science-blue": 2, "oil-wing": 5}   # the rest is stage 1
SMELTERS = ("copper", "iron1", "steel", "iron2", "iron3", "brick")
WEST = -20                                  # where ore belts start
COAL_Y, STONE_Y = -4, -7                    # rows of the coal and stone belts, north of the smelters
RING_AT = (83, 137)                         # tile where the ammo belt reaches the ring
RING = (-23, -10, 189, 138)                 # west, north, east and south line of the ammo belt that circles the base
TURRET_EVERY, WALL_LAYERS, DOOR = 8, 1, 4   # tiles between turrets, thickness of the wall, width of the way out in the middle of each side
WALLED, WALLED4 = 9, 10                     # tags of the rings, separate blueprints
# rocket stage: a second area east of the base, fed by ore belts from the east
AT4 = {"rocket-fuel-site": (209, 2), "rocket-parts": (222, 50)}
SMELT4 = {"copper": (301, 0), "iron": (301, 11), "steel": (301, 24), "brick": (325, 35)}   # ore from the east, plates leave west
EAST, SILO = 362, (286, 36)                 # where the ore belts start, middle of the 9 by 9 silo
PAD = (172, 20)                             # corner of the 8 by 8 landing pad for white science; the game only places it on even tiles
RING4 = (198, -10, 365, 138)                # the ring around the rocket stage; its west side is the first ring

# purple and yellow stage: a third area north of the base, one block with its own smelters; ore comes from the north
AT5 = (127, -138)                           # corner of the block; its science leaves in column 57, right above LANE5
IRON5, COPPER5, COAL5 = (14, 15, 25, 26, 40, 41, 59, 60, 78, 79), (93, 94, 104, 105, 115, 116, 127, 128), 121    # columns of its ore belts
RING5 = (115, -141, 266, -19)
LANE5, AMMO5 = AT5[0] + 57, 197             # columns where science goes south and ammo goes north through the first walls
PIPES5 = {"lube4": 50, "acid4": 76, "petroleum5": 108}   # lubricant and acid from the rocket fuel site, petroleum from the first oil site
MALL5 = {"oil-refinery": ("steel-furnace", 600), "underground-belt": ("fast-transport-belt", 1100)}   # these assemblers switch product in the last stage
GATES = {(LANE5, RING[1] - 6), (AMMO5, RING[1] - 6)}   # tiles the walls leave open for them
WALLED5 = 11


class Site:
    """Helper that places belts for one stage and collects the connections to route."""
    def __init__(s, b, parts, tag):
        s.b, s.parts, s.tag, s.nets = b, parts, tag, []
    def belt(s, x, y, d, tag=None): s.b.tag = tag or s.tag; s.b.add("transport-belt", x, y, d)
    def split(s, x, y, d, tag=None, first=None):
        """first: side ("left" or "right") that is served before the other"""
        s.b.tag = tag or s.tag; s.b.splitter(x, y, d)
        if first: s.b.ents[-1]["output_priority"] = first
    def net(s, a, da, z, dz, tag=None): s.nets.append((a, da, z, dz, tag or s.tag))
    def under(s, x, y, d, kind, tag=None): s.b.tag = tag or s.tag; s.b.add("underground-belt", x, y, d, type=kind)
    def fan(s, x, y, d, n, tag=None):
        """n branches going east or west; exits that nothing uses yet stay free for later stages."""
        v, out = VEC[d][0], []
        for i in range(n - 1):
            s.split(x, y, d, tag); out.append(((x + v, y + 1), d)); x += v
            if i < n - 2:
                for _ in range(2): s.belt(x, y, d, tag); x += v
        return out + [((x, y), d)]


def base(parts, tries=40):
    """parts: finished blocks by name; blocks laid out by realize.py come as Real objects."""
    b = BP("Nauvis base", ["automation-science-pack", "logistic-science-pack"], "")
    for k, (x, y) in AT.items():
        p = parts["smelter-east" if k in SMELTERS else k]
        b.tag = STAGE.get(k, FIRST); b.paste(getattr(p, "b", p), x, y, k)
    s = Site(b, parts, FIRST)
    lab_lanes(b)
    def into(k, item):
        """Tile just west of a block's input belt."""
        x, y = parts[k].inputs[item] if hasattr(parts[k], "inputs") else parts[k].ends[item]
        return (AT[k][0] + x - (1 if hasattr(parts[k], "inputs") else 0), AT[k][1] + y), E
    def out(k, n):
        x, y = parts[k].exits[n]
        return (AT[k][0] + x + 1, AT[k][1] + y), E
    # --- ore, stone and coal from the west; a smelter takes ore on its west side and plates leave at x = 53
    for k, t in (("copper", 1), ("iron1", 1), ("iron2", 2), ("iron3", 2)):
        y = AT[k][1] + 4; s.belt(WEST, y, E, t); s.net((WEST + 1, y), E, (-1, y), E, t)
    s.belt(WEST, STONE_Y, E); s.split(WEST + 1, STONE_Y, E)
    s.net((WEST + 2, STONE_Y), E, *into("mall", "stone")); s.net((WEST + 2, STONE_Y + 1), E, (-1, AT["brick"][1] + 4), E, 2)
    # coal runs through the stack of smelters from north to south; each one takes what it needs
    s.belt(WEST, COAL_Y, E); s.split(WEST + 1, COAL_Y, E); s.net((WEST + 2, COAL_Y), E, *into("mall", "coal"))
    s.net((WEST + 2, COAL_Y + 1), E, (4, -3), S); s.under(4, -2, S, "input")
    y = AT["brick"][1] + 12                                     # what is left goes to the robots block and the oil site
    s.under(4, y, S, "output", 2); s.split(4, y + 1, S, 2); s.split(4, y + 3, S, 2); s.belt(4, y + 2, S, 2)
    s.net((5, y + 2), S, *into("robots", "coal"), 2); s.net((5, y + 4), S, (AT["oil"][0] - 4, AT["oil"][1]), E, 2)
    # --- plates: splitters with free exits are the places where later stages connect
    plates = lambda k: (53, AT[k][1] + 5)
    c = s.fan(*plates("copper"), E, 6)
    s.net(*c[0], *into("mall", "copper")); s.net(*c[1], *into("science-red-green", "copper-plate"))
    s.net(*c[2], *into("science-blue", "copper-plate"), 2); s.net(*c[3], *into("robots", "copper-plate"), 2)
    i = s.fan(*plates("iron1"), E, 4)
    s.net(*i[0], *into("mall", "iron")); s.net(*i[1], *into("science-red-green", "iron-plate"))
    s.net(*i[2], (AT["ammo"][0] - 1, AT["ammo"][1]), E)
    sy = AT["steel"][1]                                         # steel smelter: iron from iron1 now, from iron2 and iron3 later
    s.net(*i[3], (-1, sy + 4), E)
    st = s.fan(*plates("steel"), E, 4)
    s.net(*st[0], *into("mall", "steel")); s.net(*st[1], *into("science-blue", "steel-plate"), 2); s.net(*st[2], *into("robots", "steel-plate"), 2)
    # iron2 and iron3 are joined, then shared by blue science, robots, the oil site and steel
    hx, hy = 57, AT["iron2"][1] + 9
    s.split(hx, hy, E, 2)
    for k, y in (("iron2", hy), ("iron3", hy + 1)): s.net(plates(k), E, (hx - 1, y), E, 2)
    s.belt(hx + 1, hy, E, 2); s.belt(hx + 1, hy + 1, E, 2)
    s.split(hx + 2, hy - 1, E, 2, "left"); s.split(hx + 2, hy + 1, E, 2, "right")    # science and robots first, steel gets the rest
    s.net((hx + 3, hy - 1), E, *into("science-blue", "iron-plate"), 2)
    for y in (hy, hy + 1, hy + 2): s.belt(hx + 3, y, E, 2)
    s.split(hx + 4, hy, E, 2); s.split(hx + 4, hy + 2, E, 2)
    s.net((hx + 5, hy), E, (-1, sy + 5), E, 2); s.net((hx + 5, hy + 2), E, *into("robots", "iron-plate"), 2)
    ox, oy = AT["oil"]
    # iron and copper share one belt into the east side of the oil site: iron on the south lane, copper on the north lane
    for x in (24, 23, 22): s.belt(ox + x, oy, W, 2)
    s.net((hx + 5, hy + 3), E, (ox + 23, oy + 1), N, 2); s.net(*c[4], (ox + 23, oy - 1), S, 2)
    s.net(*(plates("brick"), E), *into("robots", "stone-brick"), 2)
    # --- oil products: the west belt carries plastic and sulfur, a filter separates them
    x, y = ox - 4, oy + 1; s.belt(x, y, W, 2)
    s.split(x - 1, y, W, 2, "left"); b.ents[-1]["filter"] = {"name": "sulfur", "quality": "normal", "comparator": "="}   # left of west = south
    s.net((x - 2, y + 1), W, *into("science-blue", "sulfur"), 2)
    s.belt(x - 2, y, W, 2); s.split(x - 3, y - 1, W, 2)
    s.net((x - 4, y - 1), W, *into("science-blue", "plastic-bar"), 2); s.net((x - 4, y), W, *into("robots", "plastic-bar"), 2)
    s.net((ox + 22, oy + 1), E, *into("robots", "battery"), 2)
    # --- science to the labs
    lx, ly = AT["labs"]
    s.net(*out("science-red-green", 0), (lx - 1, ly), E)
    for x in range(lx - 5, lx): s.belt(x, ly + 1, E, 2)
    s.net(*out("science-blue", 0), (lx - 4, ly + 2), N, 2); s.net(*out("robots", 0), (lx - 4, ly), S, 2)
    px, py = PAD                                                # white science from the landing pad to both sides of the labs
    s.net((px - 1, py + 9), W, (lx - 1, ly - 15), E, 4); s.net((px - 1, py + 10), W, (lx - 1, ly + 16), E, 4)
    # --- ammo to the ring: yellow at first, red joins on the other side of the splitter; its free exit feeds the next ring
    rx, ry = RING_AT
    s.split(rx, ry - 2, S); s.belt(rx, ry - 1, S); s.belt(rx, ry, S)
    s.net((AT["ammo"][0] + 10, AT["ammo"][1] + 6), E, (rx, ry - 3), S); s.net(*out("robots", 1), (rx + 1, ry - 3), S, 2)
    # --- pipes first, belts pass under them; crude and water come from the south
    b.tag = 2; b.nets, b.ports = {}, {}; south = RING_AT[1] - 1
    b.pipes = {t: ("lubricant" if n in ("oil:lubricant", "robots:lubricant") else n, o) for t, (n, o) in b.pipes.items()}
    rp = parts["robots"].pipes["lubricant"]; wing, (wx, wy) = parts["oil-wing"], AT["oil-wing"]
    for n, ts in {"lubricant": [((ox + 24, oy + 7), W), ((AT["robots"][0] + rp[0] - 1, AT["robots"][1] + rp[1]), E)],
                  "crude": [((ox + 23, oy + 23), W), ((wx + wing.inlets["crude"][0] + 1, wy + wing.inlets["crude"][1]), W), ((ox + 35, south), S)],
                  "water": [((ox + 23, oy + 25), W), ((wx + wing.inlets["water"][0] + 1, wy + wing.inlets["water"][1]), W), ((ox + 38, south), S)]}.items():
        for t, d in ts: b.port(t, d, n)
    lanes_free(b, s.nets, lambda: b.route(["lubricant", "crude", "water"], pad=(0, 0, 0, 0)))
    X = max(t[0] for t in b.tile) + 4
    assert b.run(s.nets, (WEST, RING[1] + 2, X, south), tries), ("belts", b.fail)
    b.tag = 1; b.link(only=lambda e: e["_s"] == 1); b.tag = 2; b.link(); b.tag = None
    b.powered = True
    b.inputs = {"copper-ore": [(WEST, AT["copper"][1] + 4)], "iron-ore": [(WEST, AT[k][1] + 4) for k in ("iron1", "iron2", "iron3")], "stone": [(WEST, STONE_Y)], "coal": [(WEST, COAL_Y)]}
    b.pipes_in = {"crude-oil": (ox + 35, south + 1), "water": (ox + 38, south + 1)}
    x0, y0, x1, y1 = RING
    b.outer, b.outer_pipes = ring(b, RING, WALLED, ((rx, y1), (x0, y1), (x0, y0), (x1, y0), (x1, y1), (rx + 2, y1)), "nswe", b.inputs, b.pipes_in)   # clockwise, ends next to its start
    b.link("small-electric-pole", only=lambda e: e["_s"] in (FIRST, WALLED))
    if "rocket-parts" in parts:
        rocket_stage(b, parts, tries)
        b.tag = 4; b.link(only=lambda e: e["_s"] <= 4)
        x0, y0, x1, y1 = RING4
        b.outer4, b.outer_pipes4 = ring(b, RING4, WALLED4, ((x0, y1), (x1, y1), (x1, y0), (x0, y0)), "nse", b.inputs4, b.pipes_in4, wall_from=RING[2] + 6 + WALL_LAYERS)
        b.link("small-electric-pole", only=lambda e: e["_s"] <= 4 or e["_s"] == WALLED4); b.tag = None
    if "purple-yellow" in parts:
        science_stage(b, parts, tries)
        b.tag = 5; b.link(only=lambda e: e["_s"] <= 5)
        x0, y0, x1, y1 = RING5
        b.outer5, b.outer_pipes5 = ring(b, RING5, WALLED5, ((AMMO5, y1), (x1, y1), (x1, y0), (x0, y0), (x0, y1)), "nwe", b.inputs5, {})
        b.link("small-electric-pole", only=lambda e: e["_s"] <= 5 or e["_s"] == WALLED5); b.tag = None
    return b


INWARD = [{"index": i + 1, "name": n, "quality": "normal", "comparator": "="} for i, n in enumerate(("space-science-pack", "production-science-pack", "utility-science-pack"))]
ONLY_INWARD = {"use_filters": True, "filters": INWARD}      # packs that enter at the outer labs move in, all others move out;
NOT_INWARD = {**ONLY_INWARD, "filter_mode": "blacklist"}    # without this split two labs hand the same pack back and forth and block


def lab_lanes(b):
    """Belts north and south of the labs: white science on the outer ones, purple and yellow on the inner ones. Extra inserters hand the packs inward."""
    x, y = AT["labs"]
    for far, near, i, d in ((y - 15, y - 14, y - 13, N), (y + 16, y + 15, y + 14, S)):
        b.tag = 4; b.belt((x, far), (x + 14, far)); [b.ins(x + k, i, d, LONG) for k in range(1, 15, 3)]
        for k in (2, 8, 14): b.add("small-electric-pole", x + k, i)
        b.tag = 5; b.belt((x, near), (x + 14, near)); [b.ins(x + k - 1, i, d) for k in range(1, 15, 3)]
    b.tag = 4
    for k in range(1, 15, 3):
        for q in (1, 2): b.ins(x + k - 1, y - 1 - 4 * q, N, **ONLY_INWARD); b.ins(x + k - 1, y + 2 + 4 * q, S, **ONLY_INWARD)
    px, py = PAD
    b.add("cargo-landing-pad", px, py, request_filters={"sections": [{"index": 1, "filters": [{"index": 1, "name": "space-science-pack", "quality": "normal", "comparator": "=", "count": 1000}]}]})
    b.ins(px + 3, py + 8, N, "fast-inserter"); b.belt((px + 3, py + 9), (px + 1, py + 9)); b.add("small-electric-pole", px + 4, py + 8)
    b.splitter(px, py + 9, W)


def lanes_free(b, nets, route):
    """Run a pipe route while the first tiles of every belt connection are reserved."""
    hold = {(n[k][0] + s * VEC[n[k + 1]][0] * i, n[k][1] + s * VEC[n[k + 1]][1] * i) for n in nets for k, s in ((0, 1), (2, -1)) for i in range(3)} | b.keepout
    hold = {t for t in hold if t not in b.tile}
    for t in hold: b.tile[t] = {"name": "reserved for a belt"}
    ok = route()
    for t in hold: del b.tile[t]
    assert ok, ("pipes", b.fail)


def rocket_stage(b, parts, tries):
    """Rocket fuel, rocket parts and the place for the silo, east of the base. Only adds pieces, tagged 4."""
    b.tag = K = 4; nets = []
    def belt(x, y, d): b.tag = K; b.add("transport-belt", x, y, d)
    def split(x, y, d): b.tag = K; b.splitter(x, y, d)
    for k, (x, y) in AT4.items(): b.paste(getattr(parts[k], "b", parts[k]), x, y, k)
    for k, (x, y) in SMELT4.items(): b.paste(parts["smelter-small-west" if k == "brick" else "smelter-west"], x, y, "east " + k)
    fx, fy = AT4["rocket-fuel-site"]; px, py = AT4["rocket-parts"]; P = parts["rocket-parts"]
    into = lambda j: ((px + P.inputs[j][0] - 1, py + P.inputs[j][1]), E)
    X4 = SMELT4["copper"][0] + 53                                               # first tile east of the smelters
    ore = lambda k: ((X4, SMELT4[k][1] + 4), W)
    plates = lambda k: (SMELT4[k][0] - 1, SMELT4[k][1] + 5)
    # ore from the east; a splitter hands iron ore to the concrete assembler
    b.inputs4 = {}
    for k, j in (("copper", "copper-ore"), ("iron", "iron-ore"), ("brick", "stone")):
        y = SMELT4[k][1] + 4; b.inputs4.setdefault(j, []).append((EAST, y)); belt(EAST, y, W)
        if k == "iron":
            split(EAST - 1, y, W); nets.append(((EAST - 2, y), W, *ore(k))); nets.append(((EAST - 2, y + 1), W, *into("iron-ore")))
        else: nets.append(((EAST - 1, y), W, *ore(k)))
    # coal: one branch runs through the smelters from north to south, the other goes to the fuel site
    belt(EAST, COAL_Y, W); b.inputs4["coal"] = [(EAST, COAL_Y)]; split(EAST - 1, COAL_Y - 1, W)
    nets.append(((EAST - 2, COAL_Y), W, (X4 - 5, -3), S)); b.tag = K; b.add("underground-belt", X4 - 5, -2, S, type="input")
    sx, sy = fx - 4, fy                                                         # coal and iron share the belt into the fuel site
    for x in (sx - 2, sx - 1, sx): belt(x, sy, E)
    nets.append(((EAST - 2, COAL_Y - 1), W, (sx - 1, sy - 1), S))
    # plates
    def fan(x, y, n):
        """n branches going west."""
        out = []
        for i in range(n - 1):
            split(x, y, W); out.append(((x - 1, y + 1), W)); x -= 1
            if i < n - 2:
                for _ in range(2): belt(x, y, W); x -= 1
        return out + [((x, y), W)]
    ir = fan(*plates("iron"), 4)
    nets += [(*ir[0], *into("iron-plate")), (*ir[1], *ore("steel")), (*ir[2], (sx - 1, sy + 1), N)]
    for k, j in (("copper", "copper-plate"), ("steel", "steel-plate"), ("brick", "stone-brick")): nets.append((plates(k), W, *into(j)))
    nets.append(((sx, sy + 1), W, *into("plastic-bar")))
    # the silo stands between two belts: structures and processing units to the west, rocket fuel to the east
    x, y = SILO
    b.tag = K; b.add("rocket-silo", x, y)
    for yy in range(y + 3, y - 4, -1): belt(x - 6, yy, N)
    for yy in range(y - 3, y + 4): belt(x + 6, yy, S)
    b.ins(x - 5, y, W, "fast-inserter"); b.ins(x - 5, y + 1, W, "fast-inserter"); b.ins(x + 5, y, E, "fast-inserter")
    nets.append(((px + P.exits[0][0] + 1, py + P.exits[0][1]), E, (x - 6, y + 4), N))
    nets.append(((fx + 36, fy), E, (x + 6, y - 4), S))
    b.add("medium-electric-pole", x - 5, y + 2); b.add("medium-electric-pole", x + 5, y + 1)
    # ammo for the second ring, from the free exit of the first splitter, under the east wall
    rx, ry = RING_AT; X = RING[2]
    nets.append(((rx + 1, ry - 1), S, (X - 2, ry - 1), E))
    b.tag = K; b.ug((X - 1, ry - 1), (X + 4, ry - 1), E); b.ug((X + 5, ry - 1), (X + 7, ry - 1), E); belt(X + 8, ry - 1, E); belt(X + 9, ry - 1, S); belt(X + 9, ry, S)
    # pipes
    b.nets, b.ports = {}, {}; q = P.pipes
    b.pipes = {t: ({"rocket-fuel-site:lubricant": "lube4", "rocket-parts:lubricant": "lube4", "rocket-fuel-site:acid": "acid4", "rocket-parts:acid": "acid4"}.get(n, n), o) for t, (n, o) in b.pipes.items()}
    wx = fx + 45
    for n, ts in {"lube4": [((fx + 38, fy + 7), W), ((px + q["lubricant"][0] - 1, py + q["lubricant"][1]), E)], "acid4": [((fx + 38, fy + 9), W), ((px + q["acid"][0] - 1, py + q["acid"][1]), E)],
                  "crude": [((fx + 38, fy + 23), W), ((wx, RING4[3] - 2), S)], "water": [((fx + 38, fy + 25), W), ((wx + 3, RING4[3] - 2), S), ((px + q["water"][0] - 1, py + q["water"][1]), E)]}.items():
        for t, d in ts: b.port(t, d, n)
    b.pipes_in4 = {"crude-oil": (wx, RING4[3] - 1), "water": (wx + 3, RING4[3] - 1)}
    b.keepout |= {t for n in nets for t in (n[0], n[2])}
    hold = {(n[k][0] + s * VEC[n[k + 1]][0] * i, n[k][1] + s * VEC[n[k + 1]][1] * i) for n in nets for k, s in ((0, 1), (2, -1)) for i in range(3)} | {t for t in b.keepout if t[0] > RING[2]}
    hold = {t for t in hold if t not in b.tile}
    for t in hold: b.tile[t] = {"name": "reserved for a belt"}
    ok = b.route(["crude", "water", "lube4", "acid4"], pad=(0, 0, 0, 0))
    for t in hold: del b.tile[t]
    assert ok, ("pipes 4", b.fail)
    assert b.run(nets, (WEST, RING4[1] + 2, EAST, RING_AT[1]), tries), ("belts 4", b.fail)


def science_stage(b, parts, tries):
    """Purple and yellow science north of the base. Only adds pieces, tagged 5; the bigger oil site was pasted at the start."""
    b.tag = 5; s = Site(b, parts, 5); px, py = AT5; x0, y0, x1, y1 = RING5
    b.paste(parts["purple-yellow"], px, py, "science5")
    b.inputs5 = {"iron-ore": [], "copper-ore": [], "coal": [], "stone": []}
    for j, xs in (("iron-ore", IRON5), ("copper-ore", COPPER5), ("coal", (COAL5,))):
        for x in xs: b.inputs5[j].append((px + x, y0 + 3)); b.belt((px + x, y0 + 3), (px + x, py + 1))
    y = py + 11; b.inputs5["coal"].append((x0 + 4, y)); b.belt((x0 + 4, y), (px + 1, y))
    y = py + 19; b.inputs5["stone"].append((x0 + 4, y)); b.belt((x0 + 4, y), (px - 5, y)); s.split(px - 4, y, E)      # stone for rails and for bricks
    b.belt((px - 3, y), (px + 3, y), (px + 3, y + 2)); b.belt((px - 3, y + 1), (px + 2, y + 1), last=S)
    # science, both colours on one belt: south through the first wall to both sides of the labs
    n = RING[1]; X = LANE5
    b.belt((X, py + 116), (X, n - 2)); b.ug((X, n - 1), (X, n + 1), S)
    lx, ly = AT["labs"]; s.belt(X, n + 2, S); s.split(X, n + 3, S)
    s.net((X, n + 4), S, (lx - 1, ly - 14), E); s.net((X + 1, n + 4), S, (lx - 1, ly + 15), E)
    b.belt((AMMO5, n), (AMMO5, y1 + 1))                                         # ammo for the third ring: from the end of the second one
    b.keepout = {(x, y) for x in range(px, px + 134) for y in range(py, py + 117)} | {(x, y1) for x in range(AMMO5, x1 + 1)}
    # pipes: petroleum from the bigger oil site, lubricant and acid from the nearest pipes that carry them
    b.nets, b.ports = {}, {}; wx, wy = AT["oil-wing"]; ox, oy = parts["oil-wing"].outlet
    names = {"oil-wing:petroleum": "petroleum5", "rocket-fuel-site:petroleum": "petroleum5", **{f"science5:{x}": net for net, x in PIPES5.items()}}
    b.pipes = {t: (names.get(n, n), o) for t, (n, o) in b.pipes.items()}
    def open_side(t):
        """True when the tile is not in a small pocket between machines."""
        seen, todo = {t}, [t]
        while todo and len(seen) < 500:
            q = todo.pop(0)
            for v in VEC.values():
                u = (q[0] + v[0], q[1] + v[1])
                if u not in seen and u not in b.tile: seen.add(u); todo.append(u)
        return len(seen) >= 500
    for net, x in PIPES5.items():
        goal = (px + x, py + 117); b.port(goal, N, net)
        if net == "petroleum5": b.port((wx + ox, wy + oy - 1), S, net)             # also joins the rocket fuel site, which makes the acid
        near = [((x + v[0], y + v[1]), OPP[d]) for (x, y), (m, o) in b.pipes.items() if m == net and len(o) == 4 and y < 60 for d, v in VEC.items() if (x + v[0], y + v[1]) not in b.tile]
        near.sort(key=lambda q: abs(q[0][0] - goal[0]) + abs(q[0][1] - goal[1]))
        b.port(*next(q for q in near if open_side(q[0])), net)
    lanes_free(b, s.nets, lambda: b.route(list(PIPES5), pad=(0, 0, 0, 0)))
    assert b.run(s.nets, (WEST, py, x1, ly + 16), tries), ("belts 5", b.fail)


def ring(b, rect, tag, start, sides, inputs, pipes_in, wall_from=None):
    """Ammo belt, turrets and wall around an area; everything that enters it passes underneath.
    start: corner points of the ammo belt. Returns the tiles outside the wall where the ore belts and pipes begin."""
    x0, y0, x1, y1 = rect; b.tag = tag
    b.belt(*start)
    poles, w = [], WALL_LAYERS
    for side in sides:
        a, z = (x0, x1) if side in "ns" else (y0, y1)
        # u runs along the side, v is the distance out from the ammo belt
        at = {"n": lambda u, v: (u, y0 - v), "s": lambda u, v: (u, y1 + v), "w": lambda u, v: (x0 - v, u), "e": lambda u, v: (x1 + v, u)}[side]
        inward = {"n": S, "s": N, "w": E, "e": W}[side]
        n = round((z - a - 4) / TURRET_EVERY); mid = (a + z) // 2
        for i in range(n + 1):
            u = a + 2 + round(i * (z - a - 5) / n)
            c = [at(u, 2), at(u + 1, 3)]
            b.add("gun-turret", min(q[0] for q in c), min(q[1] for q in c)); b.ins(*at(u, 1), inward); poles.append(at(u + 2, 1))
        for v in range(6, 6 + w):
            for u in range(a - v if wall_from is None or side in "we" else wall_from, z + v + 1):
                if not mid <= u < mid + DOOR and at(u, v) not in b.tile and at(u, v) not in GATES: b.add("stone-wall", *at(u, v))
    for p in poles: b.add("small-electric-pole", *p)
    outer = {}
    for j, l in inputs.items():
        for (x, y) in l:
            if y < y0 + 5:                                                       # from the north
                out = y0 - 6 - w
                b.add("transport-belt", x, out - 1, S); b.ug((x, out), (x, y0 - 5), S); b.ug((x, y0 - 4), (x, y0 + 1), S); b.belt((x, y0 + 2), (x, y - 1), last=S)
                outer.setdefault(j, []).append((x, out - 1)); continue
            d, edge, f = (E, x0, -1) if b.tile[x, y].get("direction", 0) != W and x < (x0 + x1) / 2 else (W, x1, 1)        # f points outward
            out = edge + f * (6 + w)                                             # first tile outside the wall
            b.add("transport-belt", out + f, y, d); b.ug((out, y), (edge + 5 * f, y), d); b.ug((edge + 4 * f, y), (edge - f, y), d); b.belt((edge - 2 * f, y), (x + f, y), last=d)
            outer.setdefault(j, []).append((out + f, y))
    pipes = {}
    for f, (x, y) in pipes_in.items():
        if x == x1 - 2:                                                          # from the east
            b.add("pipe-to-ground", x, y, W); b.add("pipe-to-ground", x + 10, y, E); pipes[f] = (x + 11, y); continue
        o = 1 if y > (y0 + y1) / 2 else -1                                       # toward the nearest side
        b.add("pipe-to-ground", x, y, N if o > 0 else S); b.add("pipe-to-ground", x, y + 10 * o, S if o > 0 else N); pipes[f] = (x, y + 11 * o)
    return outer, pipes


ORIGIN = (-64, -32)   # base tile that sits on a corner of the map's 32-tile grid; keep it, or stages no longer line up
IDS = {"base-1-first-hours": 1, "base-ring": WALLED, "base-2-robots": 2, "base-3-advanced-oil": 3, "base-4-rocket": 4, "base-ring-east": WALLED4, "base-5-purple-yellow": 5, "base-ring-north": WALLED5}
LABEL = {"base-1-first-hours": "Base 1: first hours", "base-ring": "Base: defence ring", "base-2-robots": "Base 2: robots", "base-3-advanced-oil": "Base 3: advanced oil",
         "base-4-rocket": "Base 4: rocket silo", "base-ring-east": "Base: defence ring, east part",
         "base-5-purple-yellow": "Base 5: purple and yellow science", "base-ring-north": "Base: defence ring, north part"}


EARLY = (1, 2, 3, WALLED)   # the mall stocks for these stages first, and for the later ones once they are pasted


def stages(b):
    """One blueprint per stage plus what the test needs to connect."""
    from base import limits
    from collections import Counter
    first, full = limits(Counter(e["name"] for e in b.ents if e["_s"] in EARLY)), limits(Counter(e["name"] for e in b.ents))
    out, ports, done = {}, [], set()
    for id, k in IDS.items():
        ringed = k in (WALLED, WALLED4, WALLED5)
        s = b.stage(k, LABEL[id], only=ringed)
        if k == 2:                             # the oil site starts on basic processing and switches recipe in the next stage
            for e in s.ents:
                if e.get("recipe") == "advanced-oil-processing": e["recipe"] = "basic-oil-processing"
        if k in (4, 5):
            for e in s.ents:
                c = e.get("control_behavior", {}).get("circuit_condition", {}); n = c.get("first_signal", {}).get("name")
                if n in first and c["comparator"] == "<" and c["constant"] == first[n]:
                    e["control_behavior"] = {"circuit_enabled": True, "circuit_condition": {**c, "constant": full[n]}}
        if k == 5:                             # the mall switches two assemblers to what only this stage needs
            for e in s.ents:
                if e.get("recipe") in MALL5: e["recipe"] = MALL5[e["recipe"]][0]
                c = e.get("control_behavior", {}).get("circuit_condition", {})
                if c.get("first_signal", {}).get("name") in MALL5 and c["comparator"] == "<":
                    new, stock = MALL5[c["first_signal"]["name"]]
                    e["control_behavior"] = {"circuit_enabled": True, "circuit_condition": {"first_signal": {"name": new}, "constant": stock, "comparator": "<"}}
        s.grid, s.origin, s.absolute = (32, 32), ORIGIN, True
        out[id] = s; done.add(k)
        belts = [[j, *(q if WALLED in done else t)] for j, l in b.inputs.items() for t, q in zip(l, b.outer[j]) if WALLED in done or t in s.tile]
        pipes = [[f, *t] for f, t in (b.outer_pipes if WALLED in done else b.pipes_in).items()] if k > 1 else []
        if 4 in done:
            belts += [[j, *(q if WALLED4 in done else t)] for j, l in b.inputs4.items() for t, q in zip(l, b.outer4[j])]
            pipes += [[f, *t] for f, t in (b.outer_pipes4 if WALLED4 in done else b.pipes_in4).items()]
        if 5 in done:
            belts += [[j, *(q if WALLED5 in done else t)] for j, l in b.inputs5.items() for t, q in zip(l, b.outer5[j])]
            pipes += [[f, *t] for f, t in b.outer_pipes5.items()]
        ports.append({"id": id, "belts": belts, "sinks": [], "fluids": pipes, "packs": 7 if 5 in done else 5 if 4 in done else 4 if done & {2, 3} else 2})
    return out, {"stages": ports, "dx": -ORIGIN[0], "dy": -ORIGIN[1]}
