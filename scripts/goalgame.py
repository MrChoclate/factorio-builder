"""Goal-down optimiser, last step: run a stage of a generated base in a headless Factorio.
Usage: goalgame.py <factorio dir> <base.pkl> <stage> <minutes>"""
import os, pickle, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow, goalbase as G, ingame, score as S

if __name__ == "__main__":
    game, f, k, minutes = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); t = time.time()
    b = pickle.load(open(f, "rb")); bp = b.stage(k, f"stage {k}").obj()["blueprint"]
    tr = flow.trace(S.Game(), bp["entities"], bp.get("wires"), G.supplied(b)); belts, fluids, exits = tr.connections()
    print(len(bp["entities"]), "pieces,", len({q[:3] for q in belts}), "belts and", len(fluids), "pipes come in,", len(exits), "ways out", flush=True)
    labs = sum(e["name"] == "lab" for e in bp["entities"])
    packs = [p for p in S.SCIENCES if any(e.get("recipe") == p for e in bp["entities"])]
    items = [*S.SCIENCES, "steel-plate", "iron-plate", "copper-plate", "plastic-bar", "electronic-circuit", "advanced-circuit", "processing-unit", "low-density-structure", "flying-robot-frame", "productivity-module", "electric-furnace", "rail", "sulfur", "battery"]
    res, notes = ingame.measure(game, tr, {"base": bp}, minutes, items, logfile=f"{f[:-4]}-game{k}.log", research=labs, packs=packs)      # 60 packs a minute over all labs
    for i in items: print(f"{i:28}{res['base'].get(i, 0):8}")
    print(notes["base"][:20], round(time.time() - t), "s")
