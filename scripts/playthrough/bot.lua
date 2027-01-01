-- A scripted player builds the base from one assembler and one furnace. Everything it uses is crafted by real machines.
local P = helpers.json_to_table(require("plan"))
local WALK, REACH, CLICK, DRAG, GRAB, DETOUR, TURN = 9, 10, 0.35, 0.10, 0.5, 1.3, 2
local AHEAD = 14
local FAR = 4                      -- seconds of turning against seconds of walking: the next piece that faces the same way may lie a few tiles further; walking counts more, because what stays behind costs a second way
local JOIN = 12                    -- before this step, belts that join what already runs go down last; later the walk back costs more than it saves
local CLICKED = {["furnace"]=1,["assembling-machine"]=1,["lab"]=1,["rocket-silo"]=1,["mining-drill"]=1,["boiler"]=1,["generator"]=1,["storage-tank"]=1,["offshore-pump"]=1,["underground-belt"]=1,["splitter"]=1}
local ORE = {["iron-ore"]=1,["copper-ore"]=1,["coal"]=1,["stone"]=1}
local SM = {["iron-plate"]={"iron-ore",1},["copper-plate"]={"copper-ore",1},["stone-brick"]={"stone",2},["steel-plate"]={"iron-plate",5}}
local S, s, f                      -- state, surface, force (S lives in storage)
local function lg(t) log("BOT " .. string.format("%.1f", game.tick/60) .. " " .. t) end
local E, O, R, RI = P.ents, P.orders, P.R, P.RI
local ent = {}                     -- entity by plan number
local ready = {}                   -- plan number -> connected
local function dist(x, y) return math.sqrt((S.x-x)^2 + (S.y-y)^2) end
local function add(i, n) S.inv[i] = (S.inv[i] or 0) + n end
local function spend(sec, why) S.busy = math.max(S.busy, game.tick) + sec*60; S.used[why] = (S.used[why] or 0) + sec end
local function walk(x, y, reach)
  local d = dist(x, y); reach = reach or REACH
  if d <= reach then return end
  local k = (d - reach*0.7)/d; S.x, S.y = S.x + (x-S.x)*k, S.y + (y-S.y)*k
  spend((d - reach*0.7)*DETOUR/WALK, S.now and "walking" or "fetching")
end

local function setup()
  s = game.create_surface("base", {width=1200, height=1200, default_enable_all_autoplace_controls=false,
    autoplace_settings={entity={treat_missing_as_default=false}, decorative={treat_missing_as_default=false}, tile={treat_missing_as_default=false}}})
  s.generate_with_lab_tiles = true; s.request_to_generate_chunks({(P.box[1]+P.box[3])/2, (P.box[2]+P.box[4])/2}, math.ceil(math.max(P.box[3]-P.box[1], P.box[4]-P.box[2])/64) + 2); s.force_generate_chunk_requests(); s.always_day = true
  s.create_global_electric_network()
  local S = {x=P.SA[1], y=P.SA[2], inv={}, busy=0, used={}, k=1, done=0, hand=0, belt=0, crude=0, drills=0, burners=0, engines=0, boilers=0, jacks=0,
    placed=0, mach={}, bymach={}, chests={}, ports={}, robots={}, air={}, orders={}, ti=0, scan={}, tick=0, conn=0, wait={}, trig={}, taken={}, grabbed=0}
  storage.S = S
  S.eei = s.create_entity{name="electric-energy-interface", position={P.box[1]-20, P.box[2]-20}, force="player"}
  S.eei.electric_buffer_size = 1e9; S.eei.power_usage = 0
end

-- an assembler without a fluid recipe forgets the direction it was placed in, so give it again with the recipe
local function recipe(e, r, q)
  e.set_recipe(r)
  if q and q.d and e.direction ~= q.d then e.direction = q.d end
  if q and q.mirror and not e.mirroring then e.mirroring = true end
end

local function register(k, e)
  local q = E[k]; local t = e.type
  if q and q.c and q.c < 1e6 and false then end
  if t == "assembling-machine" or t == "furnace" or t == "lab" then
    local m = {e=e, k=k, r=q and q.r, s=q and q.s, c=q and q.c or 1e9, t=t, x=e.position.x, y=e.position.y, burner=e.burner ~= nil, starter=(k==0), h=(k==0) or q and q.h or t == "lab"}
    S.mach[#S.mach+1] = m
    local key = t == "furnace" and "smelt" or t == "lab" and "LAB" or m.r or "?"
    S.by = S.by or {}; S.by[key] = S.by[key] or {}; table.insert(S.by[key], m)
    if t == "assembling-machine" and m.r then
      if f.recipes[m.r] and f.recipes[m.r].enabled then recipe(e, m.r, q) else S.wait[#S.wait+1] = m
        if q.r0 and f.recipes[q.r0].enabled then recipe(e, q.r0, q) end end
    end
    return m
  end
end

local function put(k)
  local q = E[k]
  local a = {name=q.n, position={q.x,q.y}, direction=q.d, force="player", type=q.type, create_build_effect_smoke=false, raise_built=false, mirror=q.mirror}
  -- a better piece of the same kind takes the spot of an older one and keeps what that holds; the old piece comes back to the hand
  local old = s.find_entities_filtered{position={q.x,q.y}, radius=0.1, type=q.n == "passive-provider-chest" and "container" or prototypes.entity[q.n].type, force="player"}[1]
  if old and old.name ~= q.n then
    local ok, on = nil, old.name; for j, x in pairs(ent) do if x == old then ok = j; break end end
    local m0; for _, m in pairs(S.mach) do if m.e == old then m0 = m; break end end
    a.fast_replace = true; a.spill = false
    local box = old.type == "container"; local bar = box and old.get_inventory(defines.inventory.chest).get_bar()
    local e = s.create_entity(a)
    if e and box then e.get_inventory(defines.inventory.chest).set_bar(bar); for j, x in pairs(S.chests) do if not x.valid or x == old then S.chests[j] = e; break end end end
    if not e then lg("CANNOT REPLACE " .. on .. " by " .. q.n .. " " .. q.x .. "," .. q.y); return end
    if old.valid then old.destroy() end
    ent[k] = e; S.ent[k] = e; if ok then ent[ok] = e; S.ent[ok] = e end
    S.inv[on] = (S.inv[on] or 0) + 1; S.replaced = (S.replaced or 0) + 1
    if m0 then m0.e = e; m0.k = k; m0.burner = e.burner ~= nil end
    if q.filter then e.splitter_filter = {name=q.filter.name} end
    if q.output_priority then e.splitter_output_priority = q.output_priority end
    if q.input_priority then e.splitter_input_priority = q.input_priority end
    if e.type ~= "furnace" then S.lines = {} end
    return
  end
  if q.n == "steam-engine" then S.engines = S.engines + 1 elseif q.n == "boiler" then S.boilers = S.boilers + 1 end
  local e = s.create_entity(a)
  if not e then lg("CANNOT PLACE " .. q.n .. " " .. q.x .. "," .. q.y); return end
  ent[k] = e; S.ent[k] = e
  if q.filter then e.splitter_filter = {name=q.filter.name} end
  if q.output_priority then e.splitter_output_priority = q.output_priority end
  if q.input_priority then e.splitter_input_priority = q.input_priority end
  if q.filters then e.use_filters = true; for i, x in pairs(q.filters) do e.set_filter(x.index or i, x.name) end end
  if q.cc then S.valves[#S.valves+1] = {e, q.to, q.cc, q.filters and q.filters[1] and q.filters[1].name} end
  local box = e.type == "container" or e.type == "logistic-container"
  if q.bar and box then e.get_inventory(defines.inventory.chest).set_bar(q.bar + 1) end
  if box then S.chests[#S.chests+1] = e end
  if e.type == "roboport" then S.ports[#S.ports+1] = {q.x, q.y} end
  register(k, e)
end

-- what is in the machines and chests, looked at every two seconds
local function stock()
  local t = {}
  local function note(i, n, x, y, inv, hand) local l = t[i]; if not l then l = {n=0}; t[i] = l end; l.n = l.n + n; l[#l+1] = {n=n, x=x, y=y, inv=inv, hand=hand} end
  for _, m in pairs(S.mach) do
    if m.t ~= "lab" then
      local o = m.e.get_output_inventory()
      if not o.is_empty() then for _, c in pairs(o.get_contents()) do note(c.name, c.count, m.x, m.y, o, m.h) end end
    end
  end
  for _, e in pairs(S.chests) do
    local o = e.get_inventory(defines.inventory.chest)
    if not o.is_empty() then for _, c in pairs(o.get_contents()) do note(c.name, c.count, e.position.x, e.position.y, o) end end
  end
  S.stock, S.stick = t, game.tick
end
local function onbelts(i)
  local c = S.scan[i]
  if c and game.tick - c.t < 300 then return c end
  c = {t=game.tick, n=0}; S.scan[i] = c
  for _, k in ipairs(P.carry[i] or {}) do
    local e = ent[k]
    if e then
      local n = e.get_transport_line(1).get_item_count(i) + e.get_transport_line(2).get_item_count(i)
      if n > 0 then c[#c+1] = {k, n}; c.n = c.n + n*3 end
    end
  end
  return c
end

-- ---- the player's thinking: what is short, down to the ore; returns jobs that can be done now
local isres, direct
local jobs, res, depth, seen, pri, ores, agg
local function job(j) jobs[#jobs+1] = j; j.res = isres; j.direct = direct and depth == 0; j.rank = #jobs; j.pri = pri; j.key = j.what .. (j.i or '') .. (j.m and j.m.k .. (j.pt or j.name or 'lab') or j.x and math.floor(j.x) .. ',' .. math.floor(j.y) or '') end
local need
local function crafts_inside(m, r)
  local e = m.e; local c = e.is_crafting() and 1 or 0
  local inv = e.get_inventory(defines.inventory.crafter_input); local least
  for _, x in pairs(r.i) do if not x[3] then local n = math.floor(inv.get_item_count(x[1]) / x[2]); if not least or n < least then least = n end end end
  return c + (least or 0)
end
local function feed_machine(m, name, n)               -- n crafts more in this machine; true if it could be arranged
  local r = R[name]; local inv = m.e.get_inventory(defines.inventory.crafter_input); local give, ok = {}, true
  for pass = 1, 2 do for _, x in pairs(r.i) do
    if not x[3] and (SM[x[1]] and 2 or 1) == pass then                -- plates last, so that the gears get theirs
      local want = math.ceil(x[2]*n) - 0
      if want > 0 then
        local got = need(x[1], want)
        if got < want then ok = false end
        if got > 0 then give[x[1]] = got end
      end
    end
  end end
  if m.starter and (seen.starter or seen[m.starter]) then return end
  if ok or next(give) and (function() for _, x in pairs(r.i) do if not x[3] and (give[x[1]] or 0) + inv.get_item_count(x[1]) < x[2] then return false end end return true end)() then
    if m.starter then seen[m.starter] = true end
    job{what="feed", m=m, give=give, name=name, x=m.x, y=m.y}
  end
end
need = function(i, n)                                  -- how many are in hand; jobs are added for the rest
  if i == "wood" then add("wood", n); return n end
  local free = (S.inv[i] or 0) - (res[i] or 0)
  local got = math.max(0, math.min(n, free)); res[i] = (res[i] or 0) + got
  local short = n - got
  if short <= 0 or depth > 7 then return got end
  if ORE[i] then
    local j = seen["g"..i]
    if j then j.n = j.n + short else
      j = {what="ore", i=i, n=short}; seen["g"..i] = j; ores[#ores+1] = j; job(j)
    end
    return got
  end
  -- finished ones somewhere?
  local st = S.stock[i]; local taken = S.taken[i] or 0
  if st and st.n > taken then
    table.sort(st, function(a, b) return a.n > b.n end); local c = 0
    for _, h in ipairs(st) do
      if short <= 0 or c > 12 then break end
      if h.n > 0 and (h.n >= math.min(short, 5) or c < 4) then
        c = c + 1; if not h.used then h.used = true; job{what="take", h=h, i=i, x=h.x, y=h.y} end
        short = short - h.n
      end
    end
  end
  if short <= 0 then return got end
  if P.carry[i] and short >= 2 then
    local b = onbelts(i)
    if b.n >= math.min(short, (S.idle2 or 0) > 20 and 1 or 30) then
      local e, bd
      for _, y in ipairs(b) do local z = ent[y[1]]; local d = dist(z.position.x, z.position.y) - 8*math.min(y[2], 8); if not e or d < bd then e, bd = z, d end end
      if not seen["b"..i] then seen["b"..i] = true; job{what="belt", i=i, n=short, x=e.position.x, y=e.position.y, b=b} end
      short = short - b.n
      if short <= 0 then return got end
    end
  end
  depth = depth + 1
  if SM[i] then                                        -- smelt it in furnaces that have no belts yet, or that make this anyway
    local ore, per = SM[i][1], SM[i][2]
    if i ~= "steel-plate" or f.technologies["steel-processing"].researched then
      local l = {}
      for _, m in pairs(S.by.smelt or {}) do if not m.dr then
        local src = m.e.get_inventory(defines.inventory.crafter_input)[1]
        local linked = (m.c <= S.conn or not m.h) and (src.valid_for_read or m.e.is_crafting() or (S.idle2 or 0) < 20)
        if m.pt and not src.valid_for_read and not m.e.is_crafting() then m.pt = nil end
        local fi = m.e.get_fuel_inventory()
        if fi and fi.is_empty() and (src.valid_for_read or m.e.is_crafting()) and m.e.burner.remaining_burning_fuel <= 0 and not seen[m] then
          seen[m] = true; local c = need("coal", 5); if c > 0 then job{what="feed", m=m, give={coal=c}, name="refuel", x=m.x, y=m.y} end
        end
        if not linked then
          if src.valid_for_read or m.e.is_crafting() then
            if m.pt == i then short = short - math.floor((src.valid_for_read and src.count or 0) / per) - 1
              if (src.valid_for_read and src.count or 0) < 8*per then l[#l+1] = m end end
          else
            local o = m.e.get_output_inventory()
            if not o.is_empty() and o[1].name ~= i then        -- a leftover of another plate would block the furnace: it goes in hand on the next visit
              S.inv[o[1].name] = (S.inv[o[1].name] or 0) + o[1].count; o.clear()
            end
            l[#l+1] = m
          end
        end
      end end
      if short > 0 and #l > 0 then
        table.sort(l, function(a, b) return dist(a.x,a.y) < dist(b.x,b.y) end)
        local use = math.min(#l, math.max(1, math.ceil(short/12))); local each = math.min(50, math.max(16, math.ceil(short/use)))
        for q = 1, use do
          local m = l[q]
          if not seen[m] then
            seen[m] = true; local a = need(ore, each*per)
            local fuel = m.e.get_fuel_inventory(); local c = 0
            if fuel and fuel.get_item_count() < 3 then c = need("coal", 5) end
            local alight = not fuel or fuel.get_item_count() + c > 0 or m.e.burner.remaining_burning_fuel > 0
            if a >= per and alight then job{what="feed", m=m, give={[ore]=a, coal=c > 0 and c or nil}, pt=i, x=m.x, y=m.y} end
          end
        end
      end
    end
    depth = depth - 1; return got
  end
  local name = RI[i]; local r = name and R[name]
  if r and f.recipes[name] and f.recipes[name].enabled then
    local out = r.o[i]; local l = S.by[name] or {}
    if not (S.idle2 and S.idle2 > 60) then                    -- once belts feed machines for this, nobody carries for the others
      for _, m in pairs(l) do if not m.h and m.c <= S.conn then depth = depth - 1; return got end end
    end
     local n = math.ceil(short/out); local some = false
    for _, m in ipairs(l) do
      if n <= 0 then break end
      if m.e.get_recipe() then
        some = true; n = n - crafts_inside(m, r)
      end
    end
    if n > 0 then
      local each = math.ceil(n/math.max(1, #l))
      for _, m in ipairs(l) do
        if n > 0 and m.e.get_recipe() and not seen[m] then
          local fluid = false; for _, x in pairs(r.i) do if x[3] then fluid = true end end
          if crafts_inside(m, r) < 3 and (m.h and not (m.c <= S.conn and m.e.is_crafting()) or (S.idle2 or 0) > 60 and not m.e.is_crafting()) then
            seen[m] = true; feed_machine(m, name, math.min(each, math.max(2, math.ceil(120/r.t)), 40)); n = n - each
          end
        end
      end
    end
    if n > 0 and r.hand and (not some or (function() for _, x in ipairs(S.loose) do if x.r == name then return true end end end)() or pri == 1 and (S.idle2 or 0) >= 70) and not seen.starter then       -- the loose assemblers make what no other machine makes
      local function now(m) local cr = m.e.get_recipe(); return cr and cr.name, not cr or m.e.status == defines.entity_status.full_output or (not m.e.is_crafting() and crafts_inside(m, R[cr.name]) == 0) end
      local m; for _, x in ipairs(S.loose) do if now(x) == name then m = x end end
      for _, x in ipairs(S.loose) do local _, idle = now(x); if not m and idle and not seen[x.starter] then m = x end end
      if m and not seen[m.starter] then
        local cr, idle = now(m)
        if idle or crafts_inside(m, r) < 3 then
          local c = S.done < 12 and n or math.max(n, math.min(math.ceil(((agg[i] or 0) - (S.inv[i] or 0))/out), math.ceil(40/r.t * math.min(1, S.rate/6))))
          feed_machine(m, name, math.min(c, math.max(2, math.ceil((pri == 1 and not isres and 100 or 30)/r.t)), 100))
        end
      elseif not m then for _, x in ipairs(S.loose) do seen[x.starter] = true end end
    end
  end
  depth = depth - 1
  return got
end

local function wants(o)
  if o.w then return o.w end
  local w = {}
  for _, k in ipairs(o.e) do if k > 0 then w[E[k].n] = (w[E[k].n] or 0) + 1 end end
  for i, n in pairs(o.v) do w[i] = (w[i] or 0) + n end
  o.w = w; return w
end
local function known(o)
  if o.ok then return true end
  for i in pairs(wants(o)) do local n = RI[i]; if n and f.recipes[n] and not f.recipes[n].enabled then return false end end
  o.ok = true; return true
end
local function current() for _, t in ipairs(P.techs) do if not f.technologies[t].researched and P.T[t].trig then
    local ok = true; for _, p in pairs(P.T[t].pre) do if not f.technologies[p].researched then ok = false end end
    if ok then return t end end end end

local function think()
  -- a step that waits two and a half minutes for its materials: the player looks after the machines that make them, by hand
  if S.headk ~= S.k then S.headk, S.headt = S.k, game.tick end
  if S.done > 10 and game.tick - S.headt > 9000 and (S.idle2 or 0) < 70 then
    if S.helped ~= S.k then S.helped = S.k; lg("HELP by hand at step " .. S.k) end
    S.idle2 = 70
  end
  jobs, res, depth, seen, ores = {}, {}, 0, {}, {}
  -- orders first in line whose things are all in hand can be placed
  agg = {}; local q = 0
  for j = S.k, #O do if not O[j].done and known(O[j]) then q = q + 1; if q > AHEAD then break end; for i, c in pairs(wants(O[j])) do agg[i] = (agg[i] or 0) + c end end end
  local function research_first()                         -- packs and trigger items
      isres = true
      local t = current()
      if t and P.T[t].trig.item then
        local i, c = P.T[t].trig.item, P.T[t].trig.count or 1
        local have = f.get_item_production_statistics(s).get_input_count(i)
        if have < c then need(i, c - have + (S.inv[i] or 0)) end
      end
      -- packs for labs without belts
      local r = f.current_research; isres = true
      if r and S.by.LAB then
        local left = math.ceil((1 - f.research_progress) * r.research_unit_count)
        local labs = {}; for _, m in ipairs(S.by.LAB) do local short = m.c > S.conn
            if short and P.lean and S.done > 17 then short = false; local iv = m.e.get_inventory(defines.inventory.lab_input); for _, p in pairs(r.research_unit_ingredients) do if iv.get_item_count(p.name) == 0 then short = true end end end      -- the packs already come by belt
          if not short and S.done < 17 then local iv = m.e.get_inventory(defines.inventory.lab_input); for _, p in pairs(r.research_unit_ingredients) do if iv.get_item_count(p.name) == 0 then short = true end end end
          if short then labs[#labs+1] = m end end
        table.sort(labs, function(a, b) return a.k < b.k end); while #labs > 24 do labs[#labs] = nil end
        if #labs > 0 then
          local per = math.max(1, math.min(math.ceil(left/#labs), math.ceil(600/(r.research_unit_energy/60)))); local pack = 0; for _, p in pairs(r.research_unit_ingredients) do pack = p.name; if (S.inv[p.name] or 0) < math.min(left, per*#labs)*(P.early and S.done < 8 and 0.2 or 0.8) then pack = false; need(p.name, math.min(left, per*#labs)); res[p.name] = 0; break end end
          table.sort(labs, function(a, b) return a.k < b.k end)
          local give = {}
          for _, p in pairs(r.research_unit_ingredients) do give[p.name] = 0 end
          for q, m in ipairs(labs) do
            local inv = m.e.get_inventory(defines.inventory.lab_input); local g, full = {}, true
            if left > 0 and pack then
              for p in pairs(give) do
                local c = inv.get_item_count(p)
                if c < math.max(1, per/2) then local x = need(p, per); if x > 0 then g[p] = x end; if x + c < 1 then full = false end end
              end
              if next(g) and full then job{what="feed", m=m, give=g, x=m.x, y=m.y, lab=true} end
              left = left - per
            end
          end
        end
      end
  end
  local place
  local n = 0
  for j = S.k, #O do
    local o = O[j]
    if o.strict and j ~= S.k and not o.done then break end              -- yellow science waits for the silo, which needs the same electric engines
    if not o.done and (known(o) or j == S.k) then
      n = n + 1; pri = n; if n > AHEAD then break end
      isres = false; local all = true; local w = wants(o); local pend = {}
      if n == 2 and S.done < 12 then seen.starter = true end             -- at first the first assembler works for the step in hand and its research only
      local go = o.hand
      if n == 1 and not go then
        go = S.collect == j
        if not go then
          go = true
          for i, c in pairs(w) do
            local st = S.stock[i]; local x = st and st.n or 0; local h = S.hist[i]
            if not h or h[1] ~= x then h = {x, game.tick}; S.hist[i] = h end
            if (S.inv[i] or 0) + x < c and (x == 0 or game.tick - h[2] < 1800) then go = false end
          end
          if go then S.collect = j; S.collectt = game.tick end
        end
      end
      local early = n == 1 and P.early and S.done < 12 and not known(o); if early then research_first(); isres = false end      -- a step that waits for its technology: packs before parts
      direct = not go
      local l = {}; for i, c in pairs(w) do l[#l+1] = {i, c, math.min(1, ((S.inv[i] or 0) + (S.stock[i] and S.stock[i].n or 0))/c)} end
      table.sort(l, function(a, b) if a[3] ~= b[3] then return a[3] < b[3] end return a[1] < b[1] end)       -- what is furthest behind first
      for _, x in ipairs(l) do local got = need(x[1], x[2]); if got < x[2] then all = false end end; direct = false
      if all and not place then place = j end
      if n == 1 and not place and #jobs > 0 then
        -- trigger technologies and packs come right after the first order
      end
      if n == 1 and not early then research_first() end
    end
  end
  -- coal for furnaces that a drill feeds, and for the drill
  isres = false; pri = 1
  for _, m in pairs(S.by["small-electric-pole"] or {}) do                     -- wood never comes by belt
    if not m.h and m.e.get_recipe() and m.e.get_item_count("wood") < 60 then m.e.insert{name="wood", count=100} end      -- from the endless chest beside it
  end
  for _, m in pairs(S.by.smelt or {}) do
    if m.dr and not S.nocoal and not seen[m] and m.e.get_fuel_inventory() and m.e.get_fuel_inventory().get_item_count() < 3 then
      seen[m] = true; local c = need("coal", 15); if c > 0 then job{what="feed", m=m, give={coal=c}, name="refuel", x=m.x, y=m.y} end
    end
  end
  return place
end

local function finish(o, j)
  for i, n in pairs(o.v) do
    if i == "electric-mining-drill" then S.drills = S.drills + n elseif i == "burner-mining-drill" then S.burners = S.burners + n
    elseif i == "steam-engine" then S.engines = S.engines + n elseif i == "boiler" then S.boilers = S.boilers + n
    elseif i == "pumpjack" then S.jacks = S.jacks + n; f.technologies["oil-processing"].researched = true end
  end
  for _, x in pairs(o.m or {}) do local e = ent[x[1]]; local v = e and e.valid and e.get_module_inventory(); if v then for i, n in pairs(x[2]) do v.insert{name=i, count=n} end end end
  for _, q in ipairs(P.loose) do if q[1] == j then local m = register(0, s.create_entity{name="assembling-machine-1", position={q[2], q[3]}, force="player"}); S.loose[#S.loose+1] = m; m.starter = "loose" .. #S.loose end end      -- more loose assemblers beside the first: until the mall runs, they make what no machine has a belt for
  for _ = 1, o.robots or 0 do S.robots[#S.robots+1] = game.tick end      -- the tick at which each robot is free again
  o.done = true; S.done = S.done + 1; S.od[j] = true
  if o.stop and not S.nocoal then S.nocoal = true; lg("no more coal by hand after step " .. j) end
  while S.k <= #O and O[S.k].done do S.k = S.k + 1 end
  -- a machine counts as connected when every order up to its last piece is placed
  local c = 0; while c < #O and O[c+1].done do c = c + 1 end
  if c + 0 > S.conn then
    S.conn = c
    for _, m in pairs(S.mach) do
      if m.c <= c and not m.clean and m.t == "furnace" then
        m.clean = true; local src = m.e.get_inventory(defines.inventory.crafter_input)[1]
        if src.valid_for_read and SM[m.s] and src.name ~= SM[m.s][1] then add(src.name, src.count); src.clear() end
        local o2 = m.e.get_output_inventory()[1]; if o2.valid_for_read and o2.name ~= m.s then add(o2.name, o2.count); o2.clear() end
      end
    end
  end
  local w = (S.short or {})[j]; if w then local z = {}; for i, n in pairs(w) do if i ~= "t" and n >= 10 then z[#z+1] = string.format("%s %d", i, n) end end; lg(string.format("WAIT %d: %d s; %s", j, w.t, table.concat(z, ", "))) end
  lg(string.format("STEP %d of %d placed, score %d s", j, #O, o["end"]))
  if j == #O and P.circuit then                        -- wires and settings of the circuit mall: the player pastes the blueprint over it once more
    local v = game.create_inventory(1); v.insert("blueprint"); local ok = v[1].import_stack(P.circuit.string)
    v[1].build_blueprint{surface=s, force="player", position={0,0}, build_mode=defines.build_mode.normal}; local gh = s.find_entities_filtered{type="entity-ghost"}
    lg("CIRCUIT import " .. ok .. " ghosts " .. #gh); for i = 1, math.min(5, #gh) do lg("GHOST " .. gh[i].ghost_name .. " " .. gh[i].position.x .. "," .. gh[i].position.y) end
    S.auto = {}; for _, z in pairs(s.find_entities_filtered{name="selector-combinator"}) do S.auto[#S.auto+1] = z end
  end
end

local function act()
  if S.now then                                        -- go on placing the order in hand
    local o = O[S.now]; local best, bd
    local left = S.left
    for n = 1, #left do local q = E[left[n]]; local d = math.sqrt((q.x-S.x)^2 + (q.y-S.y)^2); d = math.max(0, d - REACH)*DETOUR/WALK*FAR + (q.f and S.turned and q.f ~= S.turned and TURN or 0) + d*0.01 + ((q.pr and S.now < JOIN) and 1e8 or 0) + ((q.mk and not ent[q.mk] or q.mk2 and not ent[q.mk2]) and 1e6 or 0); if not best or d < bd then best, bd = n, d end end
    if not best and #S.air > 0 then spend(0.5, "robots"); return end
    if not best then
      for i, n in pairs(o.v) do add(i, -n); local p = prototypes.entity[i]; spend(n * ((not p or CLICKED[p.type]) and CLICK or DRAG), "placing") end
      for _, k in pairs(o.gone or {}) do local e = ent[k]; if e and e.valid then
        walk(e.position.x, e.position.y); spend(DRAG, "placing"); add(e.name, 1)
        for q = 1, 8 do local v = e.get_inventory(q); if v then for _, c in pairs(v.get_contents()) do add(c.name, c.count) end end end
        for l, m in pairs(S.mach) do if m.e == e then table.remove(S.mach, l); break end end
        for _, z in pairs(S.by) do for l, m in pairs(z) do if m.e == e then table.remove(z, l); break end end end
        for l, c in pairs(S.chests) do if c == e then table.remove(S.chests, l); break end end
        ent[k] = nil; S.ent[k] = nil; e.destroy() end end
      for _, x in pairs(o.drills or {}) do
        for _, m in pairs(S.mach) do if m.t == "furnace" and math.abs(m.x - x[3] - 0.5) < 1.1 and math.abs(m.y - x[4] - 0.5) < 1.1 then m.dr = x[2] end end
        S.dr[#S.dr+1] = {x[1] == 1 and 0.5 or 0.2125, x[2], x[3], x[4], 0}
        if x[1] == 1 then S.drills = S.drills - 1 else S.burners = S.burners - 1 end
      end
      finish(o, S.now); S.now = nil; return
    end
    local k = left[best]; local q = E[k]; walk(q.x, q.y); add(q.n, -1); put(k); S.placed = S.placed + 1
    if q.f then if S.turned and S.turned ~= q.f then spend(TURN, "turning") end; S.turned = q.f end      -- pieces in reach that face the same way go down first
    spend((CLICKED[prototypes.entity[q.n].type] and CLICK or DRAG) + (o.more or 0), "placing"); left[best] = left[#left]; left[#left] = nil
    return
  end
  if game.tick - S.stick > 60 or S.dirty then stock(); S.dirty = false; S.taken = {} end
  local place = think()
  local hungry
  if place and not known(O[S.k]) then
    for _, j in ipairs(jobs) do if j.res and (S.bad[j.key] or 0) < game.tick then hungry = true end end
  end
  if place and not (hungry and S.turn) then
    S.turn = true
    S.now = place; S.left = {}; for i, k in ipairs(O[place].e) do S.left[i] = k end
    local kinds = 0; for _ in pairs(wants(O[place])) do kinds = kinds + 1 end
    return
  end
  local only = place and hungry; if only then S.turn = (S.streak or 0) < 8 and true or false; S.streak = S.turn and (S.streak or 0) + 1 or 0 end
  local late = S.collect == S.k and game.tick - (S.collectt or 0) > 3600      -- the parts of the next step lie ready a minute long: small jobs nearby wait
  local best, bc
  local cum = 0; for _, j in ipairs(ores) do if S.hand < cum + math.min(j.n, 20) then j.skip = true end; cum = cum + j.n end   -- first things first while ore is scarce
  for _, j in ipairs(jobs) do if not j.skip and not (j.direct and (j.what == 'take' and not j.h.hand or j.what == 'belt')) and (not only or j.res or j.what == 'ore') and (S.bad[j.key] or 0) < game.tick then local c = (j.x and math.max(0, dist(j.x, j.y) - REACH)/7 or 0) + (j.h and 8/math.min(j.h.n, 8) - 1 or 0) + j.pri*P.pri + j.rank*0.1; if late and j.what == 'take' and j.pri == 1 and not j.res and not j.direct then c = c - 1000 end; if not bc or c < bc then best, bc = j, c end end end
  if not best then
    S.idle2 = (S.idle2 or 0) + 0.5; spend(0.5, "waiting")
    if O[S.k] then                                     -- what the step still lacks while the player has nothing to do
      S.short = S.short or {}; local w = S.short[S.k] or {t=0}; S.short[S.k] = w; w.t = w.t + 0.5
      for i, n in pairs(wants(O[S.k])) do if (S.inv[i] or 0) + (S.stock[i] and S.stock[i].n or 0) < n then w[i] = (w[i] or 0) + 0.5 end end
    end
    return
  end
  S.idle2 = math.max(0, (S.idle2 or 0) - 5)
  local w0 = S.used.fetching or 0
  if best.x then walk(best.x, best.y) end; S.dirty = true
  S.trips = S.trips or {}; local tk = S.k .. " " .. best.what .. " " .. (best.i or best.name or best.key); S.trips[tk] = (S.trips[tk] or 0) + (S.used.fetching or 0) - w0      -- where the walking for materials goes
  if best.name == "refuel" then S.coal = (S.coal or 0) + (S.used.fetching or 0) - w0; S.coals = (S.coals or 0) + 1 end
  local moved = best.what == "ore" and 1 or 0      -- ore: infinite and everywhere, so it is at hand
  if best.what == "ore" then
    local n = math.min(best.n, math.floor(S.hand)); S.hand = S.hand - n; add(best.i, n); spend(GRAB, "taking")
  elseif best.what == "take" then
    local n = best.h.inv.remove{name=best.i, count=1e6}; moved = n; add(best.i, n); spend(GRAB, "taking")
  elseif best.what == "belt" then
    local n = 0
    for _, e in ipairs(s.find_entities_filtered{type="transport-belt", position={S.x, S.y}, radius=REACH}) do
      if n < best.n then
        for q = 1, 2 do if n < best.n then n = n + e.get_transport_line(q).remove_item{name=best.i, count=math.ceil(best.n-n)} end end
      end
    end
    S.scan[best.i] = nil; moved = n; add(best.i, n); spend(GRAB + n*0.02, "taking")
  elseif best.what == "feed" then
    local e = best.m.e
    if best.name and best.name ~= "refuel" and best.m.starter then
      local cr = e.get_recipe()
      if not cr or cr.name ~= best.name then
        local o = e.get_output_inventory(); if not o.is_empty() then for _, c in pairs(o.get_contents()) do add(c.name, c.count) end; o.clear() end
        for _, c in pairs(e.set_recipe(best.name) or {}) do add(c.name, c.count) end
        best.m.r = best.name; spend(GRAB, "taking")
      end
      for _, c in pairs(e.get_output_inventory().get_contents()) do if not R[best.name].o[c.name] then add(c.name, c.count); e.get_output_inventory().remove{name=c.name, count=c.count} end end
    end
    for i, n in pairs(best.give) do
      local put_in = n
      if i == "coal" and best.m.burner then put_in = e.get_fuel_inventory().insert{name=i, count=n}
      elseif best.lab then put_in = e.get_inventory(defines.inventory.lab_input).insert{name=i, count=n}
      else put_in = e.insert{name=i, count=n} end
      add(i, -put_in); moved = moved + put_in; spend(CLICK, "feeding")
    end
    if best.pt then best.m.pt = best.pt end
  end
  if moved == 0 then S.bad[best.key] = game.tick + 3600; S.nbad = (S.nbad or 0) + 1 end
end

-- construction robots bring the pieces in reach of a roboport, one each, from the mall; the player starts at the other end of the list
local function fly()
  local t = game.tick
  for i = #S.air, 1, -1 do local a = S.air[i]; if a[1] <= t then put(a[2]); S.placed = S.placed + 1; S.flown = (S.flown or 0) + 1; table.remove(S.air, i) end end
  if not S.now or not S.ports[1] or not S.left then return end
  local home = S.ports[1]; local n = #S.left
  for i, free in ipairs(S.robots) do
    if free <= t then
      while n > 0 do
        local k = S.left[n]; local q = E[k]; local ok
        for _, p in ipairs(S.ports) do if math.max(math.abs(q.x - p[1]), math.abs(q.y - p[2])) < 52 then ok = true; break end end
        if ok and q.n ~= "roboport" and not q.mk2 and (not q.mk or ent[q.mk]) then      -- robots build in any order, so the player places the belt joints
          local way = math.sqrt((q.x - home[1])^2 + (q.y - home[2])^2) / 3.6 / (1 + f.worker_robots_speed_modifier) * 60
          add(q.n, -1); S.air[#S.air+1] = {t + way + 60, k}; S.robots[i] = t + way * 2.3 + 60; S.left[n] = S.left[#S.left]; S.left[#S.left] = nil; n = n - 1; break
        end
        n = n - 1
      end
      if n <= 0 then return end
    end
  end
end

local function flow_in()                               -- every 4 ticks: ore, power, oil
  local rate = 0.5 + 0.2125*S.burners + 0.5*S.drills - 0.45*S.boilers*(S.load or 0)
  S.rate = rate; local x = math.max(0, rate)*4/60
  local sh = #S.lines == 0 and 1 or S.hand > 500 and 0 or S.share      -- half for hand feeding until a small stock is there, the rest for the belts
  S.hand = math.min(S.hand + x*sh, 400 + rate*60); S.belt = math.min(S.belt + x*(1-sh), 200 + rate*30)
  for _, x in pairs(S.dr) do
    x[5] = math.min(x[5] + x[1]*4/60, 3)
    if x[5] >= 1 then
      local e = x[6]; if not (e and e.valid) then e = s.find_entities_filtered{position={x[3]+0.5, x[4]+0.5}, type={"transport-belt","furnace"}}[1]; x[6] = e end
      if e then
        local ok
        if e.type == "furnace" then ok = e.get_item_count(x[2]) < 10 and e.insert{name=x[2], count=1} > 0
        else ok = e.get_transport_line(1).insert_at_back({name=x[2], count=1}) or e.get_transport_line(2).insert_at_back({name=x[2], count=1}) end
        if ok then x[5] = x[5] - 1; S.mined = S.mined + 1 end
      end
    end
  end
  local e = #S.lines
  for n = 1, e do
    if S.belt < 1 then break end
    S.ptr = S.ptr % e + 1; local l = S.lines[S.ptr]
    if l[1].valid and l[1].get_transport_line(l[3]).insert_at_back({name=l[2], count=1}) then S.belt = S.belt - 1; S.mined = S.mined + 1 end
  end
end

script.on_init(function()
  f = game.forces.player; setup(); S = storage.S; S.share = 0.5; S.rate = 0.5; S.ptr = 0; S.mined = 0; S.lines = {}; S.valves = {}; S.ent = {}; S.od = {}; S.by = {}; S.rates = {}; S.bad = {}; S.hist = {}; S.dr = {}
  local a = s.create_entity{name="assembling-machine-1", position=P.SA, force="player"}; S.starter = register(0, a); S.starter.starter = "loose1"; S.loose = {S.starter}
  local b = s.create_entity{name="stone-furnace", position=P.SF, force="player"}; register(0, b).starter = false
  stock(); S.pipes = {}
end)
local function names() local t = {}; for i, n in pairs(S.used) do t[#t+1] = string.format("%s %d", i, n) end; return table.concat(t, ", ") end
local PACKS = {"automation-science-pack","logistic-science-pack","military-science-pack","chemical-science-pack","production-science-pack","utility-science-pack"}
script.on_event(defines.events.on_tick, function(ev)
  if not S then S = storage.S; f = game.forces.player; s = game.surfaces.base; ent = S.ent; for j in pairs(S.od) do O[j].done = true end end
  local t = ev.tick
  if t % 4 == 0 then flow_in() end
  if t % 15 == 0 then fly() end
  if t % 30 == 0 then
    for _, v in pairs(S.valves) do
      local c = v[2] and ent[v[2]+1]; if c and (c.type == "container" or c.type == "logistic-container") and v[1].valid then v[1].disabled_by_script = c.get_inventory(defines.inventory.chest).get_item_count(v[4]) >= v[3] end
    end
    if t % 60 == 0 then
      -- power: a tenth of a second at a time is plenty
      local kw = 75 + 900*S.engines - 90*S.drills; S.supply = kw
      S.eei.power_production = math.max(0, kw)*1000/60; S.eei.electric_buffer_size = math.max(1, kw*1000/60*4)
      S.load = kw > 0 and math.min(1, 1 - S.eei.energy/S.eei.electric_buffer_size + 0.1) or 0
      for _, x in pairs(P.fluids) do
        local p = S.pipes[x[1]]
        if not p then
          for dx = -1, 1 do for dy = -1, 1 do if not p and math.abs(dx)+math.abs(dy) == 1 and #s.find_entities_filtered{position={x[2]+0.5+dx, x[3]+0.5+dy}, radius=0.4, type={"pipe","pipe-to-ground"}} > 0 then
            p = s.create_entity{name="storage-tank", position={P.box[1]-30, P.box[2]-30}, force="player"} end end end
          if p then p.destroy(); p = s.create_entity{name="pipe", position={x[2]+0.5, x[3]+0.5}, force="player"}; S.pipes[x[1]] = p; lg("fluid " .. x[1]) end
        end
        if p and p.valid then
          if x[1] == "water" then p.insert_fluid{name="water", amount=1000}
          else S.crude = math.min(S.crude + 10*S.jacks, 2000); if S.crude > 0 then S.crude = S.crude - p.insert_fluid{name="crude-oil", amount=S.crude} end end
        end
      end
      -- research
      for _, n in ipairs(P.techs) do
        local T, q = P.T[n], f.technologies[n]
        if not q.researched and T.trig and T.trig.item and f.get_item_production_statistics(s).get_input_count(T.trig.item) >= (T.trig.count or 1) then
          local ok = true; for _, p in pairs(T.pre) do if not f.technologies[p].researched then ok = false end end
          if ok then q.researched = true; lg("tech " .. n) end
        end
      end
      if f.technologies["oil-gathering"].researched and not f.technologies["oil-processing"].researched and ((S.inv.pumpjack or 0) > 0 or S.stock and S.stock.pumpjack) then f.technologies["oil-processing"].researched = true; spend(40, "walking"); lg("tech oil-processing, first pumpjack set") end
      if not f.current_research then                         -- what the labs can work on at once comes first, in the order of the plan; purple science starts late, so its small technologies come before the big ones
        local st = f.get_item_production_statistics(s); local first, late
        for _, n in ipairs(P.techs) do
          local T, q = P.T[n], f.technologies[n]
          if not q.researched and not T.trig then
            local ok = true; for _, p in pairs(T.pre) do if not f.technologies[p].researched then ok = false end end
            local scarce = false
            for p in pairs(T.packs) do if not f.recipes[p].enabled then ok = false end; if (p == "production-science-pack" or p == "utility-science-pack") then scarce = scarce or st.get_input_count(p) < 30 end end
            if ok and not scarce and (not first or T.packs["production-science-pack"] and P.T[first].packs["production-science-pack"] and T.count < P.T[first].count) then first = n end
            if ok and (not late or T.count < P.T[late].count) then late = n end
          end
        end
        if first or late then f.add_research(first or late); lg("research " .. (first or late)) end
      end
      if t % 3600 == 0 and (S.idle2 or 0) > 120 then local w = {}; for i, b in pairs(P.carry) do local c = onbelts(i); if c.n > 0 then w[#w+1] = i .. " " .. c.n end end
        local fc, fi, fo = 0, 0, 0; for _, m in pairs(S.by.smelt) do if m.e.is_crafting() then fc = fc + 1 end; if not m.e.get_inventory(defines.inventory.crafter_input)[1].valid_for_read then fi = fi + 1 end; if m.e.get_fuel_inventory() and m.e.get_fuel_inventory().is_empty() then fo = fo + 1 end end
        lg("STUCK belts " .. table.concat(w, ", ") .. " furnaces " .. #S.by.smelt .. " crafting " .. fc .. " empty " .. fi .. " nofuel " .. fo .. " hand " .. S.hand) end
      if #S.lines < #P.belts and t % 300 == 0 then
        S.lines = {}
        for _, x in ipairs(P.belts) do
          local e = s.find_entities_filtered{position={x[2]+0.5, x[3]+0.5}, radius=0.4, type={"transport-belt","underground-belt","splitter"}}[1]
          if e then S.lines[#S.lines+1] = {e, x[1], x[4]} end
        end
      end
      -- once everything is built, the labs use up one pack of every kind a minute
      if S.done == #O and f.technologies["rocket-silo"].researched then
        if not S.drain then S.drain = t; lg("DRAIN starts") end
        for q, m in ipairs(S.by.LAB) do if (q + t/60) % 60 == 0 then local inv = m.e.get_inventory(defines.inventory.lab_input); for _, p in ipairs(PACKS) do inv.remove{name=p, count=1} end end end
      end
    end
  end
  for _ = 1, 40 do if S.now == nil and S.k > #O or S.busy > t then break end; act() end
  if t % 36000 == 0 and t > 0 then                                          -- what the makers of belts, arms and their parts hold
    for _, key in ipairs{"iron-gear-wheel","copper-cable","electronic-circuit","transport-belt","inserter","underground-belt","splitter","fast-transport-belt","steel-furnace","electric-mining-drill","assembling-machine-2"} do
      local z = {}; for _, m in pairs(S.by[key] or {}) do if m.e.valid and m.e.get_recipe() then local q = {}; for _, x in pairs(m.e.get_inventory(defines.inventory.crafter_input).get_contents()) do q[#q+1] = x.count .. " " .. x.name:gsub("%l+%-?", function(w) return w:sub(1,2) end) end
        z[#z+1] = string.format("%d,%d s%d %d%% %s", m.e.position.x, m.e.position.y, m.e.status, math.floor((m.e.products_finished - (m.pf or 0)) * m.e.get_recipe().energy / m.e.crafting_speed / 6), table.concat(q, "+")); m.pf = m.e.products_finished end end
      lg("MAKERS " .. key .. ": " .. table.concat(z, "; ")) end
  end
  if t % 108000 == 0 and t > 0 then
    local nm = {}; for k, v in pairs(defines.entity_status) do nm[v] = k end
    for _, key in ipairs{"automation-science-pack","logistic-science-pack","iron-gear-wheel","LAB","smelt","military-science-pack","chemical-science-pack","production-science-pack","utility-science-pack"} do
      local c = {}; for _, m in pairs(S.by[key] or {}) do local x = (nm[m.e.status] or "?") .. (m.c <= S.conn and "" or "*") .. (key == "smelt" and " " .. (m.s or "") or ""); c[x] = (c[x] or 0) + 1 end
      local z = {}; for i, n in pairs(c) do z[#z+1] = n .. " " .. i end; lg("DIAG " .. key .. ": " .. table.concat(z, ", "))
      if key ~= "smelt" then local m = (S.by[key] or {})[key == "LAB" and 12 or 2]; if m then local q = {}; for _, x in pairs(m.e.get_inventory(key == "LAB" and defines.inventory.lab_input or defines.inventory.crafter_input).get_contents()) do q[#q+1] = x.count .. " " .. x.name end; lg("DIAG   one holds " .. table.concat(q, ", ")) end end
    end
  end
  -- the machines that use or make a fluid and stand still, with the fluids that they hold
  if t % 108000 == 0 and t > 200000 then
    local nm = {}; for k, v in pairs(defines.entity_status) do nm[v] = k end
    for _, key in ipairs{"sulfuric-acid","sulfur","plastic-bar","lubricant","processing-unit","advanced-oil-processing","heavy-oil-cracking","light-oil-cracking","concrete"} do for n, m in pairs(S.by[key] or {}) do if n <= 6 then
      local q = {}; for i, x in pairs(m.e.get_fluid_contents()) do q[#q+1] = string.format("%.0f %s", x, i) end
      lg(string.format("FLUID %s (%.1f,%.1f) %s: %s", key, m.e.position.x, m.e.position.y, nm[m.e.status] or "?", table.concat(q, ", "))) end end end
  end
  if (t % 108000 == 0 or P.probe and t % 18000 == 0) and t > 200000 then local ok, er = pcall(function()
    local function has(b) local c = {}; for q = 1, b.get_max_transport_line_index() do for _, x in pairs(b.get_transport_line(q).get_contents()) do c[#c+1] = (q % 2 == 1 and "L " or "R ") .. x.name end end; table.sort(c); return table.concat(c, "+") end
    local ps = {}; for _, key in ipairs{"automation-science-pack","logistic-science-pack","iron-stick","assembling-machine-1"} do ps[#ps+1] = {key, (S.by[key] or {})[#(S.by[key] or {1})]} end
    if P.probe then local nm = {}; for k, v in pairs(defines.entity_status) do nm[v] = k end
      for _, r in ipairs{P.probe, "rocket-silo"} do for _, m in pairs(S.by[r] or {}) do local c = {}; for _, x in pairs(m.e.get_inventory(defines.inventory.crafter_input).get_contents()) do c[#c+1] = x.count .. " " .. x.name end
        lg(string.format("PROBE %s (%.1f,%.1f) %s made %d: ", r, m.e.position.x, m.e.position.y, nm[m.e.status] or "?", m.e.products_finished) .. table.concat(c, ", ")) end end end
    if P.probe then ps = {}; for _, m in pairs(S.by[P.probe] or {}) do if m.e.status == defines.entity_status.item_ingredient_shortage then ps[#ps+1] = {string.format("%s (%.1f,%.1f)", P.probe, m.e.position.x, m.e.position.y), m} end end end
    for _, pair in ipairs(ps) do local key, m = pair[1], pair[2]; if m then
      for _, i in pairs(s.find_entities_filtered{type="inserter", position=m.e.position, radius=3}) do if i.drop_target == m.e and i.pickup_target and i.pickup_target.type:find("belt") then
        local b, o, last = i.pickup_target, {}, nil
        for n = 1, 900 do local h = has(b); if h ~= last then o[#o+1] = string.format("%d,%d %s %s", b.position.x, b.position.y, b.type:sub(1,3), h == "" and "empty" or h); last = h end
          local nx = b.belt_neighbours.inputs; if b.type == "underground-belt" and b.belt_to_ground_type == "output" then nx = nil
            local dx, dy = ({[0]=0,[4]=-1,[8]=0,[12]=1})[b.direction], ({[0]=1,[4]=0,[8]=-1,[12]=0})[b.direction]
            for k = 1, 9 do local z = s.find_entities_filtered{name=b.name, position={b.position.x+dx*k, b.position.y+dy*k}, radius=0.3}[1]; if z and z.belt_to_ground_type == "input" and z.direction == b.direction then nx = {z}; break end end end
          b = nx and nx[1]; if not b then break end end
        lg("PATH " .. key .. " " .. (#o > 25 and #o or "") .. " " .. table.concat(o, " < "):sub(1, P.probe and 3000 or 1500))
      end end end end
  end); if not ok then lg("PATH failed " .. er) end end
  -- machines that have never made anything: what their inserters see
  if t % 108000 == 0 and t > 200000 then
    local n = 0; for _, m in pairs(S.mach) do if n < 9 and m.e.valid and m.e.type == "assembling-machine" and not m.h and m.e.get_recipe() and m.e.products_finished == 0 and m.e.status == defines.entity_status.item_ingredient_shortage then
      n = n + 1; local z = {}
      for _, i in pairs(s.find_entities_filtered{type="inserter", position=m.e.position, radius=3.2}) do if i.drop_target == m.e then
        local u = i.pickup_target; local c = {}; if u and u.type:find("belt") then for q = 1, 2 do for _, x in pairs(u.get_transport_line(q).get_contents()) do c[#c+1] = x.name end end end
        z[#z+1] = string.format("(%.1f,%.1f) s%d holds %s from %s [%s]", i.position.x, i.position.y, i.status, i.held_stack.valid_for_read and i.held_stack.name or "-", u and u.name or "nothing", table.concat(c, "+")) end end
      lg(string.format("NEVER %s (%.1f,%.1f): ", m.e.get_recipe().name, m.e.position.x, m.e.position.y) .. table.concat(z, "; ")) end end
  end
  if t % 18000 == 0 and t > 0 then
    local st = f.get_item_production_statistics(s); local l = {}
    for _, p in ipairs(PACKS) do local n = st.get_input_count(p); l[#l+1] = string.format("%.0f", (n - (S.rates[p] or 0))/5); S.rates[p] = n end
    if S.auto and S.auto[1] then local have = {}; for _, c in pairs(s.find_entities_filtered{name="steel-chest", position=S.auto[1].position, radius=45}) do for _, x in pairs(c.get_inventory(defines.inventory.chest).get_contents()) do have[x.name] = (have[x.name] or 0) + x.count end end
      local m, k, no = 0, 0, {}; for i, n in pairs(P.circuit.want) do m = m + 1; if (have[i] or 0) >= n * 0.9 then k = k + 1 else no[#no+1] = i .. " " .. (have[i] or 0) end end; local w = {}; for i, n in pairs(have) do if not P.circuit.want[i] then w[#w+1] = i .. " " .. n end end
      lg("AUTO " .. k .. " of " .. m .. " stocked; not " .. table.concat(no, ", ") .. " | materials " .. table.concat(w, ", ")) end
    do local c = {}; for _, m in pairs(S.by.smelt or {}) do if m.e.valid then local x = math.floor(m.x/12)*12 .. "," .. math.floor(m.y/60)*60; c[x] = c[x] or {}; local q = m.e.status; c[x][q] = (c[x][q] or 0) + 1 end end
      local w = {}; for x, l in pairs(c) do local z = {}; for q, n in pairs(l) do for k, v in pairs(defines.entity_status) do if v == q then q = k break end end z[#z+1] = q .. "=" .. n end; w[#w+1] = x .. " " .. table.concat(z, " ") end; lg("SMELT " .. table.concat(w, "; ")) end
    do local w = {}; for _, i in ipairs{"advanced-circuit", "speed-module", "productivity-module", "electric-furnace", "rail", "processing-unit", "concrete", "low-density-structure", "assembling-machine-3", "beacon", "roboport", "construction-robot", "electric-engine-unit", "steel-plate", "plastic-bar"} do w[#w+1] = i .. " " .. st.get_input_count(i) end; lg("MADE " .. table.concat(w, ", ")) end
    if game.tick % 180000 < 18000 and S.trips then local w = {}; for k, n in pairs(S.trips) do if n > 20 then w[#w+1] = k .. " " .. math.floor(n) end end; lg("TRIPS " .. table.concat(w, "; ")); S.trips = {} end
    lg(string.format("RATE %s | nil " .. (S.nbad or 0) .. " | orders %d/%d pieces %d machines %d | ore %d hand %d belt %d | kW %d load %.2f | drills %d+%d | %s | coal by hand %d times, %d s of walking | flown %d | time: %s", table.concat(l, " "), S.done, #O, S.placed, #S.mach, S.mined, S.hand, S.belt, S.supply or 0, S.load or 0, S.drills, S.burners, f.current_research and f.current_research.name or "-", S.coals or 0, S.coal or 0, S.flown or 0, names()))
    if S.done < 14 then local z = {}; for _, m in pairs(S.by.smelt or {}) do if m.dr then local o = m.e.get_output_inventory()[1]; local i = m.e.get_inventory(defines.inventory.crafter_input)[1]; local u = m.e.get_fuel_inventory()[1]
      z[#z+1] = string.format("%s %d>%s%d f%d s%d", m.dr:sub(1, 2), i.valid_for_read and i.count or 0, o.valid_for_read and o.name:sub(1, 2) or "", o.valid_for_read and o.count or 0, u.valid_for_read and u.count or 0, m.e.status) end end; lg("  furnaces " .. table.concat(z, ", ")) end
    if O[S.k] and S.done > 10 then
      local z = {}; for i, n in pairs(wants(O[S.k])) do if (S.inv[i] or 0) + (S.stock[i] and S.stock[i].n or 0) < n then for _, m in pairs(S.by[RI[i] or ""] or {}) do local q = {}
        for _, c in pairs(m.e.get_inventory(defines.inventory.crafter_input).get_contents()) do q[#q+1] = c.count .. " " .. c.name end
        for _, y in pairs((R[RI[i]] or {}).i or {}) do local short = m.e.get_item_count(y[1]) < y[2] and S.by[RI[y[1]] or ""]
          for _, u in pairs(short or {}) do local w = {}; for _, c in pairs(u.e.get_inventory(defines.inventory.crafter_input).get_contents()) do w[#w+1] = c.count .. " " .. c.name end
            q[#q+1] = "| no " .. y[1] .. ": its maker s" .. u.e.status .. " (" .. u.x .. "," .. u.y .. ") has " .. table.concat(w, " ") end end
        z[#z+1] = i .. " s" .. m.e.status .. " (" .. m.x .. "," .. m.y .. ") [" .. table.concat(q, " ") .. "] stock " .. (S.stock[i] and S.stock[i].n or 0) end end end
      if #z > 0 then lg("  short: " .. table.concat(z, "; "):sub(1, 900)) end
    end
    if (S.idle2 or 0) > 60 then
      local z = {}; for _, m in pairs(S.mach) do if m.t == "assembling-machine" and #z < 14 then local r = m.e.get_recipe(); local q = {}
        for _, v in pairs{defines.inventory.crafter_input, defines.inventory.crafter_output} do for _, c in pairs(m.e.get_inventory(v).get_contents()) do q[#q+1] = c.count .. " " .. c.name end; q[#q+1] = ">" end
        z[#z+1] = (r and r.name or "-") .. " s" .. m.e.status .. " [" .. table.concat(q, " ") .. "]" end end; lg("  machines " .. table.concat(z, ", "))
      z = {}; for _, j in pairs(jobs or {}) do z[#z+1] = j.key .. (j.direct and " direct" or "") .. (j.skip and " skip" or "") .. ((S.bad[j.key] or 0) > t and " bad" or "") end; lg("  jobs " .. table.concat(z, "; "):sub(1, 600)) end
    local h = O[S.k]; if h then local z = {}; for i, n in pairs(wants(h)) do if (S.inv[i] or 0) < n then z[#z+1] = i .. " " .. (S.inv[i] or 0) .. "/" .. n end end; local iv = {}; for i, n in pairs(S.inv) do if n > 0 then iv[#iv+1] = n .. " " .. i end end
      local cr = S.starter.e.get_recipe(); lg("  has " .. table.concat(iv, ", "):sub(1, 900)); lg("  starter " .. (cr and cr.name or "-") .. " status " .. S.starter.e.status .. " wait " .. #S.wait .. " jobs " .. #(jobs or {})); lg("  head order " .. S.k .. " lacks " .. table.concat(z, ", ")); local y = {}; if O[S.k] then for i, n in pairs(wants(O[S.k])) do local h = (S.inv[i] or 0) + (S.stock and S.stock[i] and S.stock[i].n or 0); if h < n then y[#y+1] = i .. " " .. h .. "/" .. n end end end; lg("  not even in the mall: " .. table.concat(y, ", ")) end
  end
end)
script.on_event(defines.events.on_research_finished, function(ev)
  if not S then return end
  lg("tech " .. ev.research.name)
  if ev.research.name == "advanced-oil-processing" then spend(20, "placing") end
  if ev.research.name == "oil-processing" then for _, m in pairs(S.wait) do local q = E[m.k]; if q and q.r0 and f.recipes[q.r0].enabled then recipe(m.e, q.r0, q) end end end
  for j = #S.wait, 1, -1 do local m = S.wait[j]; if f.recipes[m.r].enabled then recipe(m.e, m.r, E[m.k]); table.remove(S.wait, j) end end
end)
