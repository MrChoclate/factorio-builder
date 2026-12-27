"""Print a blueprint's tiles as text. Usage: python3 scripts/view.py <space|planets> <id>"""
import importlib, sys
m = importlib.import_module(sys.argv[1]); p = (m.ALL[sys.argv[2]]() if hasattr(m, "ALL") else m.build()[sys.argv[2]])
K = {"pipe": "+", "pipe-to-ground": "u", "requester-chest": "R", "passive-provider-chest": "P", "active-provider-chest": "A", "storage-chest": "$", "substation": "#", "solar-panel": "s", "roboport": "O",
     "steam-turbine": "T", "foundry": "F", "chemical-plant": "C", "electromagnetic-plant": "E", "cryogenic-plant": "Y", "biochamber": "B", "recycler": "r", "splitter": "X", "underground-belt": "U"}
xs, ys = [t[0] for t in p.tile], [t[1] for t in p.tile]
for y in range(min(ys), max(ys) + 1):
    print(f"{y:4} " + "".join((lambda e: "." if not e else "^>v<"[e.get("direction", 0) // 4] if "transport" in e["name"] else "i" if "inserter" in e["name"] else K.get(e["name"], "M"))(p.tile.get((x, y))) for x in range(min(xs), max(xs) + 1)))
