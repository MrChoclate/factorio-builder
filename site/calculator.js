import { makeModel, solve, splitQuality, recipesFor, buildingsFor, moduleAllowed } from './solver.js';
import { picker } from './picker.js';

const main = document.getElementById('main'), KEY = 'factorio-calculator';
const num = (n, digits = 1) => n.toLocaleString('en', { maximumFractionDigits: n && n < 1 ? 3 : digits });
const upper = s => s[0].toUpperCase() + s.slice(1);
let model, state, results, drawTargets, icons = { icons: {} }, openTab = 0;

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
const pick = (label, value, options, onchange) => picker({ label, value, options, onchange });
const number = (label, value, max, onchange, key = label) => {
  const i = el('input', { type: 'number', min: 0, max, step: 'any', value, ariaLabel: label, data: { key } });
  i.onchange = () => { i.value = Math.min(max, Math.max(0, Number(i.value) || 0)); onchange(Number(i.value)); };
  return i;
};

const betterQualities = () => Object.keys(model.qualities).filter(q => q !== 'normal');
const allUnlocks = () => [...Object.keys(model.machines), ...Object.keys(model.belts), ...Object.keys(model.modules), 'beacon', ...betterQualities()];
const quality = q => (Object.hasOwn(model.qualities, q) ? q : 'normal');
const preset = i => PRESETS[i][1] ? PRESETS.slice(0, i + 1).flatMap(p => p[1]) : allUnlocks();
// Plan entries can carry a quality, as in "iron-plate@rare".
const itemName = key => {
  const { item, quality: q } = splitQuality(key);
  return model.items[item].name + (q === 'normal' ? '' : ` (${model.qualities[q].name.toLowerCase()})`);
};
const qualityOption = q => [q, model.qualities[q].name, () => icon(`quality/${q}`)];
const moduleOption = m => [m, model.modules[m].name, () => icon(m)];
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

// ---- State: kept in the browser, and in the address so a plan can be shared ----
function load(source) {
  let s = {};
  try { s = JSON.parse(source ?? '{}') ?? {}; } catch { /* a broken link falls back to the defaults */ }
  const known = allUnlocks(), object = v => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
  const targets = (Array.isArray(s.targets) ? s.targets : [])
    .filter(t => t && Object.hasOwn(model.items, t.item))
    .map(t => ({ item: t.item, amount: Math.min(1e9, Math.max(0, Number(t.amount) || 0)), unit: ['min', 's', 'machines'].includes(t.unit) ? t.unit : 'min', quality: quality(t.quality) }));
  const chemical = Object.keys(model.items).filter(i => model.items[i].fuel?.[0] === 'chemical');
  return {
    targets: targets.length ? targets : [{ item: 'logistic-robot', amount: 10, unit: 'min' }],
    unlocked: new Set(Array.isArray(s.unlocked) ? s.unlocked.filter(u => known.includes(u)) : preset(1)),
    recipes: object(s.recipes),
    setups: Object.fromEntries(Object.entries(object(s.setups)).map(([k, v]) => [k, { ...object(v), beacons: Math.min(100, Math.max(0, Number(v?.beacons) || 0)) }])),
    bonuses: Object.fromEntries(Object.keys(model.bonuses).map(b => [b, Math.min(1000, Math.max(0, Number(object(s.bonuses)[b]) || 0))])),
    module: Object.hasOwn(model.modules, s.module) ? s.module : '', fuel: chemical.includes(s.fuel) ? s.fuel : 'coal',
    mining: Math.min(1e5, Math.max(0, Number(s.mining) || 0)), casting: Boolean(s.casting),
    stack: [1, 2, 3, 4].includes(s.stack) ? s.stack : 1, beaconReach: Math.min(100, Math.max(1, Math.floor(Number(s.beaconReach)) || 8)),
    quality: quality(s.quality), moduleQuality: quality(s.moduleQuality), beaconQuality: quality(s.beaconQuality),
  };
}
const dump = () => JSON.stringify({ ...state, unlocked: [...state.unlocked] });
function change() {
  try { localStorage.setItem(KEY, dump()); } catch { /* private windows may refuse */ }
  history.replaceState(null, '', '#' + encodeURIComponent(dump()));
  showResults();
}

// ---- Controls ----
function targetList() {
  const box = el('div');
  const items = Object.keys(model.items).filter(i => model.makers[i]).map(i => [i, itemName(i), () => icon(i)]).sort((a, b) => a[1].localeCompare(b[1]));
  const draw = drawTargets = () => box.replaceChildren(...state.targets.map((t, i) => {
    const better = state.unlocked.has(t.quality), qualities = openQualities();
    // A shared link can hold an item that no recipe makes, so keep it in the list.
    const options = model.makers[t.item] ? items : [[t.item, itemName(t.item), () => icon(t.item)], ...items];
    return el('div', { className: 'target' }, pick('Item to make', t.item, options, v => { t.item = v; draw(); change(); box.querySelectorAll('.target')[i].firstChild.focus(); }),
      number('Amount', t.amount, 1e9, v => { t.amount = v; change(); }),
      select('Unit', better && t.unit === 'machines' ? 'min' : t.unit, [['min', 'per minute'], ['s', 'per second'], ...(better ? [] : [['machines', 'buildings']])], v => { t.unit = v; change(); }),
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

function unlocks() {
  const boxes = {};
  const group = (title, entries) => el('fieldset', {}, el('legend', {}, title), el('div', { className: 'checks' }, entries.map(([id, name]) => {
    const c = boxes[id] = el('input', { type: 'checkbox', checked: state.unlocked.has(id) });
    c.onchange = () => { state.unlocked[c.checked ? 'add' : 'delete'](id); drawTargets(); change(); };
    return el('label', {}, c, icon(id, `quality/${id}`), name);
  })));
  const names = o => Object.entries(o).map(([id, x]) => [id, x.name]);
  const kind = k => names(model.machines).filter(([id]) => model.machines[id].kind === k);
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
    field('Default module', pick('Default module', state.module, [['', 'None'], ...Object.keys(model.modules).filter(m => model.modules[m].kind !== 'quality').map(moduleOption)], v => { state.module = v; change(); })),
    [['quality', 'Building quality'], ['moduleQuality', 'Module quality'], ['beaconQuality', 'Quality of beacons and their modules']].map(([k, t]) =>
      field(t, pick(t, state[k], Object.keys(model.qualities).map(qualityOption), v => { state[k] = v; change(); }))),
    field('Items stacked on belts', select('Items stacked on belts', String(state.stack), ['1', '2', '3', '4'].map(n => [n, n === '1' ? 'Not stacked' : `Stacks of ${n}`]), v => { state.stack = Number(v); change(); })),
    field('Buildings each beacon reaches', number('Buildings each beacon reaches', state.beaconReach, 100, v => { state.beaconReach = Math.max(1, Math.floor(v)); change(); })),
    field('Fuel for furnaces and boilers', pick('Fuel', state.fuel, fuels.map(f => [f, itemName(f), () => icon(f)]), v => { state.fuel = v; change(); })),
    field('Mining productivity bonus (%)', number('Mining productivity bonus', state.mining, 1e5, v => { state.mining = v; change(); })),
    Object.entries(model.bonuses).map(([id, b]) => field(`${b.name} level`, number(b.name, state.bonuses[id], 1000, v => { state.bonuses[id] = Math.floor(v); change(); }))),
    el('label', { className: 'tick' }, tick, 'Cast metal in foundries when unlocked')),
    el('p', { className: 'dim' }, 'The default module fills every slot that accepts it. Modules and qualities only count once you tick them as unlocked. You can change each row in the plan. To make an item of a better quality, choose the quality next to it in the Plan tab: the plan then crafts it with quality modules, recycles what falls short and crafts again.'));
}

// ---- Results ----
const perMin = rate => `${num(rate * 60)}/min`;
function belts(item, rate) {
  if (model.items[splitQuality(item).item].fluid) return null;
  const best = Object.entries(model.belts).filter(([id]) => state.unlocked.has(id)).sort((a, b) => b[1].rate - a[1].rate)[0];
  return best && rate / best[1].rate / state.stack >= 0.001 ? el('small', {}, `${num(rate / best[1].rate / state.stack, 2)} × ${best[1].name.toLowerCase()}`) : null;
}
function places(where) {
  if (!Object.keys(where).length) return '';
  const ok = Object.entries(model.planets).filter(([, p]) => Object.entries(where).every(([k, [lo, hi]]) => (lo == null || p[k] >= lo) && (hi == null || p[k] <= hi)));
  return ok.length ? `Only on: ${ok.map(([n]) => upper(n)).join(', ')}` : '';
}
function recipeSelect(item, value, showItem) {
  const options = [...recipesFor(model, item, state.unlocked).map(r => [r, model.recipes[r].name, () => recipeIcon(r)]), ['supply', 'Bring in from elsewhere']];
  return el('span', { className: 'choice' }, showItem ? el('small', {}, itemName(item)) : null,
    pick(`Recipe for ${itemName(item)}`, value, options, v => { state.recipes[item] = v; change(); }));
}
const tune = (id, props) => { state.setups[id] = { ...state.setups[id], ...props }; change(); };

function stepRow(plan, s) {
  const id = s.key, loop = s.loop, from = loop && loop.quality !== 'normal' ? ` (${model.qualities[loop.quality].name.toLowerCase()})` : '';
  const title = loop ? (loop.crafting ? `${s.recipe.name}${from && ` from${from.replace(/[()]/g, '')} parts`}` : s.recipe.name + (from || ' (normal)')) : s.recipe.name;
  const chosen = loop ? [] : Object.keys(plan.choice).filter(i => plan.choice[i] === s.recipeId);
  const made = Object.entries(s.flows).filter(([, n]) => n > 0);
  const modules = Object.entries(model.modules).filter(([m, x]) => state.unlocked.has(m) && (loop || x.kind !== 'quality') && moduleAllowed(model, s.machine, s.recipe, m)).map(([m]) => moduleOption(m));
  const beaconModules = Object.entries(model.modules).filter(([m, x]) => state.unlocked.has(m) && ['speed', 'efficiency'].includes(x.kind)).map(([m]) => moduleOption(m));
  const qualities = openQualities();
  const qualityOf = (what, value, key) => qualities.length > 1 ? pick(`${what} quality for ${title}`, value, qualities, v => tune(id, { [key]: v })) : null;
  const cell = (label, ...kids) => el('td', { data: { label } }, kids.some(Boolean) ? el('div', {}, ...kids) : null);
  return el('tr', {},
    cell('Makes', made.map(([i, n]) => labelled(itemIcon(i), `${itemName(i)} `, el('strong', {}, perMin(n * s.rate)), belts(i, n * s.rate)))),
    cell('Recipe', labelled(chosen.length || (loop?.crafting && loop.quality === 'normal') ? null : recipeIcon(s.recipeId), chosen.length ? chosen.map(i => recipeSelect(i, s.recipeId, chosen.length > 1))
      : loop?.crafting && loop.quality === 'normal' ? recipeSelect(loop.item, s.recipeId) : title,
      el('small', {}, places(s.recipe.where)))),
    cell('Buildings', labelled(s.options.length > 1 ? null : icon(s.machineId), el('span', { className: 'count' }, num(Math.ceil(s.count - 1e-6), 0)), el('small', {}, `exactly ${num(s.count, 2)}`),
      s.options.length > 1 ? pick(`Building for ${title}`, s.machineId, s.options.map(m => [m, model.machines[m].name, () => icon(m)]), v => tune(id, { machine: v })) : s.machine.name,
      s.hasQuality ? qualityOf('Building', s.quality, 'quality') : null)),
    cell('Modules', !modules.length ? null : labelled(null, pick(`Modules for ${title}`, s.module, [['', 'None'], ...modules], v => tune(id, { module: v })),
      s.module ? qualityOf('Module', s.moduleQuality, 'moduleQuality') : null, s.module ? el('small', {}, `${s.machine.slots} in each`) : null)),
    cell('Beacons', state.unlocked.has('beacon') && s.machine.beacons && beaconModules.length ? [
      number(`Beacons on each building for ${title}`, s.beaconModule ? s.beacons : 0, 100, v => tune(id, { beacons: Math.floor(v), beaconModule: state.setups[id]?.beaconModule ?? (beaconModules.filter(([m]) => model.modules[m].kind === 'speed').at(-1) ?? beaconModules[0])[0] })), ' ',
      s.beacons ? pick(`Beacon modules for ${title}`, s.beaconModule, beaconModules, v => tune(id, { beaconModule: v })) : null,
      s.beaconCount ? el('small', {}, `${num(s.beaconCount, 0)} in total`) : null] : null),
    cell('Power', s.watts ? `${num(s.watts / 1e6, 2)} MW` : s.fuel ? el('small', {}, `burns ${itemName(s.fuel).toLowerCase()}`) : ''));
}

function table(title, rows, note) {
  return rows.length ? el('section', {}, el('h2', {}, title), note ? el('p', { className: 'dim' }, note) : null,
    el('table', {}, el('tbody', {}, rows.map(r => el('tr', {}, r.map(c => el('td', {}, c))))))) : null;
}

function showResults() {
  const focus = document.activeElement?.dataset?.key, inside = results.contains(document.activeElement);
  let plan;
  const targets = state.targets.map(t => ({ ...t, quality: state.unlocked.has(t.quality) ? t.quality : 'normal' }));
  try { plan = solve(model, { ...state, targets }); } catch (e) { console.error(e); results.replaceChildren(el('p', {}, 'No plan was found for these settings. Try another recipe or fewer modules.')); return; }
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
    else if (!recipesFor(model, item, state.unlocked).length) {
      const need = buildingsFor(model, item).map(m => model.machines[m].name);
      why = need.length ? `To make it here, unlock: ${need.join(' or ')}` : 'Nothing makes this. Collect it.';
    }
    return [labelled(itemIcon(item), itemName(item), why ? el('small', {}, why) : recipeSelect(item, choice)), el('span', {}, perMin(rate), belts(item, rate))];
  });
  const rows = list => list.map(([i, rate]) => [labelled(itemIcon(i), itemName(i)), el('span', {}, perMin(rate), belts(i, rate))]);
  const copy = el('button', { type: 'button', onclick: async () => {
    const say = t => { document.getElementById('status').textContent = t; setTimeout(() => { document.getElementById('status').textContent = ''; }, 3000); };
    try { await navigator.clipboard.writeText(location.href.split('#')[0] + '#' + encodeURIComponent(dump())); say('Link copied.'); } catch { say('Your browser blocked copying.'); }
  } }, 'Copy link to this plan');
  results.replaceChildren(...[
    plan.steps.length ? el('section', {}, el('h2', {}, 'Production plan'),
      el('table', { className: 'steps' }, el('thead', {}, el('tr', {}, ['Makes', 'Recipe', 'Buildings', 'Modules', 'Beacons', 'Power'].map(h => el('th', { scope: 'col' }, h)))),
        el('tbody', {}, plan.steps.map(s => stepRow(plan, s))))) : null,
    el('div', { className: 'totals' },
      table('Bring in', supplied),
      table('Mine, pump or farm', rows(Object.entries(raw)), 'Pumpjacks assume a 100% yield, and agricultural towers 48 planted plots.'),
      table('Left over', rows(plan.spare.map(s => [s.item, s.rate])), 'Use, store or destroy these, or the line will stop.'),
      table('Buildings in total', [...Object.entries(totals).map(([m, n]) => [labelled(icon(m), model.machines[m].name), num(n, 0)]), ...(beacons ? [[labelled(icon('beacon'), 'Beacon'), num(beacons, 0)]] : []),
        ['Electric power', `${num(plan.watts / 1e6, 2)} MW`]]),
      table('Research these recipes need', [...research].sort().map(t => [t]))),
    copy, el('p', { className: 'dim' }, `Recipe data from Factorio: Space Age ${model.version}. Quality chances are averages, so small numbers of legendary items can take more or less than shown.`)].filter(Boolean));
  if (inside && focus) [...results.querySelectorAll('[data-key]')].find(e => e.dataset.key === focus)?.focus();
}

function start() {
  let source = null;
  try { source = localStorage.getItem(KEY); } catch { /* not available */ }
  if (location.hash.length > 1) try { source = decodeURIComponent(location.hash.slice(1)); } catch { /* broken link */ }
  state = load(source);
  results = el('div');
  const toSettings = el('button', { type: 'button', className: 'link', onclick: () => { showTab(1); tabs[1].focus(); scrollTo(0, 0); } }, 'Settings');
  const panels = [
    el('div', {}, targetList(), el('p', { className: 'dim' }, 'The plan only uses the buildings ticked in ', toSettings, '.'), results),
    el('div', {}, unlocks(), settings())];
  const tabs = ['Plan', 'Settings'].map((name, i) => {
    const t = el('button', { type: 'button', id: `tab-${i}`, onclick: () => showTab(i) }, name);
    t.setAttribute('role', 'tab');
    t.setAttribute('aria-controls', `panel-${i}`);
    t.onkeydown = e => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { showTab(1 - i); tabs[1 - i].focus(); } };
    return t;
  });
  panels.forEach((p, i) => { p.id = `panel-${i}`; p.setAttribute('role', 'tabpanel'); p.setAttribute('aria-labelledby', `tab-${i}`); });
  const bar = el('div', { className: 'tabs' }, tabs);
  bar.setAttribute('role', 'tablist');
  function showTab(n) {
    openTab = n;
    panels.forEach((p, i) => { p.hidden = i !== n; });
    tabs.forEach((t, i) => { t.setAttribute('aria-selected', String(i === n)); t.tabIndex = i === n ? 0 : -1; });
  }
  main.replaceChildren(bar, ...panels);
  showTab(openTab);
  showResults();
}

try {
  const [r, pictures] = await Promise.all([fetch('calculator.json'), fetch('icons.json').catch(() => null)]);
  if (pictures?.ok) icons = await pictures.json();
  if (!r.ok) throw new Error(r.status);
  model = makeModel(await r.json());
  addEventListener('hashchange', start);
  start();
} catch (e) {
  console.error(e);
  main.replaceChildren('The calculator could not be loaded. Reload the page to try again.');
}
