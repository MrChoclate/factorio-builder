// Zoom and drag for blueprint previews.
import { draw } from './blueprint.js';

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.filter(k => k != null));
  return e;
}

/** Zoom and drag for a preview. Returns the function that shows another blueprint, and the buttons. */
export function zoomable(canvas) {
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
    zoom,
    buttons: el('div', { className: 'zoom' }, button('+', 'Zoom in', () => zoom(1.6)), button('−', 'Zoom out', () => zoom(1 / 1.6)), button('Fit', 'Show everything', fit)),
  };
}
