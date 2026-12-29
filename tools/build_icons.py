#!/usr/bin/env python3
"""Pack the icons the site uses into site/icons.webp and site/icons.json. Needs Pillow.

    python3 tools/build_icons.py <factorio folder with script-output/data-raw-dump.json> <folder or zip with __mod__/graphics/...>
"""
import io, json, sys, zipfile
from pathlib import Path
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
CELL, COLUMNS = 48, 20


def layers(x):
    if x.get("icons"):
        return x["icons"]
    return [{"icon": x["icon"], "icon_size": x.get("icon_size", 64)}] if x.get("icon") else []


def tinted(img, tint):
    if not tint:
        return img
    c = [tint.get(k, d) for k, d in zip("rgba", (0, 0, 0, 1))] if isinstance(tint, dict) else (list(tint) + [1])[:4]
    if max(c) > 1:
        c = [v / 255 for v in c]
    return ImageChops.multiply(img, Image.new("RGBA", img.size, tuple(round(v * 255) for v in c)))


def compose(parts, read):
    canvas = Image.new("RGBA", (128, 128))
    for p in parts:
        n = p.get("icon_size", 64)
        img = Image.open(io.BytesIO(read(p["icon"]))).convert("RGBA").crop((0, 0, n, n))  # smaller copies sit to the right
        size = max(1, round(n * p.get("scale", 32 / n) * 4))
        shift = p.get("shift") or [0, 0]
        dx, dy = (shift.get("x", 0), shift.get("y", 0)) if isinstance(shift, dict) else shift
        layer = Image.new("RGBA", canvas.size)
        layer.paste(tinted(img, p.get("tint")).resize((size, size), Image.LANCZOS), (round(64 - size / 2 + dx * 4), round(64 - size / 2 + dy * 4)))
        canvas = Image.alpha_composite(canvas, layer)
    return canvas.resize((CELL, CELL), Image.LANCZOS)


def main(game, source):
    raw = json.loads((game / "script-output/data-raw-dump.json").read_text("utf-8"))
    data = json.loads((ROOT / "site/calculator.json").read_text("utf-8"))
    read = zipfile.ZipFile(source).read if source.is_file() else lambda p: (source / p).read_bytes()
    items = {n: x for g in raw.values() for n, x in g.items() if isinstance(x, dict) and "stack_size" in x}
    want = {n: layers(raw["fluid"].get(n) or items[n]) for n in [*data["items"], *data["modules"]]}
    want |= {"recipe/" + n: layers(raw["recipe"][n]) for n in data["recipes"] if n in raw["recipe"]}
    for n in data["recipes"]:  # without an icon of its own, a recipe shows its product
        r = raw["recipe"].get(n, {})
        if "recipe/" + n in want and not want["recipe/" + n] and r.get("results") and n not in want:
            want["recipe/" + n] = want.get(r["results"][0]["name"], [])
    want |= {"quality/" + n: layers(raw["quality"][n]) for n in data["qualities"]}
    want |= {"planet/" + n: layers(raw["planet"].get(n) or raw["space-platform-hub"]["space-platform-hub"]) for n in data["planets"]}
    index, seen, cells = {}, {}, []
    for name, parts in want.items():
        if not parts:
            continue
        key = json.dumps(parts, sort_keys=True)
        if key not in seen:
            seen[key] = len(cells)
            cells.append(compose(parts, read))
        index[name] = seen[key]
    rows = -(-len(cells) // COLUMNS)
    sheet = Image.new("RGBA", (COLUMNS * CELL, rows * CELL))
    for i, c in enumerate(cells):
        sheet.paste(c, (i % COLUMNS * CELL, i // COLUMNS * CELL))
    sheet.save(ROOT / "site/icons.webp", quality=88, method=6)
    (ROOT / "site/icons.json").write_text(json.dumps({"columns": COLUMNS, "rows": rows, "icons": index}, separators=(",", ":")) + "\n", "utf-8")
    print(f"{len(cells)} icons for {len(index)} names, {(ROOT / 'site/icons.webp').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
