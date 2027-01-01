#!/usr/bin/env python3
"""Play a list of building steps in the real game, from one assembler and one furnace, and compare with the score.

  python3 scripts/playthrough/play.py FACTORIO_DIR steps.json MINUTES [--out DIR] [--last N]     --last: only the first N steps

The scripted player is bot.lua. The report goes to DIR/out.txt (lines with BOT); a summary is printed at the end or when it stops.
"""
import json, math, os, re, shutil, subprocess, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import score as S, steps as ST
from flow import VEC


def plan(b, r):
    g, f, E = b.g, b.f, b.ents; mach = {}; hand = set()
    for i, n, rec, grp, x, y, c, d, h, ok in b.mach:
        if h: hand.add(i)
        if not h or i not in mach: mach[i] = (c, h)
    product = {b.main[m["ent"]]: m["may"][0][2] for m in f.mach if m["kind"] == "furnace" and m.get("may")}
    dst = {}                                                 # valves: inserter -> chest it fills
    for i, e in enumerate(E):
        if g.E.get(e["name"]) == "inserter":
            v = VEC[e.get("direction", 0) // 4 * 4 % 16]; q = g.arm[e["name"]]
            dst[i] = (math.floor(e["position"]["x"]) - v[0] * q, math.floor(e["position"]["y"]) - v[1] * q)
    tile = {}
    for t, k in f.tile.items():
        if isinstance(k, int): tile[t] = b.main[k]
    late = set()                                             # belts that take items from what already runs go down last
    guard = set()
    for t, l in f.feeders.items():
        k = f.tile.get(t)
        if k not in f.belt: continue
        for q, *_ in l:
            if b.at_main[q] < b.at_main[k]: late.add(b.main[k])
    starts = f.connections()
    for i, x, y, l in starts[0]:
        if (x, y) in tile: late.add(tile[x, y])
    # a belt that joins another from the side waits for the belt behind the joint: without it the joint is a bend, both lanes fill with one item and the other never gets through
    step = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}; lies = {}; behind = {}; sides = {}
    def tiles(e):
        x, y = e["position"]["x"], e["position"]["y"]; d = e.get("direction", 0) or 0
        if "splitter" in e["name"]: return [(math.floor(x - .5), math.floor(y)), (math.floor(x + .5), math.floor(y))] if d % 8 == 0 else [(math.floor(x), math.floor(y - .5)), (math.floor(x), math.floor(y + .5))]
        return [(math.floor(x), math.floor(y))]
    belts = [i for i, e in enumerate(E) if ("belt" in e["name"] or "splitter" in e["name"]) and e["name"][-7:] != "machine"]
    for i in belts:
        for t in tiles(E[i]): lies[t] = i
    for i in belts:
        if E[i].get("type") == "input": continue
        d = E[i].get("direction", 0) or 0
        for t in tiles(E[i]):
            j = lies.get((t[0] + step[d][0], t[1] + step[d][1]))
            if j is None or not E[j]["name"].endswith("transport-belt"): continue
            v = E[j].get("direction", 0) or 0
            if (v - d) % 8 != 4: continue
            u = tiles(E[j])[0]; k = lies.get((u[0] - step[v][0], u[1] - step[v][1]))
            if k is not None and (E[k].get("direction", 0) or 0) == v and E[k].get("type") != "input": behind[i] = k + 1
            else: sides.setdefault(j, []).append(i + 1)
    sides = {j: l for j, l in sides.items() if len(l) == 2}      # no room for a belt behind the joint: the joint itself comes last
    ents = []
    for i, e in enumerate(E):
        q = dict(n=b.first.get(i, e["name"]), x=e["position"]["x"], y=e["position"]["y"], d=e.get("direction", 0))
        for a in ("type", "filter", "output_priority", "filters", "use_filters", "input_priority", "mirror", "bar"):
            if e.get(a): q[a] = e[a]
        if e.get("recipe"):
            q["r"] = e["recipe"]; first = (b.steps[b.at[i]].get("recipe_first") or {}).get(e["recipe"]) or {"advanced-oil-processing": "basic-oil-processing"}.get(e["recipe"])
            if first: q["r0"] = first
        if i in product: q["s"] = product[i]
        if i in mach: c, h = mach[i]; q["c"] = 10 ** 6 if h or c == math.inf else c + 1; q["h"] = i in hand or None
        if i in late: q["pr"] = 1
        if dst.get(i) in tile and E[tile[dst[i]]].get("recipe"): q["mk"] = tile[dst[i]] + 1      # an inserter that stands before its machine takes any item in its hand and is stuck with it
        if i in behind: q["mk"] = behind[i]
        if i in sides: q["mk"], q["mk2"] = sides[i]
        w = S.facing(g, e)
        if w is not None: q["f"] = w
        cc = (e.get("control_behavior") or {}).get("circuit_condition")
        if cc:
            q["cc"] = cc.get("constant", 100)
            if dst.get(i) in tile: q["to"] = tile[dst[i]]
        ents.append({a: v for a, v in q.items() if v is not None})
    better = defaultdict(list)                               # step -> pieces that take the spot of an older one
    for k, l in b.swap.items():
        for i, _, n in l: ents.append(dict(ents[i], n=n)); better[k].append(len(ents))
    carry = defaultdict(list)
    for k, parts in f.belt.items():
        if g.E[f.ents[k]["name"]] != "transport-belt": continue
        for _, u, v in parts[:1]:
            for i in f.names(f.have[u] | f.have[v]):
                if i not in S.SOLID: carry[i].append(b.main[k] + 1)
    for l in carry.values(): l.sort(key=lambda k: b.at[k - 1])                     # the oldest belts all, the rest thinned out
    carry = {i: l[:80] + l[80::max(1, len(l) // 200)] for i, l in carry.items()}
    orders = []
    for k, st in enumerate(b.steps):
        e = [i + 1 for i in range(len(E)) if b.at[i] == k] + better[k]; have = Counter(ents[i - 1]["n"] for i in e)
        more = S.handwork(g, [dict(E[i - 1], name=ents[i - 1]["n"]) if i <= len(E) else dict(name=ents[i - 1]["n"], position=dict(x=ents[i - 1]["x"], y=ents[i - 1]["y"]), direction=ents[i - 1]["d"], type=ents[i - 1].get("type")) for i in e], S.PARAMS)
        more = sum(s for what, s in more.items() if what != "turning") / max(1, len(e))      # rows, belt runs, machines in and out of line; the player counts its turns itself
        v = {i: math.ceil(n - have[i]) for i, n in b.materials[k].items() if n - have[i] > 0}
        orders.append(dict(strict=st.get("name") == "yellow" or None, e=e, v=v, more=round(more, 4), m=[[i + 1, m] for i, m in b.mods.get(k, [])] or None, st=0, at=0, end=round(r["steps"][k]["end"]) if k < len(r["steps"]) else 0, hand=bool(st.get("hand_fed")), stop=bool(st.get("stop_feeding")) or None, robots=st.get("robots"),
                           drills=[[1 if d[0].startswith("electric") else 0, d[1], d[2], d[3]] for d in st.get("drills") or []], gone=[i + 1 for i, q in b.gone.items() if q == k]))
    recipes = {n: dict(i=[[a, c, a in g.fluids] for a, c in q["i"].items()], o=q["o"], t=q["t"], hand=any(z in ("crafting", "advanced-crafting") for z in q["cat"]) and not any(a in g.fluids for a in q["i"])) for n, q in g.R.items() if len(q["o"]) == 1}
    RI = {i: g.recipe(i) for i in {a for q in recipes.values() for a in q["o"]} if g.recipe(i) in recipes}
    techs = sorted(r["techs"], key=r["techs"].get)
    if os.environ.get("ROBOTS", "0") == "1" and {"construction-robotics", "logistic-robotics"} <= set(techs):      # the first hundred robots take nine minutes, the chests that they take from take five
        techs.remove("construction-robotics"); techs.insert(techs.index("logistic-robotics"), "construction-robotics")
    T = {t: dict(count=g.T[t]["count"], packs=g.T[t]["packs"], pre=g.T[t]["pre"], trig=g.T[t]["trig"], time=g.T[t]["time"]) for t in techs}
    used = {(math.floor(e["position"]["x"]) + a, math.floor(e["position"]["y"]) + c) for e in E for a in range(-3, 4) for c in range(-3, 4)}
    cx, cy = (math.floor(v) for v in b.start)
    free = sorted((abs(x) + abs(y), cx + x, cy + y) for x in range(-60, 61) for y in range(-60, 61) if (cx + x, cy + y) not in used)
    sa = free[0][1:]; sf = next(q[1:] for q in free if max(abs(q[1] - sa[0]), abs(q[2] - sa[1])) >= 4); spots = [sa, sf]; loose = []
    for n in [int(v) for v in os.environ.get("LOOSE", "6").split(",") if 0 < int(v) <= len(orders)]:      # the steps that each bring one more loose assembler
        q = next(q[1:] for q in free if all(max(abs(q[1] - v[0]), abs(q[2] - v[1])) >= 4 for v in spots)); spots.append(q); loose.append([n, q[0] + .5, q[1] + .5])
        v = orders[n - 1]["v"]; v["assembling-machine-1"] = v.get("assembling-machine-1", 0) + 1
    xs, ys = [e["position"]["x"] for e in E], [e["position"]["y"] for e in E]
    return dict(ents=ents, orders=orders, techs=techs, T=T, R=recipes, RI=RI, carry=carry, belts=[q for q in starts[0] if q[0] in S.SOLID], fluids=starts[1], SA=[sa[0] + .5, sa[1] + .5], loose=loose, lean=os.environ.get("LEAN", "0") == "1", probe=os.environ.get("PROBE"), early=os.environ.get("EARLY", "1") == "1", pri=float(os.environ.get("PRI", "5")), SF=[sf[0] + 1, sf[1] + 1],
                box=[min(xs), min(ys), max(xs), max(ys)], circuit=b.circuit)


def main(a):
    opt = {k: a[a.index(k) + 1] for k in ("--out", "--last") if k in a}; game, file, minutes = a[0], a[1], int(a[2])
    doc = json.load(open(file)); g = S.Game()
    if "--last" in opt: doc["steps"] = doc["steps"][:int(opt["--last"])]
    b = ST.Base(g, doc); r = ST.run(b); b.circuit = doc.get("circuit")
    d = os.path.abspath(opt.get("--out", "playthrough-out")); shutil.rmtree(d, ignore_errors=True); mod = d + "/mods/bot"; os.makedirs(mod)
    json.dump({"name": "bot", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    shutil.copy(HERE + "/bot.lua", mod + "/control.lua")
    open(mod + "/plan.lua", "w").write("return [==[" + json.dumps(plan(b, r), separators=(",", ":")) + "]==]")
    game = os.path.abspath(game); open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    x = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    q = subprocess.run(x + ["--create", d + "/t.zip"], capture_output=True, text=True)
    if q.returncode: sys.exit(q.stdout[-2500:])
    with open(d + "/out.txt", "w") as o: subprocess.run(x + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(minutes * 3600 + 1)], stdout=o, stderr=o)
    summary(d, r)


def summary(d, r):
    t = open(d + "/out.txt").read(); hm = S.hm
    done = {int(n): float(s) for s, n in re.findall(r"BOT ([\d.]+) STEP (\d+)", t)}
    tech = {n: float(s) for s, n in re.findall(r"BOT ([\d.]+) tech (\S+)", t)}
    print("step   score   game")
    for x in r["steps"]:
        if x["step"] + 1 in done: print(f"{x['step'] + 1:4} {hm(x['end']):>7} {hm(done[x['step'] + 1]):>6}  {x['name']}")
    for n in ("automation", "logistic-science-pack", "chemical-science-pack", "rocket-silo"): print(f"{n:24} {hm(r['techs'].get(n)):>6} {hm(tech.get(n)):>6}")
    first = {}
    for s, l in re.findall(r"BOT ([\d.]+) RATE ([\d ]+?) \|", t):
        for p, v in zip(S.SCIENCES, l.split()):
            if int(v) >= 55 and p not in first: first[p] = float(s)
    for p in S.SCIENCES: print(f"{p + ' at 55/min':34} {hm(r['sciences'][p]):>6} {hm(first.get(p)):>6}")
    e = re.search(r"non-recoverable error[\s\S]{0,400}", t)
    if e: print(e.group())


if __name__ == "__main__": main(sys.argv[1:]) if len(sys.argv) > 3 else print(__doc__)
