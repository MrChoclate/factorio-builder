#!/usr/bin/env python3
"""Fly real deliveries with the inner planets ship in a headless Factorio: silos and robots load it, landing pads empty it.
Usage: python3 scripts/test_delivery.py <factorio dir> [minutes]
BUILD=1 also builds the ship by rocket: only the starter pack is given, the hub asks for the rest.
OUT is the cargo to each planet (item=count,...), HOME the science packs to bring back from each, ROUTE the planets.
SHIP=<file> flies another blueprint."""
import json, os, re, sys
from test_space import LUA as SPACE, ROOT, factorio
LUA = r'''
local OUT, HOME, ROUTE = helpers.json_to_table([==[@OUT@]==]), @HOME@, helpers.json_to_table([==[@ROUTE@]==])
local PACK = {vulcanus="metallurgic-science-pack", fulgora="electromagnetic-science-pack", gleba="agricultural-science-pack"}
local MAIN = defines.inventory.hub_main
local function ground(name, silos, stock)
  local s = name == "nauvis" and game.surfaces.nauvis or game.planets[name].create_surface()
  s.request_to_generate_chunks({0, 0}, 3); s.force_generate_chunk_requests()
  for _, e in pairs(s.find_entities_filtered{area={{-60, -60}, {60, 60}}}) do if e.valid and e.type ~= "character" then e.destroy() end end
  local t = {}; for x = -50, 50 do for y = -50, 50 do t[#t+1] = {name="refined-concrete", position={x, y}} end end; s.set_tiles(t)
  local function add(n, x, y) local e = s.create_entity{name=n, position={x, y}, force="player", raise_built=true}; if not e then error("cannot place " .. n .. " on " .. name) end; e.destructible = false; return e end
  local g = {silos={}, chests={}, stock=stock}
  local e = add("electric-energy-interface", -30, 0); e.power_production = 1e8; e.electric_buffer_size = 1e10; e.energy = 1e10
  for x = -27, 27, 9 do for y = -15, 15, 10 do add("substation", x, y) end end
  for _, x in pairs{-20, 0, 20} do local r = add("roboport", x, -10); r.insert{name="logistic-robot", count=50}; r.energy = 1e9 end
  if name == "fulgora" then for x = -45, 45, 15 do for y = -45, 45, 15 do if s.can_place_entity{name="lightning-collector", position={x, y}} then add("lightning-collector", x, y) end end end end
  for i = 1, silos do local q = add("rocket-silo", -20 + (i - 1) * 11, 3); q.use_transitional_requests = true; g.silos[i] = q end
  g.pad = add("cargo-landing-pad", 0, 25)
  local i = 0
  for n, c in pairs(stock) do local q = add("passive-provider-chest", -25 + i % 50, -20 - math.floor(i / 50) * 2); g.chests[n] = q; i = i + 1 end
  return g
end
local function restock()
  for _, g in pairs(storage.g) do
    for n, q in pairs(g.chests) do local want = g.stock[n] - q.get_item_count(n); if want > 0 then q.insert{name=n, count=want} end end
    for _, q in pairs(g.silos) do if q.rocket_silo_status == defines.rocket_silo_status.building_rocket then q.rocket_parts = q.prototype.rocket_parts_required end end
  end
end
local function count(p) local m = {}; for _, c in pairs(p.hub.get_inventory(MAIN).get_contents()) do m[c.name] = (m[c.name] or 0) + c.count end; return m end
local function show(p)
  local t = {}; for n, c in pairs(count(p)) do t[#t+1] = n .. "=" .. c end; table.sort(t)
  return "free slots " .. p.hub.get_inventory(MAIN).count_empty_stacks() .. " of " .. #p.hub.get_inventory(MAIN) .. " | " .. table.concat(t, " ")
end
script.on_init(function()
  local f = game.forces.player
  f.enable_all_recipes()
  for _, n in pairs{"inserter-capacity-bonus-1", "inserter-capacity-bonus-2", "rocket-silo", "logistic-robotics", "logistic-system", "space-platform", "space-platform-thruster"} do f.technologies[n].researched = true end
  for i = 1, 5 do for _, n in pairs{"physical-projectile-damage-", "weapon-shooting-speed-"} do f.technologies[n .. i].researched = true end end
  for _, p in pairs(game.planets) do f.unlock_space_location(p.name) end
  game.map_settings.enemy_expansion.enabled = false
  storage.lost, storage.g, storage.p = {}, {}, {}
  local p = f.create_space_platform{name="ship", planet="nauvis", starter_pack="space-platform-starter-pack"}
  p.apply_starter_pack(); storage.ship = p
  BUILD = @BUILD@
  if BUILD then  -- find the right spot on another platform, so the ship gets its ghosts only once
    local probe = f.create_space_platform{name="probe", planet="nauvis", starter_pack="space-platform-starter-pack"}
    probe.apply_starter_pack(); put(probe, BP["inner-ship"], "probe"); probe.destroy(1)
  end
  put(p, BP["inner-ship"], "ship")
  local stock = {}
  for n in pairs(OUT) do stock[n] = 4000 end
  if BUILD then
    stock["space-platform-foundation"] = 1000
    for _, g in pairs(p.surface.find_entities_filtered{name="entity-ghost"}) do for _, i in pairs(g.ghost_prototype.items_to_place_this) do stock[i.name] = 400 end; for _, i in pairs(g.item_requests) do stock[i.name] = 400 end end
  else
    for _, g in pairs(p.surface.find_entities_filtered{name="item-request-proxy"}) do for _, i in pairs(g.item_requests) do p.hub.insert{name=i.name, count=i.count} end end
  end
  storage.g.nauvis = ground("nauvis", 3, stock)
  log("RESULT hub asks for its parts: " .. tostring(p.hub.request_missing_construction_materials))
  local pad = storage.g.nauvis.pad.get_logistic_sections().add_section()
  local hub = p.hub.get_logistic_sections().add_section(); storage.hub = hub
  for i, n in pairs(ROUTE) do
    storage.g[n] = ground(n, 2, {[PACK[n]]=8000})
    pad.set_slot(i, {value=PACK[n], min=100000})
    local s, k = storage.g[n].pad.get_logistic_sections().add_section(), 1
    for item in pairs(OUT) do s.set_slot(k, {value=item, min=100000}); k = k + 1 end
  end
  restock()
end)
script.on_event(defines.events.on_rocket_launched, function(ev) storage.launched = (storage.launched or 0) + 1 end)
script.on_event(defines.events.on_space_platform_changed_state, function(ev)
  local p = ev.platform
  if p.space_location and storage.gone then log("RESULT at " .. p.space_location.name .. " minute " .. string.format("%.1f", ev.tick / 3600) .. " lost " .. lost() .. " rockets " .. (storage.launched or 0) .. " | " .. show(p)) end
end)
script.on_nth_tick(60, function(ev)
  restock()
  local p = storage.ship; if not (p and p.valid and p.hub and p.hub.valid) then return end
  local ghosts = p.surface.count_entities_filtered{name={"entity-ghost", "tile-ghost", "item-request-proxy"}}
  if not storage.built and ghosts == 0 then storage.built = true; log("RESULT ship complete minute " .. string.format("%.1f", ev.tick / 3600) .. " rockets " .. (storage.launched or 0) .. " | " .. show(p)) end
  local m = count(p)
  storage.least = math.min(storage.least or 9999, storage.gone and (m["firearm-magazine"] or 0) or 9999)
  if storage.built and not storage.gone and (m["firearm-magazine"] or 0) >= 450 then
    storage.gone = true
    log("RESULT ready to load minute " .. string.format("%.1f", ev.tick / 3600) .. " | " .. show(p))
    local recs, k = {}, 1
    for item, n in pairs(OUT) do storage.hub.set_slot(k, {value=item, min=n, import_from="nauvis"}); k = k + 1 end
    for _, n in pairs(ROUTE) do
      storage.hub.set_slot(k, {value=PACK[n], min=HOME, import_from=n}); k = k + 1
      local load, swap = {}, {}
      for item, c in pairs(OUT) do load[#load+1] = {type="item_count", compare_type="and", condition={first_signal={type="item", name=item}, comparator=">=", constant=c}}; swap[#swap+1] = {type="item_count", compare_type="and", condition={first_signal={type="item", name=item}, comparator="=", constant=0}} end
      for _, q in pairs(ROUTE) do load[#load+1] = {type="item_count", compare_type="and", condition={first_signal={type="item", name=PACK[q]}, comparator="=", constant=0}} end
      swap[#swap+1] = {type="item_count", compare_type="and", condition={first_signal={type="item", name=PACK[n]}, comparator=">=", constant=HOME}}
      recs[#recs+1] = {station="nauvis", wait_conditions=load}; recs[#recs+1] = {station=n, wait_conditions=swap}
    end
    p.schedule = {current=1, records=recs}; p.paused = false
  end
  if ev.tick % 36000 == 0 then
    local left = {}
    for _, e in pairs(p.surface.find_entities_filtered{name={"entity-ghost", "tile-ghost", "item-request-proxy"}}) do local n = e.name == "item-request-proxy" and "modules" or e.ghost_name; left[n] = (left[n] or "") .. " " .. e.position.x .. "," .. e.position.y end
    if ev.tick > 0 and next(left) then log("RESULT   not built yet " .. serpent.line(left)) end
    log("RESULT min " .. ev.tick / 3600 .. " ghosts " .. ghosts .. " rockets " .. (storage.launched or 0) .. " least ammo " .. (storage.least or 0) .. " lost " .. lost() .. " | " .. show(p))
    for n, g in pairs(storage.g) do local t = {}; for _, c in pairs(g.pad.get_inventory(defines.inventory.cargo_landing_pad_main).get_contents()) do t[#t+1] = c.name .. "=" .. c.count end; log("RESULT   delivered on " .. n .. " " .. table.concat(t, " ")) end
  end
end)
'''

if __name__ == "__main__":
    minutes = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    ship = open(os.environ.get("SHIP", os.path.join(ROOT, "blueprints", "inner-ship.txt"))).read().strip()
    out = {k: int(v) for k, v in (x.split("=") for x in os.environ.get("OUT", "steel-plate=800,concrete=500,assembling-machine-2=100").split(","))}
    build = "true" if os.environ.get("BUILD") else "false"
    # share the functions that place and watch the ship, up to where the flight test starts
    common = SPACE[:SPACE.index("script.on_init")].replace("@FLY@", "0").replace("@ROUTE@", "").replace("@BP@", json.dumps({"inner-ship": ship}))
    died = SPACE[SPACE.index("script.on_event(defines.events.on_entity_died"):SPACE.index("script.on_event(defines.events.on_space_platform_changed_state")]
    common = common.replace("  for pass = 1, 60 do", "  AT = at; if BUILD then return end\n  for pass = 1, 60 do").replace("local at = {0, 0}", "local at = AT or {0, 0}")
    lua = "BUILD = " + build + "\n" + common + LUA.replace("BUILD = @BUILD@", "").replace("@OUT@", json.dumps(out)).replace("@HOME@", os.environ.get("HOME_PACKS", "2000")).replace("@ROUTE@", json.dumps(os.environ.get("ROUTE", "vulcanus,fulgora,gleba").split(","))) + died
    print("\n".join(factorio(sys.argv[1], lua, minutes * 3600 + 1)))
