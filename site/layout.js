// Turns a plan into a blueprint: a bus of vertical belts and pipes on the left, and one block of buildings per recipe on the right.
// No page code here, so tools/test_layout.mjs can test it.
import { setup, solve } from './solver.js';

const N = 0, E = 4, S = 8, W = 12;
const DX = { [N]: 0, [E]: 1, [S]: 0, [W]: -1 }, DY = { [N]: -1, [E]: 0, [S]: 1, [W]: 0 };
const PIPE_HOP = 10; // tiles from one end of an underground pipe to the other
const START = 4; // first column of the blocks. Columns 0 to 3 lead the belts from the bus to their rows.
const LONGEST = 110; // tiles of buildings in one row, before a recipe gets a second block

const SPARE = 1.03; // a little extra, because real inserters and belts never run at their exact rates

const B = 3, REACH = 3; // size of a beacon, and the tiles it reaches beyond its edge

export class CannotDraw extends Error {}

const fluid = (model, item) => Boolean(model.items[item].fluid);

/** Best unlocked belt, and the inserters and poles that fit that stage of the game. Rates are items per second between a belt and a building. */
function kit(model, state) {
  const has = id => state.unlocked.has(id), belts = Object.keys(model.belts).filter(has);
  const belt = belts.at(-1) ?? 'transport-belt', early = !has('assembling-machine-2');
  return {
    belt, under: belt.replace('transport-belt', 'underground-belt'), splitter: belt.replace('transport-belt', 'splitter'),
    cap: model.belts[belt].rate, hop: model.belts[belt].under,
    arms: early ? [['inserter', 0.8]] : has('express-transport-belt') ? [['fast-inserter', 2.2], ['bulk-inserter', 4]] : [['fast-inserter', 2.2]], long: ['long-handed-inserter', 1.1],
    pole: early ? 'small-electric-pole' : 'medium-electric-pole', reach: early ? 2 : 3, wire: early ? 7.5 : 9,
  };
}

/** Everything that one craft takes and gives, before a product that goes back in is subtracted. */
function craft(model, s) {
  const inputs = s.recipe.in.map(([item, n]) => ({ item, n }));
  if (s.fuel) { const same = inputs.find(i => i.item === s.fuel); if (same) same.n += s.fuelUse; else inputs.push({ item: s.fuel, n: s.fuelUse }); }
  const outputs = s.recipeId === 'rocket-part' ? [] : s.recipe.out.map(([item, n, fixed]) => ({ item, n: n + (n - fixed) * s.bonus.productivity })).filter(o => o.n > 0);
  const split = list => [list.filter(i => !fluid(model, i.item)), list.filter(i => fluid(model, i.item))];
  const [solidIn, fluidIn] = split(inputs), [solidOut, fluidOut] = split(outputs);
  return { solidIn, fluidIn, solidOut, fluidOut };
}

function reasonNotDrawn(model, s) {
  const c = craft(model, s), m = s.machine, ports = m.ports ?? { input: [], output: [] };
  if (s.loop) return 'upcycling';
  if (s.machineId === 'biochamber') return 'ingredients that spoil';
  if (m.kind !== 'crafting' || !m.size || ['boiler', 'recycler', 'captive-biter-spawner'].includes(s.machineId)) return 'outside';
  if (c.solidIn.length > 4) return 'more than four solid ingredients';
  if (c.solidOut.length > 2) return 'more than two solid products';
  if (c.fluidIn.length > ports.input.length || c.fluidOut.length > ports.output.length) return 'no pipe connection';
  return null;
}

/** Share the ingredients over at most two belts with two lanes each. The last belt is the one next to the buildings. */
function lanes(items, cap) {
  if (items.some(i => i.rate > cap)) return null;
  const sorted = [...items].sort((a, b) => b.rate - a.rate), belts = [], small = [];
  for (const i of sorted) if (i.rate > cap / 2) belts.push([i]); else small.push(i);
  // Leave items alone on a belt while there is room, which keeps both lanes for them.
  while (small.length) belts.push(belts.length + small.length > 2 && small.length > 1 ? small.splice(0, 2) : small.splice(0, 1));
  const load = b => b.reduce((sum, i) => sum + i.rate, 0);
  return belts.length <= 2 ? belts.sort((a, b) => load(a) - load(b)) : null;
}

/** The connection a fluid uses. With two fluids on three connections the game gives the first two to the first fluid. */
export const portOf = (ports, recipe, item, n, used) => ports[recipe.boxes?.[item] ?? (n && n === used - 1 ? ports.length - 1 : n)];

/** First column of every building in a row, and of every gap between them. */
function columns({ rows, group, gap, w }) {
  const spots = [], gaps = [];
  let x = START;
  for (let i = 0; i < rows[0]; i += group) {
    gaps.push(x); x += gap;
    for (let k = i; k < Math.min(rows[0], i + group); k++) { spots.push(x); x += w; }
  }
  return { spots, gaps: [...gaps, x] };
}

/**
 * Where beacons go around a block: in the gaps between the buildings (sides) and in rows beyond a single belt (outer).
 * Rows count from the top of the upper buildings. fewest: how many beacons reach the building that gets the least.
 */
function beaconSpots(m, { sides, outer }) {
  const { w, h, c, double, rows, gap, width } = m, { spots, gaps } = columns(m), last = START + width - 1, all = [];
  const between = (c.solidOut.length || c.fluidOut.length ? 2 : 0) + c.solidOut.length + 3 * c.fluidOut.length, low = h + between;
  if (sides) gaps.forEach((q, i) => {
    const x = q + (gap - B) / 2, many = Math.floor((h + 1) / (B + 1)), cross = between === 3; // a beacon that moves next to the middle belt also reaches the other row
    for (let k = 0; k < many; k++) {
      all.push([x, many > 1 ? k * (B + 1) : h - B + (double && cross && i % 2 === 0 ? 1 : 0)]);
      if (double) all.push([x, low + k * (B + 1) - (many === 1 && cross && i % 2 ? 1 : 0)]);
    }
  });
  if (outer) for (let x = START; x + B - 1 <= last; x += B) {
    all.push([x, -2 - B]);
    if (double) all.push([x, low + h + 2]);
    else if (c.solidOut.length === 1 && !c.fluidOut.length) all.push([x, h + 2]);
  }
  const buildings = rows.flatMap((n, r) => spots.slice(0, n).map(x => [x, r ? low : 0]));
  const reached = all.map(([x, y]) => buildings.flatMap(([bx, by], i) => (x < bx + w + REACH && x + B > bx - REACH && y < by + h + REACH && y + B > by - REACH ? [i] : [])));
  const near = buildings.map(() => 0);
  for (const list of reached) for (const i of list) near[i]++;
  return { all, reached, near, fewest: Math.min(...near) };
}

/** Work out one block, with the beacons that save the most buildings. Returns null when it does not fit, so the caller can split it. */
function measure(model, s, rate, tools) {
  const plain = arrange(model, s, rate, tools);
  let best = plain;
  if (!s.wanted || s.machine.size[1] < B || tools.reach < 3) return best;
  for (const how of [{ sides: true }, { outer: true }, { sides: true, outer: true }]) {
    for (let n = Math.min(s.wanted, 12); n > 0;) {
      const m = arrange(model, s, rate, tools, { ...how, n });
      if (!m) break;
      const spots = beaconSpots(m, how);
      if (spots.fewest < n) { n = spots.fewest; continue; }
      // Leave out the beacons that no building needs.
      const near = [...spots.near];
      m.beacons = spots.all.filter((_, i) => { const drop = spots.reached[i].every(k => near[k] > n); if (drop) for (const k of spots.reached[i]) near[k]--; return !drop; });
      m.each = n;
      const better = !best || m.count < best.count || (m.count === best.count && (best === plain ? !s.faster : m.beacons.length < best.beacons.length));
      if (better) best = m;
      break;
    }
  }
  return best;
}

/** The rows, inserters and number of buildings of one block. */
function arrange(model, s, rate, tools, beacons = {}) {
  const c = craft(model, s), [w, h] = s.machine.size, { cap } = tools;
  const belts = lanes(c.solidIn.map(i => ({ ...i, rate: i.n * rate })), cap);
  if (!belts || c.solidOut.some(o => o.n * rate > cap)) return null;
  const arm = need => tools.arms.find(a => a[1] >= need) ?? tools.arms.at(-1);
  // Slow the buildings down on paper until their inserters keep up.
  const ports = s.machine.ports ?? { input: [], output: [] }, across = (list, used) => list.slice(0, used).filter(p => p[2] === N || p[2] === S).length;
  // A building wider than the reach of a wire leaves one tile for a pole.
  const inSlots = w - across(ports.input, c.fluidIn.length) - (w + 1 > tools.wire ? 1 : 0), outSlots = w - across(ports.output, c.fluidOut.length);
  const full = beacons.n ? s.speedWith(beacons.n) : s.crafts;
  let speed = full, feed, take;
  for (;; speed *= 0.93) {
    const [near, far] = [belts.at(-1), belts.length > 1 ? belts[0] : []].map(b => (b ?? []).reduce((sum, i) => sum + i.n, 0) * speed);
    const group = (need, tool, more) => (need > 1e-9 ? Array(Math.ceil(need / tool[1] - 1e-9)).fill({ name: tool[0], ...more }) : []);
    feed = [...group(near, arm(near), { far: false }), ...group(far, tools.long, { far: true })];
    // With two products each gets its own inserter, and the second one goes to the belt further away.
    const arms = c.solidOut.map(o => o.n * speed).map(need => [group(need, arm(need)).length, group(need, tools.long).length]);
    const out = arms.length < 2 ? arms[0]?.[0] ?? 0 : Math.max(arms[0][0] + arms[1][1], arms[0][1] + arms[1][0]);
    if (feed.length <= inSlots && out <= outSlots) {
      take = { arm, group };
      break;
    }
    if (speed < full / 200) return null;
  }
  let count = Math.max(1, Math.ceil(rate * SPARE / speed - 1e-6));
  // Two rows share the belt between them, unless pipes and belts would have to share it as well.
  const double = count > 1 && c.fluidOut.length < 2 && !(c.fluidOut.length && c.solidOut.length);
  const heavy = Math.max(0, ...c.solidOut.map(o => o.n * rate));
  if (!double && heavy > cap / 2) return null;
  if (double && count % 2 && heavy * Math.ceil(count / 2) / count > cap / 2) count++;
  const rows = double ? [Math.ceil(count / 2), Math.floor(count / 2)] : [count];
  const aside = c.fluidIn.length && ports.input[0][2] % 8; // pipes in the gaps
  // Beacons beyond the belt only reach over a single one, and only without pipes in between.
  if (beacons.outer && (belts.length !== 1 || c.fluidIn.length || w > 6)) return null;
  const gap = beacons.sides ? B + (aside ? 2 : 0) : aside && c.fluidIn.length > 1 ? 2 : 1, group = beacons.sides ? 1 : Math.max(1, Math.floor(2 * tools.reach / w));
  const width = rows[0] * w + (Math.ceil(rows[0] / group) + 1) * gap;
  if (rows[0] > 1 && width > LONGEST) return null;
  return { s, c, rate, belts, speed, feed, take, count, double, rows, gap, group, width, w, h, ports, outer: Boolean(beacons.outer), beacons: [], each: 0 };
}

/** Split every step into blocks for one copy of the plan, and check that one belt per item is enough. */
function blocksFor(model, plan, targets, copies, tools) {
  const blocks = [], total = {}, lane = {};
  for (const s of plan.steps) {
    const rate = s.rate / copies;
    let found = null;
    for (let parts = 1; parts <= 6 && !found; parts++) {
      const b = measure(model, s, rate / parts, tools);
      if (b) found = Array.from({ length: parts }, () => ({ ...b }));
    }
    if (!found) return null;
    blocks.push(...found);
  }
  const add = (item, rate, single) => { total[item] = (total[item] ?? 0) + rate; lane[item] = (lane[item] ?? 0) + (single ? rate : rate / 2); };
  for (const b of blocks) for (const o of b.c.solidOut) add(o.item, o.n * b.rate, !b.double);
  for (const x of plan.supplied) if (!fluid(model, x.item)) add(x.item, x.rate / copies);
  const over = Object.keys(total).some(i => total[i] > tools.cap * 1.001 || lane[i] > tools.cap / 2 * 1.001);
  return over ? null : blocks;
}

/** Producers before consumers, as far as loops allow. */
function sortBlocks(blocks) {
  const left = [...blocks], done = [], made = b => [...b.c.solidOut, ...b.c.fluidOut].map(o => o.item), used = b => [...b.c.solidIn, ...b.c.fluidIn].map(i => i.item);
  while (left.length) {
    const waiting = b => left.filter(x => x !== b && x.s !== b.s && made(x).some(i => used(b).includes(i))).length;
    // Among those that are ready, stay close to the blocks that share a fluid: a pipe network only works over 320 tiles.
    const wet = b => [...b.c.fluidIn, ...b.c.fluidOut].map(f => f.item), near = b => done.findLastIndex(d => wet(d).some(f => wet(b).includes(f)));
    const next = left.map(b => [waiting(b) * 1e4 - near(b), b]).reduce((a, b) => (b[0] < a[0] ? b : a))[1];
    left.splice(left.indexOf(next), 1);
    done.push(next);
  }
  return done;
}

/** The tiles of the blueprint. Two things on one tile is a bug, so it throws. */
class Ground {
  constructor() { this.entities = []; this.taken = new Map(); this.kept = new Set(); this.poles = []; }
  free(x, y) { return !this.taken.has(`${x},${y}`) && !this.kept.has(`${x},${y}`); }
  keep(x, y) { this.kept.add(`${x},${y}`); }
  put(name, x, y, direction = 0, more = {}, w = 1, h = 1) {
    for (let i = 0; i < w; i++) for (let j = 0; j < h; j++) {
      const k = `${x + i},${y + j}`;
      if (this.taken.has(k)) throw new Error(`${name} and ${this.taken.get(k)} both at ${k}`);
      this.taken.set(k, name);
    }
    const e = { entity_number: this.entities.length + 1, name, position: { x: x + w / 2, y: y + h / 2 }, ...(direction ? { direction } : {}), ...more };
    this.entities.push(e);
    return e;
  }
}

function draw(model, blocks, plan, targets, copies, tools) {
  const g = new Ground(), { belt, under, splitter } = tools;
  const lay = (x, y, dir) => g.put(belt, x, y, dir);
  /** A belt along a row from x0 to x1, east (1) or west (-1). It dives under whatever is in the way. */
  const run = (x0, x1, y, dir, surface = false) => {
    if (Math.sign(x1 - x0) === -dir) return;
    const d = dir > 0 ? E : W, n = Math.abs(x1 - x0) + 1, at = i => x0 + dir * i, best = [[0, null]];
    for (let i = 0; i < n; i++) {
      if (!best[i]) continue;
      const reach = (j, cost, how) => { if (!best[j] || best[j][0] > cost) best[j] = [cost, how, i]; };
      if (!g.free(at(i), y)) continue;
      reach(i + 1, best[i][0] + 1, 'belt');
      if (!(surface && i === 0)) for (let k = 1; k <= tools.hop && i + k < n; k++) if (g.free(at(i + k), y)) reach(i + k + 1, best[i][0] + 2.5, 'under');
    }
    if (!best[n]) throw new Error(`no way for a belt in row ${y}`);
    for (let i = n; i > 0; i = best[i][2]) {
      const from = best[i][2];
      if (best[i][1] === 'belt') lay(at(from), y, d);
      else { g.put(under, at(from), y, d, { type: 'input' }); g.put(under, at(i - 1), y, d, { type: 'output' }); }
    }
  };
  /** Pipes under the bus, always as pairs, so that they never touch another fluid. */
  const pipeRun = (x0, x1, y) => {
    const n = x1 - x0 + 1, best = [[0, null]];
    for (let i = 0; i < n; i++) {
      if (!best[i] || !g.free(x0 + i, y)) continue;
      for (let k = 1; k <= PIPE_HOP && i + k < n; k++) if (g.free(x0 + i + k, y) && (!best[i + k + 1] || best[i + k + 1][0] > best[i][0] + 1)) best[i + k + 1] = [best[i][0] + 1, i];
    }
    if (!best[n]) throw new Error(`no way for a pipe in row ${y}`);
    for (let i = n; i > 0; i = best[i][1]) { g.put('pipe-to-ground', x0 + best[i][1], y, W); g.put('pipe-to-ground', x0 + i - 1, y, E); }
  };

  // ---- Rows: every line between the bus and a block gets rows of its own ----
  const taps = {}, joins = {}, note = (list, item, y, more) => (list[item] ??= []).push({ y, ...more });
  const uses = (b, item) => [...b.c.solidIn].some(i => i.item === item), makes = (b, item) => b.c.solidOut.some(o => o.item === item);
  const solids = [...new Set(blocks.flatMap(b => [...b.c.solidIn, ...b.c.solidOut].map(i => i.item)))];
  const turns = {}; // items that some block uses before the last block that makes them: they first go up, then down
  let y = 2;
  blocks.forEach((b, n) => {
    const start = y;
    for (const item of solids) if (!(item in turns) && uses(b, item)) {
      turns[item] = null;
      if (blocks.some((x, m) => m >= n && makes(x, item))) { turns[item] = y; y += 3; }
    }
    b.mix = b.belts.map(items => {
      const first = y + 1;
      note(taps, items[0].item, first);
      if (items.length === 1) { y += 2; return { row: first, items }; }
      note(taps, items[1].item, first + 2);
      y += 4;
      return { row: first + 1, items };
    });
    b.top = b.c.fluidIn.map(() => { y += 2; return y - 2; }).reverse(); // the first fluid is next to the belts
    b.c.fluidIn.forEach((f, i) => note(taps, f.item, b.top[i]));
    if (b.outer) y = Math.max(y, start + B); // the beacons use the rows where the belts come from the bus
    b.belt = b.belts.map(() => y++); // far, then near
    b.arm1 = y++;
    b.y1 = y; y += b.h;
    b.out1 = b.c.solidOut.length || b.c.fluidOut.length ? y++ : null;
    b.out = b.c.solidOut.map(o => ({ item: o.item, row: y++ }));
    b.pipes = b.c.fluidOut.map(o => { const r = y + 1; y += b.double ? 3 : 2; note(joins, o.item, r); return r; });
    if (b.out[0]) note(joins, b.out[0].item, b.out[0].row, { b });
    let low = y;
    if (b.out[1]) { b.shift = Math.max(b.out[1].row, ...b.pipes) + 2; note(joins, b.out[1].item, b.shift, { b }); low = b.shift + 3; }
    if (b.double) {
      b.out2 = b.c.solidOut.length || b.c.fluidOut.length ? y++ : null;
      b.y2 = y; y += b.h;
      b.arm2 = y++;
      b.belt2 = b.belts.map(() => y++).reverse();
      b.bottom = b.c.fluidIn.map(f => { const r = y + 1; y += 2; note(taps, f.item, r); return r; });
    }
    y = Math.max(y, low) + 2 + (b.outer ? B : 0);
  });
  const end = y + 1;

  // ---- The bus: which rows each item needs, then the columns ----
  const importOf = Object.fromEntries(plan.supplied.map(x => [x.item, x.rate / copies]));
  const exitOf = {};
  for (const x of plan.spare) exitOf[x.item] = (exitOf[x.item] ?? 0) + x.rate / copies;
  for (const [item, rate] of Object.entries(targets)) exitOf[item] = (exitOf[item] ?? 0) + rate / copies;
  const trunks = [];
  for (const item of new Set([...Object.keys(taps), ...Object.keys(joins)])) {
    const t = (taps[item] ?? []).sort((a, b) => a.y - b.y), j = (joins[item] ?? []).sort((a, b) => a.y - b.y), comes = importOf[item] > 0;
    const goes = exitOf[item] > 0 || !t.length;
    if (fluid(model, item)) {
      const rows = [...t, ...j].map(r => r.y);
      trunks.push({ item, fluid: true, comes, goes, top: Math.min(...rows), bottom: Math.max(...rows) });
      continue;
    }
    const turn = turns[item] ?? null, down = turn == null ? j : j.filter(r => r.y < turn), up = turn == null ? [] : j.filter(r => r.y > turn);
    const main = { item, comes, goes, taps: t, joins: up.length ? [...down, { y: turn, from: 'up' }].sort((a, b) => a.y - b.y) : down };
    main.top = comes ? 0 : main.joins[0].y;
    main.bottom = goes ? end : t.at(-1).y;
    if (up.length) { main.up = { item, joins: up, top: turn, bottom: up.at(-1).y }; trunks.push(main.up); main.up.main = main; }
    trunks.push(main);
  }
  const used = []; // per column, the rows taken
  const clash = (c, t) => (used[c] ?? []).some(([a, b]) => t.top - 2 <= b && t.bottom + 3 >= a);
  const settle = (t, from) => { let c = from; while (clash(c, t)) c++; (used[c] ??= []).push([t.top, t.bottom]); t.column = c; t.x = -3 * (c + 1); };
  for (const t of trunks.filter(t => !t.up).sort((a, b) => a.bottom - a.top - b.bottom + b.top)) settle(t, 0);
  for (const t of trunks.filter(t => t.up)) settle(t, t.up.column + 1); // left of the belt that goes up, so everything joins from the right
  const mainOf = Object.fromEntries(trunks.filter(t => !t.main).map(t => [t.item, t])), joinAt = (item, row) => {
    const main = mainOf[item];
    return main.up?.joins.some(r => r.y === row) ? main.up : main;
  };

  const panels = [];
  const lines = []; // rows still to draw, once all vertical belts stand
  for (const t of trunks) {
    const { x } = t, special = new Map();
    if (t.fluid) {
      for (let r = t.top; r <= t.bottom; r++) g.put('pipe', x, r);
    } else if (t.main) {
      t.joins.forEach(({ y: r }, i) => {
        if (i === t.joins.length - 1) return; // the lowest one starts the belt
        special.set(r - 1, () => g.put(splitter, x, r - 1, N, {}, 2, 1));
        special.set(r, () => { lay(x, r, N); lay(x + 1, r, N); g.keep(x + 1, r - 2); });
      });
      for (let r = t.bottom; r > t.top; r--) if (special.has(r)) special.get(r)(); else lay(x, r, N);
      lay(x, t.top, W);
      const m = t.main, starts = !m.comes && m.joins[0].from === 'up';
      lines.push(() => run(x - 1, m.x + (starts ? 1 : 2), t.top, -1));
    } else {
      t.joins.forEach(({ y: r }, i) => {
        if (i === 0 && !t.comes) return;
        special.set(r, () => { lay(x, r, S); lay(x + 1, r, S); });
        special.set(r + 1, () => { g.put(splitter, x, r + 1, S, {}, 2, 1); g.keep(x + 1, r + 2); });
      });
      t.taps.forEach(({ y: r }, i) => {
        if (i === t.taps.length - 1 && !t.goes) { special.set(r, () => lay(x, r, E)); return; }
        special.set(r - 1, () => g.put(splitter, x, r - 1, S, t.goes ? { output_priority: 'left' } : {}, 2, 1)); // what leaves the bus comes last
        special.set(r, () => lay(x, r, S));
      });
      for (let r = t.top; r <= t.bottom; r++) if (special.has(r)) special.get(r)(); else lay(x, r, S);
    }
    if (t.fluid) continue;
    if (t.comes) panels.push([x + 1, t.top, t.item, `In: ${label(model, t.item, importOf[t.item])}`]);
    if (t.goes) panels.push([x + 1, t.bottom, t.item, `Out: ${label(model, t.item, exitOf[t.item] ?? 0)}`]);
  }
  for (const f of lines) f();
  // Fluids enter and leave at the left edge, next to their first or last user, which keeps the pipes short.
  const edge = Math.min(...trunks.map(t => t.x)) - 4;
  for (const t of trunks.filter(t => t.fluid && (t.comes || t.goes))) {
    const row = t.comes ? t.top : t.bottom;
    pipeRun(edge + 1, t.x - 1, row);
    g.put('pipe', edge, row);
    panels.push([edge, row - 1, t.item, t.comes ? `In: ${label(model, t.item, importOf[t.item])}` : `Out: ${label(model, t.item, exitOf[t.item])}`]);
  }
  for (const [x, row, item, text] of panels) g.put('display-panel', x, row, 0, { icon: { ...(fluid(model, item) ? { type: 'fluid' } : {}), name: item }, text, always_show: true });

  // ---- Blocks ----
  const feedPipe = (x, from, to) => { // from the port row to the row next to the line
    const up = to < from;
    if (Math.abs(to - from) > PIPE_HOP) throw new Error('an underground pipe is too long');
    g.put('pipe-to-ground', x, from, up ? S : N);
    g.put('pipe-to-ground', x, to, up ? N : S);
  };
  for (const b of blocks) {
    const { s, w, h } = b, last = START + b.width - 1;
    // Belts from the bus, two lanes each
    b.mix.forEach(({ row, items }, k) => {
      const near = k === b.mix.length - 1, col = near ? 1 : 2, target = b.belt[k];
      if (items.length === 1) run(mainOf[items[0].item].x + 1, col - 1, row, 1, true);
      else {
        run(mainOf[items[0].item].x + 1, -1, row - 1, 1, true); lay(0, row - 1, S);
        run(mainOf[items[1].item].x + 1, -1, row + 1, 1, true); lay(0, row + 1, N);
        run(0, col - 1, row, 1, true);
      }
      for (let r = row; r < target; r++) lay(col, r, S);
      const side = last + (near ? 1 : 2), to = b.double ? side : last;
      for (let x = col; x < to; x++) lay(x, target, E);
      if (!b.double) { lay(to, target, E); return; }
      const back = b.belt2[k];
      for (let r = target; r < back; r++) lay(side, r, S);
      for (let x = side; x >= START; x--) lay(x, back, W);
    });
    // Buildings, inserters and the poles between them
    const { spots, gaps } = columns(b);
    for (const [x, row] of b.beacons) g.put('beacon', x, b.y1 + row, 0, {
      ...(s.beaconQuality !== 'normal' ? { quality: s.beaconQuality } : {}),
      items: Object.entries(Object.groupBy(s.beaconModules.map((m, n) => [m, n]).filter(([m]) => m), ([m]) => m)).map(([name, list]) => ({ id: { name, ...(s.beaconQuality !== 'normal' ? { quality: s.beaconQuality } : {}) }, items: { in_inventory: list.map(([, stack]) => ({ inventory: 1, stack })) } })),
    }, B, B);
    // One pole in the middle of a gap, or one at each side when its area is too small for that
    const posts = b.gap < B ? [0] : w + b.gap > 2 * tools.reach + 1 ? [0, b.gap - 1] : [1];
    const ends = { top: 0, bottom: 0, out: 0 };
    const natural = b.ports.input[0]?.[2] === S ? S : N; // the side of the fluid inputs in a building that is not turned
    if (b.beacons.length && h > 2 * B) for (const q of gaps) for (const top of b.double ? [b.y1, b.y2] : [b.y1]) if (g.free(q + 1, top + B)) g.poles.push(g.put(tools.pole, q + 1, top + B)); // between stacked beacons
    const place = (row, count) => {
      const upper = row === 1, y0 = upper ? b.y1 : b.y2, turned = (natural === N) !== upper, armIn = upper ? b.arm1 : b.arm2, armOut = upper ? b.out1 : b.out2;
      const manifold = upper ? b.top : b.bottom, away = upper ? N : S;
      for (let i = 0; i < count; i++) {
        const mx = spots[i], cx = mx + w / 2, cy = y0 + h / 2;
        const slots = s.modules.map((m, n) => [m, n]).filter(([m]) => m), byName = Object.groupBy(slots, ([m]) => m);
        g.put(s.machineId, mx, y0, turned && s.machine.ports ? S : 0, {
          ...(model.recipes[s.recipeId] && !/furnace/.test(s.machineId) ? { recipe: s.recipeId } : {}), ...(s.quality !== 'normal' ? { quality: s.quality } : {}),
          ...(slots.length ? { items: Object.entries(byName).map(([name, list]) => ({ id: { name, ...(s.moduleQuality !== 'normal' ? { quality: s.moduleQuality } : {}) }, items: { in_inventory: list.map(([, stack]) => ({ inventory: 4, stack })) } })) } : {}),
        }, w, h);
        const busy = { in: new Set(), out: new Set() };
        const connect = (list, ports, rows, side, end) => list.forEach((f, n) => {
          const p = portOf(ports, s.recipe, f.item, n, list.length), sign = turned ? -1 : 1, dir = (p[2] + (turned ? 8 : 0)) % 16;
          const px = Math.floor(cx + sign * p[0]) + DX[dir], py = Math.floor(cy + sign * p[1]) + DY[dir], line = rows[n], stop = line + (side === N ? 1 : -1);
          if (dir % 8) { g.put('pipe', px, py); feedPipe(px, py + DY[side], stop); } else { feedPipe(px, py, stop); busy[side === away ? 'in' : 'out'].add(px); }
          ends[end] = Math.max(ends[end], px);
          (b.reach ??= {})[line] = Math.max(b.reach[line] ?? 0, px);
        });
        connect(b.c.fluidIn, b.ports.input, manifold, away, 'top');
        connect(b.c.fluidOut, b.ports.output, b.pipes, upper ? S : N, 'out');
        const near = q => Math.min(...gaps.flatMap(q0 => Array.from({ length: b.gap }, (_, z) => Math.abs(q - q0 - z)))), open = set => Array.from({ length: w }, (_, q) => mx + q).filter(q => !set.has(q)).sort((a, c) => near(a) - near(c));
        const ins = open(busy.in), outs = open(busy.out);
        for (const a of b.feed) g.put(a.name, ins.shift(), armIn, upper ? N : S);
        b.c.solidOut.forEach((o, n) => {
          const need = o.n * b.speed, close = b.c.solidOut.length === 1 || (n === 0) === upper;
          for (const a of b.take.group(need, close ? b.take.arm(need) : tools.long)) g.put(a.name, outs.shift(), armOut, upper ? N : S,
            b.c.solidOut.length > 1 ? { use_filters: true, filters: [{ index: 1, name: o.item, quality: 'normal', comparator: '=' }] } : {});
        });
      }
      for (const q0 of gaps) if (q0 <= gaps.find(q => q > spots[count - 1]) || b.beacons.length) for (const p of posts) for (const r of [armIn, armOut]) if (r != null && g.free(q0 + p, r)) g.poles.push(g.put(tools.pole, q0 + p, r));
    };
    place(1, b.rows[0]);
    if (b.double) place(2, b.rows[1]);
    // Fluids: a pipe along the block, then under the bus to its column
    const pipes = [...b.c.fluidIn.flatMap((f, n) => [[f.item, b.top[n]], ...(b.double ? [[f.item, b.bottom[n]]] : [])]), ...b.c.fluidOut.map((f, n) => [f.item, b.pipes[n]])];
    for (const [item, row] of pipes) {
      for (let q = START; q <= b.reach[row]; q++) g.put('pipe', q, row);
      pipeRun(mainOf[item].x + 1, START - 1, row);
    }
    // Products to the bus
    b.out.forEach(({ item, row }, n) => {
      const goal = n ? b.shift : row, t = joinAt(item, goal), first = t.main ? t.joins.at(-1).y === goal : !t.comes && t.joins[0].y === goal, stop = t.x + (first ? 1 : 2);
      for (let q = last; q >= START; q--) lay(q, row, W); // in the open, where the inserters drop
      if (!n) run(START - 1, stop, row, -1);
      else { run(START - 1, 3, row, -1); for (let r = row; r < goal; r++) lay(2, r, S); run(2, stop, goal, -1, true); }
    });
  }
  // Belts that go up start where their lowest product arrives, which `first` above turns by itself.
  const wires = power(g, tools);
  const span = Math.max(0, ...trunks.filter(t => t.fluid).map(t => t.bottom - t.top));
  return { entities: g.entities, wires, span, trunks: trunks.filter(t => !t.main).map(t => ({ item: t.item, in: importOf[t.item] ?? 0, out: exitOf[t.item] ?? 0 })) };
}

const label = (model, item, rate) => `${model.items[item].name}, ${Math.round(rate * 600) / 10} per minute`;

/** Join all poles into one network, with extra poles where the gaps are too long. */
function power(g, tools) {
  const { poles } = g, at = p => [p.position.x, p.position.y], far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const root = new Map(poles.map(p => [p, p])), find = p => { let r = p; while (root.get(r) !== r) r = root.get(r); while (p !== r) { const next = root.get(p); root.set(p, r); p = next; } return r; }, wires = [];
  const join = (a, b) => { root.set(find(a), find(b)); wires.push([a.entity_number, 5, b.entity_number, 5]); };
  const cells = new Map(), cell = p => `${Math.floor(p.position.x / 10)},${Math.floor(p.position.y / 10)}`, file = p => cells.set(cell(p), [...(cells.get(cell(p)) ?? []), p]);
  poles.forEach(file);
  const around = p => { const [cx, cy] = at(p).map(v => Math.floor(v / 10)), out = []; for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) out.push(...(cells.get(`${cx + i},${cy + j}`) ?? [])); return out; };
  const pairs = poles.flatMap(a => around(a).filter(b => b.entity_number > a.entity_number && far(at(a), at(b)) <= tools.wire).map(b => [far(at(a), at(b)), a, b])).sort((a, b) => a[0] - b[0]);
  for (const [, a, b] of pairs) if (find(a) !== find(b)) join(a, b);
  for (let guard = 0; guard < 3000; guard++) {
    const groups = Map.groupBy(poles, find);
    if (groups.size < 2) break;
    const home = [...groups.values()].reduce((a, b) => (b.length < a.length ? b : a)), others = [...groups.values()].filter(x => x !== home).flat();
    let best = null;
    for (const a of home) for (const b of others) { const d = far(at(a), at(b)); if (!best || d < best[0]) best = [d, a, b]; }
    const [d, a, b] = best;
    if (d <= tools.wire) { join(a, b); continue; }
    // The free tile within reach that comes closest to the other side
    let spot = null;
    const [ax, ay] = at(a), r = Math.floor(tools.wire);
    for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) {
      const p = [ax + i, ay + j];
      if (Math.hypot(i, j) > tools.wire || !g.free(p[0] - 0.5, p[1] - 0.5)) continue;
      const rest = far(p, at(b));
      if (rest < d - 0.5 && (!spot || rest < spot[0])) spot = [rest, p];
    }
    if (!spot) throw new Error('no room for a pole');
    const p = g.put(tools.pole, spot[1][0] - 0.5, spot[1][1] - 0.5);
    poles.push(p); root.set(p, p); file(p); join(a, p);
  }
  return wires;
}

/**
 * Design a blueprint for a plan. targets: {item: rate per second}, normal quality only.
 * Returns {blueprint, copies, inputs, outputs, brought, belt, beacons}: paste it `copies` times for the full rate.
 */
export function design(model, state, targets, name = 'Factory') {
  const st = { ...state, beacons: 0, recipes: { ...state.recipes }, setups: Object.fromEntries(Object.entries(state.setups).map(([k, v]) => [k, { ...v, beacons: 0 }])),
    targets: Object.entries(targets).map(([item, amount]) => ({ item, amount, unit: 's', quality: 'normal' })) };
  if (!st.targets.length) throw new CannotDraw('Choose an item of normal quality in the Plan tab first.');
  const brought = {};
  let plan;
  for (let round = 0; ; round++) {
    plan = solve(model, { ...st });
    // Mines, farms and buildings that do not fit this kind of layout stay outside, and their products come in on the bus.
    const outside = plan.steps.map(s => [s, reasonNotDrawn(model, s)]).filter(([, why]) => why);
    if (!outside.length) break;
    for (const [s, why] of outside) for (const item of Object.keys(plan.choice).filter(i => plan.choice[i] === s.recipeId)) {
      if (item in targets) throw new CannotDraw(why === 'outside' ? `${model.items[item].name} comes from mines, farms, boilers or recyclers, which this layout does not draw.` : `${model.items[item].name} has ${why}, which this layout does not draw.`);
      st.recipes[item] = 'supply';
      if (why !== 'outside') brought[item] = why;
    }
    if (round > 60) throw new CannotDraw('No layout was found for this plan.');
  }
  if (!plan.steps.length) throw new CannotDraw('Everything in this plan is brought in, so there is nothing to build.');
  const tools = kit(model, state);
  for (const s of plan.steps) {
    const asked = setup(model, s.recipeId, state);
    s.wanted = s.fuel ? 0 : asked.beacons;
    s.beaconModules = asked.beaconModules; s.beaconQuality = asked.beaconQuality;
    s.faster = asked.beaconModules.every(m => !m || model.modules[m].kind === 'speed'); // such beacons are only worth it when they save buildings
    const known = {}, given = { ...state.setups[s.recipeId], beaconModules: asked.beaconModules };
    s.speedWith = n => (known[n] ??= setup(model, s.recipeId, { ...state, setups: { ...state.setups, [s.recipeId]: { ...given, beacons: n } } }).crafts);
  }
  let blocks = null, copies = 1;
  while (!(blocks = blocksFor(model, plan, targets, copies, tools)) && copies < 400) copies++;
  if (!blocks) throw new CannotDraw('This plan needs more than the unlocked belts can carry.');
  let made = draw(model, sortBlocks(blocks), plan, targets, copies, tools);
  // Fluids stop in pipes that span more than 320 tiles. Smaller copies are less tall.
  for (let k = 0; made.span > 300 && k < 8; k++) { blocks = blocksFor(model, plan, targets, ++copies, tools) ?? blocks; made = draw(model, sortBlocks(blocks), plan, targets, copies, tools); }
  if (made.span > 300) throw new CannotDraw('This plan needs pipes longer than the game allows. Bring in some of the products made from oil, or plan them separately.');
  const digits = model.version.split('.').map(BigInt);
  const list = key => made.trunks.filter(t => t[key] > 0).map(t => ({ item: t.item, rate: t[key] }));
  return {
    copies, span: made.span, made: Object.fromEntries(Object.entries(plan.made).map(([i, n]) => [i, n / copies])), inputs: list('in'), outputs: list('out'), brought, belt: tools.belt,
    beacons: blocks.filter(b => b.s.wanted).map(b => ({ recipe: b.s.recipeId, wanted: b.s.wanted, each: b.each })),
    blueprint: { item: 'blueprint', label: name, icons: Object.keys(targets).slice(0, 4).map((item, i) => ({ signal: { ...(fluid(model, item) ? { type: 'fluid' } : {}), name: item }, index: i + 1 })),
      entities: made.entities, wires: made.wires, version: Number((digits[0] << 48n) | (digits[1] << 32n) | (digits[2] << 16n)) },
  };
}

export async function encode(blueprint) {
  const packed = new Uint8Array(await new Response(new Blob([JSON.stringify({ blueprint })]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
  let text = '';
  for (let i = 0; i < packed.length; i += 0x8000) text += String.fromCharCode(...packed.subarray(i, i + 0x8000));
  return '0' + btoa(text);
}
