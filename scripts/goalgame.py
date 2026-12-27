"""Goal-down optimiser, last step: paste a generated base stage by stage in a headless Factorio, with ring, landing pad and mall.
Usage: goalgame.py <factorio dir> <base.pkl> <minutes of stage 1> <2> <3> <4>          (0: go on to the next stage at once)
Every stage must only add pieces; the report shows what each ten minutes made and what the chests of the mall hold."""
import json, os, pickle, re, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goalbase as G, test_base as T
from bplib import encode


def ports(b, stages):
    """What test_base.py needs: blueprints in the order of pasting and where ore, crude and water come in."""
    out = []
    starts = {(x, y): j for j, l in G.inputs(b).items() for x, y in l}
    outer = {t: o for j, l in G.inputs(b).items() for t, o in zip(l, b.outer[j])}
    for k in (1, G.RING, 2, 3, 4):
        s = next(x for x in stages if x.label.startswith("Goal-down base: defence" if k == G.RING else f"Goal-down base {k}"))
        n = 1 if k == G.RING else k; have = {(t, e["_s"]) for t, e in b.tile.items() if t in starts}
        belts = [[j, *(outer[t] if out else t)] for t, j in starts.items() if any(u == t and st <= n for u, st in have)]
        out.append(dict(id=str(k), string=encode(s.obj()), belts=belts, sinks=[], fluids=[[f, *t] for f, t in b.outer_pipes.items()] if k in (2, 3, 4) else [], packs=T.PACKS[:{1: 2, 2: 4, 3: 5, 4: 7}[n]]))
    return out


def run(game, b, minutes, echo=True):
    game = os.path.abspath(game); st = ports(b, G.finish(b))
    for s, m in zip(st, (0, *minutes)): s["minutes"] = m
    c = dict(stages=st, dx=-b.origin[0], dy=-b.origin[1], watch=T.WATCH, stocked=False, probe=[])
    d = tempfile.mkdtemp(prefix="factorio-goal-"); mod = d + "/mods/basetest"; os.makedirs(mod)
    json.dump({"name": "basetest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(T.LUA.replace("@C@", json.dumps(c)).replace("{192, 64}, 9", "{256, 224}, 11"))
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]; seen = []
    def take(l):
        if "RESULT" in l or "rror" in l:
            seen.append(re.sub(r".*RESULT ", "", l.rstrip()))
            if echo: print(seen[-1], flush=True)
    for l in subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout.splitlines(): take(l)
    p = subprocess.Popen(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(sum(minutes) * 3600 + 10)], stdout=subprocess.PIPE, text=True)
    for l in p.stdout: take(l)
    shutil.rmtree(d); return seen


if __name__ == "__main__":
    t = time.time(); run(sys.argv[1], pickle.load(open(sys.argv[2], "rb")), [int(v) for v in sys.argv[3:]]); print(round(time.time() - t), "s")
