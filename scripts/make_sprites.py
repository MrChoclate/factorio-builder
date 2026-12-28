#!/usr/bin/env python3
"""Cut the game graphics the blueprint previews need into site/sprites.webp and site/sprites.json.

Usage: python3 scripts/make_sprites.py <folder with data-raw*.json and factorio-graphics-*.zip>
       python3 scripts/make_sprites.py <data-raw.json> <Factorio data folder> [--list]
--list prints the picture files needed, without reading them. Needs Pillow.
Recipe icons come from site/icons.webp, which tools/build_icons.py makes.
"""
import base64, io, json, math, os, sys, zipfile, zlib
from glob import glob

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TILE = 64  # atlas pixels per tile, the resolution the game's own graphics use
DIRS = ("north", "east", "south", "west")
PLAYER = (255, 153, 26)  # default player colour, for tinted masks
# keys are the direction items arrive in, then the direction the belt moves them
BELT_ROWS = {"E": 0, "W": 1, "N": 2, "S": 3, "WN": 4, "SE": 5, "EN": 6, "SW": 7, "NE": 8, "WS": 9, "NW": 10, "ES": 11}


def blueprint_strings():
    for path in sorted(glob(os.path.join(ROOT, "blueprints", "*.txt"))):
        yield json.loads(zlib.decompress(base64.b64decode(open(path).read().strip()[1:])))


def plans(data):
    if "blueprint" in data:
        yield data["blueprint"]
    for child in data.get("blueprint_book", {}).get("blueprints", []):
        yield from plans(child)


def layers(pic, d=0):
    """Flatten a sprite or animation prototype to its first frame's layers for direction d (0-3)."""
    if not pic:
        return []
    if isinstance(pic, list):
        return layers(pic[0], d)
    if any(k in pic for k in DIRS):
        return layers(pic.get(DIRS[d]) or pic.get(DIRS[d % 2]) or pic["north"], d)
    if "layers" in pic:
        return [l for p in pic["layers"] for l in layers(p, d)]
    if "sheets" in pic or "sheet" in pic:
        out = []
        for s in pic.get("sheets") or [pic["sheet"]]:
            s = dict(s)
            w = s.get("width") or s["size"]
            s["x"] = s.get("x", 0) + w * (d % s.get("frames", 4))
            out.append(s)
        return out
    if "filename" not in pic and "filenames" not in pic and "stripes" not in pic:
        for k in ("picture", "animation", "structure"):
            if k in pic:
                return layers(pic[k], d)
        return []
    pic = dict(pic)
    if "filename" not in pic:
        pic["filename"] = pic["filenames"][0] if "filenames" in pic else pic["stripes"][0]["filename"]
    if pic.get("draw_as_glow") or pic.get("draw_as_light") or pic.get("blend_mode", "normal").startswith("additive"):
        return []
    n = pic.get("direction_count", 1)
    if n > 1 and pic.get("line_length", 0) == 1:  # one row per direction
        pic["y"] = pic.get("y", 0) + size(pic)[1] * (d * n // 4)
    return [pic]


def size(p):
    s = p.get("size", 0)
    sw, sh = s if isinstance(s, list) else (s, s)
    return p.get("width") or sw, p.get("height") or sh


def body(p, d):
    """The picture of a standing building, without parts that depend on its neighbours."""
    t = p["type"]
    g = p.get("graphics_set") or {}
    if t == "ammo-turret":
        return layers(g.get("base_visualisation"), d) + layers(p.get("folded_animation"), d)
    if t == "lab":
        return layers(p.get("off_animation"), d)
    if t == "roboport":
        return [l for k in ("base", "base_patch", "door_animation_down", "door_animation_up") for l in layers(p.get(k), d)]
    if t in ("accumulator", "lightning-attractor"):
        return layers(p["chargable_graphics"]["picture"], d)
    if t.endswith("-combinator"):
        return layers(p["sprites"], d)
    if t == "cargo-bay":  # drawn as on a platform
        parts = [l for part in p["platform_graphics_set"]["picture"] for l in layers(part, d)]
        return [l for l in parts if not l.get("draw_as_glow")]
    if t == "space-platform-hub":  # one entry per render layer, bottom first
        return [l for part in g["picture"] for l in layers(part, d)]
    if "animation_list" in g:
        return [l for a in g["animation_list"] if a.get("always_draw") for l in layers(a.get("animation"), d)]
    out = layers(g.get("idle_animation") or g.get("animation"), d)
    for v in g.get("working_visualisations") or []:
        if v.get("always_draw"):
            out += layers(v.get(DIRS[d] + "_animation") or v.get("animation"), d)
    out = out or layers((p.get("robot_door") or {}).get("animation"), d)
    for k in ("pictures", "picture", "animation", "animations", "integration_patch"):
        out = out or layers(p.get(k), d)
    return out


def sprites_for(p, used):
    """Yield (key, layers) for every picture an entity needs in the directions used (0-3)."""
    n, t = p["name"], p["type"]
    if t == "transport-belt":
        sheet = p["belt_animation_set"]["animation_set"]
        for key, row in BELT_ROWS.items():
            yield f"{n}/{key}", [{**sheet, "y": row * size(sheet)[1]}]
    elif t == "underground-belt":
        for d in range(4):
            for kind, part in (("input", "direction_in"), ("output", "direction_out")):
                yield f"{n}/{kind}{d}", layers(p["structure"][part], d)
    elif t == "splitter":
        for d in range(4):
            patch = [l for l in layers(p.get("structure_patch"), d) if "empty.png" not in l["filename"]]
            yield f"{n}/{d}", patch + layers(p["structure"], d)
    elif t == "inserter":
        for d in range(4):
            yield f"{n}/{d}", layers(p["platform_picture"], d)
        yield f"{n}/arm", layers(p["hand_base_picture"])
        yield f"{n}/hand", layers(p["hand_open_picture"])
    elif t in ("pipe", "wall", "heat-pipe"):
        pics = p.get("pictures") or p["connection_sprites"]
        skip = ("window", "flow", "fluid", "gas", "gate", "water", "steam", "filling", "disabled", "frozen", "visualization")
        for k, v in pics.items():
            if not any(s in k for s in skip):
                yield f"{n}/{k}", layers(v)
    else:
        for d in used:
            yield f"{n}/{d}", body(p, d)


def ports(p):
    """Tiles just outside the building that its pipes connect to, facing north, from its centre."""
    boxes = p.get("fluid_boxes") or []
    boxes = list(boxes.values()) if isinstance(boxes, dict) else list(boxes)
    boxes += [p[k] for k in ("fluid_box", "input_fluid_box", "output_fluid_box") if isinstance(p.get(k), dict)]
    out = []
    for b in boxes:
        for c in b.get("pipe_connections", []) if isinstance(b, dict) else []:
            if c.get("connection_type", "normal") == "normal" and "position" in c:
                dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[c.get("direction", 0) // 4]
                out.append([c["position"][0] + dx, c["position"][1] + dy])
    return out


def main():
    source, listing = sys.argv[1], "--list" in sys.argv
    zips = {}
    if os.path.isdir(source):
        for z in map(zipfile.ZipFile, sorted(glob(os.path.join(source, "factorio-graphics-*.zip")))):
            zips.update(dict.fromkeys(z.namelist(), z))
        source = sorted(glob(os.path.join(source, "data-raw*.json")))[-1]
    raw = json.load(open(source))
    protos = {}
    for kind in raw.values():
        for n, p in kind.items():
            if isinstance(p, dict) and "collision_box" in p and "selection_box" in p:
                protos.setdefault(n, p)
    names, recipes, used = set(), set(), {}
    for data in blueprint_strings():
        for plan in plans(data):
            for e in plan.get("entities", []):
                names.add(e["name"])
                used.setdefault(e["name"], set()).add(e.get("direction", 0) // 4)
                recipes |= {e["recipe"]} if e.get("recipe") else set()
    # undergrounds and splitters are drawn over the belt of the same speed
    names |= {n.replace(k, "transport-belt") for n in names for k in ("underground-belt", "splitter") if n.endswith(k)}

    pictures = {key: ls for n in sorted(names) for key, ls in sprites_for(protos[n], sorted(used.get(n, [0])))}
    def picture(f):
        path = f.replace("__", "", 1).replace("__/", "/", 1)
        return io.BytesIO(zips["data/" + path].read("data/" + path)) if zips else os.path.join(sys.argv[2], path)

    def found(f):
        path = f.replace("__", "", 1).replace("__/", "/", 1)
        return "data/" + path in zips if zips else os.path.exists(picture(f))

    if listing:
        print("\n".join(sorted({f["filename"] for ls in pictures.values() for f in ls})))
        return

    lost = sorted({f["filename"] for ls in pictures.values() for f in ls if not found(f["filename"])})
    if lost:  # those buildings stay plain boxes
        print("missing files:", *lost, sep="\n  ")
        pictures = {k: ls for k, ls in pictures.items() if not any(f["filename"] in lost for f in ls)}

    from PIL import Image, ImageChops
    cache, made = {}, []

    def compose(ls):
        parts = []
        for l in ls:
            f = l["filename"]
            img = cache.setdefault(f, None) or Image.open(picture(f)).convert("RGBA")
            cache[f] = img
            w, h = size(l)
            x, y = l.get("x", 0), l.get("y", 0)
            part = img.crop((x, y, x + w, y + h))
            if l.get("apply_runtime_tint"):
                part = ImageChops.multiply(part, Image.new("RGBA", part.size, PLAYER + (255,)))
            k = l.get("scale", 1) * TILE / 32
            if k != 1:
                part = part.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
            sx, sy = l.get("shift") or (0, 0)
            parts.append((part, round(sx * TILE - part.width / 2), round(sy * TILE - part.height / 2)))
        x0, y0 = min(p[1] for p in parts), min(p[2] for p in parts)
        out = Image.new("RGBA", (max(p[1] + p[0].width for p in parts) - x0, max(p[2] + p[0].height for p in parts) - y0))
        for part, x, y in parts:
            out.alpha_composite(part, (x - x0, y - y0))
        box = out.getbbox() or (0, 0, 1, 1)
        return out.crop(box), x0 + box[0], y0 + box[1]

    for key, ls in pictures.items():
        solid = [l for l in ls if not l.get("draw_as_shadow")]
        shadow = [l for l in ls if l.get("draw_as_shadow")]
        for k, part in ((key, solid), (key + "/shadow", shadow)):
            if part:
                made.append((k, *compose(part)))
    made.sort(key=lambda m: -m[1].height)
    width = max(1024, 2 ** math.ceil(math.log2(math.sqrt(sum(m[1].width * m[1].height for m in made)))))
    x = y = row = 0
    index = {}
    for k, img, ox, oy in made:
        if x + img.width > width:
            x, y, row = 0, y + row + 1, 0
        index[k] = [x, y, img.width, img.height, ox, oy]
        x, row = x + img.width + 1, max(row, img.height)
    atlas = Image.new("RGBA", (width, y + row))
    for k, img, *_ in made:
        atlas.paste(img, index[k][:2])
    atlas.save(os.path.join(ROOT, "site", "sprites.webp"), quality=85, method=6)
    reach = {n: math.hypot(*protos[n]["pickup_position"]) for n in names if "pickup_position" in protos[n]}
    fluid = {r for r in recipes if any(i.get("type") == "fluid" for k in ("ingredients", "results") for i in raw["recipe"][r].get(k) or [])}
    conn = {n: ports(protos[n]) for n in names if ports(protos[n])}
    optional = [n for n in conn if protos[n].get("fluid_boxes_off_when_no_fluid_recipe")]
    json.dump({"tile": TILE, "sprites": index, "ports": conn, "fluidOnly": optional, "fluidRecipes": sorted(fluid), "reach": reach},
              open(os.path.join(ROOT, "site", "sprites.json"), "w"), separators=(",", ":"))
    print(f"{len(index)} pictures, atlas {atlas.size}, missing: {sorted(n for n in names if not any(k.startswith(n + '/') for k in index))}")


main()
