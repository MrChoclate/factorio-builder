#!/usr/bin/env python3
"""Validate blueprints/ and write the static site to dist/. Standard library only."""
import base64, json, re, shutil, sys, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ("id", "title", "stage", "summary", "tested")
KINDS = {"blueprint", "blueprint_book", "upgrade_planner", "deconstruction_planner"}


def decode(text):
    if not text.startswith("0"):
        raise ValueError("a blueprint string must start with 0")
    data = json.loads(zlib.decompress(base64.b64decode(text[1:], validate=True)))
    if not KINDS & data.keys():
        raise ValueError("the string holds no blueprint, book or planner")
    return data


def entities(data):
    yield from data.get("blueprint", {}).get("entities", [])
    for child in data.get("blueprint_book", {}).get("blueprints", []):
        yield from entities(child)


def load(folder, stage_ids):
    items, errors = [], []
    metas, texts = ({p.stem for p in folder.glob(g)} for g in ("*.json", "*.txt"))
    for name in sorted(metas ^ texts):
        errors.append(f"{name}: needs both a .json and a .txt file")
    for name in sorted(metas & texts):
        try:
            meta = json.loads((folder / f"{name}.json").read_text("utf-8"))
            missing = [k for k in REQUIRED if not meta.get(k)]
            if missing:
                raise ValueError("missing " + ", ".join(missing))
            for key in ("inputs", "outputs"):
                rows = meta.get(key)
                if not isinstance(rows, list) or not all(
                    isinstance(r, dict) and isinstance(r.get("item"), str) and r["item"]
                    and isinstance(r.get("per_min"), (int, float)) for r in rows
                ):
                    raise ValueError(f"{key} must list every item with its per_min, or be [] if there are none")
            if not meta["inputs"] and not meta["outputs"]:
                raise ValueError("inputs and outputs cannot both be empty")
            if meta["id"] != name or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
                raise ValueError("id must be kebab-case and match the file name")
            if meta["stage"] not in stage_ids:
                raise ValueError(f"unknown stage {meta['stage']!r}")
            if meta["tested"] not in ("in-game", "calculated", "no"):
                raise ValueError('tested must be "in-game", "calculated" or "no"')
            meta["string"] = (folder / f"{name}.txt").read_text("utf-8").strip()
            decode(meta["string"])
            items.append(meta)
        except (ValueError, zlib.error) as e:
            errors.append(f"{name}: {e}")
    return sorted(items, key=lambda m: (m.get("order", 999), m["title"])), errors


def main(source=ROOT / "blueprints", out=ROOT / "dist"):
    stages = json.loads((ROOT / "stages.json").read_text("utf-8"))
    items, errors = load(Path(source), {s["id"] for s in stages})
    if errors:
        sys.exit("\n".join(errors))
    drawn = {k.split("/")[0] for k in json.loads((ROOT / "site" / "sprites.json").read_text("utf-8"))["sprites"]}
    plain = {e["name"] for m in items for e in entities(decode(m["string"]))} - drawn
    if plain:
        print("::warning::Previews show plain boxes for " + ", ".join(sorted(plain)) + ". Run scripts/make_sprites.py.")
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "site", out)
    (Path(out) / "data.json").write_text(json.dumps({"stages": stages, "blueprints": items}), "utf-8")
    texts = Path(out) / "blueprints"
    texts.mkdir(exist_ok=True)
    for m in items:
        (texts / f"{m['id']}.txt").write_text(m["string"], "utf-8")
    print(f"{len(items)} blueprints written to {out}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
