import { $, button, el, menu } from './ui.js';
import { icon } from './icons.js';

export function createTabs(callbacks) {
  let signature = '';
  const bar = $('file-tabs');
  const namePanel = $('rename-tab');
  let currentTabs = [],
    currentKey,
    start = 0;
  const overflow = button(
    'All tabs',
    'icon-btn more-tabs',
    () => {
      menu(
        overflow,
        currentTabs.map((tab) => [
          tab.id === currentKey ? 'check' : tab.sheet ? 'panels-top-left' : 'chart-no-axes-combined',
          tab.name + (tab.dirty ? ' •' : ''),
          () => callbacks.select(tab.id),
        ])
      );
    },
    'chevron-down'
  );
  overflow.setAttribute('aria-haspopup', 'menu');
  function fitTabs() {
    if (!currentTabs.length || !bar.clientWidth) return;
    const width = bar.clientWidth;
    const count = currentTabs.length;
    const active = Math.max(
      0,
      currentTabs.findIndex((t) => t.id === currentKey)
    );
    const min = width < 300 ? 90 : currentTabs.some((t) => t.name?.length > 10) ? 133 : 112;
    overflow.hidden = count === 1 || width >= min * count;
    const capacity = Math.max(1, Math.floor((width - (overflow.hidden ? 0 : 32)) / min));
    start = Math.max(0, Math.min(active, Math.max(active - capacity + 1, start), count - capacity));
    for (const [i, item] of bar.querySelectorAll('.file-tab').entries())
      item.hidden = i < start || i >= start + capacity;
    bar.classList.toggle('compact-tabs', width < 148 && !overflow.hidden);
    overflow.title = 'All tabs · ' + count;
  }
  new ResizeObserver(fitTabs).observe(bar);
  function rename() {
    namePanel.hidden = false;
    bar.hidden = true;
    $('doc-name').focus();
    $('doc-name').select();
  }
  $('doc-name').addEventListener('blur', () => {
    namePanel.hidden = true;
    bar.hidden = false;
  });
  return function paint(tabs, active) {
    const sig = JSON.stringify([active, tabs.map((t) => [t.id, t.name, t.dirty, t.ready])]);
    if (sig === signature) return;
    signature = sig;
    const keepFocus = bar.contains(document.activeElement);
    currentTabs = tabs;
    currentKey = active;
    bar.style.setProperty('--tab-count', String(tabs.length));
    bar.replaceChildren();
    tabs.forEach((tab, i) => {
      const label = tab.name || 'Untitled';
      const item = el('div', 'file-tab');
      item.dataset.current = String(active === tab.id);
      const select = button(
        label,
        'tab-label',
        () => callbacks.select(tab.id),
        tab.sheet ? 'panels-top-left' : 'chart-no-axes-combined',
        15
      );
      select.setAttribute('role', 'tab');
      select.dataset.id = tab.id;
      select.setAttribute('aria-selected', String(active === tab.id));
      select.title = label + (tab.dirty ? ' · Unsaved changes' : '');
      select.tabIndex = active === tab.id ? 0 : -1;
      select.ondblclick = () => {
        if (active === tab.id) rename();
      };
      callbacks.drag(select, tab.id);
      select.onkeydown = (e) => {
        if (e.key === 'F2') {
          e.preventDefault();
          rename();
        }
        if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
        e.preventDefault();
        e.stopPropagation();
        const key = tabs[(i + tabs.length + (e.key === 'ArrowRight' ? 1 : -1)) % tabs.length].id;
        callbacks.select(key);
      };
      select.oncontextmenu = (e) => {
        e.preventDefault();
        menu(e, [
          ['type', 'Rename', rename, 'F2', active !== tab.id],
          ['save', 'Save this tab', () => callbacks.saveOne(tab.id), null, active !== tab.id],
          null,
          ...callbacks.viewItems(tab.id),
          null,
          [
            'panels-top-left',
            'Place on new page',
            () => callbacks.page(tab.id),
            null,
            !tab.ready || tab.sheet,
          ],
          null,
          ['x', 'Close tab', () => callbacks.close(tab.id)],
        ]);
      };
      item.append(select);
      if (tab.dirty) item.append(el('i', 'tab-changed'));
      item.append(button('Close ' + label, 'icon-btn tab-close', () => callbacks.close(tab.id), 'x', 13));
      bar.append(item);
    });
    bar.append(overflow);
    fitTabs();
    if (keepFocus) bar.querySelector('[aria-selected="true"]')?.focus({ preventScroll: true });
  };
}

// Use equal physical heights and keep the original aspect of every source.
// Only resize a page that still follows the automatic placement.
export function arrangePanels(items, width, mode = 'grid', fixedHeight = null) {
  if (!items.length) return { height: fixedHeight || 120, boxes: {} };
  const count = items.length;
  const cols = mode === 'row' ? count : mode === 'column' ? 1 : Math.ceil(Math.sqrt(count));
  const rows = Math.ceil(count / cols);
  const side = Math.min(5, width * 0.045);
  const gap = Math.min(4, (width - 2 * side) / Math.max(1, cols * 3));
  const lines = Array.from({ length: rows }, (_, i) => items.slice(i * cols, (i + 1) * cols));
  const ratio = (item) => Math.max(0.02, Math.min(100, Number(item.ratio) || 1.4));
  const total = (row) => row.reduce((sum, it) => sum + ratio(it), 0);
  const full = Math.min(...lines.map((row) => (width - side * 2 - gap * (row.length - 1)) / total(row)));
  const allowance = fixedHeight ? Math.min(1, fixedHeight / (rows * 18)) : 1;
  const head = 7 * allowance,
    foot = 3 * allowance;
  const rowHeight = Math.min(width * 1.25, full, fixedHeight ? fixedHeight / rows - head - foot : Infinity);
  const natural = (rowHeight + head + foot) * rows;
  const height = fixedHeight || Math.ceil(natural * 10) / 10,
    boxes = {};
  for (const [index, row] of lines.entries()) {
    let left = (width - rowHeight * total(row) - (row.length - 1) * gap) / 2;
    row.forEach((item) => {
      const size = rowHeight * ratio(item);
      boxes[item.id] = {
        x: left / width,
        y: ((height - natural) / 2 + head + index * (rowHeight + head + foot)) / height,
        w: size / width,
        h: rowHeight / height,
      };
      left += size + gap;
    });
  }
  return { boxes, height };
}

// Reuse the decoded canvas image. Only the small JPEG survives a tab switch.
export async function historyPreview(image) {
  if (!image?.src) return '';
  const url = image.src;
  try {
    if (!image.complete) await image.decode();
    if (image.src !== url || !image.naturalWidth) return '';
    const scale = Math.min(1, 240 / image.naturalWidth, 144 / image.naturalHeight);
    const canvas = el('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    const src = canvas.toDataURL('image/jpeg', 0.78);
    return src.startsWith('data:image/jpeg;base64,') && src.length <= 24576 ? src : '';
  } catch {
    // Fast successive edits may replace an image before the browser decodes it.
    return '';
  }
}

export function historyRows(host, states, labels, current, thumbnails, choose) {
  const head = el('div', 'history-heading');
  head.append(el('strong', '', 'Edit history'), el('span', '', String(states.length - 1)));
  const list = el('div', 'history-list');
  states.forEach(({ doc }, index) => {
    const row = button(labels[index], 'history-item', () => choose(index));
    const number = el('small', '', String(index).padStart(2, '0'));
    if (thumbnails.has(doc)) {
      const thumb = el('img', 'history-preview');
      thumb.alt = '';
      thumb.title = 'Preview at edit time · Restore applies the layout to the current data';
      thumb.src = thumbnails.get(doc);
      row.prepend(thumb);
    }
    row.classList.toggle('is-future', index > current);
    row.setAttribute('aria-current', String(index === current));
    row.prepend(number);
    if (index === current) row.append(icon('check', 15));
    if (index) {
      const old = states[index - 1].doc.edits;
      const diff = [...new Set([...Object.keys(doc.edits), ...Object.keys(old)])].filter(
        (id) => doc.edits[id] !== old[id] && JSON.stringify(doc.edits[id]) !== JSON.stringify(old[id])
      );
      if (diff.length) {
        const key = diff[0];
        const item = doc.edits[key] || old[key];
        const name = doc.names?.[key] || item.panelName || item.text || item.kind || key.replace(/^gid:/, '');
        const keys = [...new Set([...Object.keys(old[key] || {}), ...Object.keys(doc.edits[key] || {})])];
        const changed = keys.filter(
          (k) => JSON.stringify(old[key]?.[k]) !== JSON.stringify(doc.edits[key]?.[k])
        );
        const detail =
          diff.length > 1
            ? diff.length + ' objects'
            : String(name) + (changed.length === 1 ? ' · ' + changed[0] : '');
        row.querySelector('span').append(el('small', 'history-detail', detail));
      }
    }
    row.disabled = index === current;
    list.append(row);
  });
  host.replaceChildren(head, list);
  list.children[current]?.scrollIntoView({ block: 'nearest' });
}

export function fillPanelTray(host, tabs, options) {
  host.replaceChildren();
  const head = el('div', 'tray-head');
  head.append(el('strong', '', 'Figures'), button('Import…', 'btn quiet', options.import, 'folder-open', 14));
  host.append(head);
  const sources = tabs.filter((t) => !t.sheet);
  if (!sources.length) host.append(el('p', 'note', 'Open a figure or project to place it here.'));
  for (const tab of sources) {
    const row = el('button', 'panel-source');
    row.type = 'button';
    const thumb = el('span', 'source-thumb');
    if (tab.image) {
      const img = el('img');
      img.src = tab.image;
      img.alt = '';
      thumb.append(img);
    } else thumb.append(icon('chart-no-axes-combined', 20));
    const text = el('span', 'source-title', tab.name);
    text.append(
      el('small', '', !tab.ready ? 'Review source' : options.placed.has(tab.id) ? 'On page' : 'Place figure')
    );
    row.append(thumb, text, icon(tab.ready ? 'plus' : 'chevron-right', 16));
    row.title = (tab.ready ? 'Place ' : 'Review ') + tab.name;
    row.onclick = () => (tab.ready ? options.place(tab.id) : options.review(tab.id));
    row.draggable = !!tab.ready;
    row.ondragstart = (e) => e.dataTransfer.setData('application/x-pyfigedit-panel', tab.id);
    host.append(row);
  }
}
