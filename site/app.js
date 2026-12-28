import { decode, flatten, summarise, draw } from './blueprint.js';

const $ = id => document.getElementById(id);
const main = $('main'), search = $('search');
const TESTED = { 'in-game': 'Tested in the game', calculated: 'Ratios calculated, not tested in the game', no: 'Not tested yet' };
const name = s => { const t = s.replaceAll('-', ' '); return t[0].toUpperCase() + t.slice(1); };
const num = n => n.toLocaleString('en', { maximumFractionDigits: 1 });
let data, icons;

// Text always goes in as text nodes, so blueprint details can never inject markup.
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.filter(k => k != null));
  return e;
}

let timer;
function say(text) {
  $('status').textContent = text;
  clearTimeout(timer);
  timer = setTimeout(() => { $('status').textContent = ''; }, 3000);
}

function copyButton(bp) {
  return el('button', { type: 'button', onclick: async () => {
    try {
      await navigator.clipboard.writeText(bp.string);
      say('Copied. In the game, import it with the string button.');
    } catch {
      const box = el('textarea', { value: bp.string, readOnly: true });
      document.body.append(box); box.select();
      const ok = document.execCommand('copy'); box.remove();
      say(ok ? 'Copied. In the game, import it with the string button.' : 'Your browser blocked copying.');
    }
  } }, 'Copy blueprint');
}

const download = bp => el('a', { href: `blueprints/${bp.id}.txt`, download: `${bp.id}.txt` }, 'Download .txt');

const parsed = new Map();
function parts(bp) {
  if (!parsed.has(bp.id)) parsed.set(bp.id, decode(bp.string).then(flatten));
  return parsed.get(bp.id);
}

const pending = new Map();
const observer = new IntersectionObserver(entries => entries.forEach(e => {
  if (!e.isIntersecting) return;
  observer.unobserve(e.target);
  pending.get(e.target)?.();
  pending.delete(e.target);
}));
function preview(bp) {
  const c = el('canvas', { role: 'img', ariaLabel: `Layout of ${bp.title}` });
  pending.set(c, async () => draw(c, (await parts(bp)).at(-1))); // the last step of a book shows it finished
  observer.observe(c);
  return c;
}

function card(bp) {
  return el('article', { className: 'card' }, preview(bp), el('div', {},
    el('h3', {}, el('a', { href: `#${bp.id}` }, bp.title)),
    el('p', { className: 'dim' }, bp.summary), chips('Input', bp.inputs), chips('Output', bp.outputs),
    el('div', { className: 'row' }, copyButton(bp), download(bp), el('a', { href: `#${bp.id}` }, 'Details'))));
}

const table = (title, rows) => rows.length ? el('section', {}, el('h3', {}, title),
  el('table', {}, el('tbody', {}, ...rows.map(r => el('tr', {}, ...r.map(c => el('td', {}, c))))))) : null;
// One cell of the game's icon sheet. It is decoration when the name stands next to it, otherwise it carries the name.
function icon(id, label) {
  const cell = icons?.icons[id];
  if (cell == null) return label ? el('span', {}, label) : null;
  const e = el('span', { className: 'pic', title: label ?? '' });
  label ? (e.role = 'img', e.ariaLabel = label) : e.ariaHidden = 'true';
  e.style.backgroundSize = `${icons.columns * 100}% ${icons.rows * 100}%`;
  e.style.backgroundPosition = `${cell % icons.columns / (icons.columns - 1) * 100}% ${Math.floor(cell / icons.columns) / (icons.rows - 1) * 100}%`;
  return e;
}
const named = (id, text = name(id)) => el('span', { className: 'named' }, icon(id), el('span', {}, text));

const rates = list => list.length ? list.map(i => [named(i.item, name(i.item) + (i.where ? ` (${i.where})` : '')), `${num(i.per_min)}/min`]) : [['Nothing']];
const flows = bp => [table('Input', rates(bp.inputs)), table('Output', rates(bp.outputs))];
const chips = (title, list) => el('section', {}, el('h3', {}, title), el('ul', { className: 'chips' },
  ...(list.length ? list.map(i => el('li', {}, icon(i.item, name(i.item)), ` ${num(i.per_min)}/min`)) : [el('li', {}, 'Nothing')])));

/** Zoom and drag for a preview. Returns the function that shows another blueprint, and the buttons. */
function zoomable(canvas) {
  let part, view, queued;
  const redraw = () => { queued ??= requestAnimationFrame(() => { queued = null; draw(canvas, part, view); }); };
  const move = (x, y) => {
    view.x = Math.min(0, Math.max(canvas.clientWidth * (1 - view.zoom), x));
    view.y = Math.min(0, Math.max(canvas.clientHeight * (1 - view.zoom), y));
    canvas.classList.toggle('zoomed', view.zoom > 1);
    redraw();
  };
  const zoom = (by, x = canvas.clientWidth / 2, y = canvas.clientHeight / 2) => {
    const old = view.zoom;
    view.zoom = Math.min(24, Math.max(1, old * by));
    move(x - (x - view.x) * view.zoom / old, y - (y - view.y) * view.zoom / old);
  };
  canvas.addEventListener('wheel', e => {
    // the wheel scrolls the page until the preview is zoomed in
    if (!e.ctrlKey && (view.zoom === 1 || !e.deltaY)) return;
    e.preventDefault();
    zoom(Math.exp(-Math.sign(e.deltaY) * Math.min(100, Math.abs(e.deltaY)) / 400), e.offsetX, e.offsetY);
  }, { passive: false });
  canvas.ondblclick = e => zoom(2.5, e.offsetX, e.offsetY);
  canvas.onpointerdown = e => { if (view.zoom > 1) canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e => { if (canvas.hasPointerCapture(e.pointerId)) move(view.x + e.movementX, view.y + e.movementY); };
  const button = (text, label, onclick) => el('button', { type: 'button', ariaLabel: label, title: label, onclick }, text);
  const fit = () => { view = { zoom: 1, x: 0, y: 0 }; move(0, 0); };
  return {
    show: p => { part = p; fit(); },
    buttons: el('div', { className: 'zoom' }, button('+', 'Zoom in', () => zoom(1.6)), button('−', 'Zoom out', () => zoom(1 / 1.6)), button('Fit', 'Show everything', fit)),
  };
}

async function detail(bp) {
  const stage = data.stages.find(s => s.id === bp.stage);
  const all = await parts(bp);
  const canvas = el('canvas', { role: 'img', ariaLabel: `Layout of ${bp.title}` });
  const { show: showIn, buttons } = zoomable(canvas), frame = el('div', { className: 'preview' }, canvas, buttons);
  const info = el('div');
  const show = part => {
    const s = summarise(part);
    // wide layouts take the whole row so that single tiles stay readable
    frame.style.gridColumn = s.width > 1.8 * s.height ? '1 / -1' : '';
    canvas.style.height = `${Math.min(560, Math.max(220, canvas.clientWidth * (s.height + 2) / (s.width || 1)))}px`;
    showIn(part);
    info.replaceChildren(...[
      table('Size and power', [['Size in tiles', `${s.width} × ${s.height}`], ...(bp.power_kw ? [['Power', `${num(bp.power_kw / 1000)} MW`]] : [])]),
      table('Buildings', s.counts.map(([n, c]) => [named(n), num(c)]))].filter(Boolean));
  };
  const picker = all.length > 1 ? el('select', { ariaLabel: 'Blueprint in this book', onchange: e => show(all[e.target.value]) },
    ...all.map((p, i) => el('option', { value: i }, p.label || `Blueprint ${i + 1}`))) : null;
  main.replaceChildren(
    el('a', { href: `#${stage.id}`, className: 'dim' }, stage.title), el('h2', {}, bp.title), el('p', {}, bp.summary), ...(bp.source ? [el('p', {}, 'Original design: ', el('a', { href: bp.source.url }, bp.source.title))] : []),
    el('div', { className: 'row' }, copyButton(bp), download(bp), el('span', { className: 'dim' }, TESTED[bp.tested]), picker),
    el('details', {}, el('summary', {}, 'Show blueprint text'),
      el('textarea', { value: bp.string, readOnly: true, rows: 8, style: 'width:100%', ariaLabel: 'Blueprint text', onfocus: e => e.target.select() })),
    el('div', { className: 'detail' }, frame, el('div', {},
      bp.steps?.length ? el('section', {}, el('h3', {}, 'How to use it'), el('ol', {}, ...bp.steps.map(s => el('li', {}, s)))) : null,
      ...flows(bp),
      table('Research first', (bp.requires ?? []).map(r => [name(r)])),
      bp.expansion ? el('section', {}, el('h3', {}, 'Room to grow'), el('p', {}, bp.expansion)) : null, info)));
  if (all.length) show(all[0]);
}

async function render() {
  const hash = decodeURIComponent(location.hash.slice(1)), q = search.value.trim().toLowerCase();
  const bp = !q && data.blueprints.find(b => b.id === hash);
  const stage = data.stages.find(s => s.id === (bp?.stage ?? hash)) ??
    data.stages.find(s => data.blueprints.some(b => b.stage === s.id)) ?? data.stages[0];
  $('stages').replaceChildren(...data.stages.map(s => {
    const a = el('a', { href: `#${s.id}` }, s.title);
    if (!q && s === stage) a.setAttribute('aria-current', 'page');
    return a;
  }));
  if (bp) return detail(bp);
  if (q) {
    const hits = data.blueprints.filter(({ string, ...b }) => JSON.stringify(b).toLowerCase().replaceAll('-', ' ').includes(q.replaceAll('-', ' ')));
    main.replaceChildren(el('h2', {}, hits.length ? 'Search results' : 'No blueprint matches'), el('div', { className: 'grid' }, ...hits.map(card)));
    return;
  }
  const list = data.blueprints.filter(b => b.stage === stage.id);
  const todo = stage.planned.filter(p => !data.blueprints.some(b => b.id === p.id));
  main.replaceChildren(el('h2', {}, stage.title), el('p', { className: 'dim' }, stage.goal),
    ...(list.length ? [el('div', { className: 'grid' }, ...list.map(card))] : []),
    ...(todo.length ? [el('h3', {}, 'Still to come'), el('ul', {}, ...todo.map(p => el('li', {}, p.title)))] : []));
}

try {
  const r = await fetch('data.json');
  if (!r.ok) throw new Error(r.status);
  data = await r.json();
  icons = await fetch('icons.json').then(i => i.ok ? i.json() : null).catch(() => null);
  const go = () => render().catch(e => { console.error(e); main.replaceChildren('This blueprint could not be displayed.'); });
  addEventListener('hashchange', () => { search.value = ''; go(); });
  search.addEventListener('input', go);
  go();
} catch (e) {
  console.error(e);
  main.replaceChildren('The blueprints could not be loaded. Reload the page to try again.');
}
