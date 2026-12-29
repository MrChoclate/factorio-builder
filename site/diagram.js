// Flow diagram of a plan: buildings as boxes, items as bands whose width follows the rate. No dependencies.
const NS = 'http://www.w3.org/2000/svg';
const WIDE = 200, GAP = 96, SPACE = 14, LOW = 46, TINY = 1.5;

function svg(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v);
  e.append(...kids.filter(k => k != null));
  return e;
}

/**
 * nodes: [{id, name, note, icon, kind}], links: [{from, to, item, size}]. Adds x, y, w, h to the nodes and y0, y1, width, back to the links.
 */
export function layout(nodes, links) {
  const by = new Map(nodes.map(n => [n.id, Object.assign(n, { out: [], in: [], layer: 0 })]));
  links = links.filter(l => by.has(l.from) && by.has(l.to));
  for (const l of links) { l.back = l.from === l.to; by.get(l.from).out.push(l); by.get(l.to).in.push(l); }
  // Links that close a loop are drawn backwards, and do not count for the columns.
  const seen = new Map();
  const visit = n => {
    seen.set(n, 1);
    for (const l of n.out) { const t = by.get(l.to), s = seen.get(t); if (s === 1) l.back = true; else if (!s) visit(t); }
    seen.set(n, 2);
  };
  for (const n of [...nodes].sort((a, b) => a.in.length - b.in.length)) if (!seen.has(n)) visit(n);
  // Columns count from the right, so ores and deliveries stand next to what uses them.
  const depth = new Map(), far = n => {
    if (!depth.has(n)) { depth.set(n, 0); depth.set(n, Math.max(0, ...n.out.filter(l => !l.back).map(l => far(by.get(l.to)) + 1))); }
    return depth.get(n);
  };
  const last = Math.max(0, ...nodes.map(far));
  const columns = Array.from({ length: last + 1 }, () => []);
  for (const n of nodes) { n.layer = last - depth.get(n); columns[n.layer].push(n); }
  const total = list => list.reduce((sum, l) => sum + l.size, 0);
  const busiest = Math.max(1e-9, ...columns.map(c => c.reduce((sum, n) => sum + Math.max(total(n.in), total(n.out)), 0)));
  const scale = Math.max(360, 26 * Math.max(...columns.map(c => c.length))) / busiest;
  for (const l of links) l.width = Math.max(TINY, l.size * scale);
  const thick = list => list.reduce((sum, l) => sum + l.width, 0);
  for (const n of nodes) { n.w = WIDE; n.h = Math.max(LOW, thick(n.in) + 8, thick(n.out) + 8); n.x = n.layer * (WIDE + GAP); }
  const place = c => { let y = 0; for (const n of c) { n.y = y; y += n.h + SPACE; } c.height = y - SPACE; };
  columns.forEach(place);
  const mid = n => n.y + n.h / 2;
  const pull = (n, side) => {
    const ls = n[side].filter(l => !l.back), sum = total(ls);
    return sum ? ls.reduce((a, l) => a + mid(by.get(side === 'in' ? l.from : l.to)) * l.size, 0) / sum : null;
  };
  for (let pass = 0; pass < 24; pass++) {
    const side = pass % 2 ? 'out' : 'in';
    for (const c of pass % 2 ? columns.toReversed() : columns) {
      for (const n of c) n.want = pull(n, side) ?? mid(n);
      c.sort((a, b) => a.want - b.want);
      // Put each box where its links pull it, then push overlaps apart around the common centre.
      let y = -Infinity;
      for (const n of c) { n.y = Math.max(y, n.want - n.h / 2); y = n.y + n.h + SPACE; }
      const off = c.length ? c.reduce((sum, n) => sum + mid(n) - n.want, 0) / c.length : 0;
      for (const n of c) n.y -= off;
    }
  }
  const top = Math.min(...nodes.map(n => n.y));
  for (const n of nodes) n.y -= top;
  for (const n of nodes) {
    n.out.sort((a, b) => by.get(a.to).y - by.get(b.to).y);
    n.in.sort((a, b) => by.get(a.from).y - by.get(b.from).y);
    let y = mid(n) - thick(n.out) / 2;
    for (const l of n.out) { l.y0 = y + l.width / 2; y += l.width; }
    y = mid(n) - thick(n.in) / 2;
    for (const l of n.in) { l.y1 = y + l.width / 2; y += l.width; }
  }
  return { nodes, links, width: (last + 1) * (WIDE + GAP) - GAP, height: Math.max(...nodes.map(n => n.y + n.h)) };
}

// Average colour of each icon, so a band looks like its item.
let shades;
async function colours(sheet) {
  if (shades) return shades;
  try {
    const img = Object.assign(new Image(), { src: 'icons.webp' });
    await img.decode();
    const c = Object.assign(document.createElement('canvas'), { width: sheet.columns * 8, height: sheet.rows * 8 }), g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, c.width, c.height);
    const { data } = g.getImageData(0, 0, c.width, c.height);
    shades = i => {
      const sum = [0, 0, 0, 1e-9], x0 = i % sheet.columns * 8, y0 = Math.floor(i / sheet.columns) * 8;
      for (let y = y0; y < y0 + 8; y++) for (let x = x0; x < x0 + 8; x++) {
        const p = (y * c.width + x) * 4, hi = Math.max(data[p], data[p + 1], data[p + 2]), lo = Math.min(data[p], data[p + 1], data[p + 2]);
        const weight = data[p + 3] * (0.15 + (hi - lo) / 255) * (hi / 255);
        for (let k = 0; k < 3; k++) sum[k] += data[p + k] * weight;
        sum[3] += weight;
      }
      const rgb = sum.slice(0, 3).map(v => v / sum[3]), lift = Math.max(1, 150 / Math.max(...rgb, 1));
      return `rgb(${rgb.map(v => Math.round(Math.min(255, v * lift))).join()})`;
    };
  } catch { shades = () => '#8a8a86'; }
  return shades;
}

/** Draw into `box`. Nodes and links carry a `tip` text and an `icon` name from `sheet`, which is icons.json. */
export async function draw(box, nodes, links, sheet) {
  const shade = await colours(sheet), plan = layout(nodes, links), pad = 24;
  const picture = (name, x, y, size) => {
    const i = [name].flat().map(n => sheet.icons[n]).find(n => n != null);
    if (i == null) return null;
    return svg('svg', { x, y, width: size, height: size, viewBox: `${i % sheet.columns * 48} ${Math.floor(i / sheet.columns) * 48} 48 48` },
      svg('image', { href: 'icons.webp', width: sheet.columns * 48, height: sheet.rows * 48 }));
  };
  const at = new Map(plan.nodes.map(n => [n.id, n]));
  const bands = plan.links.map(l => {
    const a = at.get(l.from), b = at.get(l.to), x0 = a.x + a.w, x1 = b.x, y0 = l.y0, bend = l.back ? 70 : Math.max(GAP / 2, (x1 - x0) / 2);
    const under = Math.max(a.y + a.h, b.y + b.h) + 26;
    const d = l.back ? `M${x0},${y0}C${x0 + bend},${y0} ${x0 + bend},${under} ${(x0 + x1) / 2},${under}S${x1 - bend},${l.y1} ${x1},${l.y1}`
      : `M${x0},${y0}C${x0 + bend},${y0} ${x1 - bend},${l.y1} ${x1},${l.y1}`;
    const p = svg('path', { d, class: 'band', stroke: sheet.icons[l.icon] == null ? '#8a8a86' : shade(sheet.icons[l.icon]), 'stroke-width': l.width });
    p.dataset.tip = `text:${l.tip}`;
    return Object.assign(p, { link: l });
  });
  const cut = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + '…' : t);
  const boxes = plan.nodes.map(n => {
    const y = n.y + n.h / 2, g = svg('g', { class: `node ${n.kind}` },
      svg('rect', { x: n.x, y: n.y, width: n.w, height: n.h, rx: 5 }), picture(n.icon, n.x + 8, y - 15, 30),
      Object.assign(svg('text', { x: n.x + 45, y: y - 3 }), { textContent: cut(n.name, 21) }),
      Object.assign(svg('text', { x: n.x + 45, y: y + 14, class: 'note' }), { textContent: cut(n.note, 24) }));
    g.dataset.tip = `text:${n.tip}`;
    return Object.assign(g, { node: n });
  });
  const low = plan.links.some(l => l.back) ? 40 : 0, w = plan.width + pad * 2, h = plan.height + pad * 2 + low;
  const drawing = svg('svg', { viewBox: `${-pad} ${-pad} ${w} ${h}`, role: 'img', 'aria-label': 'Flow of items between the buildings of this plan. The Plan tab has the same numbers as text.' }, ...bands, ...boxes);
  const view = Object.assign(document.createElement('div'), { className: 'flow' });
  view.append(drawing);
  let zoom = 1, pinned = null;
  const size = k => { zoom = Math.min(3, Math.max(0.15, k)); drawing.style.width = `${w * zoom}px`; drawing.style.height = `${h * zoom}px`; };
  const fit = () => size(Math.min(1.2, (view.clientWidth || 900) / w));
  const by = (k, x = view.clientWidth / 2, y = view.clientHeight / 2) => {
    const before = zoom, px = view.scrollLeft + x, py = view.scrollTop + y;
    size(zoom * k);
    view.scrollTo(px * zoom / before - x, py * zoom / before - y);
  };
  const button = (text, label, onclick) => { const b = Object.assign(document.createElement('button'), { type: 'button', className: 'quiet', textContent: text, onclick }); b.setAttribute('aria-label', label); return b; };
  const bar = Object.assign(document.createElement('div'), { className: 'zoom' });
  bar.append(button('−', 'Zoom out', () => by(1 / 1.3)), button('+', 'Zoom in', () => by(1.3)), button('Fit', 'Fit the whole diagram', fit));
  view.addEventListener('wheel', e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); const r = view.getBoundingClientRect(); by(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top); }, { passive: false });

  const light = target => {
    const n = target?.node, l = target?.link;
    drawing.classList.toggle('lit', Boolean(n || l));
    const ends = new Set(l ? [l.from, l.to] : n ? [n.id] : []);
    for (const b of bands) { const on = l ? b.link === l : n && (b.link.from === n.id || b.link.to === n.id); b.classList.toggle('on', Boolean(on)); if (on) ends.add(b.link.from).add(b.link.to); }
    for (const b of boxes) b.classList.toggle('on', ends.has(b.node.id));
  };
  const hit = e => e.target.closest?.('.node,.band');
  drawing.addEventListener('pointerover', e => { if (e.pointerType === 'mouse' && !pinned) light(hit(e)); });
  drawing.addEventListener('pointerleave', () => { if (!pinned) light(null); });
  let drag = null;
  view.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse' && e.button === 0) drag = { x: e.clientX, y: e.clientY, left: view.scrollLeft, top: view.scrollTop, moved: false }; });
  view.addEventListener('pointermove', e => {
    if (!drag || !(e.buttons & 1)) { drag = drag?.moved ? drag : null; return; }
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > 4) drag.moved = true;
    if (drag.moved) view.scrollTo(drag.left - e.clientX + drag.x, drag.top - e.clientY + drag.y);
  });
  drawing.addEventListener('click', e => {
    if (drag?.moved) { drag = null; return; }
    const t = hit(e);
    pinned = t && t !== pinned ? t : null;
    light(pinned);
  });
  box.replaceChildren(bar, view);
  fit();
  if (zoom < 0.8) size(0.8); // small enough to overview, large enough to read
  return { fit };
}
