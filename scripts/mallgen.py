"""The late mall, arranged by script: every building that can be made on this planet without space science and that no other site makes.
Only the list of products, their machines and what comes from outside is given here. planner.py searches the rows, the order in them and the
lanes of the belts; realize.py builds the plan. Each product goes into a chest of its own that holds one stack. Robots place these blocks.

  python3 scripts/mallgen.py     what each block makes
"""
import json, os
import planner as P

GAME = json.load(open(os.path.join(P.HERE, "score-data.json")))["recipes"]
CHEST = "chest:"       # a product that ends in a chest; without it the same item is made for the machines next door
FROM = ("electronic-circuit", "advanced-circuit", "battery", "engine-unit")      # made at sites of their own
# block -> (buildings, fluids that come in by pipe)
BLOCKS = {
    "mall rails": (("radar", "small-lamp", "arithmetic-combinator", "decider-combinator", "constant-combinator", "medium-electric-pole", "big-electric-pole", "display-panel",
                    "power-switch", "programmable-speaker", "rail-signal", "rail-chain-signal", "solar-panel", "train-stop", "rail", "burner-inserter", "burner-mining-drill", "gate"), ()),
    "mall late": (("bulk-inserter", "pump", "heat-exchanger", "heat-pipe", "passive-provider-chest", "storage-chest", "selector-combinator", "steam-turbine", "substation",
                   "laser-turret", "flamethrower-turret", "electric-furnace", "accumulator"), ()),
    "mall express": (("express-transport-belt", "express-underground-belt", "express-splitter"), ("lubricant",)),
    "mall concrete": (("centrifuge", "nuclear-reactor", "rail-support", "land-mine"), ("water",)),
}


def recipe(i):
    r = GAME[i]; return {"in": r["i"], "out": r["o"][i], "time": r["t"]}


def closure(i):
    if i in P.EXTERNAL or i in FROM or i in P.FLUIDS or i not in GAME: return
    P.RECIPES.setdefault(i, recipe(i))
    for j in GAME[i]["i"]: closure(j)


def add(i):
    """Register a building as a product that ends in a chest; returns its name for the planner."""
    closure(i); c = CHEST + i; P.RECIPES[c] = P.RECIPES[i]; P.LIMITED[c] = 1; return c


def products():
    """The buildings of the late mall."""
    return sorted(i for items, _ in BLOCKS.values() for i in items)


def small():
    """Entries for blocks.SMALL. A product is made slowly enough that no ingredient takes more than 8 items a minute."""
    out = {}
    for name, (items, fluids) in BLOCKS.items():
        rates = {}
        for i in items:
            c = add(i)
            rates[c] = min(1, 8 / max(n for j, n in GAME[i]["i"].items()))
        out[name] = (P.A2, rates, FROM, (3, 4, 5), [], list(fluids))
    P.CHEMISTRY += ("explosives",) * ("explosives" not in P.CHEMISTRY)
    return out


def join(parts, seeds=12):
    """The late mall as one site: its sections one above the other, and west of them one belt per item that splits towards the sections. Returns (blueprint, inputs, pipes)."""
    import itertools, random, types
    from bplib import BP, E, W
    from realize import Real
    for seed in range(seeds):
        order = list(parts); random.Random(seed).shuffle(order); made = {}; b = BP("Late mall", ["radar", "nuclear-reactor"]); y = 0; ends, pipes = {}, {}
        for n, k in enumerate(order):
            bl = parts[k]; dx, dy = -bl.box[0], y - bl.box[1]; b.paste(bl.bp, dx, dy, k); y += bl.h + 3
            for j, (t, d, r) in bl.ins.items(): ends.setdefault(j.split("#")[0], []).append(((t[0] + dx, t[1] + dy), d, r))
            for t, d, items in bl.outs.values(): made[next(iter(items))] = ((t[0] + dx, t[1] + dy), d)      # made and used inside this site
            for f, l in bl.pipes.items(): pipes[f] = [((t[0] + dx, t[1] + dy), d) for t, d in l]
        b.nets, b.ports = {}, {}
        x0 = -26; last, ins, nets = -9, {}, []
        for j, (t, d) in made.items(): (a, h, _), = ends.pop(j); nets.append((t, d, a, h))
        for j in sorted(ends, key=lambda j: sum(t[1] for t, _, _ in ends[j]) / len(ends[j])):
            l = sorted(ends[j], key=lambda q: q[0][1]); last = max(last + 3, round(sum(t[1] for t, _, _ in l) / len(l))); b.add("transport-belt", x0, last, E)
            ins[j] = ((x0 - 1, last), E, sum(r for _, _, r in l)); starts = sorted(Real.fan(types.SimpleNamespace(b=b), x0 + 1, last, E, len(l)), key=lambda q: q[0][1]); nets += [(a, d, t, h) for (a, d), (t, h, _) in zip(starts, l)]
        ys = [t[1] for t in b.tile]
        if b.run(nets, (x0, min(ys) - 4, max(t[0] for t in b.tile) + 2, max(ys) + 4), 60, seed):
            try: b.link("small-electric-pole")
            except AssertionError: continue
            b.powered = True; return b, ins, pipes
    raise AssertionError(("no way for", b.fail))


if __name__ == "__main__":
    for k, (items, fluids) in BLOCKS.items(): print(k + ":", ", ".join(items), "with " + ", ".join(fluids) if fluids else "")
