#!/usr/bin/env python3
"""Paste the base stage by stage in a headless Factorio and check that each stage only adds.
Usage: python3 scripts/test_base.py <factorio dir> <minutes for stage 1> <minutes for stage 2> ... (0 skips to the next stage at once)"""
import json, os, re, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PACKS = ["automation-science-pack", "logistic-science-pack", "chemical-science-pack", "military-science-pack", "space-science-pack", "production-science-pack", "utility-science-pack"]
WATCH = ["space-science-pack", "production-science-pack", "utility-science-pack", "automation-science-pack", "logistic-science-pack", "chemical-science-pack", "military-science-pack", "construction-robot", "logistic-robot", "firearm-magazine", "piercing-rounds-magazine",
         "flying-robot-frame", "electric-engine-unit", "engine-unit", "electronic-circuit", "advanced-circuit", "copper-cable", "low-density-structure", "processing-unit", "rocket-fuel", "rocket-part", "rocket-silo", "plastic-bar", "sulfur", "battery", "iron-plate", "copper-plate", "steel-plate", "stone-brick", "iron-ore", "copper-ore", "coal", "stone", "petroleum-gas", "lubricant", "crude-oil", "water"]
LUA = r'''
local C = helpers.json_to_table([==[@C@]==])
local function say(...) log("RESULT " .. table.concat({...}, " ")) end
local function where(e) return math.floor(e.position.x - C.dx) .. "," .. math.floor(e.position.y - C.dy) end
local function paste(k)
  local S = storage; local s = S.s
  for _, e in pairs(s.find_entities_filtered{name="infinity-pipe"}) do e.destroy() end   -- the test's own supplies move outward with the ring
  local before = {}
  for _, e in pairs(s.find_entities_filtered{force="player"}) do if e.unit_number and e.name ~= "infinity-pipe" and e.name ~= "electric-energy-interface" then before[e.unit_number] = {e, e.name, where(e), e.type=="assembling-machine" and e.get_recipe() and e.get_recipe().name} end end
  local inv = game.create_inventory(1); inv.insert("blueprint")
  say("stage", k, "import", inv[1].import_stack(C.stages[k].string), "pieces", inv[1].get_blueprint_entity_count())
  local g = inv[1].build_blueprint{surface=s, force="player", position={0, 0}, build_mode=defines.build_mode.normal}
  for pass = 1, 2 do for _, x in pairs(g) do if x.valid then x.silent_revive() end end end
  for _, p in pairs(s.find_entities_filtered{name="item-request-proxy"}) do  -- the requested modules, which robots would bring
    for _, q in pairs(p.insert_plan) do for _ = 1, #(q.items.in_inventory or {}) do p.proxy_target.get_module_inventory().insert{name=q.id.name} end end
    p.destroy()
  end
  local left = s.find_entities_filtered{name="entity-ghost"}
  for i, x in pairs(left) do if i < 6 then say("GHOST LEFT", x.ghost_name, where(x)) end end
  local gone, marked, changed = 0, 0, 0
  for _, b in pairs(before) do
    if not b[1].valid then gone = gone + 1; if gone < 6 then say("REMOVED", b[2], b[3]) end
    elseif b[1].to_be_deconstructed() or b[1].to_be_upgraded() then marked = marked + 1
    elseif b[4] and b[1].get_recipe() and b[1].get_recipe().name ~= b[4] then changed = changed + 1 end
  end
  say("stage", k, "new", #g, "ghosts left", #left, "old pieces removed", gone, "marked", marked, "recipes changed", changed)
  local n = 0
  for _, e in pairs(s.find_entities_filtered{force="player"}) do if e.type ~= "infinity-pipe" then n = n + 1 end end
  say("stage", k, "pieces on the map", n)
  S.belts, S.sinks = {}, {}
  for _, b in pairs(C.stages[k].belts) do
    local e = s.find_entities_filtered{type="transport-belt", position={b[2]+.5+C.dx, b[3]+.5+C.dy}}[1]
    if e then table.insert(S.belts, {e, b[1]}) else say("no belt for", b[1], b[2], b[3]) end
  end
  for _, b in pairs(C.stages[k].sinks) do
    local e = s.find_entities_filtered{type="transport-belt", position={b[1]+.5+C.dx, b[2]+.5+C.dy}}[1]
    if e then table.insert(S.sinks, {e, b[3]}) else say("no sink", b[1], b[2]) end
  end
  for _, f in pairs(C.stages[k].fluids) do
    if not s.find_entity("infinity-pipe", {f[2]+.5+C.dx, f[3]+.5+C.dy}) then
      s.create_entity{name="infinity-pipe", position={f[2]+.5+C.dx, f[3]+.5+C.dy}, force="player"}.set_infinity_pipe_filter{name=f[1], percentage=1, mode="at-least"}
    end
  end
  local nets, c = {}, 0
  local pole
  for _, e in pairs(s.find_entities_filtered{type="electric-pole"}) do
    if e.name ~= "substation" then pole = pole or e; if not nets[e.electric_network_id] then nets[e.electric_network_id] = true; c = c + 1 end end
  end
  if c > 1 then say("POWER SPLIT", c) end
  if not S.power then
    S.power = true
    local p = s.create_entity{name="electric-energy-interface", position={-190, -190}, force="player"}; p.power_production = 1e8; p.electric_buffer_size = 1e10; p.energy = 1e10
    s.create_entity{name="substation", position={-187, -190}, force="player"}.get_wire_connector(defines.wire_connector_id.pole_copper, true).connect_to(
      pole.get_wire_connector(defines.wire_connector_id.pole_copper, true), false, defines.wire_origin.script)
    for _, m in pairs(s.find_entities_filtered{type="assembling-machine"}) do
      if m.get_recipe() and m.get_recipe().name == "small-electric-pole" then
        for _, dx in pairs{-3.5, 3.5} do
          local w = s.find_entities_filtered{type="container", area={{m.position.x + dx - .4, m.position.y - 1.5}, {m.position.x + dx + .4, m.position.y - .5}}}[1]
          if w then w.insert{name="wood", count=200}; break end
        end
      end
    end
  end
  for _, e in pairs(s.find_entities_filtered{type="inserter"}) do if not e.is_connected_to_electric_network() then say("UNPOWERED", where(e)) end end
  if C.stocked then  -- STOCKED=1: the mall has already filled its chests and rests
    for _, m in pairs(s.find_entities_filtered{type="assembling-machine", area={{102 + C.dx, C.dy}, {186 + C.dx, 21 + C.dy}}}) do m.disabled_by_script = true end
  end
  S.pad = s.find_entities_filtered{name="cargo-landing-pad"}[1]
  S.silo = s.find_entities_filtered{name="rocket-silo"}[1]
  S.stage, S.start = k, game.tick
end
local function report()
  local s = storage.s
  local names = {}; for k, v in pairs(defines.entity_status) do names[v] = k end
  local sum = {}
  for _, e in pairs(s.find_entities_filtered{type={"assembling-machine", "furnace", "ammo-turret"}}) do
    local r = e.type ~= "ammo-turret" and e.get_recipe() and e.get_recipe().name or e.name
    local st = names[e.status]
    local key = r .. " " .. st; 
    if st:find("shortage") and e.type ~= "ammo-turret" and e.get_recipe() then for _, g in pairs(e.get_recipe().ingredients) do if g.type == "item" and e.get_item_count(g.name) < g.amount then key = key .. " -" .. g.name end end end
    sum[key] = sum[key] or {0, where(e)}; sum[key][1] = sum[key][1] + 1
  end
  for k, v in pairs(sum) do if not k:find(" working") then say("  ", v[1], "x", k, "e.g.", v[2]) end end
  for _, q in pairs(C.probe) do  -- what lies on some belts, left lane | right lane
    for _, e in pairs(s.find_entities_filtered{type={"transport-belt", "underground-belt", "splitter"}, position={q[1]+.5+C.dx, q[2]+.5+C.dy}}) do
      say("probe", q[1], q[2], e.name, e.direction, serpent.line(e.get_transport_line(1).get_contents()), "|", serpent.line(e.get_transport_line(2).get_contents()))
    end
  end
  if storage.silo then say("silo status", names[storage.silo.status], "rocket parts made", storage.silo.products_finished) end
  local have, kinds = {}, 0
  for _, ch in pairs(s.find_entities_filtered{type="container"}) do for _, it in pairs(ch.get_inventory(defines.inventory.chest).get_contents()) do if not have[it.name] then kinds = kinds + 1 end; have[it.name] = (have[it.name] or 0) + it.count end end
  say("stage", storage.stage, "chests hold", kinds, "kinds", serpent.line(have))
end
script.on_init(function()
  game.forces.player.enable_all_recipes()
  local s = game.create_surface("t", {width=1200, height=1200, default_enable_all_autoplace_controls=false,
    autoplace_settings={entity={treat_missing_as_default=false}, decorative={treat_missing_as_default=false}, tile={treat_missing_as_default=false}}})
  s.generate_with_lab_tiles = true; s.request_to_generate_chunks({256, 224}, 11); s.force_generate_chunk_requests(); s.always_day = true
  storage.s = s; storage.last = {}; storage.used = 0
  paste(1)
end)
script.on_event(defines.events.on_tick, function(ev)
  local S = storage; local s = S.s; local k = S.stage
  for _, b in pairs(S.belts) do for l = 1, 2 do local t = b[1].get_transport_line(l); if t.can_insert_at_back() then t.insert_at_back({name=b[2]}, 1) end end end
  for _, z in pairs(S.sinks) do if ev.tick % math.floor(3600 / z[2]) == 0 then
    for l = 1, 2 do local t = z[1].get_transport_line(l); if #t > 0 then t.remove_item({name=t[1].name, count=1}); break end end end end
  if ev.tick % 1800 == 0 then
    for _, e in pairs(s.find_entities_filtered{type="lab"}) do
      local inv, ok = e.get_inventory(defines.inventory.lab_input), true
      for _, n in pairs(C.stages[k].packs) do ok = ok and inv.get_item_count(n) > 0 end
      if ok then for _, n in pairs(C.stages[k].packs) do inv.remove{name=n, count=1} end; S.used = S.used + 1 end
    end
  end
  if ev.tick % 60 == 0 and S.pad and S.pad.get_item_count("space-science-pack") < 200 then S.pad.insert{name="space-science-pack", count=2} end  -- stands in for the space platform
  if ev.tick % 60 == 0 then for _, ch in pairs(s.find_entities_filtered{name="passive-provider-chest"}) do if ch.position.y - C.dy > -19 then ch.get_inventory(defines.inventory.chest).clear() end end end
  if ev.tick > 0 and ev.tick % 36000 == 0 then
    local st, fs, t = game.forces.player.get_item_production_statistics(s), game.forces.player.get_fluid_production_statistics(s), {}
    for _, w in pairs(C.watch) do
      local q = prototypes.fluid[w] and fs or st
      local now, l = {q.get_input_count(w), q.get_output_count(w)}, S.last[w] or {0, 0}
      if now[1] + now[2] > 0 then t[#t+1] = string.format("%s +%.1f -%.1f", w, (now[1]-l[1])/10, (now[2]-l[2])/10) end
      S.last[w] = now
    end
    say("stage", k, "min", ev.tick / 3600, "labs", (S.used - (S.lu or 0)) / 10, "|", table.concat(t, " | ")); S.lu = S.used
  end
  if ev.tick - S.start >= C.stages[k].minutes * 3600 - 2 then
    if not S.done then report(); if C.stages[k + 1] then paste(k + 1) else S.done = true end end
  end
end)
'''


def main():
    game = os.path.abspath(sys.argv[1]); mins = [int(a) for a in sys.argv[2:]]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    c = json.load(open(os.path.join(ROOT, "scripts", "base-ports.json")))
    for k, m in enumerate(mins):
        st = c["stages"][k]; st.update(minutes=m, packs=PACKS[:st["packs"]], string=open(os.path.join(ROOT, "blueprints", st["id"] + ".txt")).read().strip())
    c["stages"] = c["stages"][:len(mins)]; c["watch"] = WATCH; c["stocked"] = bool(os.environ.get("STOCKED")); c["probe"] = [[int(v) for v in q.split(",")] for q in os.environ.get("PROBE", "").split()]   # PROBE="12,3 14,3"
    d = tempfile.mkdtemp(prefix="factorio-base-"); mod = d + "/mods/basetest"; os.makedirs(mod)
    json.dump({"name": "basetest", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(LUA.replace("@C@", json.dumps(c)))
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
    exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    out = subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout
    p = subprocess.Popen(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(sum(mins) * 3600 + 10)], stdout=subprocess.PIPE, text=True)
    for l in list(out.splitlines()) + [None]:
        if l and ("RESULT" in l or "rror" in l): print(re.sub(r".*RESULT ", "", l), flush=True)
    seen = []
    for l in p.stdout:
        if "RESULT" in l or "rror" in l: seen.append(re.sub(r".*RESULT ", "", l.rstrip())); print(seen[-1], flush=True)
    # tested: everything built, nothing removed, powered, and the labs of the last stage use 55 of each colour a minute (yellow makes 57)
    labs = [float(re.search(r"labs ([\d.]+)", l)[1]) for l in seen if " labs " in l]
    ok = bool(labs) and labs[-1] >= 55 and not any(w in l for l in seen for w in ("GHOST LEFT", "REMOVED", "SPLIT", "UNPOWERED", "no belt", "rror"))
    print("PASS" if ok else "FAIL")
    path = os.path.join(ROOT, "scripts", "tested.json"); done = json.load(open(path))
    for st in c["stages"]:
        done.pop(st["id"], None)
        if ok: done[st["id"]] = st["string"]
    json.dump(done, open(path, "w"), indent=1)


if __name__ == "__main__":
    main()
