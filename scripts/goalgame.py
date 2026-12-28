"""Goal-down optimiser, last step: paste a generated base stage by stage in a headless Factorio, with ring, landing pad and mall.
Usage: goalgame.py <factorio dir> <base.pkl> <minutes of stage 1> <2> ... [--grid]          (0: go on to the next stage at once; the ring and the wall come last)
From ten minutes into stage 2 the base runs on its own steam engines, unless --grid is given. Every stage must only add pieces; the report shows what each ten minutes made and what the chests of the mall hold."""
import json, os, pickle, re, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, test_base as T
from bplib import encode

ORDER = [p + "-science-pack" for p in ("automation", "logistic", "chemical", "military", "production", "utility", "space")]
PACKS = {1: 1, 2: 2, 3: 2, 4: 3, 5: 3, 6: 5, 7: 5, 8: 6, 9: 7, 10: 7}      # colours that a stage has


def ports(b, stages):
    """What test_base.py needs: blueprints in the order of pasting and where ore, crude and water come in."""
    out = []
    starts = {(x, y): j for j, l in G.inputs(b).items() for x, y in l}
    outer = {t: o for j, l in G.inputs(b).items() for t, o in zip(l, b.outer[j])}
    last = len(stages) - 2
    for k in (*range(1, last + 1), G.RING, G.WALL):
        s = stages[{G.RING: last, G.WALL: last + 1}.get(k, k - 1)]
        n = min(k, last); have = {(t, e["_s"]) for t, e in b.tile.items() if t in starts}
        belts = [[j, *(outer[t] if k >= G.RING else t)] for t, j in starts.items() if any(u == t and st <= n for u, st in have)]
        out.append(dict(id=str(k), string=encode(s.obj()), belts=belts, sinks=[], fluids=[[f.split("#")[0], *t] for f, t in (b.outer_pipes if k >= G.RING else b.wells).items() if n > 3 or "#" in f], packs=ORDER[:PACKS[n]]))
    return out


REACH = {"medium-electric-pole": 3.5, "small-electric-pole": 2.5, "substation": 9}
HALF = {"beacon": 1.5, "oil-refinery": 2.5, "electric-furnace": 1.5, "lab": 1.5, "chemical-plant": 1.5, "rocket-silo": 4.5}


def dark(b):
    """Machines, beacons and inserters that no pole reaches, found before the game starts."""
    near = {}; at = lambda e: (e["position"]["x"], e["position"]["y"])
    for e in b.ents:
        if e["name"] in REACH: x, y = at(e); near.setdefault((x // 16, y // 16), []).append((x, y, REACH[e["name"]]))
    out = []
    for e in b.ents:
        r = HALF.get(e["name"], 1.5 if e["name"].startswith("assembling") else .15 if "inserter" in e["name"] else 0); x, y = at(e)
        if r and not any(abs(u - x) < r + q - .01 and abs(v - y) < r + q - .01 for i in (-1, 0, 1) for j in (-1, 0, 1) for u, v, q in near.get((x // 16 + i, y // 16 + j), ())): out.append((e["name"], x, y))
    return out


def run(game, b, minutes, echo=True):
    assert not dark(b), ("no power", dark(b)[:5])
    game = os.path.abspath(game); st = ports(b, G.finish(b))
    for s, m in zip(st, (*minutes, 1, 1)): s["minutes"] = m
    c = dict(own_power="--grid" not in sys.argv, stages=st, dx=-b.origin[0], dy=-b.origin[1], watch=T.WATCH, stocked=False, probe=[])
    d = tempfile.mkdtemp(prefix="factorio-goal-"); mod = d + "/mods/basetest"; os.makedirs(mod)
    json.dump({"name": "basetest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(T.LUA.replace("@C@", json.dumps(c)))
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]; seen = []
    def take(l):
        if "RESULT" in l or "rror" in l:
            seen.append(re.sub(r".*RESULT ", "", l.rstrip()))
            if echo: print(seen[-1], flush=True)
    for l in subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout.splitlines(): take(l)
    p = subprocess.Popen(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str((sum(minutes) + 2) * 3600 + 10)], stdout=subprocess.PIPE, text=True)
    for l in p.stdout: take(l)
    shutil.rmtree(d); return seen


if __name__ == "__main__":
    t = time.time(); run(sys.argv[1], pickle.load(open(sys.argv[2], "rb")), [int(v) for v in sys.argv[3:] if v != "--grid"]); print(round(time.time() - t), "s")
