#!/usr/bin/env python3
"""Measure real inserter speeds in the game (items per minute, hand size 1). Usage: python3 scripts/measure_inserters.py <factorio dir>"""
import json, os, re, subprocess, sys, tempfile
LUA = r'''
script.on_init(function()
  game.forces.player.enable_all_recipes()
  local s = game.create_surface("t", {width=200, height=200, default_enable_all_autoplace_controls=false,
    autoplace_settings={entity={treat_missing_as_default=false}, decorative={treat_missing_as_default=false}, tile={treat_missing_as_default=false}}})
  s.generate_with_lab_tiles = true; s.request_to_generate_chunks({0,0}, 4); s.force_generate_chunk_requests()
  local e = s.create_entity{name="electric-energy-interface", position={-11,-30}, force="player"}; e.power_production = 1e7; e.electric_buffer_size = 1e10; e.energy = 1e10
  storage.t = {}
  local y = -30
  for _, n in pairs{"burner-inserter", "inserter", "long-handed-inserter", "fast-inserter"} do
    for _, from in pairs{"belt", "chest"} do for _, to in pairs{"belt", "chest"} do
      local k = n == "long-handed-inserter" and 2 or 1
      s.create_entity{name="substation", position={-6, y}, force="player"}
      local i = s.create_entity{name=n, position={.5, y + .5}, direction=defines.direction.north, force="player"}
      if n == "burner-inserter" then i.get_fuel_inventory().insert{name="coal", count=5} end
      local function side(kind, yy)
        if kind == "chest" then return s.create_entity{name="steel-chest", position={.5, yy + .5}, force="player"} end
        local first; for x = -8, 8 do local b = s.create_entity{name="transport-belt", position={x + .5, yy + .5}, direction=defines.direction.east, force="player"}; first = first or b; if x == 8 then return {first, b} end end
      end
      storage.t[#storage.t+1] = {n=n, from=from, to=to, i=i, a=side(from, y - k), b=side(to, y + k), c=0}
      y = y + 7
      if y > 90 then y = -90 end
    end end
  end
end)
script.on_event(defines.events.on_tick, function(ev)
  for _, t in pairs(storage.t) do
    if t.from == "chest" then if ev.tick % 60 == 0 then t.a.insert{name="iron-plate", count=100} end
    else for l = 1, 2 do local b = t.a[1].get_transport_line(l); if b.can_insert_at_back() then b.insert_at_back({name="iron-plate"}, 1) end end end
    if t.to == "belt" then for l = 1, 2 do t.b[2].get_transport_line(l).clear() end end
    local held = t.i.held_stack.valid_for_read
    if t.held and not held and ev.tick > 600 then t.c = t.c + 1 end
    t.held = held
    if ev.tick == 7800 then log(string.format("RESULT %s %s %s %.1f", t.n, t.from, t.to, t.c / 2)) end
  end
end)
'''
game = os.path.abspath(sys.argv[1]); d = tempfile.mkdtemp(); mod = d + "/mods/m"; os.makedirs(mod)
json.dump({"name": "m", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base"]}, open(mod + "/info.json", "w"))
open(mod + "/control.lua", "w").write(LUA)
open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n")
exe = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
out = subprocess.run(exe + ["--create", d + "/t.zip"], capture_output=True, text=True).stdout
out += subprocess.run(exe + ["--benchmark", d + "/t.zip", "--benchmark-ticks", "7801"], capture_output=True, text=True).stdout
rows = [l.split("RESULT ")[1].split() for l in out.splitlines() if "RESULT" in l]
if not rows: sys.exit(out[-1500:])
table = {}
for n, a, b, v in rows: table.setdefault(n, {})[f"{a}-{b}"] = float(v)
json.dump(table, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "inserters.json"), "w"), indent=1)
for n, t in table.items(): print(n, t)
