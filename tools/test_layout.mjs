// Draws a blueprint for every item on every planet, and follows the belts to see that they connect. Run: node tools/test_layout.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeModel } from '../site/solver.js';
import { portOf, design, CannotDraw } from '../site/layout.js';

const model = makeModel(JSON.parse(readFileSync(new URL('../site/calculator.json', import.meta.url))));
const all = [...Object.keys(model.machines), ...Object.keys(model.belts), ...Object.keys(model.modules), 'beacon'];
const middle = ['assembling-machine-1', 'assembling-machine-2', 'steel-furnace', 'stone-furnace', 'chemical-plant', 'oil-refinery', 'transport-belt', 'fast-transport-belt', 'electric-mining-drill', 'pumpjack', 'offshore-pump'];
const early = ['assembling-machine-1', 'stone-furnace', 'transport-belt', 'electric-mining-drill'];
const state = (unlocked, planet, more) => ({ recipes: {}, setups: {}, bonuses: {}, casting: false, module: '', fuel: 'coal', mining: 0, unlocked: new Set(unlocked), planets: [planet], ...more });

/** Every fluid connection of the buildings must reach one network per fluid, and no network may hold two fluids. */
function checkPipes(entities) {
  const at = new Map(), root = new Map(), key = (x, y) => `${Math.floor(x)},${Math.floor(y)}`, step = { 0: [0, -1], 4: [1, 0], 8: [0, 1], 12: [-1, 0] };
  const find = k => { while (root.get(k) !== k) k = root.get(k); return k; }, join = (a, b) => root.set(find(a), find(b));
  for (const e of entities) if (e.name.startsWith('pipe')) { const k = key(e.position.x, e.position.y); at.set(k, e); root.set(k, k); }
  const opens = (e, d) => e.name === 'pipe' || (e.direction ?? 0) === d;
  for (const [k, e] of at) {
    const { x, y } = e.position;
    for (const d of [4, 8]) { const o = at.get(key(x + step[d][0], y + step[d][1])); if (o && opens(e, d) && opens(o, d + 8 - (d === 8 ? 16 : 0))) join(k, key(o.position.x, o.position.y)); }
    if (e.name === 'pipe-to-ground') {
      const back = ((e.direction ?? 0) + 8) % 16, [dx, dy] = step[back];
      let i = 1;
      while (i <= 10) { const o = at.get(key(x + dx * i, y + dy * i)); if (o?.name === 'pipe-to-ground' && (o.direction ?? 0) === back) break; i++; }
      if (i > 10) return `pipe to ground at ${k} has no other end`;
      join(k, key(x + dx * i, y + dy * i));
    }
  }
  const nets = {}, seen = {};
  for (const e of entities) {
    const m = model.machines[e.name], r = model.recipes[e.recipe];
    if (!m?.ports || !r) continue;
    const turned = e.direction === 8 ? -1 : 1;
    for (const [list, ports] of [[r.in, m.ports.input], [r.out, m.ports.output]]) list.filter(([i]) => model.items[i].fluid).forEach(([item], n, all) => {
      const p = portOf(ports, r, item, n, all.length), [dx, dy] = step[p[2]], k = key(e.position.x + turned * (p[0] + dx), e.position.y + turned * (p[1] + dy));
      const pipe = at.get(k);
      if (!pipe || !opens(pipe, (p[2] + 8 + (turned < 0 ? 8 : 0)) % 16)) { seen.bad = `${e.recipe}: no pipe for ${item} at ${k}`; return; }
      const net = find(k);
      if ((nets[net] ??= item) !== item) seen.bad = `${item} meets ${nets[net]} at ${k}`;
      if ((seen[item] ??= net) !== net) seen.bad = `${e.recipe}: ${item} is in two networks, at ${k}`;
    });
  }
  return seen.bad;
}

// Seen in the game: a recipe with two fluids in a cryogenic plant takes the second one on the third connection.
{
  const { input } = model.machines['cryogenic-plant'].ports, pick = (item, n, used) => input.indexOf(portOf(input, model.recipes.sulfur, item, n, used));
  if (pick('water', 0, 2) !== 0 || pick('petroleum-gas', 1, 2) !== 2) { console.log('cryogenic plant: wrong connection for petroleum gas'); process.exitCode = 1; }
}

/** Every beacon and inserter needs a pole in range, and every building the beacons that the design counted on. */
function checkBeacons({ beacons, blueprint: { entities } }) {
  const inside = (e, half, o, w, h) => Math.abs(e.position.x - o.position.x) < half + w / 2 && Math.abs(e.position.y - o.position.y) < half + h / 2;
  const all = entities.filter(e => e.name === 'beacon'), poles = entities.filter(e => e.name === 'medium-electric-pole');
  for (const e of entities) if (e.name === 'beacon' || (e.name.endsWith('inserter') && poles.length)) {
    const size = e.name === 'beacon' ? 3 : 1;
    if (!poles.some(p => inside(p, 3.5, e, size, size))) return `${e.name} without power at ${e.position.x},${e.position.y}`;
  }
  for (const { recipe, each } of beacons) if (each) {
    const least = Math.min(...entities.filter(e => e.recipe === recipe).map(e => { const [w, h] = model.machines[e.name].size; return all.filter(b => inside(b, 4.5, e, w, h)).length; }));
    if (least < Math.min(...beacons.filter(b => b.recipe === recipe).map(b => b.each))) return `${recipe}: ${least} beacons instead of ${each}`;
  }
}

let drawn = 0, not = 0, biggest = 0;
// An item name draws only that item. A number such as 2/4 draws one part, so that several can run side by side.
const arg = process.argv[2], [part, parts] = arg?.includes('/') ? arg.split('/').map(Number) : [1, 1], only = arg?.includes('/') ? null : arg;
let turn = 0;
for (const [stage, planet, rate, more] of [[early, 'nauvis', 0.5], [middle, 'nauvis', 1], [all, 'nauvis', 2, { module: 'productivity-module-3', module2: 'speed-module-3' }],
  ...['nauvis', 'vulcanus', 'fulgora', 'aquilo'].flatMap(p => [2, 8].map(n => [all, p, 1, { module: 'productivity-module-3', module2: 'speed-module-3', beacons: n, beaconModule: 'speed-module-3' }])), [all, 'vulcanus', 1], [all, 'gleba', 1], [all, 'fulgora', 1], [all, 'aquilo', 0.2], [all, 'space-platform', 1]]) {
  for (const item of Object.keys(model.items)) {
    if ((only && item !== only) || turn++ % parts !== part - 1) continue;
    let r;
    try { r = design(model, state(stage, planet, more), { [item]: rate }); } catch (e) {
      if (!(e instanceof CannotDraw)) { console.log(`${planet} ${item}: ${e.message}`); process.exitCode = 1; }
      not++;
      continue;
    }
    drawn++;
    const leak = checkPipes(r.blueprint.entities) ?? checkBeacons(r);
    if (leak) { console.log(`${planet} ${item}: ${leak}`); process.exitCode = 1; }
    biggest = Math.max(biggest, r.blueprint.entities.length);
    assert.ok(r.blueprint.entities.every(e => Number.isFinite(e.position.x) && Number.isFinite(e.position.y)), item);
  }
}
console.log(`${drawn} blueprints drawn, ${not} plans that have no layout, at most ${biggest} pieces`);
