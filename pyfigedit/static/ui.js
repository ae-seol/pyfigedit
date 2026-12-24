import { icon } from './icons.js';

export const $ = (id) => document.getElementById(id);
export function el(tag, cls = '', text = '') {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== '') node.textContent = text;
  return node;
}
export function button(label, cls, action, glyph, size = 15) {
  const b = el('button', cls);
  b.type = 'button';
  b.title = label;
  b.setAttribute('aria-label', label);
  if (glyph) b.append(icon(glyph, size));
  if (!cls.includes('icon-btn')) b.append(el('span', '', label));
  if (action) b.addEventListener('click', action);
  return b;
}
export function setIcon(node, name, size = 16) {
  node.replaceChildren(icon(name, size));
}
export function setPressed(node, active) {
  node.setAttribute('aria-pressed', String(Boolean(active)));
}
export function installIcons() {
  for (const holder of document.querySelectorAll('[data-glyph]'))
    holder.replaceWith(icon(holder.dataset.glyph, Number(holder.dataset.size) || 16));
}
export function stem(value) {
  return (
    String(value || 'figure')
      .replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_')
      .trim()
      .replace(/[. ]+$/g, '') || 'figure'
  );
}
export function byteSize(n) {
  if (n < 1024) return n + ' B';
  if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
  return (n / 1048576).toFixed(1) + ' MB';
}

let token = '',
  tabKey = '';
export function useTab(key) {
  tabKey = key;
}
export function connect() {
  const fragment = location.hash.slice(1);
  try {
    token = fragment || sessionStorage.getItem('pfe-token') || '';
    if (fragment) sessionStorage.setItem('pfe-token', fragment);
  } catch {
    token = fragment;
  }
  if (fragment) window.history.replaceState(null, '', location.pathname);
}
export async function api(route, body, options = {}) {
  const headers = { 'X-PyFigEdit-Key': token, 'X-PyFigEdit-Scene': 'blocks-2' };
  const target = options.tab || tabKey;
  if (target) headers['X-PyFigEdit-Tab'] = target;
  const request = { cache: 'no-store', headers, credentials: 'omit', signal: options.signal };
  if (body !== undefined) {
    request.method = 'POST';
    headers['Content-Type'] = options.raw ? 'application/octet-stream' : 'application/json';
    request.body = options.raw ? body : JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch('/api/' + route, request);
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw Error('Cannot reach the local Python server. Check the launcher.');
  }
  if (!response.ok) {
    const info = await response.json().catch(() => ({ error: response.statusText }));
    const err = new Error(info.error || 'Request failed');
    err.trace = info.trace;
    err.log = info.log;
    err.missing = info.missing;
    err.status = response.status;
    throw err;
  }
  if (options.blob) return response.blob();
  const value = await response.json();
  const blocks = value?.scene?.nodes?.markerBlocks;
  if (blocks) value.scene.nodes = unpackMarkerBlocks(blocks);
  if (value?.updates?.markerBlocks) value.updates = unpackMarkerBlocks(value.updates.markerBlocks);
  return value;
}

// Match the Python node shape. The grouped wire format never becomes
// part of application state, checkpoints or downloaded projects.
export function unpackMarkerBlocks(blocks) {
  const nodes = [];
  const littleEndian = new Uint8Array(new Uint16Array([1]).buffer)[0] === 1;
  // Keep the immutable transfer buffer until a caller needs the ordinary
  // nested path arrays. The viewport can index and hit-test it directly.
  function paths() {
    const points = this._markerPairs, rows = [];
    for (let i = 0; i < points.length; i += 2) rows.push([[points[i], points[i + 1]]]);
    delete this._markerPairs;
    Object.defineProperty(this, 'paths', { value: rows, enumerable: true, writable: true, configurable: true });
    return rows;
  }
  for (const block of blocks) {
    if (!block.markers) {
      nodes.push(block);
      continue;
    }
    const { markers, ids, names, sizes, data } = block;
    const raw = atob(data), bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; ++i) bytes[i] = raw.charCodeAt(i);
    const view = new DataView(bytes.buffer);
    const num = index => view.getFloat64(8 * index, true);
    const flat = littleEndian ? new Float64Array(bytes.buffer) :
      Float64Array.from({length: raw.length / 8}, (_, i) => num(i));
    let offset = 4 * sizes.length;
    for (let i = 0; i < sizes.length; ++i) {
      const end = offset + sizes[i] * 2;
      const k = i * 4;
      const node = {
        ...markers, id: ids[i], name: names[i],
        box: [num(k), num(k + 1), num(k + 2), num(k + 3)],
        props: { ...markers.props }, clipBox: markers.clipBox.slice(),
      };
      Object.defineProperty(node, '_markerPairs', {
        value: flat.subarray(offset, end), configurable: true,
      });
      Object.defineProperty(node, 'paths', { get: paths, enumerable: true, configurable: true });
      offset = end;
      if (markers.seriesLinks) node.seriesLinks = markers.seriesLinks.slice();
      nodes.push(node);
    }
    if (offset * 8 !== raw.length) throw Error('Incomplete marker geometry.');
  }
  return nodes;
}
export function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = el('a');
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export function downloadText(text, name) {
  download(new Blob([text], { type: 'text/plain;charset=utf-8' }), name);
}
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {}
  const field = el('textarea');
  field.value = text;
  field.style.position = 'fixed';
  field.style.left = '-10000px';
  field.style.top = '0';
  document.body.append(field);
  field.focus();
  field.select();
  let copied = false;
  try {
    copied = document.execCommand('copy');
  } catch {}
  field.remove();
  return copied;
}

export function toast(message, kind = '', extra) {
  if (!message) return;
  const host = $('notices');
  if (host.lastElementChild?.querySelector('span')?.textContent === message) return;
  const item = el('div', 'toast ' + kind);
  if (extra?.scope) item.dataset.scope = extra.scope;
  item.append(
    icon(kind === 'error' ? 'circle-alert' : kind === 'ok' ? 'circle-check' : 'info', 15),
    el('span', '', message)
  );
  if (extra)
    item.append(
      button(extra.label, '', () => {
        item.remove();
        extra.action();
      })
    );
  if (kind === 'error') item.append(button('Close', 'icon-btn', () => item.remove(), 'x', 13));
  while (host.childElementCount > 1) host.firstChild.remove();
  host.append(item);
  setTimeout(() => item.remove(), kind === 'error' ? 6500 : 2900);
}

let trigger = null;
export function closeMenu() {
  if (trigger?.setAttribute) trigger.setAttribute('aria-expanded', 'false');
  $('popup').dispatchEvent(new Event('menuclose'));
  $('popup').hidden = true;
  trigger = null;
}
export function menu(anchor, items) {
  if (anchor === trigger && !$('popup').hidden) {
    closeMenu();
    return;
  }
  closeMenu();
  const host = $('popup');
  host.replaceChildren();
  trigger = anchor;
  if (anchor.setAttribute) anchor.setAttribute('aria-expanded', 'true');
  for (const item of items) {
    if (item instanceof HTMLElement) {
      host.append(item);
      continue;
    }
    if (!item) {
      host.append(el('hr'));
      continue;
    }
    if (typeof item === 'string') {
      host.append(el('div', 'menu-title', item));
      continue;
    }
    const [glyph, label, action, shortcut, disabled, cls] = item;
    const row = button(
      label,
      cls || '',
      () => {
        closeMenu();
        action();
      },
      glyph
    );
    row.title = '';
    row.setAttribute('role', 'menuitem');
    row.disabled = Boolean(disabled);
    if (shortcut) row.append(el('span', 'shortcut', shortcut));
    host.append(row);
  }
  const rect = anchor.getBoundingClientRect?.();
  const x = rect ? rect.left : anchor.clientX;
  const y = rect ? rect.bottom + 5 : anchor.clientY;
  host.hidden = false;
  const w = host.offsetWidth,
    h = host.offsetHeight;
  host.style.left = Math.max(6, Math.min(x, innerWidth - w - 8)) + 'px';
  host.style.top = Math.max(6, y + h > innerHeight - 6 ? (rect ? rect.top : innerHeight) - h - 7 : y) + 'px';
  host.querySelector('button:enabled')?.focus({ preventScroll: true });
}
document.addEventListener(
  'pointerdown',
  (event) => {
    const host = $('popup');
    if (!host.hidden && !host.contains(event.target) && !trigger?.contains?.(event.target)) closeMenu();
  },
  true
);
window.addEventListener('resize', closeMenu);
document.addEventListener(
  'keydown',
  (event) => {
    const pop = $('popup');
    if (pop.hidden || (event.target.tagName === 'SELECT' && event.key !== 'Escape')) return;
    if (event.key === 'Escape') {
      trigger?.focus?.();
      closeMenu();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      const buttons = [...pop.querySelectorAll('button:enabled')];
      const i = buttons.indexOf(document.activeElement);
      buttons[(i + buttons.length + (event.key === 'ArrowDown' ? 1 : -1)) % buttons.length]?.focus();
    } else if (event.key === 'Tab') {
      closeMenu();
      return;
    } else return;
    event.preventDefault();
    event.stopImmediatePropagation();
  },
  true
);

export function modal(title, setup, opts = {}) {
  closeMenu();
  const dialog = $('modal'),
    root = $('modal-body');
  if (dialog.open) dialog.close();
  return new Promise((resolve) => {
    let settled = false;
    const done = (result) => {
      if (settled) return;
      settled = true;
      dialog.oncancel = null;
      dialog.onclick = null;
      dialog.close();
      resolve(result);
    };
    dialog.classList.toggle('wide', !!opts.wide);
    dialog.setAttribute('aria-label', title);
    const head = el('div', 'dialog-head'),
      body = el('div', 'dialog-body'),
      actions = el('div', 'dialog-actions');
    head.append(
      el('h2', '', title),
      button('Close', 'icon-btn', () => done(null), 'x', 18)
    );
    root.replaceChildren(head, body, actions);
    setup(body, actions, done);
    actions.hidden = !actions.childNodes.length;
    dialog.oncancel = (event) => {
      event.preventDefault();
      done(null);
    };
    dialog.onclick = (event) => {
      if (event.target !== dialog) return;
      const r = dialog.getBoundingClientRect();
      if (
        event.clientX < r.left ||
        event.clientX > r.right ||
        event.clientY < r.top ||
        event.clientY > r.bottom
      )
        done(null);
    };
    dialog.showModal();
    const first = root.querySelector('[autofocus],.dialog-actions .primary,.dialog-actions .secondary');
    first?.focus({ preventScroll: true });
  });
}
export function ask(title, message, ok = 'Continue', danger = false) {
  return modal(title, (body, actions, done) => {
    body.append(el('p', '', message));
    actions.append(
      button('Cancel', 'btn secondary', () => done(false)),
      button(ok, 'btn ' + (danger ? 'danger' : 'primary'), () => done(true))
    );
  });
}
export function checkbox(label, checked = false) {
  const holder = el('label', 'check'),
    input = el('input');
  input.type = 'checkbox';
  input.checked = checked;
  holder.append(input, el('span', '', label));
  return { holder, input };
}
export function field(label, value, type = 'text') {
  const holder = el('label', 'field', label),
    input = el('input');
  input.type = type;
  input.value = value;
  holder.append(input);
  return { holder, input };
}
