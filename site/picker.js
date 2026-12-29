// A dropdown that can show a picture next to each option, which <select> cannot.
// options: [[value, text, makeIcon?, {tip, group}?], ...]. Long lists get a search box, and groups get a heading and a button to jump to it.
// compact: the closed button only shows the picture.
let menu, count = 0;

export function picker({ label, value, options, onchange, key = label, compact }) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = compact ? 'picker slot' : 'picker';
  button.dataset.key = key;
  button.setAttribute('aria-haspopup', 'listbox');
  button.setAttribute('aria-expanded', 'false');
  const show = () => {
    const [, text, makeIcon, more] = options.find(o => o[0] === value) ?? options[0];
    const name = document.createElement('span');
    name.textContent = compact ? '–' : text;
    button.replaceChildren(...[makeIcon?.(), compact && makeIcon ? null : name].filter(Boolean));
    if (more?.tip) button.dataset.tip = more.tip; else if (compact) button.dataset.tip = `text:${text}`; else delete button.dataset.tip;
    button.setAttribute('aria-label', `${label}: ${text}`);
  };
  show();
  const choose = v => { if (v === value) return; value = v; show(); onchange(v); };
  button.onclick = () => (menu?.button === button ? close() : open(button, label, value, options, choose));
  button.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); button.click(); } };
  return button;
}

function close(refocus = true) {
  if (!menu) return;
  const { box, button, stop } = menu;
  menu = null;
  stop.abort();
  box.remove();
  button.setAttribute('aria-expanded', 'false');
  if (refocus) button.focus();
}

function open(button, label, value, options, choose) {
  close(false);
  const box = document.createElement('div'), list = document.createElement('ul'), stop = new AbortController();
  const id = `menu-${++count}`, pictures = options.some(o => o[2]);
  box.className = 'menu';
  list.id = id;
  list.tabIndex = -1;
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', label);
  let search = null, items = [], active = -1;
  if (options.length > 12) {
    search = document.createElement('input');
    Object.assign(search, { type: 'text', placeholder: 'Search', autocomplete: 'off' });
    for (const [k, v] of [['role', 'combobox'], ['aria-label', `Search: ${label}`], ['aria-expanded', 'true'], ['aria-controls', id], ['aria-autocomplete', 'list']]) search.setAttribute(k, v);
    box.append(search);
  }
  const point = i => {
    items[active]?.li.classList.remove('active');
    active = i;
    const li = items[i]?.li;
    li?.classList.add('active');
    li?.scrollIntoView({ block: 'nearest' });
    for (const e of [list, search]) if (li) e?.setAttribute('aria-activedescendant', li.id); else e?.removeAttribute('aria-activedescendant');
  };
  const pick = i => { const v = items[i]?.value; if (v == null) return; close(); choose(v); };
  const fill = () => {
    const q = (search?.value ?? '').trim().toLowerCase();
    const found = options.filter(o => o[1].toLowerCase().includes(q));
    if (q) found.sort((a, b) => b[1].toLowerCase().startsWith(q) - a[1].toLowerCase().startsWith(q));
    items = found.map(([v, text, makeIcon, more], i) => {
      const li = document.createElement('li'), name = document.createElement('span');
      li.id = `${id}-${i}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', String(v === value));
      name.textContent = text;
      if (more?.tip) li.dataset.tip = more.tip;
      const gap = document.createElement('span');
      gap.className = 'gap';
      li.append(...[makeIcon?.() ?? (pictures ? gap : null), name].filter(Boolean));
      li.onclick = () => pick(i);
      li.onpointermove = () => { if (active !== i) point(i); };
      return { li, value: v, group: q ? null : more?.group };
    });
    const none = document.createElement('li');
    none.textContent = 'Nothing found';
    none.className = 'none';
    const heading = text => {
      const h = document.createElement('li');
      Object.assign(h, { className: 'heading', textContent: text });
      h.setAttribute('role', 'presentation');
      return h;
    };
    list.replaceChildren(...(items.length ? items.flatMap((x, i) => (x.group && x.group !== items[i - 1]?.group ? [heading(x.group), x.li] : [x.li])) : [none]));
    active = -1;
    point(q ? (items.length ? 0 : -1) : Math.max(0, items.findIndex(i => i.value === value)));
  };
  const place = () => {
    if (!button.isConnected) return close(false);
    const b = button.getBoundingClientRect(), wide = document.documentElement.clientWidth, view = window.visualViewport;
    const top = view?.offsetTop ?? 0, bottom = top + (view?.height ?? innerHeight), below = bottom - b.bottom - 12, above = b.top - top - 12;
    const up = below < 220 && above > below, width = Math.min(wide - 16, Math.max(b.width, 270));
    box.style.width = `${width}px`;
    box.style.left = `${Math.max(8, Math.min(b.left, wide - width - 8))}px`;
    box.style.maxHeight = `${Math.max(140, Math.min(380, up ? above : below))}px`;
    box.style.top = up ? 'auto' : `${b.bottom + 4}px`;
    box.style.bottom = up ? `${document.documentElement.clientHeight - b.top + 4}px` : 'auto';
  };
  const groups = [...new Set(options.map(o => o[3]?.group).filter(Boolean))];
  if (groups.length > 1) {
    const bar = document.createElement('div');
    bar.className = 'groups';
    bar.append(...groups.map(g => {
      const b = Object.assign(document.createElement('button'), { type: 'button', textContent: g });
      b.onclick = () => {
        if (search?.value) { search.value = ''; fill(); }
        const i = items.findIndex(x => x.group === g);
        point(i);
        list.scrollTop = items[i].li.previousSibling.offsetTop;
      };
      return b;
    }));
    box.append(bar);
  }
  let typed = '', last = 0;
  box.onkeydown = e => {
    const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8 }[e.key];
    if (e.target.closest('.groups') && ['Enter', ' ', 'Tab'].includes(e.key)) return;
    if (step) point(Math.max(0, Math.min(items.length - 1, active + step)));
    else if (e.key === 'Enter' || (e.key === ' ' && !search)) pick(active);
    else if (e.key === 'Escape') close();
    else if (e.key === 'Tab') { close(); return; } // focus goes back to the button first, then moves on
    else if (!search && e.key.length === 1) {
      typed = e.timeStamp - last > 800 ? e.key : typed + e.key;
      last = e.timeStamp;
      const i = items.findIndex(x => x.li.textContent.toLowerCase().startsWith(typed.toLowerCase()));
      if (i >= 0) point(i);
    } else return;
    e.preventDefault();
  };
  if (search) search.oninput = fill;
  box.append(list);
  document.body.append(box);
  menu = { box, button, stop };
  button.setAttribute('aria-expanded', 'true');
  place();
  fill();
  // A touch keyboard would cover the list, so only open it when the search box is tapped.
  (search && !matchMedia('(pointer: coarse)').matches ? search : list).focus({ preventScroll: true });
  const on = { signal: stop.signal };
  addEventListener('scroll', place, { ...on, capture: true, passive: true });
  addEventListener('resize', place, on);
  window.visualViewport?.addEventListener('resize', place, on);
  document.addEventListener('pointerdown', e => { if (!box.contains(e.target) && !button.contains(e.target)) close(false); }, on);
}
