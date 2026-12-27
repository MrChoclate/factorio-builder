#!/usr/bin/env python3
"""Build a planet base on its own planet in a headless Factorio and measure it.
Usage: python3 scripts/test_planets.py <factorio dir> [minutes] [id ...]   DETAIL=1 lists every machine at the end."""
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
from test_space import factorio
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# belts: item, tile, lane (none = both); fluids: name, pipe end tile, direction out; sinks: belt end tiles
CASES = {
    "vulcanus-base": dict(planet="vulcanus", nets=2, bots=60, anchor="roboport", expect={"metallurgic-science-pack": 58},
        belts=[["tungsten-ore", -3, 4, 1], ["coal", -3, 4, 2], ["calcite", -4, 23]], sinks=[[-4, 22]],
        fluids=[["sulfuric-acid", -3, -4, 12], ["lava", -3, 25, 12], ["sulfuric-acid", 24, 28, 8]],
        watch=["metallurgic-science-pack", "tungsten-carbide", "tungsten-plate", "carbon", "tungsten-ore", "coal", "calcite", "stone", "sulfuric-acid", "lava"]),
    "fulgora-base": dict(planet="fulgora", nets=2, bots=30, anchor="roboport", expect={"electromagnetic-science-pack": 13},
        belts=[["scrap", -7, 6]], fluids=[["heavy-oil", -8, 18, 12]],
        start=[["chemical-plant", "ice", 50, "ice-melting"], ["boiler", "solid-fuel", 20]],
        watch=["electromagnetic-science-pack", "scrap", "holmium-ore", "holmium-plate", "supercapacitor", "accumulator", "superconductor", "solid-fuel", "ice", "water", "holmium-solution", "electrolyte"]),
    "gleba-base": dict(planet="gleba", bots=20, anchor="roboport", expect={"agricultural-science-pack": 58},
        belts=[["yumako", -9, -3, 1], ["jellynut", -9, -3, 2]], fluids=[["water", -3, 7, 12]],
        start=[["biochamber", "nutrients", 10], ["biochamber", "pentapod-egg", 2, "pentapod-egg"], ["heating-tower", "rocket-fuel", 20]],
        watch=["agricultural-science-pack", "yumako", "jellynut", "yumako-mash", "jelly", "bioflux", "nutrients", "pentapod-egg", "spoilage", "yumako-seed"]),
    "aquilo-base": dict(planet="aquilo", nets=2, bots=250, anchor="roboport", expect={"cryogenic-science-pack": 50},
        fluids=[["ammoniacal-solution", 30, -3, 0], ["crude-oil", 64, 27, 8], ["lithium-brine", 0, 27, 12], ["fluorine", 25, 27, 8]],
        start=[["heating-tower", "rocket-fuel", 60, 1], ["heating-tower", "rocket-fuel", 140, 2], ["chemical-plant", "ice", 50, "ice-melting"], ["requester-chest", "ice", 350, [71, 19]]], supply=["holmium-plate"], research=["worker-robots-speed-3", "worker-robots-speed-4", "worker-robots-storage-2"],
        watch=["cryogenic-science-pack", "ice", "lithium", "lithium-plate", "holmium-plate", "solid-fuel", "ammonia", "fluoroketone-hot", "fluoroketone-cold", "water", "crude-oil"]),
}
LUA = r'''
local C, STR, ID = helpers.json_to_table([==[@CASE@]==]), "@STR@", "@ID@"
local names = {}; for k, v in pairs(defines.entity_status) do names[v] = k end
local V = {[0]={0, -1}, [4]={1, 0}, [8]={0, 1}, [12]={-1, 0}}
script.on_init(function()
  local f = game.forces.player
  f.enable_all_recipes()
  -- robot research that only needs red, green and blue science
  for _, n in pairs{"worker-robots-speed-1", "worker-robots-speed-2", "worker-robots-storage-1", "inserter-capacity-bonus-1", "inserter-capacity-bonus-2"} do f.technologies[n].researched = true end
  for _, n in pairs(C.research or {}) do f.technologies[n].researched = true end
  local pl = game.planets[C.planet]
  local s = pl.surface or pl.create_surface()
  s.request_to_generate_chunks({0, 0}, 5); s.force_generate_chunk_requests()
  for _, e in pairs(s.find_entities()) do if e.valid then e.destroy() end end
  local t = {}
  for x = -80, 80 do for y = -80, 80 do t[#t+1] = {name=C.floor or "concrete", position={x, y}} end end
  s.set_tiles(t)
  for _, e in pairs(s.find_entities()) do if e.valid then e.destroy() end end
  s.destroy_decoratives{}
  local inv = game.create_inventory(1); inv.insert("blueprint")
  log("RESULT " .. ID .. " import " .. inv[1].import_stack(STR))
  if C.setup_floor then end
  local gs = inv[1].build_blueprint{surface=s, force=f, position={0, 0}, build_mode=defines.build_mode.forced}
  for pass = 1, 60 do local n = 0; for _, g in pairs(s.find_entities_filtered{name="tile-ghost"}) do g.revive(); n = n + 1 end if n == 0 then break end end
  for pass = 1, 3 do for _, g in pairs(s.find_entities_filtered{name="entity-ghost"}) do g.revive() end end
  -- the modules the robots would bring
  for _, g in pairs(s.find_entities_filtered{name="item-request-proxy"}) do local m, q = g.proxy_target.get_module_inventory(), g.item_requests; for _, i in pairs(q) do m.insert{name=i.name, count=i.count} end g.destroy() end
  local left = {}; for _, g in pairs(s.find_entities_filtered{name="entity-ghost"}) do left[g.ghost_name] = (left[g.ghost_name] or 0) + 1 end
  if next(left) then log("RESULT " .. ID .. " GHOST LEFT " .. serpent.line(left)) end
  local best
  for _, e in pairs(s.find_entities_filtered{name=C.anchor}) do if not best or e.position.y < best.y or (e.position.y == best.y and e.position.x < best.x) then best = e.position end end
  local dx, dy = best.x - C.ax, best.y - C.ay
  local r = {s=s, belts={}, sinks={}, dx=dx, dy=dy, last={}}
  for _, b in pairs(C.belts or {}) do
    local e = s.find_entities_filtered{type="transport-belt", position={b[2]+.5+dx, b[3]+.5+dy}}[1]
    if e then table.insert(r.belts, {e, b[1], b[4]}) else log("RESULT " .. ID .. " no belt for " .. b[1]) end
  end
  for _, k in pairs(C.sinks or {}) do r.sinks[#r.sinks+1] = s.find_entities_filtered{type="transport-belt", position={k[1]+.5+dx, k[2]+.5+dy}}[1] end
  for _, q in pairs(C.fluids or {}) do
    local v = V[q[4]]
    local p = s.create_entity{name="infinity-pipe", position={q[2]+.5+v[1]+dx, q[3]+.5+v[2]+dy}, force=f}
    p.set_infinity_pipe_filter{name=q[1], percentage=1, mode="at-least"}
  end
  -- things that other planets send: a full chest near the first roboport
  for i, n in pairs(C.supply or {}) do local c = s.create_entity{name="passive-provider-chest", position={best.x + 10 + i, dy - 6}, force=f}; c.insert{name=n, count=4800} end
  for _, q in pairs(s.find_entities_filtered{name="roboport"}) do q.insert{name="logistic-robot", count=math.floor(C.bots / s.count_entities_filtered{name="roboport"})} end
  for n, k in pairs(C.stock or {}) do s.find_entities_filtered{name="storage-chest"}[1].insert{name=n, count=k} end
  local nets, n = {}, 0
  for _, e in pairs(s.find_entities_filtered{type="electric-pole"}) do if not nets[e.electric_network_id] then nets[e.electric_network_id] = true; n = n + 1 end end
  if n > (C.nets or 1) then log("RESULT " .. ID .. " POWER SPLIT " .. n) end
  if C.power then
    local pole = s.find_entities_filtered{type="electric-pole"}[1]
    local p2 = s.create_entity{name="electric-energy-interface", position={-60, -60}, force=f}
    p2.power_production = 1e7; p2.electric_buffer_size = 1e10; p2.energy = 1e10
    local sub = s.create_entity{name="substation", position={-57, -60}, force=f}
    sub.get_wire_connector(defines.wire_connector_id.pole_copper, true).connect_to(pole.get_wire_connector(defines.wire_connector_id.pole_copper, true), false, defines.wire_origin.script)
  end
  storage.r = r
end)
script.on_event(defines.events.on_entity_died, function(ev) log("RESULT " .. ID .. " DIED " .. ev.entity.name .. " minute " .. math.floor(ev.tick / 3600)) end)
script.on_event(defines.events.on_tick, function(ev)
  local r = storage.r; local s = r.s
  for _, b in pairs(r.belts) do for l = b[3] or 1, b[3] or 2 do local t = b[1].get_transport_line(l); if t.can_insert_at_back() then t.insert_at_back({name=b[2]}, 1) end end end
  -- what the player puts in by hand to start: entity name, item, amount for each, recipe, number or tile of the machine
  if ev.tick % 60 == 0 then for _, k in pairs(C.start or {}) do for i, e in pairs(s.find_entities_filtered{name=k[1]}) do
    k.left = k.left or {}; k.left[i] = k.left[i] or (not k[4] or k[4] == i or (type(k[4]) == "table" and math.floor(e.position.x - r.dx) == k[4][1] and math.floor(e.position.y - r.dy) == k[4][2]) or (e.type == "assembling-machine" and e.get_recipe() and e.get_recipe().name == k[4])) and k[3] or 0
    if k.left[i] > 0 then k.left[i] = k.left[i] - e.insert{name=k[2], count=k.left[i]} end end end end
  for _, k in pairs(r.sinks) do k.get_transport_line(1).clear(); k.get_transport_line(2).clear() end
  if ev.tick % 60 == 0 then  -- the science goes to the rocket
    for _, c in pairs(s.find_entities_filtered{type="logistic-container"}) do local i = c.get_inventory(defines.inventory.chest)
      for n in pairs(C.expect) do if c.name ~= "requester-chest" then i.remove{name=n, count=1000} end end end
  end
  if ev.tick > 0 and ev.tick % (3600 * 5) == 0 then
    local st, fs, t = game.forces.player.get_item_production_statistics(s), game.forces.player.get_fluid_production_statistics(s), {}
    for _, w in pairs(C.watch) do
      local q = prototypes.fluid[w] and fs or st
      local now = {q.get_input_count(w), q.get_output_count(w)}; local l = r.last[w] or {0, 0}
      t[#t+1] = string.format("%s +%.1f -%.1f", w, (now[1] - l[1]) / 5, (now[2] - l[2]) / 5); r.last[w] = now
    end
    local seen, mw = {}, ""
    for _, e in pairs(s.find_entities_filtered{type="electric-pole"}) do if not seen[e.electric_network_id] then
      seen[e.electric_network_id] = true; local made, pw = 0, e.electric_network_statistics
      for q in pairs(pw.output_counts) do made = made + pw.get_flow_count{name=q, category="output", precision_index=defines.flow_precision_index.ten_minutes} end
      mw = mw .. string.format(" %.1f", made * 60 / 1e6) end end
    log("RESULT " .. ID .. " MW per grid" .. mw)
    local bots = s.find_entities_filtered{name="roboport"}[1]
    log("RESULT " .. ID .. " min " .. ev.tick / 3600 .. " per_min: " .. table.concat(t, " | ") .. " | free bots " .. (bots and bots.logistic_network and bots.logistic_network.available_logistic_robots or "-"))
  end
  if ev.tick == @MIN@ * 3600 - 60 then
    local sum = {}
    for _, e in pairs(s.find_entities_filtered{type={"assembling-machine", "furnace", "generator", "reactor", "inserter", "agricultural-tower", "lightning-attractor"}}) do
      local st = names[e.status] or "?"
      if @DETAIL@ and e.type ~= "inserter" then
        local fl = {}; for i = 1, e.fluids_count do local v = e.get_fluid(i); fl[#fl+1] = v and (v.name .. ":" .. math.floor(v.amount)) or "-" end
        log(string.format("RESULT @%d,%d %s %s %s", e.position.x - r.dx, e.position.y - r.dy, (e.type == "assembling-machine" or e.type == "furnace") and e.get_recipe() and e.get_recipe().name or e.name, st, table.concat(fl, " ")))
      end
      local k = e.name .. " " .. st; sum[k] = (sum[k] or 0) + 1
    end
    if @DETAIL@ then for _, e in pairs(s.find_entities_filtered{type="logistic-container"}) do
      local h = {}; for _, i in pairs(e.get_inventory(defines.inventory.chest).get_contents()) do h[#h+1] = i.name .. "=" .. i.count end
      log(string.format("RESULT chest %s @%d,%d %s", e.name:sub(1, 8), e.position.x - r.dx, e.position.y - r.dy, table.concat(h, " "))) end end
    log("RESULT " .. ID .. " " .. serpent.line(sum))
    if C.stock_report then local h = {}; for _, c in pairs(s.find_entities_filtered{type="logistic-container"}) do for _, i in pairs(c.get_inventory(defines.inventory.chest).get_contents()) do h[i.name] = (h[i.name] or 0) + i.count end end log("RESULT " .. ID .. " stock " .. serpent.line(h)) end
  end
end)
'''


def run(game, i, minutes):
    import base64, zlib
    c = dict(CASES[i]); s = open(os.path.join(ROOT, "blueprints", i + ".txt")).read().strip()
    ents = json.loads(zlib.decompress(base64.b64decode(s[1:])))["blueprint"]["entities"]
    c["ay"], c["ax"] = min((e["position"]["y"], e["position"]["x"]) for e in ents if e["name"] == c["anchor"])
    lua = LUA.replace("@CASE@", json.dumps(c)).replace("@STR@", s).replace("@ID@", i).replace("@MIN@", str(minutes)).replace("@DETAIL@", "true" if os.environ.get("DETAIL") else "false")
    out = factorio(game, lua, minutes * 3600 + 1)
    last = ([l for l in out if "per_min" in l] or [""])[-1]
    ok = not any(w in l for l in out for w in ("GHOST LEFT", "POWER SPLIT", "DIED", "no belt", "rror"))
    for item, rate in c["expect"].items():
        m = re.search(rf"[ :]{item} \+([\d.]+)", last); ok = ok and bool(m) and float(m[1]) >= rate
    return out + [f"{i} {'PASS' if ok else 'FAIL'}"], ok and s


if __name__ == "__main__":
    minutes, ids = int(sys.argv[2]) if len(sys.argv) > 2 else 30, sys.argv[3:] or list(CASES)
    path = os.path.join(ROOT, "scripts", "tested.json")
    with ThreadPoolExecutor(3) as pool:
        res = list(pool.map(lambda i: run(sys.argv[1], i, minutes), ids))
    done = json.load(open(path)) if os.path.exists(path) else {}
    for i, (lines, ok) in zip(ids, res):
        print("\n".join(lines)); done.pop(i, None)
        if ok: done[i] = ok
    json.dump(done, open(path, "w"), indent=1)
