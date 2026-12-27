#!/usr/bin/env python3
"""Goal-down optimiser: cut a finished base into small building steps with the materials of each, for steps.py and the scripted player.
Usage: goalsteps.py base.pkl steps.json [--cap 2500]
Inside a stage producers come before consumers, so that a step works as soon as it stands. The bootstrap comes first: burner drills and
furnaces, then the assemblers of the mall that make parts for all the others, fed by hand until their belts arrive."""
import json, math, os, pickle, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G
from base import STACK
from bplib import BP, encode

FIRST = ("iron-gear-wheel", "copper-cable", "electronic-circuit", "transport-belt", "inserter", "assembling-machine-1", "stone-furnace")     # hand-fed at the start
PER_DRILL = 30                                                  # ore a minute of an electric drill
BASIC = {"advanced-oil-processing": "basic-oil-processing"}


def group(b, e):
    """The block or belt that a piece belongs to."""
    n = e["entity_number"]
    if n in b.part: return b.part[n]
    if n in b.net_of:
        p, c = b.net_users[b.net_of[n]]; return c if b.site[c][3] >= b.site[p][3] else p
    return "power" if "pole" in e["name"] else "pipes"


def order(b, keys, s):
    """Producers first; what the mall uses before everything else."""
    after = defaultdict(set)
    for _, p, _, c, _, _ in b.links:
        if p in keys and c in keys and p != c: after[c].add(p)
    out, todo = [], sorted(keys, key=lambda k: (k not in ("power", "pipes"), not k.startswith("burner"), k))
    while todo:
        k = next((k for k in todo if not after[k] - set(out)), todo[0]); todo.remove(k); out.append(k)
    return out


def stacks(c): return sum(math.ceil(n / STACK.get(k, 100 if "belt" in k or "wall" in k or "pipe" in k else 50)) for k, n in c.items())


def cut(b, cap=2500, ring=False):
    """[(stage, name, entities, hand fed)]"""
    by = defaultdict(lambda: defaultdict(list)); out = []
    for e in b.ents: by[e["_s"]][group(b, e)].append(e)
    for s in sorted(by):
        g = by[s]
        if s >= G.RING and not ring: continue
        if s >= G.RING: out.append((s, "ammo ring" if s == G.RING else "wall", [e for l in g.values() for e in l], False)); continue
        parts = []
        for k in order(b, set(g), s):
            l = g[k]
            if s == 1 and k.startswith("burner iron"):          # a few drills at a time, because each pair pays for the next
                x0 = min(e["position"]["x"] for e in l if "drill" in e["name"]); w = lambda e: 0 if (e["position"]["x"] - x0) < 4 else 1 if (e["position"]["x"] - x0) < 10 else 2
                own = [e for e in l if "drill" in e["name"] or "furnace" in e["name"]]; ids = {id(e) for e in own}
                for q in range(3): parts.append((f"{k} {q + 1}", [e for e in own if w(e) == q], True, q))
                parts.append((k + " belts", [e for e in l if id(e) not in ids], False, 5))
            elif s == 1 and k.startswith("burner"): parts.append((k, l, True, 1))
            elif k == "first science":
                lab = [e for e in l if e["name"] in ("lab", "small-electric-pole")]; parts.append(("first labs", lab, True, 2)); parts.append(("first red science", [e for e in l if e not in lab], True, 4))
            elif s == 1 and k == "mall":
                near = lambda e: any(q is not e and q.get("recipe") in FIRST and abs(q["position"]["x"] - e["position"]["x"]) < 2 and abs(q["position"]["y"] - e["position"]["y"]) < 3 for q in first)
                seen, first = Counter(), []
                for e in sorted(l, key=lambda e: e["position"]["x"]):
                    if e.get("recipe") in FIRST and seen[e["recipe"]] < {"iron-gear-wheel": 3, "copper-cable": 1}.get(e["recipe"], 1): seen[e["recipe"]] += 1; first.append(e)
                ids = {id(e) for e in first}; parts.append(("first assemblers", first, True, 3)); parts.append(("mall", [e for e in l if id(e) not in ids], False, 6))
            else: parts.append((k, l, False, 2 if k == "power" and s == 1 else 4 if k == "power" else 7))
        if s == 1: parts.sort(key=lambda p: p[3])
        cur = None
        for k, l, hand, _ in parts:
            if not l: continue
            if cur and not hand and not cur[3] and len(cur[2]) + len(l) <= cap and stacks(Counter(e["name"] for e in cur[2] + l)) <= 70: cur[1].append(k); cur[2].extend(l)
            else: cur = [s, [k], list(l), hand]; out.append(cur)
    return out


def ores(b, s):
    """Ore a minute that a stage needs, by the block that takes it."""
    B = {k: (v[0], v[3]) for k, v in b.site.items()}; d = G.demand(B, b.links, s); out = {}
    for k, r in d.items():
        for ore, _ in B[k][0].west: out[k, ore] = r * (2 if ore == "stone" else 1)
    for j, p, _, c, r, i in b.links:
        if p.startswith("raw ") and max(B[c][1], getattr(B[c][0], "start", {}).get(i, 0)) <= s: out[p, j] = out.get((p, j), 0) + r
    for k, (bl, _, _, st) in b.site.items():                     # coal for the columns from the west edge
        if k.endswith(" coal") and bl.west and st <= s: out[k, "coal"] = sum(r / 900 * 65 for q, r in d.items() if B[q][0].west and b.site[q][1] < 100) / 2
    return out


def document(b, cap=2500, silo=12):
    """silo: steps that the silo waits, because its processing units take long to make."""
    G.finish(b); last = max(e["_s"] for e in b.ents if e["_s"] < G.RING); at = {}; done = Counter(); steps = []; kw = 0; engines = 0; tier = 0
    ox, oy = b.origin; where = defaultdict(list)
    for k, (bl, x, y, _) in b.site.items():
        for ore, t in getattr(bl.bp, "drills", []): where[k].append((ore, x + t[0], y + t[1]))
    need = {s: ores(b, s) for s in range(1, last + 1)}
    pulled = Counter()
    for n, (s, names, l, hand) in enumerate(cut(b, cap)):
        p = BP("Step", ["transport-belt"], ""); p.powered = True; p.grid, p.origin, p.absolute = (32, 32), b.origin, True
        drills = [e for e in l if e["name"] == "burner-mining-drill"]; keep = [e for e in l if e["name"] != "burner-mining-drill"]
        p.ents = [{**{a: v for a, v in e.items() if a != "_s"}, "entity_number": i + 1} for i, e in enumerate(keep)]
        num = {e["entity_number"]: i + 1 for i, e in enumerate(keep)}; p.wires = [[num[a], c, num[z], d] for a, c, z, d in b.wires if a in num and z in num]
        name = names if isinstance(names, str) else ", ".join(names); st = dict(id=f"{n + 1:02}", name=name, stage=min(s, 90), blueprint=encode(p.obj()), pieces=len(l)); out = defaultdict(Counter)
        if drills:
            boxes = {(e["position"]["x"], e["position"]["y"]) for e in drills}; st["burner"] = Counter(); st["drills"] = []
            for k, w in where.items():
                for ore, x, y in w:
                    if any(abs(x + .5 - q[0]) <= 1 and abs(y + .5 - q[1]) < 2 for q in boxes): st["burner"][ore] += 1; st["drills"].append(["burner-mining-drill", ore, x - ox, y - oy])
        if hand: st["hand_fed"] = True
        if s <= last:
            for (k, ore), r in need[s].items():                   # drills come with the step that brings their belt, or with the first of a later stage that needs more
                c = math.ceil(r / PER_DRILL)
                if s > 1 and c > pulled[k, ore] and (b.site[k][3] < s or any(q == k for q in (names if not isinstance(names, str) else [names]))):
                    out["electric-mining-drill"][ore] += c - pulled[k, ore]; pulled[k, ore] = c
        kw += p.kw() + 90 * sum(out["electric-mining-drill"].values()); e2 = math.ceil(kw / 900) if any(p.ents) else 0
        if e2 > engines and not (hand and n < 4): out["steam-engine"] = e2 - engines; out["boiler"] = math.ceil(e2 / 2) - math.ceil(engines / 2); engines = e2
        ref = sum(e["name"] == "oil-refinery" for e in l)
        if ref: out["pumpjack"] = 2 * ref
        if out: st["outside"] = {k: dict(v) if isinstance(v, Counter) else v for k, v in out.items() if v}
        m = Counter(e["name"] for e in l); d = sum(out["electric-mining-drill"].values()) if "electric-mining-drill" in out else 0
        for k, v in out.items(): m[k] += sum(v.values()) if isinstance(v, Counter) else v
        if d: m["small-electric-pole"] += math.ceil(d / 2); m["transport-belt"] += 2 * d
        if engines and "offshore-pump" not in at and out.get("boiler"): m["offshore-pump"] += 1; at["offshore-pump"] = 1
        st["materials"] = dict(m); st["stacks"] = stacks(m)
        if any(e.get("recipe") in BASIC for e in l): st["recipe_first"] = BASIC
        steps.append(st)
    i = next((i for i, x in enumerate(steps) if "silo" in x["name"].split(", ")), None)
    if i is not None: steps.insert(min(len(steps) - 1, i + silo), steps.pop(i))
    for i, x in enumerate(steps): x["id"] = f"{i + 1:02}"
    supply = [[j, x - ox, y - oy] for (x, y, lane), j in G.supplied(b).items() if lane]
    for k, (bl, x, y, _) in b.site.items():
        if k.startswith("burner "): supply.append([next(iter(bl.outs["out"][2])), x - ox, y + 5 - oy])
    return {"grid": [32, 32], "origin_note": "all blueprints on the absolute 32-tile grid of the published base", "steps": steps, "supply": supply}


if __name__ == "__main__":
    b = pickle.load(open(sys.argv[1], "rb")); doc = document(b, int(sys.argv[sys.argv.index("--cap") + 1]) if "--cap" in sys.argv else 2500)
    json.dump(doc, open(sys.argv[2], "w"))
    for s in doc["steps"]: print(s["id"], s["stage"], s["pieces"], s["stacks"], "hand" if s.get("hand_fed") else "", s["name"][:80], s.get("outside", ""), dict(s.get("burner", {})))
