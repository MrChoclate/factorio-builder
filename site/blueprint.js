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

function boxes(bp) {
  const out = (bp.entities ?? []).map(e => {
    let [w, h] = SIZE[e.name] ?? [1, 1];
    const dir = quarter(e, bp);
    if (dir % 2) [w, h] = [h, w];
    return { e, dir, w, h, x: e.position.x - w / 2, y: e.position.y - h / 2 };
  });
  for (const t of bp.tiles ?? []) out.unshift({ tile: true, e: t, w: 1, h: 1, x: t.position.x, y: t.position.y });
  return out;
}

function bounds(list) {
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const i of list) { a = Math.min(a, i.x); b = Math.min(b, i.y); c = Math.max(c, i.x + i.w); d = Math.max(d, i.y + i.h); }
  return list.length ? { x: a, y: b, width: Math.ceil(c - a), height: Math.ceil(d - b) } : { x: 0, y: 0, width: 0, height: 0 };
}

export function summarise(bp) {
  const counts = {};
  for (const e of bp.entities ?? []) {
    const n = (e.quality && e.quality !== 'normal' ? e.quality + '-' : '') + e.name;
    counts[n] = (counts[n] ?? 0) + 1;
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

export function draw(canvas, bp) {
  const ratio = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  canvas.width = W * ratio; canvas.height = H * ratio;
  if (!bp) return;
  const g = canvas.getContext('2d'), list = boxes(bp), b = bounds(list);
  if (!list.length) return;
  const s = Math.min((W - 24) / b.width, (H - 24) / b.height, 32);
  g.scale(ratio, ratio);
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
