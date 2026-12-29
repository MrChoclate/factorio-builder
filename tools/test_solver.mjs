// Checks the calculator against ratios known from the game. Run: node tools/test_solver.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeModel, solve, setup, planetsFor, buildingsFor, upcycle, qualityShares } from '../site/solver.js';

const model = makeModel(JSON.parse(readFileSync(new URL('../site/calculator.json', import.meta.url))));
const everything = [...Object.keys(model.machines), ...Object.keys(model.modules), ...Object.keys(model.qualities), 'beacon'];
const run = (item, amount, o = {}) => solve(model, { targets: [{ item, amount, unit: 'min' }], recipes: {}, setups: {}, bonuses: {},
  module: '', fuel: 'coal', mining: 0, ...o, unlocked: new Set(o.unlocked ?? everything) });
const count = (r, id) => r.steps.find(s => s.recipeId === id)?.count ?? 0;
const near = (a, b, what) => assert.ok(Math.abs(a - b) < 1e-3 * Math.max(1, Math.abs(b)), `${what}: got ${a}, expected ${b}`);
const early = ['assembling-machine-1', 'stone-furnace', 'electric-mining-drill'];

let r = run('electronic-circuit', 60, { unlocked: early });
near(count(r, 'electronic-circuit'), 1, 'circuit assemblers');
near(count(r, 'copper-cable'), 1.5, 'cable assemblers');
near(count(r, 'iron-plate'), 3.2, 'iron furnaces');
near(count(r, 'mine-iron-ore'), 2, 'iron drills');
// Coal for the furnaces: 90 kW x (3.2 + 4.8) / 4 MJ
near(r.made.coal, 0.18, 'coal');

r = run('electronic-circuit', 60, { unlocked: ['assembling-machine-1'] });
assert.deepEqual(r.supplied.map(s => s.item).sort(), ['copper-plate', 'iron-plate'], 'locked furnaces leave plates to bring in');
assert.ok(buildingsFor(model, 'iron-plate').includes('stone-furnace'));

r = run('iron-plate', 60, { module: 'productivity-module-3', unlocked: ['electric-furnace', 'electric-mining-drill', 'productivity-module-3'] });
near(count(r, 'iron-plate'), 1 / 1.2 * 3.2 / (2 * 0.7), 'furnaces with productivity 3');

r = run('iron-gear-wheel', 60, { setups: { 'iron-gear-wheel': { machine: 'assembling-machine-3', beacons: 4, beaconModule: 'speed-module-3' } } });
near(count(r, 'iron-gear-wheel'), 0.5 / (1.25 * (1 + 4 * 2 * 1.5 * 0.5 * 0.5)), 'gears with 4 beacons');

// Speeds and bonuses measured in Factorio 2.1.28: assembling machine 3, four productivity 3, one beacon with two speed 3, all one quality.
for (const [q, speed, productivity, consumption] of [['normal', 2.375, 0.4, 5.3], ['uncommon', 4.24125, 0.52, 5.58], ['rare', 6.88, 0.64, 5.86],
  ['epic', 10.42625, 0.76, 6.14], ['legendary', 20.78125, 1, 6.7]]) {
  r = run('iron-gear-wheel', 60, { module: 'productivity-module-3', quality: q, moduleQuality: q, beaconQuality: q,
    setups: { 'iron-gear-wheel': { machine: 'assembling-machine-3', beacons: 1, beaconModule: 'speed-module-3' } } });
  const s = r.steps.find(x => x.recipeId === 'iron-gear-wheel');
  near(s.crafts * 0.5, speed, `${q} speed`);
  near(s.bonus.productivity, productivity, `${q} productivity`);
  near(s.bonus.consumption, consumption, `${q} power use`);
}

// 100 crude gives 25 heavy, 45 light and 55 petroleum, and cracking turns that into 97.5 petroleum.
r = run('petroleum-gas', 97.5 * 60, {});
near(count(r, 'advanced-oil-processing'), 5, 'refineries');
near(r.made['crude-oil'], 100, 'crude oil');
assert.equal(r.spare.length, 0, 'cracking leaves nothing over');
r = run('petroleum-gas', 60, { recipes: { 'petroleum-gas': 'basic-oil-processing' } });
near(r.made['crude-oil'], 100 / 45, 'basic oil');

r = run('uranium-235', 1, { recipes: { 'uranium-235': 'kovarex-enrichment-process' } });
// Each craft nets one U-235, and making its three U-238 yields a little more.
near(count(r, 'kovarex-enrichment-process'), 1 / (1 + 3 * 0.007 / 0.993), 'Kovarex centrifuges');
near(r.made['sulfuric-acid'], r.made['uranium-ore'], 'one sulfuric acid per uranium ore');

// Shares measured in the game with a 25% chance: 74.9% normal, 22.7% uncommon, 2.1% rare, 0.27% epic, 0.03% legendary.
[0.75, 0.225, 0.0225, 0.00225, 0.00025].forEach((s, i) => near(qualityShares(0.25, 0, 5)[i], s, `quality share ${i}`));
near(qualityShares(0.25, 0, 3)[2], 0.025, 'the best unlocked quality takes the rest');

// Beacon power: 10 buildings with 4 beacons each, 8 buildings to a beacon.
r = run('iron-gear-wheel', 60, { beaconReach: 8, beaconQuality: 'legendary', setups: { 'iron-gear-wheel': { machine: 'assembling-machine-3', beacons: 4, beaconModule: 'speed-module' } },
  targets: [{ item: 'iron-gear-wheel', amount: 10, unit: 'machines' }] });
let s0 = r.steps.find(s => s.recipeId === 'iron-gear-wheel');
assert.equal(s0.beaconCount, 5);
near(s0.beaconWatts, 5 * 480e3 / 6, 'legendary beacon power');

// One tier by hand: a rare plate from a self-recycling loop needs the inverse of its chance to pass.
{
  const state = { recipes: {}, setups: {}, bonuses: {}, module: '', fuel: 'coal', mining: 0,
    unlocked: new Set(['electric-furnace', 'electric-mining-drill', 'recycler', 'quality-module-3', 'uncommon']) };
  const u = upcycle(model, 'iron-plate', 'uncommon', state);
  // Furnace: 2 x 2.5% = 5%. Recycler: 4 x 2.5% = 10%, returning a quarter.
  let normal = 0.95, good = 0.05;
  for (let i = 0; i < 60; i++) { good += normal * 0.25 * 0.1; normal *= 0.25 * 0.9; }
  near(u.parts['iron-ore'], 1 / good, 'ore for one uncommon plate');
}
for (const item of Object.keys(model.items).filter(i => !model.items[i].fluid)) for (const q of ['uncommon', 'rare', 'epic', 'legendary']) for (const casting of [false, true]) {
  const u = upcycle(model, item, q, { recipes: {}, setups: {}, bonuses: {}, casting, module: '', fuel: 'coal', mining: 0, unlocked: new Set(everything) });
  if (!u) continue;
  const net = { [`${item}@${q}`]: -1 };
  for (const s of u.steps) for (const [k, n] of Object.entries(s.flows)) net[k] = (net[k] ?? 0) + n * s.rate;
  for (const o of [u.parts, u.missing]) for (const k in o) net[k] = (net[k] ?? 0) + o[k];
  for (const k in u.spare) net[k] -= u.spare[k];
  const size = Math.max(1, ...u.steps.map(s => s.rate));
  for (const [k, n] of Object.entries(net)) assert.ok(Math.abs(n) < 1e-6 * size, `${q} ${item}: ${k} is off by ${n}`);
  if (Object.keys(u.missing).length) console.log(`${q} ${item}: cannot reach`, u.missing);
}

for (const item of Object.keys(model.items)) {
  for (const o of [{}, { casting: true, module: 'productivity-module-3' }, { unlocked: early }]) {
    r = run(item, 60, o);
    const net = Object.fromEntries(r.order.map(i => [i, 0]));
    for (const s of r.steps) for (const [i, n] of Object.entries(s.flows)) net[i] += n * s.rate;
    for (const s of r.supplied) net[s.item] += s.rate;
    for (const s of r.spare) net[s.item] -= s.rate;
    for (const [i, n] of Object.entries(net)) assert.ok(Math.abs(n - (i === item ? 1 : 0)) < 1e-4, `${item}: ${i} is off by ${n}`);
  }
  r = run(item, 60);
  const short = r.supplied.filter(s => s.choice !== 'supply').map(s => s.item);
  if (short.length) console.log(`${item}: cannot sustain ${short}`);
}

// Each planet: the plan only runs what that planet has and allows, and no chain feeds on itself.
for (const planet of Object.keys(model.planets)) {
  const o = { planets: [planet] };
  for (const item of Object.keys(model.items)) {
    r = run(item, 60, o);
    for (const s of r.steps) assert.ok(planetsFor(model, s.recipeId, s.machineId).includes(planet), `${planet}: ${s.recipeId} in ${s.machineId}`);
    const short = r.supplied.filter(s => s.choice !== 'supply').map(s => s.item);
    if (item !== 'carbon') assert.deepEqual(short, [], `${planet}: ${item} cannot sustain ${short}`);
  }
}
const uses = (item, planet) => run(item, 60, { planets: [planet] }).steps.map(s => s.recipeId);
assert.ok(uses('iron-plate', 'vulcanus').includes('molten-iron-from-lava'));
assert.ok(uses('iron-plate', 'fulgora').includes('scrap-recycling'));
assert.ok(uses('iron-plate', 'gleba').includes('spoil-iron-bacteria'));
assert.ok(uses('iron-plate', 'space-platform').includes('metallic-asteroid-crushing'));

// Mixed modules, defaults and the launch of rockets, against figures measured in the game.
const at = (recipe, setups = {}, o = {}) => setup(model, recipe, { recipes: {}, setups, bonuses: {}, module: '', mining: 0, unlocked: new Set(everything), ...o });
const only = { unlocked: new Set(['assembling-machine-3', 'speed-module-3', 'productivity-module-3', 'beacon']) };
let m = at('iron-gear-wheel', { 'iron-gear-wheel': { modules: ['speed-module-3', 'productivity-module-3', '', ''] } }, only);
near(m.bonus.speed, 0.35, 'mixed speed');
near(m.bonus.productivity, 0.1, 'mixed productivity');
m = at('inserter', {}, { ...only, module: 'productivity-module-3', module2: 'speed-module-3', beacons: 1, beaconModule: 'speed-module-3' });
near(m.bonus.speed, 0.5 * 4 + 0.5 * 2 * model.beacon.efficiency, 'second default module and default beacon');
m = at('rocket-part', { 'rocket-part': { modules: Array(4).fill('speed-module-3'), beacons: 20, beaconModule: 'speed-module-3', quality: 'legendary' } });
near(m.rockets, 60 / 1097, 'rockets per second when the launch is the limit');
console.log('Calculator checks passed');
