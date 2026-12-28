#!/usr/bin/env python3
"""Build every blueprint in a headless Factorio and measure it.
Usage: python3 scripts/test_ingame.py <factorio dir> [minutes] [id ...]
DRAIN_FROM=50 leaves the robot chests alone for 50 minutes, to check that a full factory restarts."""
import json, os, re, shutil, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BP = os.path.join(ROOT, "scripts", "parts")
# belts: item, tile, items per second on each lane (left, right); fluids: name, tile; watch: outputs to count
CASES = {
 "robot-factory": dict(belts=[], fluids=[], origin=["assembling-machine-2", 2, 4], drain=True, sink_rates=[False, 15],
    expect={"flying-robot-frame": 10.8, "military-science-pack": 59.5, "piercing-rounds-magazine": 44},
    watch=["construction-robot", "logistic-robot", "roboport", "military-science-pack", "firearm-magazine", "piercing-rounds-magazine", "grenade", "stone-wall", "flying-robot-frame", "electric-engine-unit",
           "engine-unit", "electronic-circuit", "advanced-circuit", "battery", "plastic-bar", "lubricant", "iron-plate", "copper-plate", "steel-plate", "coal", "stone-brick"]),
 "rocket-parts": dict(belts=[], fluids=[], origin=["assembling-machine-2", 2, 4], drain=True, expect={"low-density-structure": 9.9, "processing-unit": 9.9},
    watch=["low-density-structure", "processing-unit", "rocket-silo", "cargo-landing-pad", "space-platform-starter-pack", "space-platform-foundation", "concrete", "electronic-circuit", "advanced-circuit",
           "copper-cable", "electric-engine-unit", "engine-unit", "iron-plate", "copper-plate", "steel-plate", "plastic-bar", "stone-brick", "iron-ore", "sulfuric-acid", "water", "lubricant"]),
 "rocket-fuel-site": dict(belts=[["coal", -3, 0, 1], ["iron-plate", -3, 0, 2]], fluids=[["crude-oil", 38, 23], ["water", 38, 25]], taps=[["lubricant", 38, 7, 100], ["sulfuric-acid", 38, 9, 100]],
    origin=["chemical-plant", 1, 4], sinks=[[-3, 1], [35, 0]], expect={"rocket-fuel": 11, "plastic-bar": 100, "lubricant": 99, "sulfuric-acid": 95},
    watch=["rocket-fuel", "solid-fuel", "plastic-bar", "sulfuric-acid", "lubricant", "petroleum-gas", "light-oil", "heavy-oil", "crude-oil", "water", "coal"]),
 "oil-extension": dict(belts=[], fluids=[["crude-oil", 68, 21], ["water", 67, 19]], taps=[["petroleum-gas", 64, 6, 3100], ["petroleum-gas", 64, 5, 3100], ["petroleum-gas", 64, 4, 3100]], origin=["chemical-plant", 3, 5], sinks=[], expect={"petroleum-gas": 9100},
    watch=["petroleum-gas", "light-oil", "heavy-oil", "crude-oil", "water"]),
 "smelter-column": dict(stack=2, extra=[["transport-belt", 53, 4, 12], ["transport-belt", 53, 15, 12], ["transport-belt", 48, -3, 8], ["underground-belt", 48, -2, 8]],
    belts=[["iron-ore", 53, 4], ["iron-ore", 53, 15], ["coal", 48, -3]], fluids=[], origin=["stone-furnace", 0, 2], sinks=[[0, 5], [0, 16]], expect={"iron-plate": 1780}, watch=["iron-plate", "coal"]),
 "smelter-tile": dict(belts=[["iron-ore", 0, 0, 1], ["coal", 0, 0, 2], ["iron-ore", 0, 10, 1], ["coal", 0, 10, 2],
      ["iron-ore", 0, 11, 1], ["coal", 0, 11, 2], ["iron-ore", 0, 21, 1], ["coal", 0, 21, 2]], fluids=[], origin=["stone-furnace", 0, 2],
    copies=6, stack=2, sinks=[[47, 5], [47, 16]], expect={"iron-plate": 1780}, watch=["iron-plate"]),
 "ammo-starter": dict(belts=[["iron-plate", 0, 0]], fluids=[], origin=["assembling-machine-1", 1, 3], sink=[9, 6], expect={"firearm-magazine": 54}, watch=["firearm-magazine"]),
 "complete-base": dict(belts=[["iron-ore", -17, 4], ["iron-ore", -17, 15], ["copper-ore", -17, 26], ["coal", -14, -3], ["stone", 90, 112]],
    fluids=[["water", 100, 115], ["crude-oil", 102, 115]], origin=["stone-furnace", 0, 2], drain=True, wood=True, stock=29, research=30,
    expect={"automation-science-pack": 58, "logistic-science-pack": 58, "chemical-science-pack": 58, "construction-robot": 5, "logistic-robot": 5},
    watch=["automation-science-pack", "logistic-science-pack", "chemical-science-pack", "construction-robot", "logistic-robot", "roboport", "piercing-rounds-magazine",
           "iron-plate", "copper-plate", "steel-plate", "iron-ore", "copper-ore", "coal", "stone", "water", "crude-oil"]),
 "mall": dict(belts=[["iron-plate", -22, -1], ["copper-plate", -22, 6], ["steel-plate", -22, 8], ["stone", -22, 10], ["coal", -22, 14]], fluids=[], origin=["assembling-machine-1", 1, -3],
    detail=True, wood=True, watch=[], stock=26),
 "science-red-green": dict(belts=[["iron-plate", -15, 9], ["copper-plate", -15, 12]], fluids=[], origin=["assembling-machine-1", 4, 1], sink=[59, 8],
    expect={"automation-science-pack": 59, "logistic-science-pack": 59}, watch=["automation-science-pack", "logistic-science-pack", "iron-gear-wheel", "electronic-circuit", "inserter", "transport-belt", "iron-plate", "copper-plate"]),
 "labs": dict(copies=2, belts=[["automation-science-pack", 0, 0, 1], ["logistic-science-pack", 0, 0, 2], ["chemical-science-pack", 0, 1]], fluids=[], origin=["lab", 1, -11], research=30, watch=[]),
 "science-blue": dict(belts=[["steel-plate", -15, 0], ["iron-plate", -15, 8], ["copper-plate", -15, 14], ["plastic-bar", -15, 20], ["sulfur", -15, 23]], fluids=[],
    origin=["assembling-machine-2", 4, 1], sink=[57, 8], expect={"chemical-science-pack": 58},
    watch=["chemical-science-pack", "engine-unit", "advanced-circuit", "sulfur", "plastic-bar", "electronic-circuit", "copper-cable", "iron-plate", "copper-plate", "steel-plate", "coal", "water", "crude-oil"]),
 "oil-site": dict(belts=[["coal", -3, 0], ["iron-plate", 21, 0, 1], ["copper-plate", 21, 0, 2]], fluids=[["crude-oil", 23, 23], ["water", 23, 25]], taps=[["lubricant", 24, 7, 165]],
    origin=["chemical-plant", 1, 4], sinks=[[-3, 1], [21, 1]], expect={"plastic-bar": 105, "sulfur": 34},
    watch=["plastic-bar", "sulfur", "battery", "lubricant", "petroleum-gas", "light-oil", "heavy-oil", "crude-oil", "water", "coal", "iron-plate"]),
 "science-purple-yellow": dict(modules=True, belts=[["iron-ore", x, 2] for x in (14, 15, 25, 26, 40, 41, 59, 60, 78, 79)] + [["copper-ore", x, 2] for x in (93, 94, 104, 105, 115, 116, 127, 128)]
    + [["coal", 2, 11], ["coal", 121, 2], ["stone", 2, 21], ["stone", 3, 22]], fluids=[["lubricant", 50, 117], ["sulfuric-acid", 76, 117], ["petroleum-gas", 108, 117]],
    origin=["assembling-machine-2", 0, 0], sinks=[[57, 115]], expect={"production-science-pack": 45, "utility-science-pack": 45},
    watch=["production-science-pack", "utility-science-pack", "rail", "iron-stick", "electric-furnace", "productivity-module", "electronic-circuit", "advanced-circuit", "processing-unit", "copper-cable", "low-density-structure",
           "battery", "flying-robot-frame", "electric-engine-unit", "engine-unit", "pipe", "iron-gear-wheel", "plastic-bar", "steel-plate", "stone-brick", "stone", "iron-plate", "copper-plate", "iron-ore", "copper-ore", "coal",
           "sulfuric-acid", "lubricant", "petroleum-gas"]),
 "defence-wall": dict(copies=3, belts=[["firearm-magazine", 0, 7]], fluids=[], origin=["gun-turret", 1, 4], watch=[]),
}
CASES["oil-site-advanced"] = {**CASES["oil-site"], "expect": {"plastic-bar": 202, "sulfur": 74, "battery": 21, "lubricant": 160}}
PORTS = json.load(open(os.path.join(ROOT, "scripts", "ports.json")))
SIZE_EVEN = {"stone-furnace": 1, "gun-turret": 1}  # centre offset of 2x2 entities
LUA = r'''
local CASES = helpers.json_to_table([==[@CASES@]==])
local minutes = @MIN@
local function name(e) return e.name end
script.on_init(function()
  storage.runs = {}
  game.forces.player.enable_all_recipes()
  for id, c in pairs(CASES) do
    local s = game.create_surface("t-" .. id, {width=400, height=400, default_enable_all_autoplace_controls=false,
      autoplace_settings={entity={treat_missing_as_default=false}, decorative={treat_missing_as_default=false}, tile={treat_missing_as_default=false}}})
    s.generate_with_lab_tiles = true
    s.request_to_generate_chunks({0,0}, 6); s.force_generate_chunk_requests(); s.always_day = true
    local inv = game.create_inventory(1)
    inv.insert("blueprint")
    local r = inv[1].import_stack(c.string)
    log("RESULT " .. id .. " import=" .. r .. " entities=" .. inv[1].get_blueprint_entity_count())
    local ghosts = {}
    for k = 0, (c.copies or 1) * (c.stack or 1) - 1 do  -- repeat along x (copies) and y (stack), like dragging a tileable blueprint
      local cx, cy = k % (c.copies or 1), math.floor(k / (c.copies or 1))
      for _, g in pairs(inv[1].build_blueprint{surface=s, force="player", position={cx * (c.step or 0), cy * (c.stepy or 0)}, build_mode=defines.build_mode.forced}) do
        ghosts[#ghosts+1] = g
        if g.valid then g.silent_revive() end
      end
    end
    local fails = 0
    for pass = 1, 2 do
      for _, g in pairs(ghosts) do if g.valid then g.silent_revive() end end
    end
    if c.modules then  -- the requested modules, which robots would bring
      for _, p in pairs(s.find_entities_filtered{name="item-request-proxy"}) do
        for _, q in pairs(p.insert_plan) do
          for _ = 1, #(q.items.in_inventory or {}) do p.proxy_target.get_module_inventory().insert{name=q.id.name} end
        end
        p.destroy()
      end
    end
    if @SHAPES@ then  -- true belt shapes, to compare with a drawing
      for _, e in pairs(s.find_entities_filtered{type="transport-belt"}) do
        if e.belt_shape ~= "straight" then log(string.format("RESULT %s CURVE %.1f %.1f %s %d", id, e.position.x, e.position.y, e.belt_shape, e.direction)) end
      end
    end
    for _, g in pairs(s.find_entities_filtered{name="entity-ghost"}) do fails = fails + 1; log("RESULT " .. id .. " GHOST LEFT " .. g.ghost_name) end
    -- offset between generator tiles and the map
    local o = c.origin; local best
    for _, e in pairs(s.find_entities_filtered{name = c.anchor}) do
      if not best or e.position.y < best.y or (e.position.y == best.y and e.position.x < best.x) then best = e.position end
    end
    local dx, dy = best.x - c.ax, best.y - c.ay
    for _, x in pairs(c.extra or {}) do  -- belts around the blueprint that the player lays
      s.create_entity{name=x[1], position={x[2]+.5+dx, x[3]+.5+dy}, direction=x[4], force="player", type=x[1] == "underground-belt" and "input" or nil}
    end
    local run = {id=id, s=s, belts={}, dx=dx, dy=dy, last={}, built=#ghosts}
    for _, b in pairs(c.belts) do
      local e = s.find_entities_filtered{type="transport-belt", position={b[2]+.5+dx, b[3]+.5+dy}}[1]
      if e then table.insert(run.belts, {e, b[1], b[4]}) else log("RESULT " .. id .. " no belt for " .. b[1]) end
    end
    for _, f in pairs(c.fluids) do
      local p = s.create_entity{name="infinity-pipe", position={f[2]+.5+dx, f[3]+.5+dy}, force="player"}
      p.set_infinity_pipe_filter{name=f[1], percentage=1, mode="at-least"}
    end
    run.taps = {}
    for _, f in pairs(c.taps or {}) do  -- a steady outside user of a fluid, amount per minute
      run.taps[#run.taps+1] = {s.create_entity{name="pipe", position={f[2]+.5+dx, f[3]+.5+dy}, force="player"}, f[1], f[4]}
    end
    run.sinks = {}
    for _, k in pairs(c.sinks or {c.sink}) do
      run.sinks[#run.sinks+1] = s.find_entities_filtered{type="transport-belt", position={k[1]+.5+dx, k[2]+.5+dy}}[1]
    end
    local nets, n = {}, 0
    for _, e in pairs(s.find_entities_filtered{type="electric-pole"}) do
      if not nets[e.electric_network_id] then nets[e.electric_network_id] = true; n = n + 1 end
    end
    if n > 1 then log("RESULT " .. id .. " POWER SPLIT into " .. n .. " networks") end
    if c.wood then  -- the small pole assembler takes wood from the chest west of it
      for _, m in pairs(s.find_entities_filtered{type="assembling-machine"}) do
        if m.get_recipe() and m.get_recipe().name == "small-electric-pole" then
          local w = s.find_entities_filtered{type="container", area={{m.position.x - 4, m.position.y - 1.5}, {m.position.x - 3, m.position.y - .5}}}[1]
          if not w then w = s.find_entities_filtered{type="container", area={{m.position.x + 3, m.position.y - 1.5}, {m.position.x + 4, m.position.y - .5}}}[1] end
          w.insert{name="wood", count=200}
        end
      end
    end
    -- free power, joined by one wire
    local pole = s.find_entities_filtered{type="electric-pole"}[1]
    if pole then
      local p2 = s.create_entity{name="electric-energy-interface", position={-100, -100}, force="player"}
      p2.power_production = 1e7; p2.electric_buffer_size = 1e10; p2.energy = 1e10
      local sub = s.create_entity{name="substation", position={-97, -100}, force="player"}
      sub.get_wire_connector(defines.wire_connector_id.pole_copper, true).connect_to(
        pole.get_wire_connector(defines.wire_connector_id.pole_copper, true), false, defines.wire_origin.script)
    end
    storage.runs[id] = run
  end
end)
script.on_event(defines.events.on_tick, function(ev)
  for id, r in pairs(storage.runs) do
    for _, b in pairs(r.belts) do
      for l = b[3] or 1, b[3] or 2 do local t = b[1].get_transport_line(l); if t.can_insert_at_back() then t.insert_at_back({name=b[2]}, 1) end end
    end
    for n, k in pairs(r.sinks) do
      local rate = CASES[id].sink_rates and CASES[id].sink_rates[n]   -- items per minute this exit takes, or everything
      if not rate then k.get_transport_line(1).clear(); k.get_transport_line(2).clear()
      elseif ev.tick % math.floor(3600 / rate) == 0 then
        for l = 1, 2 do local t = k.get_transport_line(l); if #t > 0 then t.remove_item({name=t[1].name, count=1}); break end end
      end
    end
    if ev.tick % 60 == 0 then for _, t in pairs(r.taps) do t[1].remove_fluid(1, t[3] / 60) end end
    local c = CASES[id]
    if c.research and ev.tick % (60 * c.research) == 0 then  -- every lab uses one pack of each colour, as real research would
      for _, e in pairs(r.s.find_entities_filtered{type="lab"}) do
        local inv, ok = e.get_inventory(defines.inventory.lab_input), true
        for _, n in pairs{"automation-science-pack", "logistic-science-pack", "chemical-science-pack"} do ok = ok and inv.get_item_count(n) > 0 end
        if ok then
          for _, n in pairs{"automation-science-pack", "logistic-science-pack", "chemical-science-pack"} do inv.remove{name=n, count=1} end
          r.used = (r.used or 0) + 1
        end
      end
    end
    if c.drain and ev.tick % 60 == 0 then
      for _, ch in pairs(r.s.find_entities_filtered{name="passive-provider-chest"}) do
        local inv = ch.get_inventory(defines.inventory.chest)
        for _, n in pairs{"construction-robot", "logistic-robot"} do
          local k = inv.get_item_count(n)
          if @DRAIN@ and k > 0 then inv.remove{name=n, count=k} end
        end
      end
    end
    if ev.tick > 0 and ev.tick % (3600*10) == 0 then
      local st = game.forces.player.get_item_production_statistics(r.s)
      local fs = game.forces.player.get_fluid_production_statistics(r.s)
      local t = {}
      for _, w in pairs(c.watch) do
        local st = prototypes.fluid[w] and fs or st
        local now = {st.get_input_count(w), st.get_output_count(w)}
        local l = r.last[w] or {0,0}
        t[#t+1] = string.format("%s +%.1f -%.1f", w, (now[1]-l[1])/10, (now[2]-l[2])/10)
        r.last[w] = now
      end
      if c.research then log("RESULT " .. id .. " researched in total " .. (r.used or 0)) end
      log("RESULT " .. id .. " min " .. ev.tick/3600 .. " per_min: " .. table.concat(t, " | "))
    end
    if ev.tick == minutes*3600 - 60 then
      local names = {}
      for k, v in pairs(defines.entity_status) do names[v] = k end
      for _, e in pairs(r.s.find_entities_filtered{type={"assembling-machine","furnace","ammo-turret"}}) do
        local st = names[e.status] or "?"
        if c.drain or c.detail then
          local fl = {}
          for i = 1, e.fluids_count do local f = e.get_fluid(i); fl[#fl+1] = f and (f.name .. ":" .. math.floor(f.amount)) or "-" end
          if st == "item_ingredient_shortage" and e.get_recipe() then
            for _, g in pairs(e.get_recipe().ingredients) do if g.type == "item" and e.get_item_count(g.name) < g.amount then fl[#fl+1] = "lacks " .. g.name end end
          end
          log(string.format("RESULT %s @%d,%d %s %s made=%d %s", id, e.position.x-r.dx, e.position.y-r.dy, e.get_recipe() and e.get_recipe().name or e.name, st, e.products_finished, table.concat(fl, " ")))
        else r.sum = r.sum or {}; r.sum[e.name .. " " .. st] = (r.sum[e.name .. " " .. st] or 0) + 1 end
      end
      if r.sum then log("RESULT " .. id .. " " .. serpent.line(r.sum)) end
      for _, e in pairs(r.s.find_entities_filtered{type="ammo-turret"}) do log("RESULT " .. id .. " turret ammo " .. e.get_inventory(defines.inventory.turret_ammo).get_item_count()) end
      if c.stock then
        local have, kinds = {}, 0
        for _, ch in pairs(r.s.find_entities_filtered{type={"container", "logistic-container"}}) do
          for _, it in pairs(ch.get_inventory(defines.inventory.chest).get_contents()) do
            if it.name ~= "wood" then
              if not have[it.name] then kinds = kinds + 1 end
              have[it.name] = (have[it.name] or 0) + it.count
            end
          end
        end
        log("RESULT " .. id .. " STOCK " .. kinds .. " kinds " .. serpent.line(have))
        if kinds < c.stock then log("RESULT " .. id .. " STOCK MISSING") end
      end
      for _, e in pairs(r.s.find_entities_filtered{type="lab"}) do
        local inv = e.get_inventory(defines.inventory.lab_input)
        for _, n in pairs{"automation-science-pack", "logistic-science-pack", "chemical-science-pack"} do
          if inv.get_item_count(n) == 0 then log("RESULT " .. id .. " LAB MISSING " .. n) end
        end
      end
      for _, e in pairs(r.s.find_entities_filtered{type="inserter"}) do if e.status == defines.entity_status.no_power or not e.is_connected_to_electric_network() then log("RESULT " .. id .. " UNPOWERED") end end
    end
  end
end)
'''


def main():
    game, minutes = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 60
    ids = sys.argv[3:] or list(CASES)
    cases = {}
    for i in ids:
        c = dict(CASES[i]); c.update(PORTS.get(i, {})); c["string"] = open(os.path.join(BP, i + ".txt")).read().strip()
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import base64, zlib
        bp = json.loads(zlib.decompress(base64.b64decode(c["string"][1:])))["blueprint"]
        ents = bp["entities"]
        if c.get("stack"): c["stepy"] = bp["snap-to-grid"]["y"]
        if c.get("copies"): c["step"] = bp["snap-to-grid"]["x"]
        c["anchor"] = c["origin"][0] if c["origin"][0] in {e["name"] for e in ents} else "assembling-machine-2"
        a = min((e["position"]["y"], e["position"]["x"]) for e in ents if e["name"] == c["anchor"])
        c["ay"], c["ax"] = a
        if "snap-to-grid" in bp:  # positions are shifted to the grid, so use the known anchor tile
            c["ax"], c["ay"] = c["origin"][1] + (SIZE_EVEN.get(c["anchor"], .5)), c["origin"][2] + SIZE_EVEN.get(c["anchor"], .5)
        cases[i] = c
    d = tempfile.mkdtemp(prefix="factorio-test-")
    mod = os.path.join(d, "mods", "bptest"); os.makedirs(mod)
    json.dump({"name": "bptest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(LUA.replace("@CASES@", json.dumps(cases)).replace("@SHAPES@", "true" if os.environ.get("SHAPES") else "false").replace("@MIN@", str(minutes)).replace("@DRAIN@", "ev.tick > 3600 * " + os.environ.get("DRAIN_FROM", "0")))
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    out = subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout
    out += subprocess.run(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(minutes * 3600 + 1)], capture_output=True, text=True).stdout
    seen = [re.sub(r".*RESULT ", "", l) for l in out.splitlines() if "RESULT" in l]
    print("\n".join(seen) if seen else out[-3000:])
    for l in out.splitlines():
        if "Error" in l or "error" in l: print(l)
    shutil.rmtree(d)
    # a blueprint counts as tested when it is fully built, powered, and its last 10 minutes reach the expected rates
    path = os.path.join(ROOT, "scripts", "tested.json")
    done = json.load(open(path)) if os.path.exists(path) else {}
    for i, c in cases.items():
        mine = [l for l in seen if l.startswith(i + " ")]
        ok = any("import=0" in l for l in mine) and not any("GHOST LEFT" in l or "UNPOWERED" in l or "POWER SPLIT" in l or "no belt" in l or "LAB MISSING" in l or "STOCK MISSING" in l for l in mine)
        last = ([l for l in mine if "per_min" in l] or [""])[-1]
        for item, rate in c.get("expect", {}).items():
            m = re.search(rf"[ :]{item} \+([\d.]+)", last)
            ok = ok and bool(m) and float(m[1]) >= rate
        print(i, "PASS" if ok else "FAIL")
        done.pop(i, None)
        if ok: done[i] = c["string"]
    json.dump(done, open(path, "w"), indent=1)


main()
