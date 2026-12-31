"""Goal-down optimiser: draw a generated base from above, one colour per stage, with the block names.
Usage: goalmap.py <base.pkl> <out.png>"""
import os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont
import goalbase

NAMES = {"rg": "red + green", "robots": "robots", "silo": "silo", "pad": "landing pad", "military": "military, ammo", "blue": "blue, engines", "circuits": "green circuits", "circuits2": "green circuits", "advanced": "advanced circuits", "oil": "oil, plastic, rocket fuel", "processing": "processing units",
         "lds": "low density", "purple": "purple", "yellow": "yellow", "frames": "frames", "workshop": "workshop", "space": "silo parts", "labs": "labs", "mall": "mall", "late mall": "second mall", "plant": "power plant", "steel": "steel", "boot": "bootstrap"}
STAGE = {1: (226, 160, 70), 2: (214, 200, 90), 3: (190, 140, 110), 4: (92, 168, 226), 5: (110, 130, 220), 6: (226, 110, 120), 7: (240, 150, 170), 8: (190, 120, 220), 9: (160, 90, 190), 10: (150, 205, 120), 11: (90, 200, 190), goalbase.RING: (200, 200, 200), goalbase.WALL: (130, 130, 130)}

if __name__ == "__main__":
    b = pickle.load(open(sys.argv[1], "rb")); K = 5
    P = [(e["position"]["x"], e["position"]["y"]) for e in b.ents]; x0, y0 = min(p[0] for p in P) - 3, min(p[1] for p in P) - 12
    im = Image.new("RGB", (int((max(p[0] for p in P) - x0 + 4) * K), int((max(p[1] for p in P) - y0 + 4) * K)), (28, 30, 34)); d = ImageDraw.Draw(im); at = lambda x, y: ((x - x0) * K, (y - y0) * K)
    font = lambda n: ImageFont.load_default(n)
    for e in b.ents:
        n, x, y = e["name"], e["position"]["x"], e["position"]["y"]; c = STAGE[e["_s"]]
        r = 4.5 if n == "rocket-silo" else 4 if n == "cargo-landing-pad" else 2.5 if "refinery" in n else 1.5 if n.startswith(("assembling", "chemical", "lab")) else 1 if "furnace" in n else .5
        if r < 1: c = tuple(v * 6 // 10 for v in c) if "belt" in n or n == "splitter" else (120, 120, 170) if "pipe" in n else tuple(v * 4 // 10 for v in c)
        a, z = at(x - r, y - r), at(x + r, y + r); d.rectangle((a[0], a[1], z[0] - 1, z[1] - 1), fill=c)
    for k, (bl, x, y, st) in b.site.items():
        name = NAMES.get(k.rstrip("0123456789"))
        if not name: continue
        X = bl.box; X = (34, -3, 41, 4) if k == "pad" else X; cx, cy = at(x + (X[0] + X[2] + 1) / 2, y + (X[1] + X[3] + 1) / 2); f = font(30 if bl.bp and X[3] - X[1] > 12 else 24); t = d.textbbox((cx, cy), name, font=f, anchor="mm")
        d.rectangle((t[0] - 5, t[1] - 4, t[2] + 5, t[3] + 4), fill=(20, 20, 24)); d.text((cx, cy), name, font=f, anchor="mm", fill=(255, 255, 255))
    if getattr(b, "auto", None):
        q = [e["position"] for e in b.ents if e["name"] in ("selector-combinator", "decider-combinator")]; cx, cy = at(sum(p["x"] for p in q) / len(q), min(p["y"] for p in q) + 12); f = font(24); t = d.textbbox((cx, cy), "circuit mall", font=f, anchor="mm"); d.rectangle((t[0] - 5, t[1] - 4, t[2] + 5, t[3] + 4), fill=(20, 20, 24)); d.text((cx, cy), "circuit mall", font=f, anchor="mm", fill=(255, 255, 255))
    x = 12
    for s, t in ((1, "start, mall"), (2, "red, green"), (3, "ammo, steel"), (4, "blue"), (5, "robots"), (6, "purple"), (7, "upgrades"), (8, "yellow"), (9, "rocket/min"), (10, "second mall"), (goalbase.RING, "ring, wall")):
        d.rectangle((x, 14, x + 26, 40), fill=STAGE[s]); d.text((x + 36, 27), t, font=font(24), anchor="lm", fill=(255, 255, 255)); x += 175
    im.save(sys.argv[2]); print(im.size)
