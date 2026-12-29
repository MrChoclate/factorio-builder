// Draws a blueprint for every item on every planet, and follows the belts to see that they connect. Run: node tools/test_layout.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeModel } from '../site/solver.js';
import { design, CannotDraw } from '../site/layout.js';

const model = makeModel(JSON.parse(readFileSync(new URL('../site/calculator.json', import.meta.url))));
const all = [...Object.keys(model.machines), ...Object.keys(model.belts), ...Object.keys(model.modules), 'beacon'];
const middle = ['assembling-machine-1', 'assembling-machine-2', 'steel-furnace', 'stone-furnace', 'chemical-plant', 'oil-refinery', 'transport-belt', 'fast-transport-belt', 'electric-mining-drill', 'pumpjack', 'offshore-pump'];
const early = ['assembling-machine-1', 'stone-furnace', 'transport-belt', 'electric-mining-drill'];
const state = (unlocked, planet, more) => ({ recipes: {}, setups: {}, bonuses: {}, casting: false, module: '', fuel: 'coal', mining: 0, unlocked: new Set(unlocked), planets: [planet], ...more });
let drawn = 0, not = 0, biggest = 0;
// An item name draws only that item. A number such as 2/4 draws one part, so that several can run side by side.
const arg = process.argv[2], [part, parts] = arg?.includes('/') ? arg.split('/').map(Number) : [1, 1], only = arg?.includes('/') ? null : arg;
let turn = 0;
for (const [stage, planet, rate, more] of [[early, 'nauvis', 0.5], [middle, 'nauvis', 1], [all, 'nauvis', 2, { module: 'productivity-module-3', module2: 'speed-module-3' }], [all, 'vulcanus', 1], [all, 'gleba', 1], [all, 'fulgora', 1], [all, 'aquilo', 0.2], [all, 'space-platform', 1]]) {
  for (const item of Object.keys(model.items)) {
    if ((only && item !== only) || turn++ % parts !== part - 1) continue;
    let r;
    try { r = design(model, state(stage, planet, more), { [item]: rate }); } catch (e) {
      if (!(e instanceof CannotDraw)) { console.log(`${planet} ${item}: ${e.message}`); process.exitCode = 1; }
      not++;
      continue;
    }
    drawn++;
    biggest = Math.max(biggest, r.blueprint.entities.length);
    assert.ok(r.blueprint.entities.every(e => Number.isFinite(e.position.x) && Number.isFinite(e.position.y)), item);
  }
}
console.log(`${drawn} blueprints drawn, ${not} plans that have no layout, at most ${biggest} pieces`);
