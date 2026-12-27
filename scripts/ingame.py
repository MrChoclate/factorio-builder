#!/usr/bin/env python3
"""Run several versions of one block side by side in a headless Factorio, and measure them.

measure(factorio_dir, trace of the original, {name: blueprint}, minutes, items) -> {name: {item: made per minute in the last 10 minutes}}, notes
Reuses the test map of test_ingame.py."""
import json, os, re, shutil, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))


def harness():
    src = open(os.path.join(HERE, "test_ingame.py")).read()
    env = {"__file__": os.path.join(HERE, "test_ingame.py"), "__name__": "harness"}
    exec(compile(src[:src.rindex("main()")], "test_ingame.py", "exec"), env)
    return env


def measure(game, original, versions, minutes=20, watch=(), logfile=None, **more):
    """All versions get what the original takes in, at the same places. `original` is its trace from flow.py, or a trace for each version.
    more: other settings of a test_ingame.py case, such as research=30 (every lab uses one pack of each colour every 30 s)
    or packs=[names] (the colours, else red, green and blue)."""
    from bplib import encode
    three = '{"automation-science-pack", "logistic-science-pack", "chemical-science-pack"}'
    h = harness(); cases = {}
    for name, bp in versions.items():
        belts, fluids, exits = (original[name] if isinstance(original, dict) else original).connections()
        ents = bp["entities"]; kinds = [e["name"] for e in ents]
        anchor = next((n for n in ("assembling-machine-1", "assembling-machine-2", "chemical-plant", "stone-furnace") if n in kinds), kinds[0])
        y, x = min((e["position"]["y"], e["position"]["x"]) for e in ents if e["name"] == anchor)
        cases[name] = dict(string=encode({"blueprint": bp}), belts=belts, fluids=fluids, sinks=exits, watch=list(watch), drain=True, anchor=anchor, ax=x, ay=y, origin=[anchor, 0, 0], **more)
    game = os.path.abspath(game); d = tempfile.mkdtemp(prefix="factorio-test-"); mod = os.path.join(d, "mods", "bptest"); os.makedirs(mod)
    json.dump({"name": "bptest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(h["LUA"].replace(three, "(c.packs or %s)" % three).replace("@CASES@", json.dumps(cases)).replace("@SHAPES@", "false").replace("@MIN@", str(minutes)).replace("@DRAIN@", "true"))
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    out = subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout
    out += subprocess.run(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(minutes * 3600 + 1)], capture_output=True, text=True).stdout
    shutil.rmtree(d)
    if logfile: open(logfile, "w").write(out)
    res = {n: {} for n in cases}; notes = {n: [] for n in cases}
    for l in out.splitlines():
        if "RESULT" not in l: continue
        name, _, rest = re.sub(r".*RESULT ", "", l).partition(" ")
        if name not in res: continue
        if "per_min:" in rest: res[name] = {a: float(b) for a, b in re.findall(r"([\w-]+) \+([\d.]+)", rest)}
        elif re.search("GHOST LEFT|UNPOWERED|POWER SPLIT|no belt|import=[^0]", rest): notes[name].append(rest)
    if not any(res.values()): raise RuntimeError(out[-2000:])
    return res, notes
