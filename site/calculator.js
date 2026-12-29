import { makeModel, solve, withQuality, splitQuality, recipesFor, buildingsFor, planetsFor, moduleAllowed } from './solver.js';
import { picker } from './picker.js';
import { draw as drawFlow } from './diagram.js';
import * as tips from './tips.js';
import { design, encode, CannotDraw } from './layout.js';
import { summarise } from './blueprint.js';
import { zoomable } from './zoom.js';

const main = document.getElementById('main'), KEY = 'factorio-calculator';
const num = (n, digits = 1) => n.toLocaleString('en', { maximumFractionDigits: n && n < 1 ? 3 : digits });
const RATES = { s: [1, 's', 'second'], min: [60, 'min', 'minute'], h: [3600, 'h', 'hour'] };
let model, state, results, flow, paper, plan, drawTargets, showTab, icons = { icons: {} }, openTab = 0;
// Open details and rows with a module picker per slot. They last until the page is closed.
const opened = new Set(), mixing = new Set();

const PRESETS = [
  ['First hours', ['assembling-machine-1', 'stone-furnace', 'burner-mining-drill', 'electric-mining-drill', 'offshore-pump', 'boiler', 'transport-belt']],
  ['Robots', ['assembling-machine-2', 'steel-furnace', 'electric-furnace', 'oil-refinery', 'chemical-plant', 'pumpjack', 'fast-transport-belt',
    'speed-module', 'productivity-module', 'efficiency-module', 'quality-module', 'uncommon', 'rare']],
  ['Rocket and platforms', ['assembling-machine-3', 'centrifuge', 'rocket-silo', 'crusher', 'express-transport-belt', 'beacon']],
  ['Other planets', ['foundry', 'electromagnetic-plant', 'biochamber', 'recycler', 'big-mining-drill', 'agricultural-tower', 'turbo-transport-belt',
    'speed-module-2', 'productivity-module-2', 'efficiency-module-2', 'quality-module-2']],
  ['Everything', null],
];

// Text always goes in as text nodes, so a shared link can never inject markup.
function el(tag, props = {}, ...kids) {
  const { data, ...rest } = props, e = Object.assign(document.createElement(tag), rest);
  Object.assign(e.dataset, data);
  e.append(...kids.flat(Infinity).filter(k => k != null && k !== ''));
  return e;
}
const select = (label, value, options, onchange, key = label) => {
  const s = el('select', { ariaLabel: label, data: { key } }, options.map(([v, t]) => el('option', { value: v }, t)));
  s.value = value;
  s.onchange = () => onchange(s.value);
  return s;
};
const pick = (label, value, options, onchange, more) => picker({ label, value, options, onchange, ...more });
const number = (label, value, max, onchange, key = label) => {
  const i = el('input', { type: 'number', min: 0, max, step: 'any', value, ariaLabel: label, data: { key } });
  i.onchange = () => { i.value = Math.min(max, Math.max(0, Number(i.value) || 0)); onchange(Number(i.value)); };
  return i;
};

const betterQualities = () => Object.keys(model.qualities).filter(q => q !== 'normal');
const buildings = () => Object.entries(model.machines).filter(([, m]) => !m.always);
const allUnlocks = () => [...buildings().map(([id]) => id), ...Object.keys(model.belts), ...Object.keys(model.modules), 'beacon', ...betterQualities()];
const quality = q => (Object.hasOwn(model.qualities, q) ? q : 'normal');
const preset = i => PRESETS[i][1] ? PRESETS.slice(0, i + 1).flatMap(p => p[1]) : allUnlocks();
// Plan entries can carry a quality, as in "iron-plate@rare".
const itemName = key => {
  const { item, quality: q } = splitQuality(key);
  return model.items[item].name + (q === 'normal' ? '' : ` (${model.qualities[q].name.toLowerCase()})`);
};
const qualityOption = q => [q, model.qualities[q].name, () => icon(`quality/${q}`)];
const moduleOption = m => [m, model.modules[m].name, () => icon(m), { tip: `module:${m}` }];
const machineOption = m => [m, model.machines[m].name, () => icon(m), { tip: `machine:${m}` }];
const recipeOption = r => [r, model.recipes[r].name, () => recipeIcon(r), { tip: `recipe:${r}` }];
const itemOption = i => [i, itemName(i), () => icon(i), { group: model.groups[model.items[i].group] }];
const link = (text, label, onclick) => el('button', { type: 'button', className: 'link small', ariaLabel: label, data: { key: label }, onclick }, text);
const openQualities = () => ['normal', ...betterQualities().filter(q => state.unlocked.has(q))].map(qualityOption);

// The game's own icons, from one sheet. Names stay next to them, so screen readers can skip the pictures.
function icon(...names) {
  const cell = names.map(n => icons.icons[n]).find(n => n != null);
  if (cell == null) return null;
  const e = el('span', { className: 'icon', ariaHidden: 'true' });
  e.style.backgroundSize = `${icons.columns * 100}% ${icons.rows * 100}%`;
  e.style.backgroundPosition = `${cell % icons.columns / (icons.columns - 1) * 100}% ${Math.floor(cell / icons.columns) / (icons.rows - 1) * 100}%`;
  return e;
}
function itemIcon(key) {
  const { item, quality: q } = splitQuality(key), e = icon(item);
  if (e && q !== 'normal') e.append(icon(`quality/${q}`) ?? '');
  return e;
}
const recipeIcon = id => icon(`recipe/${id}`, model.recipes[id].recycle ? model.recipes[id].in[0][0] : model.recipes[id].out.toSorted((a, b) => b[1] - a[1])[0][0]);
const labelled = (picture, ...kids) => el('div', { className: 'labelled' }, picture, el('div', {}, kids));

const list = names => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`);
const planetNames = ids => list(ids.map(p => model.planets[p].name));
const signed = v => `${v > 0 ? '+' : '−'}${num(Math.abs(v) * 100)}%`;
function describe(tip) {
  const [kind, id] = [tip.slice(0, tip.indexOf(':')), tip.slice(tip.indexOf(':') + 1)], title = t => el('strong', {}, t);
  if (kind === 'text') return id.split('\n');
  if (kind === 'module') {
    const m = model.modules[id], names = { speed: 'Speed', productivity: 'Productivity', consumption: 'Energy use', quality: 'Quality' };
    return [title(m.name), ...Object.entries(names).filter(([k]) => m[k]).map(([k, t]) => `${t}: ${signed(m[k])}`)];
  }
  if (kind === 'machine') {
    const m = model.machines[id];
    return [title(m.name), `Speed: ${num(m.speed, 2)}`, m.slots ? `Module slots: ${m.slots}` : '', m.productivity ? `Built-in productivity: ${signed(m.productivity)}` : '',
      m.power ? `${m.energy === 'electric' ? 'Electricity' : 'Fuel'}: ${num(m.power / 1e3, 0)} kW` : ''].filter(Boolean);
  }
  const r = model.recipes[id], part = ([i, n]) => el('div', { className: 'named' }, icon(i), `${num(n, 2)} × ${itemName(i)}`), where = planetsFor(model, id);
  return [title(r.name), ...r.in.map(part), el('div', { className: 'dim' }, r.in.length ? `${num(r.time, 2)} s makes` : 'Gives'), ...r.out.map(part),
    el('div', { className: 'dim' }, `In: ${list(Object.keys(model.machines).filter(m => model.machines[m].categories.some(c => r.categories.includes(c))).map(m => model.machines[m].name))}`),
    ...(where.length < Object.keys(model.planets).length ? [el('div', { className: 'dim' }, `Only on: ${planetNames(where)}`)] : [])];
}

// ---- State: kept in the browser, and in the address so a plan can be shared ----
function load(source) {
  let s = {};
  try { s = JSON.parse(source ?? '{}') ?? {}; } catch { /* a broken link falls back to the defaults */ }
  const known = allUnlocks(), fresh = source == null, clean = (o, max) => Math.min(max, Math.max(0, Math.floor(Number(o) || 0)));
  if (Number.isInteger(s.unlocked) && PRESETS[s.unlocked]) s.unlocked = preset(s.unlocked);
  const planets = Array.isArray(s.planets) ? s.planets.filter(p => Object.hasOwn(model.planets, p)) : fresh ? ['nauvis'] : [];
  const plainModule = m => (Object.hasOwn(model.modules, m) && model.modules[m].kind !== 'quality' ? m : ''), object = v => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
  const targets = (Array.isArray(s.targets) ? s.targets : [])
    .filter(t => t && Object.hasOwn(model.items, t.item))
    .map(t => ({ item: t.item, amount: Math.min(1e9, Math.max(0, Number(t.amount) || 0)), unit: ['min', 's', 'h', 'machines'].includes(t.unit) ? t.unit : 'min', quality: quality(t.quality) }));
  const chemical = Object.keys(model.items).filter(i => model.items[i].fuel?.[0] === 'chemical');
  return {
    targets: targets.length ? targets : [{ item: 'logistic-robot', amount: 10, unit: 'min' }],
    unlocked: new Set(Array.isArray(s.unlocked) ? s.unlocked.filter(u => known.includes(u)) : preset(1)),
    recipes: object(s.recipes),
    // Older plans hold 0 beacons for every row that was ever changed. That means "not set".
    setups: Object.fromEntries(Object.entries(object(s.setups)).map(([k, v]) => {
      const { beacons, ...own } = object(v);
      return [k, beacons > 0 || (beacons === 0 && (own.beaconModule || own.beaconModules)) ? { ...own, beacons: clean(beacons, 100) } : own];
    })),
    // Plans from before the planet choice were made without one.
    planets: planets.length ? planets : Object.keys(model.planets), rate: Object.hasOwn(RATES, s.rate) ? s.rate : 'min',
    module2: plainModule(s.module2), beacons: clean(s.beacons, 100), beaconModule: plainModule(s.beaconModule),
    bonuses: Object.fromEntries(Object.keys(model.bonuses).map(b => [b, Math.min(1000, Math.max(0, Number(object(s.bonuses)[b]) || 0))])),
    module: plainModule(s.module), fuel: chemical.includes(s.fuel) ? s.fuel : 'coal',
    mining: Math.min(1e5, Math.max(0, Number(s.mining) || 0)), casting: Boolean(s.casting),
    stack: [1, 2, 3, 4].includes(s.stack) ? s.stack : 1, beaconReach: Math.min(100, Math.max(1, Math.floor(Number(s.beaconReach)) || 8)),
    quality: quality(s.quality), moduleQuality: quality(s.moduleQuality), beaconQuality: quality(s.beaconQuality),
  };
}
const dump = () => JSON.stringify({ ...state, unlocked: [...state.unlocked] });
// Links hold what differs from a new plan, squeezed. Links from before that are plain JSON and keep working.
async function pack() {
  if (!globalThis.CompressionStream) return encodeURIComponent(dump());
  const base = JSON.parse(JSON.stringify({ ...load('{}'), unlocked: null, planets: null })), now = JSON.parse(dump());
  const stage = PRESETS.findIndex((_, i) => { const p = preset(i); return p.length === now.unlocked.length && p.every(u => state.unlocked.has(u)); });
  if (stage >= 0) now.unlocked = stage;
  now.targets = now.targets.map(({ quality: q, ...t }) => (q === 'normal' ? t : { ...t, quality: q }));
  now.bonuses = Object.fromEntries(Object.entries(now.bonuses).filter(([, n]) => n));
  if (!Object.keys(now.bonuses).length) delete now.bonuses;
  now.setups = Object.fromEntries(Object.entries(now.setups).filter(([, v]) => Object.keys(v).length));
  const small = Object.fromEntries(Object.entries(now).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(base[k])));
  const bytes = new Uint8Array(await new Response(new Blob([JSON.stringify(small)]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer());
  return 'z=' + btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
async function unpack(hash) {
  if (!hash.startsWith('z=')) return decodeURIComponent(hash);
  const bytes = Uint8Array.from(atob(hash.slice(2).replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();
}
let edits = 0;
function change() {
  try { localStorage.setItem(KEY, dump()); } catch { /* private windows may refuse */ }
  const mine = ++edits;
  pack().then(hash => { if (mine === edits) history.replaceState(null, '', '#' + hash); });
  showResults();
}

// ---- Controls ----
function targetList() {
  const box = el('div');
  const items = Object.keys(model.items).filter(i => model.makers[i]).map(itemOption); // in the order of the game's own menus
  const draw = drawTargets = () => box.replaceChildren(...state.targets.map((t, i) => {
    const better = state.unlocked.has(t.quality), qualities = openQualities();
    // A shared link can hold an item that no recipe makes, so keep it in the list.
    const options = model.makers[t.item] ? items : [[t.item, itemName(t.item), () => icon(t.item)], ...items];
    return el('div', { className: 'target' }, pick('Item to make', t.item, options, v => { t.item = v; draw(); change(); box.querySelectorAll('.target')[i].firstChild.focus(); }),
      number('Amount', t.amount, 1e9, v => { t.amount = v; change(); }),
      select('Unit', better && t.unit === 'machines' ? 'min' : t.unit, [['s', 'per second'], ['min', 'per minute'], ['h', 'per hour'], ...(better ? [] : [['machines', 'buildings']])], v => { t.unit = v; change(); }),
      qualities.length > 1 && !model.items[t.item].fluid ? pick('Quality of the item', better ? t.quality : 'normal', qualities, v => {
        t.quality = v; if (v !== 'normal' && t.unit === 'machines') t.unit = 'min'; draw(); change();
      }) : null,
      state.targets.length > 1 ? el('button', { type: 'button', className: 'quiet', ariaLabel: `Remove ${itemName(t.item)}`, onclick: () => { state.targets.splice(i, 1); draw(); change(); } }, 'Remove') : null);
  }), el('button', { type: 'button', className: 'quiet', onclick: () => {
    state.targets.push({ item: 'iron-plate', amount: 60, unit: 'min', quality: 'normal' }); draw(); change();
    [...box.querySelectorAll('.target')].at(-1).firstChild.click();
  } }, 'Add an item'));
  draw();
  return el('section', {}, el('h2', {}, 'What to make'), box);
}

function planetList() {
  const boxes = Object.entries(model.planets).map(([id, p]) => {
    const c = el('input', { type: 'checkbox', checked: state.planets.includes(id) });
    c.onchange = () => {
      const next = Object.keys(model.planets).filter(x => (x === id ? c.checked : state.planets.includes(x)));
      if (next.length) state.planets = next; else c.checked = true; // a plan needs a place
      change();
    };
    return el('label', {}, c, icon(`planet/${id}`), p.name);
  });
  return el('fieldset', { className: 'planets' }, el('legend', {}, 'Where you build'), el('div', { className: 'checks' }, boxes),
    el('p', { className: 'dim' }, 'The plan only uses what these planets have and allow. The rest is listed under “Bring in”. Tick several to let the plan spread over them.'));
}

function unlocks() {
  const boxes = {};
  const group = (title, entries) => el('fieldset', {}, el('legend', {}, title), el('div', { className: 'checks' }, entries.map(([id, name]) => {
    const c = boxes[id] = el('input', { type: 'checkbox', checked: state.unlocked.has(id) });
    c.onchange = () => { state.unlocked[c.checked ? 'add' : 'delete'](id); drawTargets(); change(); };
    return el('label', model.machines[id] ? { data: { tip: `machine:${id}` } } : model.modules[id] ? { data: { tip: `module:${id}` } } : {}, c, icon(id, `quality/${id}`), name);
  })));
  const names = o => Object.entries(o).map(([id, x]) => [id, x.name]);
  const kind = k => buildings().filter(([, m]) => m.kind === k).map(([id, m]) => [id, m.name]);
  return el('section', {}, el('h2', {}, 'Unlocked buildings'),
    el('p', { className: 'dim' }, 'Only ticked buildings are used. Start from a stage, then change what differs in your game.'),
    el('div', { className: 'row' }, PRESETS.map(([title], i) => el('button', { type: 'button', className: 'quiet', onclick: () => {
      state.unlocked = new Set(preset(i));
      for (const id in boxes) boxes[id].checked = state.unlocked.has(id);
      drawTargets(); change();
    } }, title))),
    group('Crafting', kind('crafting')), group('Mining and pumping', kind('mining')), group('Belts', names(model.belts)),
    group('Modules and beacons', [...names(model.modules), ['beacon', 'Beacon']]),
    group('Quality', betterQualities().map(q => [q, model.qualities[q].name])));
}

function settings() {
  const field = (text, control) => el(control.matches('button') ? 'div' : 'label', { className: 'field' }, text, control);
  const tick = el('input', { type: 'checkbox', checked: state.casting });
  tick.onchange = () => { state.casting = tick.checked; change(); };
  const fuels = Object.keys(model.items).filter(i => model.items[i].fuel?.[0] === 'chemical');
  return el('section', {}, el('h2', {}, 'Modules, quality, belts, fuel and research'), el('div', { className: 'fields' },
    [['module', 'Default module', () => true], ['module2', 'Where that one is not allowed', () => true], ['beaconModule', 'Default beacon modules', m => ['speed', 'efficiency'].includes(model.modules[m].kind)]].map(([k, t, ok]) =>
      field(t, pick(t, state[k], [['', 'None'], ...Object.keys(model.modules).filter(m => model.modules[m].kind !== 'quality' && ok(m)).map(moduleOption)], v => { state[k] = v; change(); }))),
    field('Default beacons on each building', number('Default beacons on each building', state.beacons, 100, v => { state.beacons = Math.floor(v); change(); })),
    [['quality', 'Building quality'], ['moduleQuality', 'Module quality'], ['beaconQuality', 'Quality of beacons and their modules']].map(([k, t]) =>
      field(t, pick(t, state[k], Object.keys(model.qualities).map(qualityOption), v => { state[k] = v; change(); }))),
    field('Items stacked on belts', select('Items stacked on belts', String(state.stack), ['1', '2', '3', '4'].map(n => [n, n === '1' ? 'Not stacked' : `Stacks of ${n}`]), v => { state.stack = Number(v); change(); })),
    field('Buildings each beacon reaches', number('Buildings each beacon reaches', state.beaconReach, 100, v => { state.beaconReach = Math.max(1, Math.floor(v)); change(); })),
    field('Fuel for furnaces and boilers', pick('Fuel', state.fuel, fuels.map(f => [f, itemName(f), () => icon(f)]), v => { state.fuel = v; change(); })),
    field('Mining productivity bonus (%)', number('Mining productivity bonus', state.mining, 1e5, v => { state.mining = v; change(); })),
    Object.entries(model.bonuses).map(([id, b]) => field(`${b.name} level`, number(b.name, state.bonuses[id], 1000, v => { state.bonuses[id] = Math.floor(v); change(); }))),
    el('label', { className: 'tick' }, tick, 'Cast metal in foundries when unlocked')),
    el('p', { className: 'dim' }, 'The default module fills every slot that accepts it, and the default beacons go on crafting buildings. Modules and qualities only count once you tick them as unlocked. You can change each row in the plan. To make an item of a better quality, choose the quality next to it in the Plan tab: the plan then crafts it with quality modules, recycles what falls short and crafts again.'));
}

// ---- Results ----
const speed = rate => `${num(rate * RATES[state.rate][0], state.rate === 's' ? 2 : 1)}/${RATES[state.rate][1]}`;
function belts(item, rate) {
  if (model.items[splitQuality(item).item].fluid) return null;
  const best = Object.entries(model.belts).filter(([id]) => state.unlocked.has(id)).sort((a, b) => b[1].rate - a[1].rate)[0];
  return best && rate / best[1].rate / state.stack >= 0.001 ? el('small', {}, `${num(rate / best[1].rate / state.stack, 2)} × ${best[1].name.toLowerCase()}`) : null;
}
function places(recipeId, machineId) {
  const all = planetsFor(model, recipeId, machineId), here = state.planets.filter(p => all.includes(p));
  return here.length < state.planets.length ? `Only on: ${planetNames(here)}` : '';
}
const isTarget = item => state.targets.some(t => t.item === item && (t.quality === 'normal' || !state.unlocked.has(t.quality)));
function recipeSelect(item, value, showItem) {
  const options = [...recipesFor(model, item, state).map(recipeOption), ['supply', 'Bring in from elsewhere']], set = v => { state.recipes[item] = v; change(); };
  return el('span', { className: 'choice' }, showItem ? el('small', {}, itemName(item)) : null, pick(`Recipe for ${itemName(item)}`, value, options, set),
    value === 'supply' || isTarget(item) ? null : link('Bring this in', `Bring in ${itemName(item)}`, () => set('supply')));
}
const tune = (id, props) => { state.setups[id] = { ...state.setups[id], ...props }; change(); };

/** One picker that fills every slot, and a picker per slot when they differ. */
function slots(title, key, values, options, set) {
  const same = values.every(v => v === values[0]), mixed = !same || mixing.has(key), none = ['', 'None'];
  return [pick(title, same ? values[0] : 'mix', [none, ...options, ...(same ? [] : [['mix', 'Mixed']])], v => { if (v !== 'mix') { mixing.delete(key); set(v); } }),
    mixed ? el('span', { className: 'slots' }, values.map((m, i) => pick(`${title}, slot ${i + 1}`, m, [none, ...options], v => { mixing.add(key); set(values.map((x, k) => (k === i ? v : x))); }, { compact: true }))) : null,
    !mixed && values.length > 1 ? link('Mix', `Mix: ${title}`, () => { mixing.add(key); showResults(); }) : null];
}
const one = v => (Array.isArray(v) ? { modules: v, module: undefined } : { module: v, modules: undefined });
const oneBeacon = v => (Array.isArray(v) ? { beaconModules: v, beaconModule: undefined } : { beaconModule: v, beaconModules: undefined });

function details(key, summary, ...kids) {
  const d = el('details', { open: opened.has(key) }, el('summary', { data: { key } }, summary), ...kids);
  d.ontoggle = () => { opened[d.open ? 'add' : 'delete'](key); };
  return d;
}
const stepTitle = s => {
  const from = s.loop && s.loop.quality !== 'normal' ? model.qualities[s.loop.quality].name.toLowerCase() : '';
  return !s.loop ? s.recipe.name : s.loop.crafting ? `${s.recipe.name}${from && ` from ${from} parts`}` : `${s.recipe.name} (${from || 'normal'})`;
};
/** Everything that takes an item: [name, icon names, rate, buildings]. */
function usersOf(item) {
  const list = plan.steps.filter(s => s.flows[item] < 0).map(s => [stepTitle(s), [`recipe/${s.recipeId}`, s.machineId], -s.flows[item] * s.rate, s.count]);
  const wanted = plan.targets[item];
  if (wanted) list.push(['Your target', [splitQuality(item).item], wanted]);
  for (const s of plan.spare) if (s.item === item) list.push(['Left over', [splitQuality(item).item], s.rate]);
  return list.sort((a, b) => b[2] - a[2]);
}
function usage(item) {
  const users = usersOf(item), total = users.reduce((sum, u) => sum + u[2], 0);
  return users.map(([name, pictures, rate]) => labelled(icon(...pictures), name, el('small', {}, `${speed(rate)}, ${num(rate / total * 100, 0)}%`, belts(item, rate))));
}

function stepRow(s) {
  const id = s.key, loop = s.loop, title = stepTitle(s);
  const chosen = loop ? [] : Object.keys(plan.choice).filter(i => plan.choice[i] === s.recipeId);
  const made = Object.entries(s.flows).filter(([, n]) => n > 0), used = Object.entries(s.flows).filter(([, n]) => n < 0);
  const modules = Object.entries(model.modules).filter(([m, x]) => state.unlocked.has(m) && (loop || x.kind !== 'quality') && moduleAllowed(model, s.machine, s.recipe, m)).map(([m]) => moduleOption(m));
  const beaconModules = Object.entries(model.modules).filter(([m, x]) => state.unlocked.has(m) && ['speed', 'efficiency'].includes(x.kind)).map(([m]) => moduleOption(m));
  const qualities = openQualities();
  const qualityOf = (what, value, key) => qualities.length > 1 ? pick(`${what} quality for ${title}`, value, qualities, v => tune(id, { [key]: v })) : null;
  const cell = (label, ...kids) => el('td', { data: { label } }, kids.flat().some(Boolean) ? el('div', {}, ...kids) : null);
  const usualBeacon = () => (beaconModules.filter(([m]) => model.modules[m].kind === 'speed').at(-1) ?? beaconModules[0])[0];
  const picture = recipeIcon(s.recipeId);
  if (picture) picture.dataset.tip = `recipe:${s.recipeId}`;
  return el('tr', {},
    cell('Makes', made.map(([i, n]) => labelled(itemIcon(i), `${itemName(i)} `, el('strong', {}, speed(n * s.rate)), belts(i, n * s.rate))),
      s.rockets ? el('small', {}, `${num(s.rockets * s.count * RATES[state.rate][0], 2)} rockets/${RATES[state.rate][1]}, launch time included`) : null,
      details(`use ${id}`, 'Breakdown', made.map(([i]) => [el('h4', {}, made.length > 1 ? `${itemName(i)} goes to` : 'Goes to'), usage(i)]),
        used.length ? [el('h4', {}, 'Uses'), used.map(([i, n]) => labelled(itemIcon(i), itemName(i), el('small', {}, speed(-n * s.rate), belts(i, -n * s.rate))))] : null)),
    cell('Recipe', labelled(chosen.length || (loop?.crafting && loop.quality === 'normal') ? null : picture, chosen.length ? chosen.map(i => recipeSelect(i, s.recipeId, chosen.length > 1))
      : loop?.crafting && loop.quality === 'normal' ? recipeSelect(loop.item, s.recipeId) : title,
      el('small', {}, places(s.recipeId, s.machineId)))),
    cell('Buildings', labelled(s.options.length > 1 ? null : icon(s.machineId), el('span', { className: 'count' }, num(Math.ceil(s.count - 1e-6), 0)), el('small', {}, `exactly ${num(s.count, 2)}`),
      s.options.length > 1 ? pick(`Building for ${title}`, s.machineId, s.options.map(machineOption), v => tune(id, { machine: v })) : s.machine.name,
      s.hasQuality ? qualityOf('Building', s.quality, 'quality') : null)),
    cell('Modules', !modules.length ? null : labelled(null, slots(`Modules for ${title}`, `modules ${id}`, s.modules, modules, v => tune(id, one(v))),
      s.modules.some(Boolean) ? qualityOf('Module', s.moduleQuality, 'moduleQuality') : null, s.modules.some(Boolean) && !mixing.has(`modules ${id}`) && s.modules.every(m => m === s.modules[0]) ? el('small', {}, `${s.machine.slots} in each`) : null)),
    cell('Beacons', state.unlocked.has('beacon') && s.machine.beacons && beaconModules.length ? [
      number(`Beacons on each building for ${title}`, s.beacons, 100, v => tune(id, { beacons: Math.floor(v), ...(s.beaconModules.some(Boolean) ? oneBeacon(s.beaconModules.every(m => m === s.beaconModules[0]) ? s.beaconModules[0] : s.beaconModules) : oneBeacon(usualBeacon())) })), ' ',
      s.beacons ? slots(`Beacon modules for ${title}`, `beacons ${id}`, s.beaconModules, beaconModules, v => tune(id, { beacons: s.beacons, ...oneBeacon(v) })) : null,
      s.beaconCount ? el('small', {}, `${num(s.beaconCount, 0)} in total`) : null] : null),
    cell('Power', s.watts ? `${num(s.watts / 1e6, 2)} MW` : s.fuel ? el('small', {}, `burns ${itemName(s.fuel).toLowerCase()}`) : ''));
}

/** Boxes and bands for the flow diagram, from the same plan. */
function flowParts() {
  const nodes = [], links = [], from = {}, to = {};
  const push = (list, item, id, rate) => (list[item] ??= []).push([id, rate]);
  const node = (id, kind, name, note, picture, tip) => nodes.push({ id, kind, name, note, icon: picture, tip });
  plan.steps.forEach((s, i) => {
    const title = stepTitle(s), count = num(Math.ceil(s.count - 1e-6), 0);
    node(`s${i}`, 'step', title, `${count} × ${s.machine.name}`, [`recipe/${s.recipeId}`, Object.entries(s.flows).sort((a, b) => b[1] - a[1]).map(([k]) => splitQuality(k).item)[0]],
      `${title}\n${count} × ${s.machine.name}`);
    for (const [k, n] of Object.entries(s.flows)) if (n * s.rate > 1e-9) push(from, k, `s${i}`, n * s.rate); else if (n * s.rate < -1e-9) push(to, k, `s${i}`, -n * s.rate);
  });
  const outside = (kind, list, item, rate, title) => { const id = `${kind} ${item}`; node(id, kind, itemName(item), `${title} ${speed(rate)}`, splitQuality(item).item, `${title}: ${itemName(item)}\n${speed(rate)}`); push(list, item, id, rate); };
  for (const s of plan.supplied) outside('in', from, s.item, s.rate, 'Bring in');
  for (const [item, rate] of Object.entries(plan.targets)) outside('out', to, item, rate, 'Make');
  for (const s of plan.spare) outside('spare', to, s.item, s.rate, 'Left over');
  const names = Object.fromEntries(nodes.map(n => [n.id, n.name]));
  for (const item in from) {
    const total = from[item].reduce((sum, x) => sum + x[1], 0), plainItem = splitQuality(item).item;
    for (const [a, made] of from[item]) for (const [b, used] of to[item] ?? []) {
      const rate = made * used / total;
      // Pipes carry far more units than belts, so fluids count for a tenth.
      if (rate > 1e-7) links.push({ from: a, to: b, icon: plainItem, size: rate / (model.items[plainItem].fluid ? 10 : 1), tip: `${itemName(item)}: ${speed(rate)}\nFrom ${names[a]}\nTo ${names[b]}` });
    }
  }
  return [nodes, links];
}
let sketched = null;
/** The Blueprint tab: draw the plan as a layout, and list what to connect. */
async function showBlueprint() {
  if (openTab !== 2 || sketched === plan) return;
  const mine = sketched = plan;
  const say = (...text) => paper.replaceChildren(el('p', {}, ...text));
  if (!plan?.steps.length) { say('There is nothing to build yet. Choose an item in the Plan tab.'); return; }
  say('Drawing the blueprint…');
  await new Promise(r => { setTimeout(r, 30); }); // let the message appear first
  if (mine !== plan) return;
  let made, text;
  try {
    const targets = Object.fromEntries(Object.entries(plan.targets).filter(([k]) => !k.includes('@')));
    made = design(model, state, targets, Object.keys(targets).map(i => itemName(i)).join(', ').slice(0, 60));
    text = await encode(made.blueprint);
  } catch (e) {
    if (!(e instanceof CannotDraw)) console.error(e);
    say(e instanceof CannotDraw ? e.message : 'The layout for this plan failed. Try another recipe or a smaller amount.');
    return;
  }
  if (mine !== plan) return;
  const { copies } = made, size = summarise(made.blueprint), fuelled = plan.steps.some(s => s.machineId === 'biochamber');
  const canvas = el('canvas', { role: 'img', ariaLabel: 'Picture of the blueprint' }), { show, zoom, buttons } = zoomable(canvas);
  const status = t => { const s = document.getElementById('status'); s.textContent = t; setTimeout(() => { s.textContent = ''; }, 3000); };
  const copy = el('button', { type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(text); status('Blueprint copied. Import it in the game with the “Import string” button.'); } catch { status('Your browser blocked copying. Use the download instead.'); } } }, 'Copy blueprint');
  const file = el('a', { href: URL.createObjectURL(new Blob([text], { type: 'text/plain' })), download: `${Object.keys(plan.targets)[0].replace(/@.*/, '')}.txt` }, 'Download .txt');
  const rows = list => list.map(({ item, rate }) => [labelled(itemIcon(item), itemName(item)), el('span', {}, speed(rate), belts(item, rate))]);
  const left = Object.keys(plan.targets).filter(k => k.includes('@')).map(itemName), brought = Object.entries(made.brought);
  const notes = [
    copies > 1 ? `One belt per item is not enough for this rate, so the blueprint makes 1/${copies} of it. Paste it ${copies} times.` : null,
    'Connect the belts at the top and the pipes on the left where a display panel says “In”, and pick up the products where one says “Out”. Mines, pumps and power plants are not included.',
    'It starts slowly: the belts fill up first, which can take an hour or more in a large plan.',
    made.outputs.some(o => !(o.item in plan.targets)) ? 'Store or use every leftover product, or the buildings that make it will stop.' : null,
    made.beacons.length ? `Beacons go where they save buildings and where belts and pipes leave room for them${made.beacons.some(b => b.each < b.wanted) ? ', so some buildings get fewer than in the plan' : ''}. The number of buildings is adjusted for that.` : null,
    brought.length ? `Brought in instead of made here: ${brought.map(([i, why]) => `${itemName(i)} (${why})`).join(', ')}.` : null,
    left.length ? `Not included, because it needs upcycling: ${left.join(', ')}.` : null,
    made.span > 0 && state.unlocked.has('express-transport-belt') ? 'Bulk inserters are counted with the first inserter capacity research.' : null,
  ].filter(Boolean);
  paper.replaceChildren(el('div', { className: 'row' }, copy, file, el('span', { className: 'dim' }, `${num(made.blueprint.entities.length, 0)} pieces, ${size.width} × ${size.height} tiles`)),
    el('ul', { className: 'notes' }, notes.map(n => el('li', {}, n))),
    el('div', { className: 'preview' }, canvas, buttons),
    el('div', { className: 'totals' }, table(copies > 1 ? 'In, for each copy' : 'In', rows(made.inputs)), table(copies > 1 ? 'Out, for each copy' : 'Out', rows(made.outputs)),
      table('Pieces', size.counts.map(([n, c]) => [labelled(icon(n), pieceName(n)), num(c, 0)]))));
  show(made.blueprint);
  // A tall layout starts at the top, wide enough to recognise the buildings.
  const shape = (canvas.clientWidth / size.width) / (canvas.clientHeight / size.height);
  if (shape > 1.5) zoom(Math.min(shape * 0.95, 12), canvas.clientWidth / 2, 0);
}
const pieceName = n => model.items[n]?.name ?? model.machines[n]?.name ?? model.modules[n]?.name ?? n.replaceAll('-', ' ').replace(/^./, c => c.toUpperCase());

let drawn = null;
function showFlow() {
  showBlueprint();
  if (openTab !== 1 || drawn === plan) return;
  drawn = plan;
  if (!plan?.steps.length) { flow.replaceChildren(el('p', {}, 'There is nothing to draw yet. Choose an item in the Plan tab.')); return; }
  drawFlow(flow, ...flowParts(), icons).catch(e => { console.error(e); flow.replaceChildren(el('p', {}, 'The diagram could not be drawn.')); });
}

function table(title, rows, note) {
  return rows.length ? el('section', {}, el('h2', {}, title), note ? el('p', { className: 'dim' }, note) : null,
    el('table', {}, el('tbody', {}, rows.map(r => el('tr', {}, r.map(c => el('td', {}, c))))))) : null;
}

function showResults() {
  const focus = document.activeElement?.dataset?.key, inside = results.contains(document.activeElement);
  const targets = state.targets.map(t => ({ ...t, quality: state.unlocked.has(t.quality) ? t.quality : 'normal' }));
  try { plan = solve(model, { ...state, targets }); } catch (e) { console.error(e); plan = null; showFlow(); results.replaceChildren(el('p', {}, 'No plan was found for these settings. Try another recipe or fewer modules.')); return; }
  // What leaves the plan as asked for, per item and quality.
  plan.targets = {};
  for (const t of targets) {
    if (!(t.amount > 0)) continue;
    const step = t.unit === 'machines' && plan.steps.find(s => !s.loop && s.recipeId === plan.choice[t.item]), key = withQuality(t.item, t.quality);
    plan.targets[key] = (plan.targets[key] ?? 0) + (t.unit === 'machines' ? (step ? t.amount * step.crafts * step.flows[t.item] : t.amount / 60) : t.amount / RATES[t.unit][0]);
  }
  showFlow();
  const totals = {}, raw = {}, research = new Set();
  let beacons = 0;
  for (const s of plan.steps) {
    totals[s.machineId] = (totals[s.machineId] ?? 0) + Math.ceil(s.count - 1e-6);
    if (s.beaconCount) beacons += s.beaconCount;
    if (s.recipe.tech) research.add(model.techs[s.recipe.tech]);
    if (s.recipe.raw) for (const [i, n] of Object.entries(s.flows)) if (n > 0) raw[i] = (raw[i] ?? 0) + n * s.rate;
  }
  const supplied = plan.supplied.map(({ item, rate, choice }) => {
    let why = null;
    if (choice === 'loop') why = 'Nothing unlocked can raise this item to that quality. Try a better quality module or a recycler.';
    else if (choice !== 'supply') why = 'This chain uses more than it makes. More productivity can fix that.';
    else if (!recipesFor(model, item, state).length) {
      const elsewhere = recipesFor(model, item, { ...state, planets: null }), need = buildingsFor(model, item).map(m => model.machines[m].name);
      why = elsewhere.length ? `${elsewhere.every(r => model.recipes[r].raw) ? 'Found' : 'Made'} on ${planetNames(Object.keys(model.planets).filter(p => elsewhere.some(r => planetsFor(model, r).includes(p))))}`
        : need.length ? `To make it here, unlock: ${need.join(' or ')}` : 'Nothing makes this. Collect it.';
    }
    return [labelled(itemIcon(item), itemName(item), why ? el('small', {}, why) : recipeSelect(item, choice),
      state.recipes[item] === 'supply' && !why ? link('Make it here', `Make ${itemName(item)} here`, () => { delete state.recipes[item]; change(); }) : null,
      details(`in ${item}`, 'Goes to', usage(item))), el('span', {}, speed(rate), belts(item, rate))];
  });
  const rows = list => list.map(([i, rate]) => [labelled(itemIcon(i), itemName(i)), el('span', {}, speed(rate), belts(i, rate))]);
  const copy = el('button', { type: 'button', onclick: async () => {
    const say = t => { document.getElementById('status').textContent = t; setTimeout(() => { document.getElementById('status').textContent = ''; }, 3000); };
    try { await navigator.clipboard.writeText(location.href.split('#')[0] + '#' + await pack()); say('Link copied.'); } catch { say('Your browser blocked copying.'); }
  } }, 'Copy link to this plan');
  results.replaceChildren(...[
    plan.steps.length ? el('section', {}, el('div', { className: 'head' }, el('h2', {}, 'Production plan'), el('label', {}, 'Rates per ', select('Rates per', state.rate, Object.entries(RATES).map(([k, r]) => [k, r[2]]), v => { state.rate = v; change(); }))),
      el('table', { className: 'steps' }, el('thead', {}, el('tr', {}, ['Makes', 'Recipe', 'Buildings', 'Modules', 'Beacons', 'Power'].map(h => el('th', { scope: 'col' }, h)))),
        el('tbody', {}, plan.steps.map(stepRow)))) : null,
    el('div', { className: 'totals' },
      table('Bring in', supplied),
      table('Mine, pump or farm', rows(Object.entries(raw)), 'Pumpjacks assume a 100% yield, and agricultural towers 48 planted plots.'),
      table('Left over', rows(plan.spare.map(s => [s.item, s.rate])), 'Use, store or destroy these, or the line will stop.'),
      table('Buildings in total', [...Object.entries(totals).map(([m, n]) => [labelled(icon(m), model.machines[m].name), num(n, 0)]), ...(beacons ? [[labelled(icon('beacon'), 'Beacon'), num(beacons, 0)]] : []),
        ['Electric power', `${num(plan.watts / 1e6, 2)} MW`]]),
      table('Research these recipes need', [...research].sort().map(t => [t]))),
    el('div', { className: 'row' }, el('button', { type: 'button', onclick: () => { showTab(2); scrollTo(0, 0); document.getElementById('tab-2').focus(); } }, 'Generate blueprint'), Object.assign(copy, { className: 'quiet' })), el('p', { className: 'dim' }, `Recipe data from Factorio: Space Age ${model.version}. Quality chances are averages, so small numbers of legendary items can take more or less than shown.`)].filter(Boolean));
  tips.hide();
  if (inside && focus) [...results.querySelectorAll('[data-key]')].find(e => e.dataset.key === focus)?.focus();
}

async function start() {
  let source = null;
  try { source = localStorage.getItem(KEY); } catch { /* not available */ }
  if (location.hash.length > 1) try { source = await unpack(location.hash.slice(1)); } catch { /* broken link */ }
  state = load(source);
  results = el('div');
  flow = el('div', { className: 'flowbox' });
  paper = el('div');
  drawn = sketched = null;
  const toSettings = el('button', { type: 'button', className: 'link', onclick: () => { showTab(3); tabs[3].focus(); scrollTo(0, 0); } }, 'Settings');
  const panels = [
    el('div', {}, targetList(), planetList(), el('p', { className: 'dim' }, 'The plan only uses the buildings ticked in ', toSettings, '.'), results),
    el('div', {}, el('p', { className: 'dim' }, 'Bands follow the rate of each item, and fluids count for a tenth. Hover or tap a box or a band to follow it. Drag or scroll to move around.'), flow),
    el('div', {}, paper),
    el('div', {}, unlocks(), settings())];
  const tabs = ['Plan', 'Diagram', 'Blueprint', 'Settings'].map((name, i) => {
    const t = el('button', { type: 'button', id: `tab-${i}`, onclick: () => showTab(i) }, name);
    t.setAttribute('role', 'tab');
    t.setAttribute('aria-controls', `panel-${i}`);
    t.onkeydown = e => { const to = (i + ({ ArrowLeft: 3, ArrowRight: 1 }[e.key] ?? 0)) % 4; if (to !== i) { showTab(to); tabs[to].focus(); } };
    return t;
  });
  panels.forEach((p, i) => { p.id = `panel-${i}`; p.setAttribute('role', 'tabpanel'); p.setAttribute('aria-labelledby', `tab-${i}`); });
  const bar = el('div', { className: 'tabs' }, tabs);
  bar.setAttribute('role', 'tablist');
  showTab = n => {
    openTab = n;
    panels.forEach((p, i) => { p.hidden = i !== n; });
    tabs.forEach((t, i) => { t.setAttribute('aria-selected', String(i === n)); t.tabIndex = i === n ? 0 : -1; });
    showFlow();
  };
  main.replaceChildren(bar, ...panels);
  showTab(openTab);
  showResults();
}

try {
  const [r, pictures] = await Promise.all([fetch('calculator.json'), fetch('icons.json').catch(() => null)]);
  if (pictures?.ok) icons = await pictures.json();
  if (!r.ok) throw new Error(r.status);
  model = makeModel(await r.json());
  tips.start(describe);
  addEventListener('hashchange', start);
  await start();
} catch (e) {
  console.error(e);
  main.replaceChildren('The calculator could not be loaded. Reload the page to try again.');
}
