"""Run one block of blocks.py alone in the game: endless inputs, emptied outputs, free power. run(game, block, minutes) returns {item: made a minute} of the last ten minutes."""
import json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bplib import *

LUA = r"""
local C = helpers.json_to_table(require("data_"))
local function say(...) local t = {...}; for i = 1, #t do t[i] = tostring(t[i]) end; log("OUT " .. table.concat(t, " ")) end
script.on_init(function()
  local s = game.create_surface("t", {width=600, height=600, default_enable_all_autoplace_controls=false, autoplace_settings={entity={treat_missing_as_default=false}, decorative={treat_missing_as_default=false}, tile={treat_missing_as_default=false}}})
  s.generate_with_lab_tiles = true; s.always_day = true; s.request_to_generate_chunks({0, 0}, 9); s.force_generate_chunk_requests(); s.create_global_electric_network()
  game.forces.player.research_all_technologies()
  if C.bonus == 0 then game.forces.player.inserter_stack_size_bonus = 0; game.forces.player.bulk_inserter_capacity_bonus = 0 end
  local inv = game.create_inventory(1); inv.insert("blueprint"); say("import", inv[1].import_stack(C.string))
  local g = inv[1].build_blueprint{surface=s, force="player", position={0, 0}, build_mode=defines.build_mode.forced}
  for _ = 1, 4 do for _, e in pairs(s.find_entities_filtered{type="entity-ghost"}) do if e.valid then local _, _, p = e.revive{raise_revive=false, return_item_request_proxy=true} end end end
  for _, p in pairs(s.find_entities_filtered{name="item-request-proxy"}) do for _, q in pairs(p.insert_plan) do for _ = 1, #(q.items.in_inventory or {}) do p.proxy_target.get_module_inventory().insert{name=q.id.name} end end end
  say("ghosts left", #s.find_entities_filtered{type="entity-ghost"}, "pieces", #s.find_entities_filtered{force="player"})
  local lo; for _, e in pairs(s.find_entities_filtered{force="player"}) do local p = e.selection_box and e.bounding_box.left_top; end
  storage.s = s; storage.ins = {}; storage.outs = {}; storage.last = {}
  local ref = s.find_entities_filtered{name=C.ref[1], limit=1}; 
  local ox, oy; for _, e in pairs(s.find_entities_filtered{name=C.ref[1]}) do if not ox or e.position.y < oy or e.position.y == oy and e.position.x < ox then ox, oy = e.position.x, e.position.y end end
  local dx, dy = ox - C.ref[2], oy - C.ref[3]; say("offset", dx, dy)
  local function belt(t) return s.find_entities_filtered{type={"transport-belt", "underground-belt", "splitter"}, position={t[1] + .5 + dx, t[2] + .5 + dy}}[1] end
  for _, q in pairs(C.ins) do local b = belt(q); if b then storage.ins[#storage.ins+1] = {b, q[3]} else say("no belt for", q[1], q[2], q[3]) end end
  for _, q in pairs(C.outs) do local b = belt(q); if b then storage.outs[#storage.outs+1] = b else say("no out belt", q[3]) end end
  for _, q in pairs(C.fluids) do local e = s.create_entity{name="infinity-pipe", position={q[1] + .5 + dx, q[2] + .5 + dy}, force="player"}; say("fluid", q[3], q[4]); e.set_infinity_pipe_filter{name=q[3], percentage=q[4], mode="exactly"} end
  local p = s.create_entity{name="electric-energy-interface", position={250, 250}, force="player"}; p.power_production = 1e8; p.electric_buffer_size = 1e10
end)
script.on_event(defines.events.on_tick, function(ev)
  local s = storage.s
  for _, q in pairs(storage.ins) do for l = 1, 2 do local t = q[1].get_transport_line(l); if t.can_insert_at_back() then t.insert_at_back{name=q[2]} end; if t.can_insert_at(0.5) then t.insert_at(0.5, {name=q[2]}) end end end
  for _, b in pairs(storage.outs) do for l = 1, 2 do local t = b.get_transport_line(l); if #t > 0 then for _, c in pairs(t.get_contents()) do t.remove_item{name=c.name, count=c.count} end end end end
  if ev.tick > 0 and ev.tick % 36000 == 0 then
    local st = game.forces.player.get_item_production_statistics(s); local fs = game.forces.player.get_fluid_production_statistics(s); local l = {}
    for _, z in pairs{st, fs} do for n, c in pairs(z.input_counts) do l[#l+1] = n .. "=" .. string.format("%.1f", (c - (storage.last[n] or 0)) / 10); storage.last[n] = c end end
    say("RATE", table.concat(l, " ")); local w = {}
    for _, e in pairs(s.find_entities_filtered{type={"assembling-machine", "furnace"}}) do local k = "?"; for a, v in pairs(defines.entity_status) do if v == e.status then k = a end end
      k = ((e.get_recipe() or {}).name or e.name) .. ":" .. k; w[k] = (w[k] or 0) + 1 end
    say("STATUS", serpent.line(w))
    local kw = 0; for _, e in pairs(s.find_entities_filtered{force="player"}) do if e.electric_drain or e.type == "beacon" then kw = kw + (e.prototype.get_max_energy_usage() * 60 / 1000) * (1 + (e.consumption_bonus or 0)) end end; say("max kW", math.floor(kw))
  end
end)
"""
FLUIDS = {"crude": "crude-oil", "water": "water", "acid": "sulfuric-acid", "lubricant": "lubricant"}


def run(game, bl, minutes=30, sinks=(), bonus=0, show=True):
    """bl: a Block. sinks: fluids that leave the block."""
    b = bl.bp; d = tempfile.mkdtemp(prefix="factorio-block-"); mod = d + "/mods/t"; os.makedirs(mod)
    count = {}
    for e in b.ents: count[e["name"]] = count.get(e["name"], 0) + 1
    r = min(e["position"]["y"] for e in b.ents if e["name"] == min(count, key=count.get)); n = min(count, key=count.get)
    ref = min(((e["position"]["y"], e["position"]["x"]) for e in b.ents if e["name"] == n))
    ins = [(*t, j.split("#")[0]) for j, (t, dd, _) in bl.ins.items()]; outs = [(*t, o) for o, (t, dd, _) in bl.outs.items()]
    v = lambda t, dd, s: (t[0] + s * VEC[dd][0], t[1] + s * VEC[dd][1])
    c2 = BP("t", ["pipe"]); c2.ents = [dict(e) for e in b.ents]; c2.tile = dict(b.tile); c2.wires = b.wires
    kind = "fast-transport-belt" if "fast-transport-belt" in count else "transport-belt"
    for j, (t, dd, _) in bl.ins.items():
        if t not in c2.tile: c2.add(kind, *t, dd)
    for o, (t, dd, _) in bl.outs.items():
        if t not in c2.tile: c2.add(kind, *t, dd)
    for e in c2.ents: e.pop("_s", None)
    fl = [(*t, FLUIDS[f], 0 if f in sinks else 1) for f, l in bl.pipes.items() for t, _ in l]
    data = dict(string=encode(c2.obj()), ref=[n, ref[1], ref[0]], ins=ins, outs=outs, fluids=fl, bonus=bonus)
    json.dump({"name": "t", "version": "0.0.1", "title": "t", "author": "t", "factorio_version": "2.1", "dependencies": ["base", "space-age"]}, open(mod + "/info.json", "w"))
    open(mod + "/control.lua", "w").write(LUA); open(mod + "/data_.lua", "w").write("return [==[" + json.dumps(data) + "]==]")
    open(d + "/config.ini", "w").write(f"[path]\nread-data={game}/data\nwrite-data={d}\n"); x = [game + "/bin/x64/factorio", "-c", d + "/config.ini", "--mod-directory", d + "/mods"]
    q = subprocess.run(x + ["--create", d + "/t.zip"], capture_output=True, text=True)
    if q.returncode: print(q.stdout[-1500:]); return {}
    bad = [l for l in re.findall(r"OUT (.*)", q.stdout) if "no belt" in l or "no out" in l or "offset" in l or "ghosts left 0" not in l and "ghosts" in l]
    if bad: print(bad)
    q = subprocess.run(x + ["--benchmark", d + "/t.zip", "--benchmark-ticks", str(minutes * 3600 + 5)], capture_output=True, text=True).stdout; t = re.findall(r"OUT (.*)", open(d + "/factorio-current.log").read() if not "OUT" in q else q)
    if "rror" in q: print(q[q.index("rror") - 200:][:900])
    if show: print("\n".join(l[:1500] for l in t if not l.startswith("RATE")), "\n", [l for l in t if l.startswith("RATE")][-1:])
    shutil.rmtree(d); l = [l for l in t if l.startswith("RATE")]
    return {k: float(v) for k, v in (z.split("=") for z in l[-1].split()[1:])} if l else {}
