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
  'fluoroketone-hot': ['fluoroketone'], 'sulfuric-acid': ['sulfuric-acid'],
  spoilage: [SUPPLY], 'metallic-asteroid-chunk': [SUPPLY], 'carbonic-asteroid-chunk': [SUPPLY],
  'oxide-asteroid-chunk': [SUPPLY], 'promethium-asteroid-chunk': [SUPPLY],
};
const CRACKING = ['heavy-oil-cracking', 'light-oil-cracking'];
// Far above the raw cost of anything, so a shortfall only shows when a chain really cannot feed itself.
const SHORTFALL = 1e7;

export function makeModel(data) {
  const makers = {}; // item -> recipes with a positive net yield
  for (const [id, r] of Object.entries(data.recipes).filter(([, r]) => !r.recycle))
    for (const [item, n] of r.out)
      if (n > (r.in.find(i => i[0] === item)?.[1] ?? 0)) (makers[item] ??= []).push(id);
  return { ...data, makers };
}

const fits = (m, r) => r.categories.some(c => m.categories.includes(c));

/** Unlocked buildings that can run a recipe, best first. */
export function machinesFor(model, recipeId, unlocked) {
  const r = model.recipes[recipeId], 
    // A biochamber burns nutrients, so it is only the default for recipes that belong to it first.
    value = m => m.speed * (1 + m.productivity) * (m.fuel?.includes('nutrients') && r.categories[0] !== 'organic' ? 0.01 : 1);
  return Object.keys(model.machines).filter(id => unlocked.has(id) && fits(model.machines[id], r))
    .sort((a, b) => value(model.machines[b]) - value(model.machines[a]) || model.machines[b].slots - model.machines[a].slots);
}

/** Recipes for an item that the unlocked buildings can run. */
export const recipesFor = (model, item, unlocked) => (model.makers[item] ?? []).filter(r => machinesFor(model, r, unlocked).length);

/** Buildings that would make an item, whether or not they are unlocked. */
export function buildingsFor(model, item) {
  const all = model.makers[item] ?? [], direct = all.filter(r => r !== 'scrap-recycling');
  return Object.keys(model.machines).filter(m => (direct.length ? direct : all).some(r => fits(model.machines[m], model.recipes[r])));
}

export function chosenRecipe(model, item, state) {
  const options = recipesFor(model, item, state.unlocked), pick = state.recipes[item];
  if (pick === SUPPLY || options.includes(pick)) return pick;
  if (state.casting) {
    const cast = options.find(r => r.startsWith('casting-') || r === 'concrete-from-molten-iron');
    if (cast) return cast;
  }
  const preferred = DEFAULTS[item]?.find(r => r === SUPPLY || options.includes(r));
  return preferred ?? options.find(r => model.recipes[r].raw) ?? options.find(r => r === item) ?? options[0] ?? SUPPLY;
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
  const options = machinesFor(model, recipeId, state.unlocked);
  const machineId = options.includes(own.machine) ? own.machine : options[0];
  const machine = model.machines[machineId];
  const wanted = own.module ?? loop?.module ?? state.module;
  const module = wanted && (loop || model.modules[wanted]?.kind !== 'quality') && state.unlocked.has(wanted) && moduleAllowed(model, machine, recipe, wanted) ? wanted : '';
  const beaconModule = state.unlocked.has('beacon') && machine.beacons && state.unlocked.has(own.beaconModule) ? own.beaconModule : '';
  const beacons = beaconModule ? Math.max(0, Math.floor(own.beacons ?? 0)) : 0;
  const usable = q => (q === 'normal' || (model.qualities[q] && state.unlocked.has(q)) ? q : 'normal');
  // Drills, pumps and towers do not get faster with quality.
  const hasQuality = machine.kind === 'crafting';
  const quality = hasQuality ? usable(own.quality ?? state.quality ?? 'normal') : 'normal';
  const moduleQuality = usable(own.moduleQuality ?? state.moduleQuality ?? 'normal'), beaconQuality = usable(state.beaconQuality ?? 'normal');
  const faster = 1 + 0.3 * model.qualities[quality].level;
  const bonus = { speed: 0, productivity: machine.productivity, consumption: 0, quality: 0 };
  if (module) for (const e in bonus) bonus[e] += moduleEffects(model, module, moduleQuality)[e] * machine.slots;
  if (beacons) {
    const b = model.beacon, k = beacons * b.slots * (b.efficiency + b.per_level * model.qualities[beaconQuality].level) * b.profile[Math.min(beacons, b.profile.length) - 1];
    for (const e of ['speed', 'consumption', 'quality']) bonus[e] += moduleEffects(model, beaconModule, beaconQuality)[e] * k;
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
  const crafts = speed / recipe.time; // per second, for one building
  let fuel = '', fuelUse = 0;
  if (machine.energy === 'burner') {
    fuel = machine.fuel.includes('chemical') ? state.fuel : Object.keys(model.items).find(i => machine.fuel.includes(model.items[i].fuel?.[0]));
    fuelUse = power / model.items[fuel].fuel[1] / crafts;
    add(fuel, -fuelUse);
  }
  return { key, recipeId, recipe, machineId, machine, options, module, beaconModule, beacons, beaconQuality, quality, moduleQuality, hasQuality, bonus, crafts, flows, fuel, fuelUse,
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
  const recipeId = chosenRecipe(model, item, state), solid = i => !model.items[i].fluid, steps = [];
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
  if (model.recipes[recycle] && machinesFor(model, recycle, state.unlocked).length) for (let i = 0; i < goal; i++) step(recycle, i);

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
 * state: { targets: [{item, amount, unit: 'min' | 's' | 'machines', quality}], unlocked: Set, recipes: {item: recipe | 'supply'},
 *          setups: {step key: {machine, module, beacons, beaconModule, quality, moduleQuality}},
 *          module, quality, moduleQuality, beaconQuality, fuel, mining, bonuses, casting,
 *          beaconReach: buildings that share one beacon }
 * All rates in the result are per second.
 */
export function solve(model, state) {
  const need = {}, targets = [], loops = [], missing = {}, extra = {};
  const add = (list, k, n) => { list[k] = (list[k] ?? 0) + n; };
  for (const t of state.targets) {
    if (!(t.amount > 0) || !model.items[t.item]) continue;
    let rate = t.unit === 's' ? t.amount : t.amount / 60;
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
      const id = chosenRecipe(model, t.item, state);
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
      choice[item] = chosenRecipe(model, item, state);
      if (choice[item] !== SUPPLY) use(choice[item]);
    }
    // Oil recipes give a fixed mix, so cracking must be able to balance it.
    for (const id of CRACKING) {
      const from = id === CRACKING[0] ? 'heavy-oil' : 'light-oil';
      if (!active.has(id) && [...active.values()].some(s => s.flows[from] > 0) && machinesFor(model, id, state.unlocked).length) use(id);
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
