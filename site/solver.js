// Production maths for the calculator. No page code here, so tools/test_solver.mjs can test it.

const SUPPLY = 'supply';
// Used when several recipes make an item and none has the item's own name.
const DEFAULTS = {
  'petroleum-gas': ['advanced-oil-processing', 'basic-oil-processing'], 'light-oil': ['advanced-oil-processing'],
  'heavy-oil': ['advanced-oil-processing'], 'solid-fuel': ['solid-fuel-from-light-oil'], nutrients: ['nutrients-from-bioflux'],
  'uranium-235': ['uranium-processing'], 'uranium-238': ['uranium-processing'], 'molten-iron': ['iron-ore-melting'],
  'molten-copper': ['copper-ore-melting'], 'copper-bacteria': ['copper-bacteria-cultivation'],
  'iron-bacteria': ['iron-bacteria-cultivation'], ice: ['oxide-asteroid-crushing', 'ammoniacal-solution-separation'],
  'yumako-seed': ['yumako-processing'], 'jellynut-seed': ['jellynut-processing'],
  steam: ['boil-water'], 'fluoroketone-hot': ['fluoroketone'], 'sulfuric-acid': ['sulfuric-acid'],
  spoilage: [SUPPLY], 'metallic-asteroid-chunk': [SUPPLY], 'carbonic-asteroid-chunk': [SUPPLY],
  'oxide-asteroid-chunk': [SUPPLY], 'promethium-asteroid-chunk': [SUPPLY],
};
const CRACKING = ['heavy-oil-cracking', 'light-oil-cracking'];
// Far above the raw cost of anything, so a shortfall only shows when a chain really cannot feed itself.
const SHORTFALL = 1e7;

// Collected by hand or by drones, so a chain on that planet can start from them.
const STARTERS = ['tree-seed', 'yumako-seed', 'jellynut-seed', 'pentapod-egg', 'spoilage', 'raw-fish', 'metallic-asteroid-chunk', 'carbonic-asteroid-chunk', 'oxide-asteroid-chunk', 'promethium-asteroid-chunk'];
const FOUND = { 'space-platform': STARTERS.slice(6), nauvis: ['tree-seed', 'raw-fish'], gleba: STARTERS.slice(1, 5) };

export function makeModel(data) {
  const makers = {}; // item -> recipes with a positive net yield
  const add = ([id, r]) => {
    for (const [item, n] of r.out)
      if (n > (r.in.find(i => i[0] === item)?.[1] ?? 0) && !makers[item]?.includes(id)) (makers[item] ??= []).push(id);
  };
  Object.entries(data.recipes).filter(([, r]) => !r.recycle).forEach(add);
  // Fulgora gets its plates by recycling what the scrap gives. Recycling ore out of concrete is never worth it.
  const second = data.recipes['scrap-recycling'].out.toSorted((a, b) => b[1] - a[1]).map(([i]) => `recycle-${i}`).filter(id => data.recipes[id] && id !== 'recycle-concrete')
    .sort((a, b) => (b === 'recycle-copper-cable') - (a === 'recycle-copper-cable'));
  second.forEach(id => add([id, data.recipes[id]]));
  return { ...data, makers, second: new Set(second) };
}

const fits = (m, r) => r.categories.some(c => m.categories.includes(c));
const meets = (surface, where) => Object.entries(where ?? {}).every(([k, [lo, hi]]) => (lo == null || surface[k] >= lo) && (hi == null || surface[k] <= hi));

/** Planets where a recipe can run, in a given building or in any. */
export function planetsFor(model, recipeId, machineId) {
  const r = model.recipes[recipeId], found = r.raw && !recipeId.startsWith('farm-');
  return Object.keys(model.planets).filter(p => {
    const { surface, raw } = model.planets[p];
    if (!meets(surface, r.where) || (found && !raw.includes(recipeId))) return false;
    return !machineId || meets(surface, model.machines[machineId].where);
  });
}
const allPlanets = (model, state) => !state.planets || Object.keys(model.planets).every(p => state.planets.includes(p));
const allowed = (model, recipeId, machineId, state) => allPlanets(model, state) || planetsFor(model, recipeId, machineId).some(p => state.planets.includes(p));

/** Unlocked buildings that can run a recipe on the chosen planets, best first. */
export function machinesFor(model, recipeId, state) {
  const r = model.recipes[recipeId],
    // A biochamber burns nutrients, so it is only the default for recipes that belong to it first.
    value = m => m.speed * (1 + m.productivity) * (m.fuel?.includes('nutrients') && r.categories[0] !== 'organic' ? 0.01 : 1);
  return Object.keys(model.machines).filter(id => (state.unlocked.has(id) || model.machines[id].always) && fits(model.machines[id], r) && allowed(model, recipeId, id, state))
    .sort((a, b) => value(model.machines[b]) - value(model.machines[a]) || model.machines[b].slots - model.machines[a].slots);
}

/** Recipes for an item that the unlocked buildings can run on the chosen planets. */
export function recipesFor(model, item, state) {
  const scrap = allowed(model, 'mine-scrap', '', state);
  return (model.makers[item] ?? []).filter(r => (scrap || !model.second.has(r)) && machinesFor(model, r, state).length);
}

/** Buildings that would make an item, whether or not they are unlocked. */
export function buildingsFor(model, item) {
  const all = model.makers[item] ?? [], direct = all.filter(r => r !== 'scrap-recycling' && !model.second.has(r));
  return Object.keys(model.machines).filter(m => (direct.length ? direct : all).some(r => fits(model.machines[m], model.recipes[r])));
}

// What the chosen planets can make from their own ground, with the round in which each item first appears.
const reach = new WeakMap();
function reachable(model, state) {
  let have = reach.get(state);
  if (have) return have;
  reach.set(state, have = new Map());
  for (const p of state.planets ?? Object.keys(model.planets)) for (const i of FOUND[p] ?? []) have.set(i, 0);
  const left = new Set(Object.keys(model.items).flatMap(i => recipesFor(model, i, state)));
  for (let round = 1, more = true; more; round++) {
    const ready = [...left].filter(r => model.recipes[r].in.every(([i]) => have.has(i)));
    more = ready.length > 0;
    for (const r of ready) { left.delete(r); for (const [i] of model.recipes[r].out) if (!have.has(i)) have.set(i, round); }
  }
  return have;
}

/** The recipe the plan uses for an item, or 'supply'. A target is made here even when nothing in it is local. */
export function chosenRecipe(model, item, state, target = false) {
  const all = recipesFor(model, item, state), pick = state.recipes[item];
  if (pick === SUPPLY || all.includes(pick)) return pick;
  const have = reachable(model, state), everywhere = allPlanets(model, state), inputs = r => model.recipes[r].in.map(([i]) => i);
  let options = all.filter(r => inputs(r).every(i => have.has(i)));
  if (!everywhere) {
    if (item === 'raw-fish') return SUPPLY; // the nutrients to breed fish come from fish
    // Without a local source, make it from what the planet has plus a delivery. Nobody ships fluids or scrap.
    if (!options.length) options = all.filter(r => inputs(r).some(i => have.has(i)) && inputs(r).every(i => have.has(i) || !(model.items[i].fluid || i === 'scrap')));
    if (!options.length && !target) return SUPPLY;
    // Coal from carbon from coal: skip a recipe when its ingredient can only come from the item itself.
    const circular = r => inputs(r).some(i => { const q = have.get(i) === 0 ? [] : recipesFor(model, i, state); return q.length && q.every(x => inputs(x).includes(item)); });
    const straight = options.filter(r => !circular(r));
    if (options.length && !straight.length && !target) return SUPPLY;
    if (straight.length) options = straight;
  }
  if (!options.length) options = all;
  if (state.casting || (!everywhere && !have.has('iron-ore'))) {
    const cast = options.find(r => r.startsWith('casting-') || r === 'concrete-from-molten-iron');
    if (cast) return cast;
  }
  const raw = options.find(r => model.recipes[r].raw);
  if (!everywhere) {
    if (raw) return raw;
    const early = r => inputs(r).every(i => have.get(i) < have.get(item));
    // On Fulgora the scrap already holds many parts, and the plates for the usual recipe come out of those parts.
    if (options.includes('scrap-recycling') && !options.some(r => r !== 'scrap-recycling' && early(r))) return 'scrap-recycling';
    // Where water only comes from steam, steam has to come from acid. On platforms, sulfur comes from asteroids and not from oil.
    if (['steam', 'sulfur'].includes(item) && options.some(early)) options = options.filter(early);
  }
  const preferred = DEFAULTS[item]?.find(r => r === SUPPLY || options.includes(r));
  return preferred ?? raw ?? options.find(r => r === item) ?? options[0] ?? SUPPLY;
}

export const moduleAllowed = (model, machine, recipe, module) => {
  const m = model.modules[module];
  if (!m || !machine.slots) return false;
  if (m.kind === 'productivity') return machine.effects.includes('productivity') && recipe.productivity;
  if (m.kind === 'quality') return machine.effects.includes('quality') && recipe.quality;
  return m.kind === 'speed' ? machine.effects.includes('speed') : machine.effects.includes('consumption');
};

/** Module effects at a quality. Quality adds 30% per level to the good effects and leaves the bad ones alone. */
function moduleEffects(model, module, quality) {
  const m = model.modules[module], k = 1 + 0.3 * model.qualities[quality].level;
  return { speed: m.speed * (m.speed > 0 ? k : 1), productivity: m.productivity * k, consumption: m.consumption * (m.consumption < 0 ? k : 1),
    quality: m.quality * (m.quality > 0 ? k : 1) };
}

/** Speed, yield and power of one building that runs one recipe. A step that aims for quality has its own key and default module. */
export function setup(model, recipeId, state, loop) {
  const key = loop?.key ?? recipeId, recipe = model.recipes[recipeId], own = state.setups[key] ?? {};
  const options = machinesFor(model, recipeId, state);
  const machineId = options.includes(own.machine) ? own.machine : options[0];
  const machine = model.machines[machineId];
  const canUse = m => (loop || model.modules[m]?.kind !== 'quality') && state.unlocked.has(m) && moduleAllowed(model, machine, recipe, m);
  // One entry per slot. A single name fills every slot, and the second default covers buildings that refuse the first.
  const wanted = own.modules ?? own.module ?? loop?.module ?? [state.module, state.module2].find(m => m && canUse(m)) ?? '';
  const modules = Array.from({ length: machine.slots }, (_, i) => (Array.isArray(wanted) ? wanted[i] : wanted)).map(m => (m && canUse(m) ? m : ''));
  const plain = !loop && machine.kind === 'crafting' && own.beacons == null; // the default beacons apply
  const inBeacon = m => state.unlocked.has(m) && ['speed', 'efficiency'].includes(model.modules[m]?.kind);
  const beaconWanted = own.beaconModules ?? own.beaconModule ?? (plain ? state.beaconModule : '');
  const beaconModules = Array.from({ length: model.beacon.slots }, (_, i) => (Array.isArray(beaconWanted) ? beaconWanted[i] : beaconWanted)).map(m => (m && inBeacon(m) ? m : ''));
  const beacons = state.unlocked.has('beacon') && machine.beacons && beaconModules.some(Boolean) ? Math.max(0, Math.floor((plain ? state.beacons : own.beacons) ?? 0)) : 0;
  const usable = q => (q === 'normal' || (model.qualities[q] && state.unlocked.has(q)) ? q : 'normal');
  // Drills, pumps and towers do not get faster with quality.
  const hasQuality = machine.kind === 'crafting';
  const quality = hasQuality ? usable(own.quality ?? state.quality ?? 'normal') : 'normal';
  const moduleQuality = usable(own.moduleQuality ?? state.moduleQuality ?? 'normal'), beaconQuality = usable(state.beaconQuality ?? 'normal');
  const faster = 1 + 0.3 * model.qualities[quality].level;
  const bonus = { speed: 0, productivity: machine.productivity, consumption: 0, quality: 0 };
  for (const m of modules.filter(Boolean)) for (const e in bonus) bonus[e] += moduleEffects(model, m, moduleQuality)[e];
  if (beacons) {
    const b = model.beacon, k = beacons * (b.efficiency + b.per_level * model.qualities[beaconQuality].level) * b.profile[Math.min(beacons, b.profile.length) - 1];
    for (const m of beaconModules.filter(Boolean)) for (const e of ['speed', 'consumption', 'quality']) bonus[e] += moduleEffects(model, m, beaconQuality)[e] * k;
  }
  if (recipeId.startsWith('mine-')) bonus.productivity += (state.mining ?? 0) / 100;
  for (const [id, b] of Object.entries(model.bonuses)) bonus.productivity += (b.recipes[recipeId] ?? 0) * (state.bonuses[id] ?? 0);
  // The game caps recipe productivity at +300%. Mining has no cap.
  if (!recipeId.startsWith('mine-')) bonus.productivity = Math.min(3, bonus.productivity);
  const speed = machine.speed * faster * Math.max(0.2, 1 + bonus.speed);
  // A better boiler burns more fuel to make more steam. Other buildings keep their power use.
  const power = machine.power * (machineId === 'boiler' ? faster : 1) * Math.max(0.2, 1 + bonus.consumption);
  const flows = {}, add = (item, n) => { flows[item] = (flows[item] ?? 0) + n; };
  for (const [item, n] of recipe.in) add(item, -n);
  for (const [item, n, fixed] of recipe.out) add(item, n + (n - fixed) * bonus.productivity);
  let crafts = speed / recipe.time; // per second, for one building
  // A silo takes no new rocket until the last one is gone, however fast it makes the parts.
  let rockets = 0;
  if (recipeId === 'rocket-part') {
    const each = model.silo.parts / (1 + bonus.productivity);
    crafts = Math.min(crafts, each / (model.silo.ticks[quality] / 60));
    rockets = crafts / each;
  }
  let fuel = '', fuelUse = 0;
  if (machine.energy === 'burner') {
    fuel = machine.fuel.includes('chemical') ? state.fuel : Object.keys(model.items).find(i => machine.fuel.includes(model.items[i].fuel?.[0]));
    fuelUse = power / model.items[fuel].fuel[1] / crafts;
    add(fuel, -fuelUse);
  }
  return { key, recipeId, recipe, machineId, machine, options, modules, beaconModules, beacons, rockets, beaconQuality, quality, moduleQuality, hasQuality, bonus, crafts, flows, fuel, fuelUse,
    electric: machine.energy === 'electric' ? power : 0, drain: machine.drain };
}

/** Minimise cost subject to rows * x = need, x >= 0. The last columns must be an identity matrix. */
function simplex(columns, need, cost) {
  const m = need.length, n = columns.length, eps = 1e-9;
  const t = need.map((b, i) => Float64Array.from([...columns.map(c => c[i] ?? 0), b]));
  const basis = need.map((_, i) => n - m + i);
  const z = Float64Array.from([...cost, 0]);
  basis.forEach((b, i) => { const c = cost[b]; for (let j = 0; j <= n; j++) z[j] -= c * t[i][j]; });
  for (let step = 0; step < 20000; step++) {
    let col = -1;
    if (step < 5000) { let low = -eps; for (let j = 0; j < n; j++) if (z[j] < low) { low = z[j]; col = j; } }
    else for (let j = 0; j < n && col < 0; j++) if (z[j] < -eps) col = j; // Bland's rule, which cannot cycle
    if (col < 0) {
      const x = new Float64Array(n);
      basis.forEach((b, i) => { x[b] = Math.max(0, t[i][n]); });
      return x;
    }
    let row = -1, best = Infinity;
    for (let i = 0; i < m; i++) if (t[i][col] > eps) {
      const q = t[i][n] / t[i][col];
      if (q < best - 1e-12 || (q <= best + 1e-12 && basis[i] < basis[row])) { best = q; row = i; }
    }
    if (row < 0) break;
    const p = t[row][col];
    for (let j = 0; j <= n; j++) t[row][j] /= p;
    for (const r of [...t.filter((_, i) => i !== row), z]) {
      const f = r[col];
      if (f) for (let j = 0; j <= n; j++) r[j] -= f * t[row][j];
    }
    basis[row] = col;
  }
  throw new Error('No solution found');
}

export const withQuality = (item, quality) => (quality === 'normal' ? item : `${item}@${quality}`);
export const splitQuality = key => { const [item, quality = 'normal'] = key.split('@'); return { item, quality }; };

/** Average share of each quality in the output, from the quality of the ingredients up to the best one unlocked. */
export function qualityShares(chance, from, count) {
  const c = Math.min(1, Math.max(0, chance)), atLeast = i => (i === from ? 1 : i < count ? c * 0.1 ** (i - from - 1) : 0);
  return Array.from({ length: count }, (_, i) => (i < from ? 0 : atLeast(i) - atLeast(i + 1)));
}

/**
 * Make one item of a quality: craft with quality modules, recycle what falls short, and craft again from the better parts.
 * Returns the steps for one item per second, the normal parts they need and what is left over.
 */
export function upcycle(model, item, quality, state) {
  const names = Object.keys(model.qualities), goal = names.indexOf(quality);
  const count = Math.max(goal, ...names.map((q, i) => (state.unlocked.has(q) ? i : 0))) + 1;
  const best = Object.keys(model.modules).filter(m => model.modules[m].kind === 'quality' && state.unlocked.has(m)).at(-1) ?? '';
  const recipeId = chosenRecipe(model, item, state, true), solid = i => !model.items[i].fluid, steps = [];
  if (recipeId === SUPPLY) return null;
  const step = (id, from) => {
    const crafting = id === recipeId, q = names[from];
    const s = setup(model, id, state, { key: `${id}@${q}@${quality}`, module: crafting && from === goal ? undefined : best });
    const flows = {}, add = (k, n) => { flows[k] = (flows[k] ?? 0) + n; };
    for (const [i, n] of s.recipe.in) add(solid(i) ? withQuality(i, q) : i, -n);
    const shares = qualityShares(s.recipe.quality ? s.bonus.quality : 0, from, count);
    for (const [i, n, fixed] of s.recipe.out) {
      const total = n + (n - fixed) * s.bonus.productivity;
      if (!solid(i)) add(i, total);
      else shares.forEach((share, k) => { if (share) add(withQuality(i, names[k]), total * share); });
    }
    if (s.fuel) add(s.fuel, -s.fuelUse);
    steps.push({ ...s, flows, loop: { item, quality: q, goal: quality, crafting } });
  };
  const parts = model.recipes[recipeId].in.some(([i]) => solid(i)), recycle = `recycle-${item}`;
  for (let i = 0; i <= goal; i++) if (i === 0 || parts) step(recipeId, i);
  if (model.recipes[recycle] && machinesFor(model, recycle, state).length) for (let i = 0; i < goal; i++) step(recycle, i);

  const rows = [...new Set(steps.flatMap(s => Object.keys(s.flows)))], wanted = withQuality(item, quality);
  if (!rows.includes(wanted)) rows.push(wanted);
  const bought = k => k !== item && !k.includes('@');
  const columns = steps.map(s => Object.fromEntries(rows.map((k, i) => [i, s.flows[k] ?? 0])));
  // Every normal part goes in through the first step, so the fewest crafts there is also the cheapest loop.
  const cost = steps.map((s, i) => (i === 0 ? 1e-2 : 1e-8 / s.crafts));
  rows.forEach((_, i) => { columns.push({ [i]: -1 }); cost.push(0); });
  rows.forEach((k, i) => { columns.push({ [i]: 1 }); cost.push(bought(k) ? 1e-6 / Math.max(1, -(steps[0].flows[k] ?? 0)) : SHORTFALL); });
  const x = simplex(columns, rows.map(k => (k === wanted ? 1 : 0)), cost), n = steps.length, r = rows.length;
  const pick = (offset, keep) => Object.fromEntries(rows.map((k, i) => [k, x[offset + i]]).filter(([k, v]) => v > 1e-9 && keep(k)));
  return { steps: steps.map((s, i) => ({ ...s, rate: x[i] })), spare: pick(n, () => true), parts: pick(n + r, bought), missing: pick(n + r, k => !bought(k)) };
}

/**
 * state: { targets: [{item, amount, unit: 'min' | 's' | 'h' | 'machines', quality}], unlocked: Set, recipes: {item: recipe | 'supply'},
 *          setups: {step key: {machine, modules: one per slot, or module for all, beacons, beaconModules or beaconModule, quality, moduleQuality}},
 *          planets: where to build, or nothing for everywhere,
 *          module, module2: for buildings that refuse the first, beacons and beaconModule: on every crafting building, quality, moduleQuality, beaconQuality, fuel, mining, bonuses, casting,
 *          beaconReach: buildings that share one beacon }
 * All rates in the result are per second.
 */
export function solve(model, state) {
  const need = {}, targets = [], loops = [], missing = {}, extra = {};
  const add = (list, k, n) => { list[k] = (list[k] ?? 0) + n; };
  for (const t of state.targets) {
    if (!(t.amount > 0) || !model.items[t.item]) continue;
    let rate = t.amount / ({ s: 1, h: 3600 }[t.unit] ?? 60);
    if (t.quality && t.quality !== 'normal' && !model.items[t.item].fluid) {
      const u = upcycle(model, t.item, t.quality, state);
      if (!u) { add(missing, withQuality(t.item, t.quality), rate); continue; }
      for (const s of u.steps) {
        const same = loops.find(l => l.key === s.key);
        if (same) same.rate += s.rate * rate; else loops.push({ ...s, rate: s.rate * rate });
      }
      for (const [k, n] of Object.entries(u.parts)) { add(need, k, n * rate); targets.push(k); }
      for (const [k, n] of Object.entries(u.spare)) add(extra, k, n * rate);
      for (const [k, n] of Object.entries(u.missing)) add(missing, k, n * rate);
      continue;
    }
    if (t.unit === 'machines') {
      const id = chosenRecipe(model, t.item, state, true);
      if (id !== SUPPLY) { const s = setup(model, id, state); rate = t.amount * s.crafts * s.flows[t.item]; }
    }
    need[t.item] = (need[t.item] ?? 0) + rate;
    targets.push(t.item);
  }
  const choice = {}, active = new Map(), order = [], queue = [...targets];
  const use = id => {
    if (active.has(id)) return;
    const s = setup(model, id, state);
    active.set(id, s);
    queue.push(...Object.keys(s.flows).filter(i => s.flows[i] < 0));
    for (const item in s.flows) if (!order.includes(item)) order.push(item);
  };
  for (;;) {
    while (queue.length) {
      const item = queue.shift();
      if (item in choice) continue;
      if (!order.includes(item)) order.push(item);
      choice[item] = chosenRecipe(model, item, state, targets.includes(item));
      if (choice[item] !== SUPPLY) use(choice[item]);
    }
    // Oil recipes give a fixed mix, so cracking must be able to balance it.
    for (const id of CRACKING) {
      const from = id === CRACKING[0] ? 'heavy-oil' : 'light-oil';
      if (!active.has(id) && [...active.values()].some(s => s.flows[from] > 0) && machinesFor(model, id, state).length) use(id);
    }
    if (!queue.length) break;
  }
  const row = Object.fromEntries(order.map((item, i) => [item, i])), plans = [...active.values()];
  const columns = [], cost = [];
  for (const s of plans) {
    const c = {};
    for (const item in s.flows) c[row[item]] = s.flows[item];
    columns.push(c);
    const drawn = s.recipe.raw ? s.recipe.out.reduce((sum, [i, n]) => sum + n * (i === 'water' || i === 'lava' ? 1e-5 : model.items[i].fluid ? 0.01 : 1), 0) : 0;
    cost.push(drawn + 1e-6 / s.crafts);
  }
  order.forEach((_, i) => { columns.push({ [i]: -1 }); cost.push(0); });
  order.forEach((item, i) => { columns.push({ [i]: 1 }); cost.push(choice[item] === SUPPLY ? (model.items[item].fluid ? 0.01 : 1) : SHORTFALL); });
  const x = order.length ? simplex(columns, order.map(i => need[i] ?? 0), cost) : [];
  const p = plans.length, k = order.length, tiny = 1e-7;
  const steps = [...loops, ...plans.map((s, i) => ({ ...s, rate: x[i] }))].map(s => {
    const count = s.rate / s.crafts, whole = Math.ceil(count - 1e-6);
    // Each building needs its own set of beacons in range, and neighbours can share them.
    const beaconCount = s.beacons && whole ? Math.max(s.beacons, Math.ceil(whole * s.beacons / Math.max(1, state.beaconReach ?? 1))) : 0;
    const beaconWatts = beaconCount * model.beacon.power * model.qualities[s.beaconQuality].beacon_power;
    return { ...s, count, beaconCount, beaconWatts, watts: count * s.electric + whole * s.drain + beaconWatts };
  }).filter(s => s.rate > tiny && s.count > tiny);
  const list = offset => order.map((item, i) => ({ item, rate: x[offset + i], choice: choice[item] })).filter(e => e.rate > tiny);
  // Everything an item's makers and suppliers bring in, for the belt count.
  const made = {};
  for (const s of steps) for (const [item, n] of Object.entries(s.flows)) if (n > 0) made[item] = (made[item] ?? 0) + n * s.rate;
  const rest = o => Object.entries(o).map(([item, rate]) => ({ item, rate, choice: 'loop' })).filter(e => e.rate > tiny);
  return { steps, spare: [...rest(extra), ...list(p)], supplied: [...rest(missing), ...list(p + k)], made, choice, order, watts: steps.reduce((sum, s) => sum + s.watts, 0) };
}
