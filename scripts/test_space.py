#!/usr/bin/env python3
"""Build the platforms in orbit in a headless Factorio, measure them, then fly the ship around the inner planets.
Usage: python3 scripts/test_space.py <factorio dir> [minutes] [space-science inner-ship]
PARK is the minutes parked at each planet of ROUTE (default 1, vulcanus,fulgora,gleba). SEED=1 starts with a full hub, LEVEL is the turret damage research, TRACE=1 and DETAIL=1 print more.
SHIP=<file> or SCIENCE=<file> tests another blueprint instead, without marking it as tested."""
import json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LUA = r'''
local BP = helpers.json_to_table([==[@BP@]==])
local FLY = @FLY@
local function lost() local n = 0; for _, k in pairs(storage.lost or {}) do n = n + k end; return n end
local ROUTE = {@ROUTE@}
local function used(p)  -- totals of a platform: thruster fluids, electricity, ammo
  local t, f = {}, game.forces.player.get_fluid_production_statistics(p.surface)
  for _, n in pairs{"thruster-fuel", "thruster-oxidizer"} do t[#t+1] = n .. " made " .. math.floor(f.get_input_count(n)) .. " burned " .. math.floor(f.get_output_count(n)) end
  local i, st = game.forces.player.get_item_production_statistics(p.surface), p.surface.global_electric_network_statistics
  t[#t+1] = "magazines made " .. i.get_input_count("firearm-magazine") .. " used " .. i.get_output_count("firearm-magazine")
  if st then local e = 0; for n, v in pairs(st.input_counts) do e = e + v; if v > 2e7 then t[#t+1] = n .. " " .. math.floor(v / 1e6) .. " MJ" end end; t[#t+1] = "MJ " .. math.floor(e / 1e6) end
  local mods, wait = 0, p.surface.count_entities_filtered{name="item-request-proxy"}
  for _, e in pairs(p.surface.find_entities_filtered{type={"assembling-machine", "furnace"}}) do mods = mods + e.get_module_inventory().get_item_count() end
  t[#t+1] = "modules in machines " .. mods .. " machines still waiting " .. wait
  t[#t+1] = "slots " .. #p.hub.get_inventory(defines.inventory.hub_main)
  return table.concat(t, " ")
end
local function put(p, str, id)
  local s, inv = p.surface, game.create_inventory(1)
  inv.insert("blueprint"); inv[1].import_stack(str)
  local anchor = "solar-panel"
  for _, e in pairs(inv[1].get_blueprint_entities()) do if e.name == "thruster" then anchor = "thruster" end end
  local want  -- lowest, then leftmost solar panel
  for _, e in pairs(inv[1].get_blueprint_entities()) do if e.name == anchor and (not want or e.position.y > want.y or (e.position.y == want.y and e.position.x < want.x)) then want = e.position end end
  s.request_to_generate_chunks({0, 0}, 3); s.force_generate_chunk_requests()
  local before = s.count_entities_filtered{force="player"}
  local at = {0, 0}
  for try = 1, 3 do  -- the game centres a blueprint on the given point, so shift it until it lands on the hub
    inv[1].build_blueprint{surface=s, force="player", position=at, build_mode=defines.build_mode.forced}
    local g; for _, q in pairs(s.find_entities_filtered{name="entity-ghost", ghost_name=anchor}) do
      if not g or q.position.y > g.y or (q.position.y == g.y and q.position.x < g.x) then g = q.position end end
    if not g then log("RESULT " .. id .. " nothing placed at " .. at[1] .. "," .. at[2]); if try == 3 then error("the game refused the blueprint") end at = {at[1], at[2] + 1}
    else
      local dx, dy = want.x - g.x, want.y - g.y
      if dx == 0 and dy == 0 then break end
      at = {at[1] + dx, at[2] + dy}
      for _, q in pairs(s.find_entities_filtered{name={"entity-ghost", "tile-ghost"}}) do q.destroy() end
    end
  end
  for _, q in pairs(s.find_entities_filtered{to_be_deconstructed=true}) do log("RESULT " .. id .. " REMOVES " .. q.name) end
  local tiles, n = {}, 0
  for pass = 1, 60 do  -- floor grows outwards from the hub, like in a real build
    n = 0
    for _, g in pairs(s.find_entities_filtered{name="tile-ghost"}) do
      local x, y, touch = g.position.x, g.position.y, false
      for _, d in pairs{{1, 0}, {-1, 0}, {0, 1}, {0, -1}} do touch = touch or s.get_tile(x + d[1], y + d[2]).name == "space-platform-foundation" end
      if touch then s.set_tiles{{name="space-platform-foundation", position={math.floor(x), math.floor(y)}}}; if g.valid then g.destroy() end; n = n + 1 end
    end
    if n == 0 then break end
  end
  n = s.count_entities_filtered{name="tile-ghost"}
  if n > 0 then log("RESULT " .. id .. " FLOOR NOT CONNECTED " .. n) end
  for pass = 1, 2 do for _, g in pairs(s.find_entities_filtered{name="entity-ghost"}) do if g.valid then g.revive() end end end
  local left = {}; for _, g in pairs(s.find_entities_filtered{name="entity-ghost"}) do left[g.ghost_name] = (left[g.ghost_name] or "") .. " " .. g.position.x .. "," .. g.position.y end
  if next(left) then log("RESULT " .. id .. " GHOST LEFT " .. serpent.line(left)) end
  log("RESULT " .. id .. " built, entities " .. before .. " -> " .. s.count_entities_filtered{force="player"} .. " tiles " .. s.count_tiles_filtered{name="space-platform-foundation"})
end
script.on_init(function()
  local f = game.forces.player
  f.enable_all_recipes()
  -- damage research the ship needs (red, green, blue and military science only)
  f.technologies["inserter-capacity-bonus-1"].researched = true; f.technologies["inserter-capacity-bonus-2"].researched = true
  for i = 1, @LEVEL@ do for _, n in pairs{"physical-projectile-damage-", "weapon-shooting-speed-"} do f.technologies[n .. i].researched = true end end
  for _, p in pairs(game.planets) do f.unlock_space_location(p.name) end
  storage.p, storage.last = {}, {}
  for _, id in pairs(@IDS@) do
    local p = f.create_space_platform{name=id, planet="nauvis", starter_pack="space-platform-starter-pack"}
    p.apply_starter_pack()
    put(p, BP[id], id)
    -- the hub has to install the modules by itself, as in a real build
    for _, g in pairs(p.surface.find_entities_filtered{name="item-request-proxy"}) do for _, i in pairs(g.item_requests) do p.hub.insert{name=i.name, count=i.count} end end
    if @SEED@ then for _, k in pairs(p.surface.find_entities_filtered{name="storage-tank"}) do k.insert_fluid{name=k.position.x < -1 and "thruster-fuel" or "thruster-oxidizer", amount=25000} end end
    if @SEED@ then for n, k in pairs{["firearm-magazine"]=@STOCK@, ["iron-ore"]=200, carbon=200, ice=200} do p.hub.insert{name=n, count=k} end end
    storage.p[id] = p; storage.last[id] = {}
  end
end)
script.on_event(defines.events.on_entity_died, function(ev)
  if ev.entity.force.name ~= "player" then return end
  local n = ev.entity.name
  storage.lost = storage.lost or {}; storage.lost[n] = (storage.lost[n] or 0) + 1
  log("RESULT lost " .. n .. " at " .. ev.entity.position.x .. "," .. ev.entity.position.y .. " to " .. (ev.cause and ev.cause.name or "?") .. " minute " .. math.floor(ev.tick / 3600))
  if n == "space-platform-hub" then log("RESULT SHIP DESTROYED"); storage.p = {} end
end)
script.on_event(defines.events.on_space_platform_changed_state, function(ev)
  local p = ev.platform
  if p.space_location then log("RESULT  used so far " .. used(p)); log("RESULT " .. p.name .. " at " .. p.space_location.name .. " minute " .. string.format("%.1f", ev.tick / 3600) .. " lost " .. lost()) end
end)
script.on_event(defines.events.on_tick, function(ev)
  if storage.p["space-science"] and ev.tick % 3600 == 0 then storage.p["space-science"].hub.get_inventory(defines.inventory.hub_main).remove{name="space-science-pack", count=2000} end
  -- leave once the ship has its first ammo; after that it flies without waiting
  local ready = not storage.gone and ev.tick >= FLY * 3600 and ev.tick % 60 == 0
  if ready then for id, p in pairs(storage.p) do if id ~= "space-science" and p.hub.get_inventory(defines.inventory.hub_main).get_item_count("firearm-magazine") < @START@ then ready = false end end end
  if ready then
    storage.gone = true
    for _, id in pairs{"inner-ship"} do if storage.p[id] then
      local recs = {}
      for _, n in pairs(ROUTE) do
        local w = {{type="time", compare_type="and", ticks=n == "nauvis" and 3600 or @PARK@ * 3600}}
        if n == "nauvis" then w[2] = {type="item_count", compare_type="and", condition={first_signal={type="item", name="firearm-magazine"}, comparator=">=", constant=@MAGS@}} end
        recs[#recs+1] = {station=n, wait_conditions=w}
      end
      storage.p[id].schedule = {current=#recs, records=recs}
      storage.p[id].paused = false
      log("RESULT " .. id .. " leaves, state " .. storage.p[id].state)
    end end
  end
  if @TRACE@ and ev.tick > FLY * 3600 and ev.tick % 1800 == 0 then
    for id, p in pairs(storage.p) do
      local a, n = {}, 0
      for _, q in pairs(p.surface.find_entities_filtered{type="ammo-turret"}) do n = n + 1; a[#a+1] = q.get_inventory(defines.inventory.turret_ammo).get_item_count() end
      local rocks = p.surface.find_entities_filtered{type="asteroid"}
      local near = 999; for _, r in pairs(rocks) do near = math.min(near, r.position.y) end
      log("RESULT  t+" .. (ev.tick / 60 - FLY * 60) .. "s v " .. string.format("%.2f", p.speed) .. " ammo " .. table.concat(a, ",") .. " rocks " .. #rocks .. " top " .. math.floor(near) .. " hubmag " .. p.hub.get_inventory(defines.inventory.hub_main).get_item_count("firearm-magazine") .. " lost " .. lost())
    end
  end
  if ev.tick > 0 and ev.tick % 18000 == 0 then
    for id, p in pairs(storage.p) do
      local st, t = game.forces.player.get_item_production_statistics(p.surface), {}
      for _, w in pairs{"space-science-pack", "firearm-magazine"} do
        local n = st.get_input_count(w); t[#t+1] = string.format("%s +%.1f/min", w, (n - (storage.last[id][w] or 0)) / 5); storage.last[id][w] = n
      end
      local have = {}
      for _, c in pairs(p.hub.get_inventory(defines.inventory.hub_main).get_contents()) do have[#have+1] = c.name .. "=" .. c.count end
      local e = p.surface.find_entities_filtered{type="solar-panel"}
      local low = 0; local n = 0
      for _, a in pairs(p.surface.find_entities_filtered{type={"assembling-machine", "furnace"}}) do n = n + 1; if a.status == defines.entity_status.low_power then low = low + 1 end end
      local th = p.surface.find_entities_filtered{type="thruster"}[1]
      local fuel = th and (math.floor((th.get_fluid(1) or {amount=0}).amount) .. "/" .. math.floor((th.get_fluid(2) or {amount=0}).amount)) or "-"
      if @DETAIL@ and ev.tick % 36000 == 0 then
        for _, q in pairs(p.surface.find_entities_filtered{name={"chemical-plant", "thruster"}}) do
          local fl = {}; for i = 1, q.fluids_count do local v = q.get_fluid(i); fl[#fl+1] = v and v.name .. "=" .. math.floor(v.amount) or "-" end
          local s = "?"; for k, v in pairs(defines.entity_status) do if v == q.status then s = k end end
          log("RESULT   " .. id .. " " .. q.name .. " " .. q.position.x .. "," .. q.position.y .. " " .. s .. " " .. table.concat(fl, " "))
        end
      end
      if @LINE@ then
        for _, q in pairs(p.surface.find_entities_filtered{type={"assembling-machine", "furnace"}}) do
          local st = "?"; for k, v in pairs(defines.entity_status) do if v == q.status then st = k end end
          log("RESULT   " .. id .. " line " .. q.name .. " " .. q.position.x .. "," .. q.position.y .. " " .. st .. " made " .. q.products_finished)
        end
        for _, q in pairs(p.surface.find_entities_filtered{type="transport-belt", area={{-12, -5}, {-9, 16}}}) do
          local c = {}; for i = 1, 2 do local t = {}; for _, w in pairs(q.get_transport_line(i).get_contents()) do t[#t+1] = w.name .. w.count end; c[i] = table.concat(t, "+") end
          log("RESULT   " .. id .. " belt " .. q.position.x .. "," .. q.position.y .. " L " .. c[1] .. " R " .. c[2])
        end
      end
      local tur = {}; for _, q in pairs(p.surface.find_entities_filtered{type="ammo-turret"}) do tur[#tur+1] = q.get_inventory(defines.inventory.turret_ammo).get_item_count() end
      log("RESULT " .. id .. " min " .. ev.tick / 3600 .. " " .. table.concat(t, " ") .. " | " .. table.concat(have, " ") .. " | low " .. low .. "/" .. n .. " fuel " .. fuel .. " speed " .. string.format("%.2f", p.speed) .. " ammo " .. table.concat(tur, ",") .. " lost " .. lost() .. " hub hp " .. math.floor(p.hub.health) .. " entities " .. p.surface.count_entities_filtered{force="player"})
    end
  end
end)
'''


def factorio(game, lua, ticks):
    """Run a control script in a throwaway headless game and return its log lines."""
    game, d = os.path.abspath(game), tempfile.mkdtemp(prefix="factorio-test-")
    mod = d + "/mods/bptest"; os.makedirs(mod)
    json.dump({"name": "bptest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(lua)
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    out = subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout
    out += subprocess.run(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(ticks)], capture_output=True, text=True).stdout
    shutil.rmtree(d)
    seen = [re.sub(r".*RESULT ", "", l) for l in out.splitlines() if "RESULT" in l or "Error" in l or "error" in l or "__bptest__" in l and "Checksum" not in l or "LuaEntity" in l or "attempt to" in l or "control.lua:" in l and "Checksum" not in l]
    return seen or [out[-3000:]]


if __name__ == "__main__":
    minutes = int(sys.argv[2]) if len(sys.argv) > 2 else 45
    bp = {i: open(os.path.join(ROOT, "blueprints", i + ".txt")).read().strip() for i in ("space-science", "inner-ship")}
    if os.environ.get("SHIP"): bp["inner-ship"] = open(os.environ["SHIP"]).read().strip()  # compare with another ship
    if os.environ.get("SCIENCE"): bp["space-science"] = open(os.environ["SCIENCE"]).read().strip()  # or another science platform
    route = os.environ.get("ROUTE", "vulcanus,fulgora,gleba").split(",")
    def one(i):
        lua = LUA.replace("@BP@", json.dumps(bp)).replace("@FLY@", os.environ.get("FLY", "1")).replace("@MAGS@", os.environ.get("MAGS", "0")).replace("@STOCK@", os.environ.get("STOCK", "500")).replace("@START@", os.environ.get("START", "450")).replace("@SEED@", "true" if os.environ.get("SEED") else "false").replace("@TRACE@", "true" if os.environ.get("TRACE") else "false").replace("@PARK@", os.environ.get("PARK", "1")).replace("@ROUTE@", ", ".join(f'"{x}", "nauvis"' for x in route)).replace("@LEVEL@", os.environ.get("LEVEL", "5")).replace("@IDS@", '{"%s"}' % i).replace("@LINE@", "true" if os.environ.get("LINE") else "false").replace("@DETAIL@", "true" if os.environ.get("DETAIL") else "false")
        out = factorio(sys.argv[1], lua, minutes * 3600 + 1)
        ok = not any(w in l for l in out for w in ("GHOST LEFT", "REMOVES", "NOT CONNECTED", "DESTROYED", "rror"))
        if i == "space-science":
            rate = re.findall(r"space-science-pack \+([\d.]+)", "\n".join(out)); steady = [float(x) for x in rate[6:] or rate[-1:]]  # after 30 min: the first stocks take time to fill
            ok = ok and sum(steady) / len(steady) >= 58
        else:  # back at Nauvis from every planet without losing a single building
            stops = re.findall(r" at (\w+) minute [\d.]+ lost (\d+)", "\n".join(out))
            names = [n for n, _ in stops]
            ok = ok and all(n == "0" for _, n in stops) and all(r in names and "nauvis" in names[names.index(r):] for r in route)
        return out + [f"{i} {'PASS' if ok else 'FAIL'}"], ok
    ids = sys.argv[3:] or ["space-science", "inner-ship"]
    path = os.path.join(ROOT, "scripts", "tested.json")
    with ThreadPoolExecutor(3) as pool:
        res = dict(zip(ids, pool.map(one, ids)))
    for lines, _ in res.values():  # print first: a long run must not be lost if tested.json can't be read
        print("\n".join(lines))
    done = json.load(open(path)) if os.path.exists(path) else {}
    for i, (_, ok) in res.items():
        if i in bp and not os.environ.get({"inner-ship": "SHIP", "space-science": "SCIENCE"}[i]):
            done.pop(i, None)
            if ok: done[i] = bp[i]
    json.dump(done, open(path, "w"), indent=1)
