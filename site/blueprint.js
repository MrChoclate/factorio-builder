// Decodes Factorio blueprint strings and draws a schematic of them.

// Building sizes in tiles [width, height] facing north. Anything not listed is 1x1.
const SIZE = {};
for (const [size, names] of Object.entries({
  '1x2': 'pump offshore-pump arithmetic-combinator decider-combinator selector-combinator',
  '2x1': 'splitter fast-splitter express-splitter turbo-splitter',
  '2x2': 'stone-furnace steel-furnace burner-mining-drill gun-turret laser-turret substation big-electric-pole accumulator lightning-collector train-stop',
  '2x3': 'flamethrower-turret crusher', '2x4': 'recycler', '3x2': 'boiler heat-exchanger',
  '3x3': 'assembling-machine-1 assembling-machine-2 assembling-machine-3 electric-furnace electric-mining-drill pumpjack lab radar chemical-plant beacon solar-panel centrifuge storage-tank biochamber heating-tower agricultural-tower rocket-turret artillery-turret asteroid-collector',
  '3x5': 'steam-engine steam-turbine fusion-generator railgun-turret',
  '4x4': 'roboport electromagnetic-plant cargo-bay tesla-turret', '4x5': 'thruster',
  '5x5': 'foundry oil-refinery nuclear-reactor big-mining-drill cryogenic-plant biolab captive-biter-spawner',
  '6x6': 'fusion-reactor', '8x8': 'cargo-landing-pad space-platform-hub', '9x9': 'rocket-silo',
})) for (const n of names.split(' ')) SIZE[n] = size.split('x').map(Number);

const DIRS = [[0, -1], [1, 0], [0, 1], [-1, 0]];

export async function decode(string) {
  const bytes = Uint8Array.from(atob(string.trim().slice(1)), c => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).json();
}

/** Lists every blueprint in a string, looking inside nested books. */
export function flatten(data) {
  if (data.blueprint) return [data.blueprint];
  return (data.blueprint_book?.blueprints ?? []).flatMap(flatten);
}

// 2.0 uses 16 directions, 1.x used 8. The game version is in the top 16 bits.
const quarter = (e, bp) => Math.floor((e.direction ?? 0) / (Number(BigInt(bp.version ?? 0) >> 48n) >= 2 ? 4 : 2)) % 4;

export function boxes(bp) {
  const out = (bp.entities ?? []).map(e => {
    let [w, h] = SIZE[e.name] ?? [1, 1];
    const dir = quarter(e, bp);
    if (dir % 2) [w, h] = [h, w];
    return { e, dir, mirror: !!e.mirror, w, h, x: e.position.x - w / 2, y: e.position.y - h / 2 };
  });
  for (const t of bp.tiles ?? []) out.unshift({ tile: true, e: t, dir: 0, w: 1, h: 1, x: t.position.x, y: t.position.y });
  return out;
}

function bounds(list) {
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const i of list) { a = Math.min(a, i.x); b = Math.min(b, i.y); c = Math.max(c, i.x + i.w); d = Math.max(d, i.y + i.h); }
  return list.length ? { x: a, y: b, width: Math.ceil(c - a), height: Math.ceil(d - b) } : { x: 0, y: 0, width: 0, height: 0 };
}

/** The modules in a building, as [name, how many]. */
const modules = e => (Array.isArray(e.items) ? e.items : []).filter(i => /-module/.test(i.id?.name))
  .map(i => [i.id.name, (i.items?.in_inventory ?? []).reduce((n, q) => n + (q.count ?? 1), 0)]);

export function summarise(bp) {
  const counts = {};
  for (const e of bp.entities ?? []) {
    const n = (e.quality && e.quality !== 'normal' ? e.quality + '-' : '') + e.name;
    counts[n] = (counts[n] ?? 0) + 1;
    for (const [name, n] of modules(e)) counts[name] = (counts[name] ?? 0) + n;
  }
  const { width, height } = bounds(boxes(bp));
  return { width, height, counts: Object.entries(counts).sort((a, b) => b[1] - a[1]) };
}

const COLOURS = [
  [/belt|splitter|loader/, '#d8a93a'], [/inserter/, '#5fa8d3'], [/pole|substation/, '#a9744f'], [/pipe|pump|tank/, '#8b939c'],
  [/chest/, '#c98a4b'], [/turret|wall|gate/, '#b5524a'], [/furnace|foundry/, '#c8703c'], [/beacon/, '#9a78c9'],
  [/roboport/, '#d9d3c3'], [/assembling|plant|chamber|lab|recycler|centrifuge|refinery|silo/, '#5c8a72'], [/drill/, '#8d8a4e'],
  [/rail/, '#6b6258'], [/solar|accumulator|engine|turbine|reactor|boiler/, '#4c6fa5'],
];
const colour = n => COLOURS.find(([r]) => r.test(n))?.[1] ?? '#85827c';

// Game graphics cut out by scripts/make_sprites.py. Without them the drawing falls back to coloured boxes.
let atlas;
const loadAtlas = () => atlas ??= (async () => {
  const image = new Image();
  image.src = 'sprites.webp';
  const icons = new Image();
  icons.src = 'icons.webp';
  const json = f => fetch(f).then(r => r.ok ? r.json() : Promise.reject(new Error(r.status)));
  const [data, cells] = await Promise.all([json('sprites.json'), json('icons.json'), image.decode(), icons.decode()]);
  return { ...data, image, icon: (g, recipe, x, y, size) => {
    const cell = cells.icons[`recipe/${recipe}`] ?? cells.icons[recipe], c = icons.width / cells.columns;
    if (cell != null) g.drawImage(icons, cell % cells.columns * c, Math.floor(cell / cells.columns) * c, c, c, x - size / 2, y - size / 2, size, size);
  } };
})().catch(e => { console.error('Game graphics unavailable', e); return null; });

const LETTER = 'NESW';
const at = (x, y) => `${Math.floor(x)},${Math.floor(y)}`;
const turn = ([x, y], dir) => { for (let i = 0; i < dir; i++) [x, y] = [-y, x]; return [x, y]; };
const isBelt = n => n.endsWith('transport-belt'), isUnder = n => n.endsWith('underground-belt'), isSplitter = n => /(^|-)splitter$/.test(n);
const isPipe = n => n === 'pipe', isHeat = n => n === 'heat-pipe', isWall = n => n === 'stone-wall';

/** For every tile that something moves items onto, the directions they arrive in. */
export function beltFeeds(list) {
  const feeds = new Map();
  const feed = (x, y, dir) => {
    const k = at(x + DIRS[dir][0], y + DIRS[dir][1]);
    feeds.set(k, [...(feeds.get(k) ?? []), dir]);
  };
  for (const { e, dir } of list) {
    const { x, y } = e.position, [dx, dy] = DIRS[dir];
    if (isBelt(e.name) || (isUnder(e.name) && e.type === 'output')) feed(x, y, dir);
    if (isSplitter(e.name)) { feed(x - dy / 2, y - dx / 2, dir); feed(x + dy / 2, y + dx / 2, dir); }
  }
  return feeds;
}

/** A belt bends only when a single side feeds it and nothing comes from behind. */
export function beltKey(from = [], dir) {
  const side = from.filter(d => (d - dir + 4) % 2);
  return (!from.includes(dir) && side.length === 1 ? LETTER[side[0]] : '') + LETTER[dir];
}

/** Every pair of tiles joined by a fluid connection, as "from>to". */
function pipeLinks(list, { ports, fluidOnly, fluidRecipes }) {
  const links = new Set();
  for (const { e, dir, mirror } of list) {
    if (fluidOnly.includes(e.name) && !fluidRecipes.includes(e.recipe)) continue;
    for (const [px, py] of ports[e.name] ?? []) {
      const [x, y] = turn([mirror ? -px : px, py], dir), { x: cx, y: cy } = e.position;
      // the port tile is just outside the building, so step back once to find the tile inside
      const [ox, oy] = Math.abs(x) > Math.abs(y) ? [Math.sign(x), 0] : [0, Math.sign(y)];
      links.add(`${at(cx + x - ox, cy + y - oy)}>${at(cx + x, cy + y)}`);
    }
  }
  return links;
}

function pipeKey([up, right, down, left]) {
  switch (up + right + down + left) {
    case 4: return 'cross';
    case 3: return !up ? 't_down' : !right ? 't_left' : !down ? 't_up' : 't_right';
    case 2: return up && down ? 'straight_vertical' : left && right ? 'straight_horizontal' : `corner_${up ? 'up' : 'down'}_${right ? 'right' : 'left'}`;
    case 1: return `ending_${up ? 'up' : right ? 'right' : down ? 'down' : 'left'}`;
    default: return 'straight_vertical_single';
  }
}

function wallKey([, right, down, left]) {
  if (down) return left && right ? 't_up' : right ? 'corner_right_down' : left ? 'corner_left_down' : 'straight_vertical';
  return left && right ? 'straight_horizontal' : right ? 'ending_right' : left ? 'ending_left' : 'single';
}

function drawSprites(g, list, b, s, art, seen) {
  const k = s / art.tile;
  // Express and turbo belts have no graphics of their own on this site, so they look like fast ones.
  const put = (key, x, y) => {
    const f = art.sprites[key] ?? art.sprites[key.replace(/(express|turbo)-/, 'fast-')];
    if (!f) return;
    const X = (x - b.x) * s + f[4] * k, Y = (y - b.y) * s + f[5] * k, W = f[2] * k, H = f[3] * k;
    if (X < seen.right && Y < seen.bottom && X + W > seen.left && Y + H > seen.top) g.drawImage(art.image, f[0], f[1], f[2], f[3], X, Y, W, H);
  };
  const feeds = beltFeeds(list), links = pipeLinks(list, art), walls = new Set(list.filter(i => isWall(i.e.name)).map(i => at(i.e.position.x, i.e.position.y)));
  const heat = new Set(list.filter(i => isHeat(i.e.name)).map(i => at(i.e.position.x, i.e.position.y)));
  const around = (x, y, test) => DIRS.map(([dx, dy]) => test(at(x, y), at(x + dx, y + dy)) ? 1 : 0);
  const ground = [], standing = [], arms = [], arrows = [], icons = [], shadows = [];

  // cargo bays join the hub or the bay they touch
  const cargo = list.filter(i => /^cargo-bay$|^space-platform-hub$/.test(i.e.name));
  cargo.forEach((p, i) => cargo.slice(i + 1).forEach(q => {
    const x = Math.max(p.x, q.x), y = Math.max(p.y, q.y), w = Math.min(p.x + p.w, q.x + q.w) - x, h = Math.min(p.y + p.h, q.y + q.h) - y;
    if (Math.max(w, h) < 1 || Math.min(w, h) !== 0) return;
    const X = (x + w / 2 - b.x) * s, Y = (y + h / 2 - b.y) * s, W = (w ? Math.min(w, 2) : 1.6) * s, H = (h ? Math.min(h, 2) : 1.6) * s;
    arms.push(() => {
      g.fillStyle = '#2b2d2f'; g.fillRect(X - W / 2, Y - H / 2, W, H);
      g.fillStyle = '#8d8f8c'; g.fillRect(X - W / 2 + s * .12, Y - H / 2 + s * .12, W - s * .24, H - s * .24);
      g.fillStyle = '#c9a13b'; g.fillRect(X - (w ? W / 2 - s * .12 : s * .1), Y - (h ? H / 2 - s * .12 : s * .1), w ? W - s * .24 : s * .2, h ? H - s * .24 : s * .2);
    });
  }));

  for (const item of list) {
    const { e, tile, dir, w, h } = item;
    // modules sit in a row along the bottom edge
    const slots = tile ? [] : modules(e).flatMap(([name, n]) => Array(n).fill(name));
    slots.forEach((name, i) => icons.push(() => {
      const z = Math.min(s * .8, w * s / slots.length), X = (e.position.x - b.x) * s + (i - (slots.length - 1) / 2) * z, Y = (item.y + h - b.y) * s - z * .55;
      g.fillStyle = 'rgb(20 20 20 / .75)'; g.fillRect(X - z / 2, Y - z / 2, z, z);
      art.icon(g, name, X, Y, z * .92);
    }));
    if (tile) { ground.push(() => { g.fillStyle = '#6a6760'; g.fillRect((item.x - b.x) * s, (item.y - b.y) * s, s, s); }); continue; }
    const { x, y } = e.position, n = e.name, [dx, dy] = DIRS[dir];
    if (isBelt(n)) {
      const key = beltKey(feeds.get(at(x, y)), dir);
      ground.push(() => put(`${n}/${key}`, x, y));
    } else if (isUnder(n)) {
      const back = e.type === 'input' ? -1 : 1, belt = n.replace('underground-belt', 'transport-belt');
      ground.push(() => {
        g.save(); g.beginPath();
        // only the half outside the tunnel shows the belt
        g.rect((x - b.x + (dx ? (dx * back > 0 ? 0 : -.5) : -.5)) * s, (y - b.y + (dy ? (dy * back > 0 ? 0 : -.5) : -.5)) * s, (dx ? .5 : 1) * s, (dy ? .5 : 1) * s);
        g.clip(); put(`${belt}/${LETTER[dir]}`, x, y); g.restore();
      });
      standing.push([y, () => put(`${n}/${e.type}${dir}`, x, y)]);
    } else if (isSplitter(n)) {
      const belt = n.replace('splitter', 'transport-belt');
      for (const o of [-.5, .5]) ground.push(() => put(`${belt}/${LETTER[dir]}`, x + (dy ? o : 0), y + (dx ? o : 0)));
      standing.push([y, () => put(`${n}/${dir}`, x, y)]);
    } else if (isPipe(n)) {
      const key = pipeKey(around(x, y, (a, c) => links.has(`${a}>${c}`) && links.has(`${c}>${a}`)));
      standing.push([y - .5, () => put(`${n}/${key}`, x, y)]);
    } else if (isHeat(n)) {
      const key = pipeKey(around(x, y, (a, c) => heat.has(c))).replace(/^corner_(\w+)_(\w+)$/, 'corner_$2_$1').replace(/.*_single$/, 'single');
      ground.push(() => put(`${n}/${key}`, x, y));
    } else if (isWall(n)) {
      const key = `${n}/${wallKey(around(x, y, (a, c) => walls.has(c)))}`;
      shadows.push(() => put(`${key}/shadow`, x, y));
      standing.push([y, () => put(key, x, y)]);
    } else if (art.reach[n]) {
      standing.push([y, () => put(`${n}/${dir}`, x, y)]);
      arms.push(() => {
        const r = art.reach[n] * s, [arm, hand] = ['arm', 'hand'].map(p => art.sprites[`${n}/${p}`]);
        g.save(); g.translate((x - b.x) * s, (y - b.y) * s); g.rotate(dir * Math.PI / 2);
        // the hand rests over the side it picks up from
        g.drawImage(art.image, ...arm.slice(0, 4), -arm[2] * k / 2, -r * .6, arm[2] * k, r * .6);
        g.drawImage(art.image, ...hand.slice(0, 4), -hand[2] * k / 2, -r * 1.05, hand[2] * k, r * .55);
        g.restore();
      });
      // the arm at rest does not show where items go, so an arrow points at the side it drops on
      if (s >= 12) arrows.push(() => {
        const r = art.reach[n] * s;
        g.save(); g.translate((x - b.x) * s, (y - b.y) * s); g.rotate(dir * Math.PI / 2);
        g.lineJoin = 'round'; g.beginPath(); g.moveTo(0, r - s * .1);
        g.lineTo(-s * .2, r - s * .42); g.lineTo(-s * .07, r - s * .42); g.lineTo(-s * .07, s * .12);
        g.lineTo(s * .07, s * .12); g.lineTo(s * .07, r - s * .42); g.lineTo(s * .2, r - s * .42); g.closePath();
        g.strokeStyle = '#1b1c1d'; g.lineWidth = Math.max(1, s * .06); g.stroke(); g.fillStyle = '#ffe14d'; g.fill();
        g.restore();
      });
    } else {
      const key = [dir, dir % 2, 0].map(d => `${n}/${d}`).find(q => art.sprites[q]);
      if (key) {
        shadows.push(() => put(`${key}/shadow`, x, y));
        standing.push([y + h / 2 - .5, () => put(key, x, y)]);
      } else standing.push([y, () => {
        g.fillStyle = colour(n);
        g.fillRect((item.x - b.x) * s + 1, (item.y - b.y) * s + 1, w * s - 2, h * s - 2);
        if (!e.recipe) art.icon(g, n, (x - b.x) * s, (y - b.y) * s, Math.min(w, h) * s * .8);
      }]);
      if (e.recipe) icons.push(() => {
        const z = Math.min(w, h) * s * .5, X = (x - b.x) * s, Y = (y - b.y) * s;
        g.fillStyle = 'rgb(20 20 20 / .65)'; g.beginPath(); g.arc(X, Y, z * .62, 0, 7); g.fill();
        art.icon(g, e.recipe, X, Y, z);
      });
    }
  }
  ground.forEach(f => f());
  g.globalAlpha = .4; shadows.forEach(f => f()); g.globalAlpha = 1;
  standing.sort((a, c) => a[0] - c[0]).forEach(f => f[1]());
  arms.forEach(f => f());
  arrows.forEach(f => f());
  icons.forEach(f => f());
}

const wanted = new WeakMap();
/** Draw the whole blueprint, or the part that view shows: {zoom, x, y} with x and y in pixels from the canvas corner. */
export async function draw(canvas, bp, view = { zoom: 1, x: 0, y: 0 }) {
  wanted.set(canvas, bp);
  const art = await loadAtlas();
  if (wanted.get(canvas) !== bp || !canvas.clientWidth) return; // replaced or left the page while loading
  const ratio = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  canvas.width = W * ratio; canvas.height = H * ratio;
  if (!bp) return;
  const g = canvas.getContext('2d'), list = boxes(bp), b = bounds(list);
  if (!list.length) return;
  g.scale(ratio, ratio);
  g.translate(view.x, view.y);
  if (art) {
    // tall buildings such as poles reach above their tiles, so make room for them
    const above = Math.max(.3, ...list.filter(i => !i.tile).map(({ e }) => b.y - e.position.y - (art.sprites[`${e.name}/0`]?.[5] ?? 0) / art.tile));
    const s = Math.min((W - 24) / b.width, (H - 16) / (b.height + above + .5), 48);
    g.imageSmoothingQuality = 'high';
    const left = (W - b.width * s) / 2 * view.zoom, top = (H - (b.height - above + .5) * s) / 2 * view.zoom;
    g.translate(left, top);
    const seen = { left: -view.x - left, top: -view.y - top };
    return drawSprites(g, list, b, s * view.zoom, art, { ...seen, right: seen.left + W, bottom: seen.top + H });
  }
  g.scale(view.zoom, view.zoom);
  drawBoxes(g, list, b, W, H);
}

function drawBoxes(g, list, b, W, H) {
  const s = Math.min((W - 24) / b.width, (H - 24) / b.height, 32);
  g.translate((W - b.width * s) / 2, (H - b.height * s) / 2);
  g.textAlign = 'center'; g.textBaseline = 'middle';
  for (const { e, tile, dir, w, h, x, y } of list) {
    const X = (x - b.x) * s, Y = (y - b.y) * s, gap = tile ? 0 : Math.min(1, s * .08);
    g.fillStyle = tile ? '#35373a' : colour(e.name);
    g.fillRect(X + gap, Y + gap, w * s - 2 * gap, h * s - 2 * gap);
    if (tile) continue;
    if (s >= 5 && /belt|splitter|inserter/.test(e.name)) {
      // Blueprints store the side an inserter picks up from, so its arrow is reversed to show where items go.
      const [dx, dy] = DIRS[/inserter/.test(e.name) ? (dir + 2) % 4 : dir], cx = X + w * s / 2, cy = Y + h * s / 2, r = s * .28;
      g.fillStyle = '#1b1c1d'; g.beginPath();
      g.moveTo(cx + dx * r, cy + dy * r); g.lineTo(cx - dx * r - dy * r, cy - dy * r + dx * r); g.lineTo(cx - dx * r + dy * r, cy - dy * r - dx * r);
      g.fill();
    }
    if (e.recipe && w * s >= 44) {
      g.fillStyle = '#fff'; g.font = `${Math.min(12, s * .5)}px system-ui,sans-serif`;
      const words = e.recipe.split('-');
      words.forEach((t, i) => g.fillText(t, X + w * s / 2, Y + h * s / 2 + (i - (words.length - 1) / 2) * 13, w * s - 6));
    }
  }
}
