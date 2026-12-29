// One tooltip for the whole page. Any element with data-tip shows it on hover or keyboard focus.
let box, timer, owner;

export function hide() {
  clearTimeout(timer);
  owner?.removeAttribute('aria-describedby');
  owner = null;
  box?.remove();
}

/** describe(tip) returns the lines or nodes to show, or nothing. */
export function start(describe) {
  box = Object.assign(document.createElement('div'), { className: 'tip', id: 'tip' });
  box.setAttribute('role', 'tooltip');
  const show = (e, x, y) => {
    const lines = describe(e.dataset.tip);
    if (!lines?.length || !e.isConnected) return;
    owner = e;
    box.replaceChildren(...lines.map(l => (typeof l === 'string' ? Object.assign(document.createElement('div'), { textContent: l }) : l)));
    document.body.append(box);
    e.setAttribute('aria-describedby', 'tip');
    const { width, height } = box.getBoundingClientRect(), wide = document.documentElement.clientWidth;
    box.style.left = `${Math.max(8, Math.min(x + 14, wide - width - 8))}px`;
    box.style.top = `${y + 18 + height > innerHeight ? Math.max(8, y - height - 12) : y + 18}px`;
  };
  document.addEventListener('pointerover', e => {
    if (e.pointerType !== 'mouse') return;
    const t = e.target.closest?.('[data-tip]');
    if (t === owner && t) return;
    hide();
    if (t) timer = setTimeout(() => show(t, at.x, at.y), 350);
  });
  const at = { x: 0, y: 0 };
  document.addEventListener('pointermove', e => { at.x = e.clientX; at.y = e.clientY; }, { passive: true });
  document.addEventListener('focusin', e => {
    hide();
    if (e.target.matches?.('[data-tip]:focus-visible')) { const r = e.target.getBoundingClientRect(); show(e.target, r.left - 14, r.bottom - 12); }
  });
  document.addEventListener('pointerdown', hide);
  document.addEventListener('keydown', hide);
  addEventListener('scroll', hide, { capture: true, passive: true });
}
