#!/usr/bin/env python3
"""Write site/calculator.json from a Factorio install (the free headless server is enough).

Run `factorio --dump-data` with Space Age enabled, then:
    python3 tools/extract_game_data.py <factorio folder>
"""
import configparser, json, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNITS = {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}
MACHINES = ("assembling-machine", "furnace", "rocket-silo", "mining-drill")
MODULE_EFFECTS = ("speed", "productivity", "consumption", "quality")
# Ticks from one launch until the silo takes its next rocket, by silo quality. Measured in the game, because it follows the silo's animations.
LAUNCH_TICKS = {"normal": 1617, "uncommon": 1426, "rare": 1304, "epic": 1217, "legendary": 1097}
TOWER_PLOTS = 48  # 7 x 7 plots around the tower, less the tower itself


def watts(text):
    n, unit = re.fullmatch(r"([\d.]+)([kMG]?)[WJ]", text).groups()
    return float(n) * UNITS[unit]


def locale(data):
    names = {}
    for mod in ("core", "base", "quality", "recycler", "elevated-rails", "space-age"):
        for f in (data / mod / "locale/en").glob("*.cfg"):
            c = configparser.RawConfigParser(delimiters="=", strict=False, comment_prefixes=(";", "#"),
                                             allow_no_value=True, interpolation=None)
            c.optionxform = str
            c.read_string("[_top]\n" + f.read_text("utf-8-sig"))
            for s in c.sections():
                names.setdefault(s, {}).update(c[s])
    return names


def expected(p):
    """Average yield of one product. The part that productivity does not multiply comes second."""
    n = p.get("amount", (p.get("amount_min", 0) + p.get("amount_max", 0)) / 2) + p.get("extra_count_fraction", 0)
    chance = p.get("independent_probability", p.get("probability", 1))
    if "shared_probability" in p:
        chance *= p["shared_probability"]["max"] - p["shared_probability"]["min"]
    return [p["name"], round(n * chance, 9), round(min(p.get("ignored_by_productivity", 0), n) * chance, 9)]


def main(game):
    raw = json.loads((game / "script-output/data-raw-dump.json").read_text("utf-8"))
    text = locale(game / "data")
    items = {n: x for group in raw.values() for n, x in group.items() if isinstance(x, dict) and "stack_size" in x}

    def label(section, n, fallback=None):
        t = text.get(section, {}).get(n)
        if t and "__" not in t:
            return t
        return fallback or n.replace("-", " ").capitalize()

    def item_label(n):
        if n in raw["fluid"]:
            return label("fluid-name", n)
        place = items[n].get("place_result")
        if n.endswith("-barrel"):
            return label("fluid-name", n[:-7]) + " barrel"
        for section, key in (("item-name", n), ("entity-name", place), ("equipment-name", n), ("tile-name", n)):
            if key and key in text.get(section, {}):
                return label(section, key)
        return label("item-name", n)

    machines, recipes = {}, {}

    def condition(r):
        return {c["property"]: [c.get("min"), c.get("max")] for c in r.get("surface_conditions") or []}

    def machine(kind, n, m, categories, speed):
        src = m["energy_source"]
        electric = src["type"] == "electric"
        power = watts(m["energy_usage"])
        allowed = m.get("allowed_effects", list(MODULE_EFFECTS))
        machines[n] = {
            "name": label("entity-name", n), "kind": kind, "categories": categories, "speed": speed,
            "power": power, "drain": (watts(src["drain"]) if "drain" in src else power / 30) if electric else 0,
            "energy": src["type"], "slots": m.get("module_slots", 0),
            "effects": [e for e in MODULE_EFFECTS if e in allowed],
            "beacons": (m.get("effect_receiver") or {}).get("uses_beacon_effects", True) and bool(allowed),
            "productivity": ((m.get("effect_receiver") or {}).get("base_effect") or {}).get("productivity", 0)}
        box = m["collision_box"]
        machines[n]["size"] = [math.ceil(b - a) for a, b in zip(*box)]
        # Fluid connections of the building facing north: x, y and side (0 north, 4 east, 8 south, 12 west).
        ports = {"input": [], "output": []}
        for f in m.get("fluid_boxes") or []:
            p = f["pipe_connections"][0]
            ports[f["production_type"]].append([*p["position"], p["direction"]])
        if ports["input"] or ports["output"]:
            machines[n]["ports"] = ports
        if condition(m):
            machines[n]["where"] = condition(m)
        if src["type"] == "burner":
            machines[n]["fuel"] = src["fuel_categories"]

    for group in MACHINES:
        for n, m in raw[group].items():
            if m.get("hidden"):
                continue
            if group == "mining-drill":
                machine("mining", n, m, ["mining-" + c for c in m["resource_categories"]], m["mining_speed"])
            else:
                machine("crafting", n, m, m["crafting_categories"], m.get("crafting_speed", 1))
    pump = raw["offshore-pump"]["offshore-pump"]
    machines["offshore-pump"] = {"name": label("entity-name", "offshore-pump"), "kind": "mining", "categories": ["pumping"],
                                 "speed": 1, "power": 0, "drain": 0, "energy": "void", "slots": 0, "effects": [],
                                 "beacons": False, "productivity": 0}
    tower = raw["agricultural-tower"]["agricultural-tower"]
    machine("mining", "agricultural-tower", {**tower, "module_slots": 0, "allowed_effects": []}, ["farming"], 1)
    boiler = raw["boiler"]["boiler"]
    machine("crafting", "boiler", {**boiler, "energy_usage": boiler["energy_consumption"], "allowed_effects": []}, ["boiling"], 1)

    unlock = {e["recipe"]: t for t, x in raw["technology"].items() for e in x.get("effects") or [] if e["type"] == "unlock-recipe"}
    for n, r in raw["recipe"].items():
        if r.get("parameter") or not r.get("results") or (r.get("hidden") and n != "biter-egg"):
            continue
        if n.startswith("empty-") and n.endswith("-barrel"):
            continue
        out = [expected(p) for p in r["results"]]
        name = label("recipe-name", n, item_label(n) if n in items or n in raw["fluid"] else None)
        recipes[n] = {"name": name, "categories": r.get("categories", ["crafting"]), "time": r.get("energy_required", 0.5),
                      "in": [[i["name"], i["amount"]] for i in r.get("ingredients") or []], "out": out,
                      "productivity": bool(r.get("allow_productivity")), "quality": r.get("allow_quality", True), "tech": unlock.get(n), "where": condition(r)}

        # Which fluid connection a recipe uses, where it does not simply take them in order.
        boxes = {i["name"]: i["fluidbox_index"] - 1 for i in (r.get("ingredients") or []) + r["results"] if "fluidbox_index" in i}
        if boxes:
            recipes[n]["boxes"] = boxes

    def source(n, categories, time, ins, out, title, extra=None):
        recipes[n] = {"name": title, "categories": categories, "time": time, "in": ins, "out": out,
                      "productivity": True, "quality": True, "tech": None, "where": {}, "raw": True, **(extra or {})}

    for n, r in raw["resource"].items():
        m = r["minable"]
        out = [expected(p) for p in m["results"]] if "results" in m else [[m["result"], m.get("count", 1), 0]]
        # The engine charges the fluid once per ten mining operations.
        ins = [[m["required_fluid"], m["fluid_amount"] / 10]] if "required_fluid" in m else []
        source("mine-" + n, ["mining-" + r.get("category", "basic-solid")], m["mining_time"], ins, out,
               ("Pump " if r.get("category") == "basic-fluid" else "Mine ") + label("entity-name", n).lower())
    for fluid in sorted({t["fluid"] for t in raw["tile"].values() if t.get("fluid")}):
        source("pump-" + fluid, ["pumping"], 1, [], [[fluid, pump["pumping_speed"] * 60, 0]], "Offshore pump: " + label("fluid-name", fluid).lower())
    for seed, x in items.items():
        if x.get("plant_result"):
            plant = raw["plant"][x["plant_result"]]
            source("farm-" + x["plant_result"], ["farming"], plant["growth_ticks"] / 60 / TOWER_PLOTS, [[seed, 1]],
                   [expected(p) for p in plant["minable"]["results"]], "Farm " + label("entity-name", x["plant_result"]).lower(),
                   {"where": condition(plant)})
    # A chest full of something that turns into something else, such as bacteria into ore on Gleba.
    machines["steel-chest"] = {**machines["offshore-pump"], "name": label("entity-name", "steel-chest"), "categories": ["spoiling"], "always": True}
    for n, x in items.items():
        if x.get("spoil_result") in items and not x.get("hidden"):
            slots = raw["container"]["steel-chest"]["inventory_size"]
            recipes["spoil-" + n] = {"name": "Let " + item_label(n).lower() + " spoil", "categories": ["spoiling"], "time": round(x["spoil_ticks"] / 60 / slots / x["stack_size"], 6),
                                     "in": [[n, 1]], "out": [[x["spoil_result"], 1, 0]], "productivity": False, "quality": False, "tech": None, "where": {}}
    steam, water = raw["fluid"]["steam"], raw["fluid"]["water"]
    joules = (boiler["target_temperature"] - water["default_temperature"]) * watts(water["heat_capacity"])
    rate = watts(boiler["energy_consumption"]) / joules
    ratio = watts(water["heat_capacity"]) / watts(steam["heat_capacity"])
    source("boil-water", ["boiling"], 1, [["water", rate]], [["steam", rate * ratio, 0]], "Boil water", {"raw": False})

    used = {i[0] for r in recipes.values() for i in r["in"] + r["out"]}
    for n in sorted(used):
        r = raw["recipe"].get(n + "-recycling")
        if r and r.get("results") and r.get("categories") == ["recycling"]:
            recipes["recycle-" + n] = {"name": "Recycle " + item_label(n).lower(), "categories": ["recycling"], "time": r.get("energy_required", 0.5),
                                       "in": [[n, 1]], "out": [expected(p) for p in r["results"]], "productivity": False, "quality": True,
                                       "tech": None, "where": {}, "recycle": True}
    fuels = {n: x for n, x in items.items() if x.get("fuel_value") and n in used}
    techs = {r["tech"] for r in recipes.values() if r["tech"]}

    def bare(n):
        return re.sub(r"-\d+$", "", n)

    beacon = raw["beacon"]["beacon"]

    def surface(properties):
        return {k: properties.get(k, d["default_value"]) for k, d in raw["surface-property"].items()}

    def found(p):
        """Mines and pumps that the map of a planet has a place for."""
        auto = p["map_gen_settings"]["autoplace_settings"]
        fluids = {raw["tile"][t].get("fluid") for t in auto["tile"]["settings"]}
        return sorted(r for r in recipes if r[:5] == "mine-" and r[5:] in auto["entity"]["settings"] or r[:5] == "pump-" and r[5:] in fluids)

    planets = {n: {"name": label("space-location-name", n), "surface": surface(p.get("surface_properties", {})), "raw": found(p)}
               for n, p in raw["planet"].items()}
    planets["space-platform"] = {"name": "Space platform", "surface": surface(raw["surface"]["space-platform"]["surface_properties"]), "raw": []}

    def place(n):
        """Where the game's own menus put an item: group, then the sorting keys."""
        x = raw["fluid"].get(n) or items[n]
        sub = raw["item-subgroup"][x.get("subgroup", "fluid" if n in raw["fluid"] else "other")]
        return sub["group"], (raw["item-group"][sub["group"]].get("order", ""), sub.get("order", ""), sub["name"], x.get("order", ""), n)

    shown = sorted(used, key=lambda n: place(n)[1])
    groups = list(dict.fromkeys(place(n)[0] for n in shown))
    result = {
        "version": json.loads((game / "data/base/info.json").read_text())["version"],
        "groups": [label("item-group-name", g) for g in groups],
        "items": {n: {"name": item_label(n), "group": groups.index(place(n)[0]), **({"fluid": True} if n in raw["fluid"] else {}),
                      **({"fuel": [fuels[n]["fuel_categories"][0], watts(fuels[n]["fuel_value"])]} if n in fuels else {})}
                  for n in shown},
        "silo": {"parts": raw["rocket-silo"]["rocket-silo"]["rocket_parts_required"], "ticks": LAUNCH_TICKS},
        "machines": machines, "recipes": recipes,
        "techs": {n: label("technology-name", n, label("technology-name", bare(n))) + (" " + n.rsplit("-", 1)[1] if bare(n) != n else "") for n in sorted(techs)},
        "modules": {n: {"name": item_label(n), "kind": m["category"], "tier": m["tier"],
                        **{e: m["effect"].get(e, 0) for e in MODULE_EFFECTS}}
                    for n, m in raw["module"].items()},
        "qualities": {n: {"name": label("quality-name", n), "level": q["level"], "beacon_power": q.get("beacon_power_usage_multiplier", 1)} for n, q in raw["quality"].items() if not q.get("hidden")},
        "beacon": {"efficiency": beacon["distribution_effectivity"], "per_level": beacon["distribution_effectivity_bonus_per_quality_level"], "slots": beacon["module_slots"], "power": watts(beacon["energy_usage"]), "profile": [round(p, 4) for p in beacon["profile"]]},
        "belts": {n: {"name": item_label(n), "rate": round(b["speed"] * 480, 3), "under": raw["underground-belt"][b["related_underground_belt"]]["max_distance"]} for n, b in raw["transport-belt"].items()},
        "bonuses": {n: {"name": label("technology-name", n), "recipes": {e["recipe"]: e["change"] for e in t["effects"]}}
                    for n, t in raw["technology"].items()
                    if t.get("effects") and all(e["type"] == "change-recipe-productivity" for e in t["effects"])},
        "planets": planets,
    }
    out = ROOT / "site/calculator.json"
    out.write_text(json.dumps(result, separators=(",", ":"), ensure_ascii=False) + "\n", "utf-8")
    print(f"{len(recipes)} recipes, {len(machines)} buildings, {len(result['items'])} items, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
