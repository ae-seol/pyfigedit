import { $, button, el, field, menu, modal } from './ui.js';
import { icon } from './icons.js';

export function createTabs(callbacks) {
  let signature = '';
  const bar = $('file-tabs');
  const namePanel = $('rename-tab');
  let currentTabs = [], currentKey;
  const track = el('div', 'tab-track');
  function scrollTabs(direction, motion = 'auto') {
    const tab = track.firstElementChild;
    if (!tab) return;
    const step = tab.getBoundingClientRect().width + 3;
    track.scrollTo({ left: (Math.round(track.scrollLeft / step) + direction) * step, behavior: motion });
  }
  const left = button('Scroll tabs left', 'icon-btn tab-step', () => scrollTabs(-1,'smooth'), 'chevron-left', 13);
  const right = button('Scroll tabs right', 'icon-btn tab-step', () => scrollTabs(1,'smooth'), 'chevron-right', 13);
  function scrollState() {
    left.disabled = track.scrollLeft <= 1;
    right.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 1;
  }
  track.addEventListener('scroll', scrollState);
  bar.addEventListener('wheel', event => {
    if (event.ctrlKey || track.scrollWidth <= track.clientWidth) return;
    const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
    event.preventDefault();
    if (event.deltaMode === 0 && Math.abs(delta) < 32) track.scrollLeft += delta;
    else scrollTabs(Math.sign(delta) * Math.max(1, Math.round(Math.abs(delta) / 110)));
  }, {passive:false});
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
    const min = currentTabs.some(t => (t.name?.length || 0) > 12) ? 172 : 144;
    overflow.hidden = count === 1 || width >= min * count;
    left.hidden = right.hidden = overflow.hidden || width < 240;
    // Use whole slots. The chevrons and All tabs menu always have their own space.
    const slots = Math.max(1, Math.min(count, Math.floor((track.clientWidth + 3) / min)));
    track.style.setProperty('--tab-slots', String(slots));
    track.classList.toggle('overflowing', slots < count);
    bar.classList.toggle('compact-tabs', width < 148 && !overflow.hidden);
    overflow.title = 'All tabs · ' + count;
    const selected = track.querySelector('[data-current=true]');
    if (selected) {
      const item = selected.getBoundingClientRect(), region = track.getBoundingClientRect();
      if (item.right > region.right + 0.5) track.scrollLeft += item.right - region.right;
      else if (item.left < region.left - 0.5) track.scrollLeft += item.left - region.left;
    }
    scrollState();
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
    const sig = JSON.stringify([active, tabs.map((t) => [t.id, t.name, t.dirty, t.ready, t.windowCount, t.windowNames])]);
    if (sig === signature) return;
    signature = sig;
    const keepFocus = bar.contains(document.activeElement);
    currentTabs = tabs;
    currentKey = active;
    bar.style.setProperty('--tab-count', String(tabs.length));
    track.replaceChildren();
    tabs.forEach((tab, i) => {
      const label = tab.name || 'Untitled';
      const item = el('div', 'file-tab');
      item.dataset.current = String(active === tab.id);
      const select = button(
        label,
        'tab-label',
        () => callbacks.select(tab.id),
        tab.windowCount ? 'grid-2x2' : tab.sheet ? 'panels-top-left' : 'chart-no-axes-combined',
        15
      );
      select.setAttribute('role', 'tab');
      select.dataset.id = tab.id;
      select.setAttribute('aria-selected', String(active === tab.id));
      select.title = label + (tab.dirty ? ' · Unsaved changes' : '');
      if (tab.windowCount) {
        select.title += ' · ' + tab.windowCount + ' windows\n' + tab.windowNames.join('\n');
        item.classList.add('window-tab');
      }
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
          tab.windowCount
            ? ['maximize-2','Ungroup windows',()=>callbacks.single(tab.id)]
            : ['x', 'Close tab', () => callbacks.close(tab.id)],
          ['x', 'Close all tabs…', callbacks.closeAll],
        ]);
      };
      item.append(select);
      if (tab.windowCount) {
        const badge=el('sup','tab-window-count',String(tab.windowCount));
        badge.title=select.title;
        item.append(badge);
      }
      if (tab.dirty) item.append(el('i', 'tab-changed'));
      item.append(tab.windowCount
        ? button('Ungroup windows', 'icon-btn tab-close', () => callbacks.single(tab.id), 'maximize-2',13)
        : button('Close ' + label, 'icon-btn tab-close', () => callbacks.close(tab.id), 'x', 13));
      track.append(item);
    });
    if (!bar.contains(track)) bar.replaceChildren(left, track, right, overflow);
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
  if (typeof image === 'string') {
    const frame = new Image();
    frame.src = image;
    image = frame;
  }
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
    for (const quality of [0.78, 0.58, 0.38]) {
      const src = canvas.toDataURL('image/jpeg', quality);
      if (src.startsWith('data:image/jpeg;base64,') && src.length <= 24576) return src;
    }
    return '';
  } catch {
    // Fast successive edits may replace an image before the browser decodes it.
    return '';
  }
}

const pinnedSections = new WeakMap();

function savedPreview(label, src) {
  return modal(label, (body, controls, done) => {
    const image = el('img', 'saved-history-preview');
    image.src = src;
    image.alt = label;
    body.append(image);
    controls.append(button('Close', 'btn secondary', () => done(null)));
  });
}

function pinnedRows(actions) {
  const { checkpoints, pin, restore, remove, previewOnly } = actions;
  const cached = pinnedSections.get(checkpoints);
  if (cached && cached.previewOnly === previewOnly) return cached.section;
  const section = el('section', 'checkpoint-section');
  pinnedSections.set(checkpoints, { section, previewOnly });
  const heading = el('div', 'checkpoint-heading');
  heading.append(el('strong', '', 'Pinned (' + checkpoints.length + ')'));
  if (!previewOnly) {
    const add = button('Pin checkpoint', 'btn quiet checkpoint-add', pin, 'plus', 14);
    add.title = 'Pin the current layout and preview · Ctrl+S';
    heading.append(add);
  }
  section.append(heading, el('p', 'checkpoint-hint', previewOnly
    ? 'Saved history · Select a thumbnail to preview. Review and run the source to restore edits.'
    : 'Ctrl+S pins a layout and preview in this tab. Save the project (Ctrl+Shift+S) to keep them after closing.'));
  if (!checkpoints.length) return section;
  const list = el('div', 'checkpoint-list');
  for (const point of [...checkpoints].reverse()) {
    const row = el('div', 'checkpoint-row');
    const open = button(point.label, 'checkpoint-preview', () => savedPreview(point.label, point.thumbnail));
    open.title = 'Preview ' + point.label;
    open.setAttribute('aria-label', open.title);
    const split = point.label.lastIndexOf(' · ');
    const name = split < 0 ? point.label : point.label.slice(0, split);
    const time = split < 0 ? '' : point.label.slice(split + 3);
    if (time) open.querySelector('span').replaceChildren(name, el('small', '', time));
    const preview = el('img', 'history-preview');
    preview.alt = '';
    preview.src = point.thumbnail;
    open.prepend(preview);
    row.append(open);
    list.append(row);
    if (previewOnly) continue;
    const rename = button('Rename ' + point.label, 'icon-btn', async () => {
      const result = await modal('Rename checkpoint', (body, controls, done) => {
        const { holder, input } = field('Checkpoint name', name);
        input.maxLength = time ? Math.max(1, 157 - time.length) : 160;
        input.autofocus = true;
        const accept = () => { if (input.value.trim()) done(input.value.trim()); };
        input.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) accept(); };
        input.onfocus = () => input.select();
        body.append(holder);
        controls.append(button('Cancel', 'btn secondary', () => done(null)),
          button('Rename', 'btn primary', accept));
      });
      if (result && result !== name) actions.rename(point, result + (time ? ' · ' + time : ''));
    }, 'pencil', 14);
    const drop = button('Remove ' + point.label, 'icon-btn', () => remove(point), 'trash-2', 14);
    const apply = button('Restore', 'btn quiet checkpoint-restore', () => restore(point));
    apply.title = 'Restore this layout on the current data · ' + point.label;
    apply.setAttribute('aria-label', 'Restore ' + point.label);
    const commands = el('div', 'checkpoint-actions');
    commands.append(apply, rename, drop);
    row.append(commands);
  }
  section.append(list);
  return section;
}

export function historyRows(host, states, labels, current, thumbnails, choose, actions) {
  const head = el('div', 'history-heading');
  head.append(el('strong', '', 'Edit history'), el('span', '', String(states.length - 1)));
  const list = el('div', 'history-list');
  states.forEach(({ doc }, index) => {
    const row = button(labels[index], 'history-item', () =>
      actions.previewOnly ? savedPreview(labels[index], thumbnails.get(doc)) : choose(index));
    row.title = labels[index];
    const number = el('small', '', String(index).padStart(2, '0'));
    if (thumbnails.has(doc)) {
      const thumb = el('img', 'history-preview');
      thumb.alt = '';
      thumb.title = actions.previewOnly ? 'Preview saved edit' : 'Preview at edit time · Restore applies the layout to the current data';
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
        const name = doc.names?.[key] || item.panelName || item.text ||
          actions.nameFor?.(key) || item.kind || key.replace(/^gid:/, '');
        const keys = [...new Set([...Object.keys(old[key] || {}), ...Object.keys(doc.edits[key] || {})])];
        const changed = keys.filter(
          (k) => JSON.stringify(old[key]?.[k]) !== JSON.stringify(doc.edits[key]?.[k])
        );
        const detail =
          diff.length > 1
            ? diff.length + ' objects'
            : String(name) + (changed.length === 1 ? ' · ' + changed[0] : '');
        const caption = el('small', 'history-detail', detail);
        caption.title = detail;
        if (diff.length === 1 && changed.length === 1 && /^#[a-f0-9]{6}$/i.test(doc.edits[key]?.[changed[0]])) {
          const color = doc.edits[key][changed[0]];
          const chip = el('i', 'history-color');
          chip.style.backgroundColor = color;
          caption.prepend(chip);
          caption.title += ' · ' + color;
        }
        row.querySelector('span').append(caption);
      }
    }
    row.disabled = actions.previewOnly ? !thumbnails.has(doc) : index === current;
    list.append(row);
  });
  const pins = pinnedRows(actions);
  if (host.firstElementChild !== pins) host.replaceChildren(pins, head, list);
  else {
    host.querySelector('.history-heading').replaceWith(head);
    host.querySelector('.history-list').replaceWith(list);
  }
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
    const available = tab.ready || tab.lazyPanel;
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
      el('small', '', !available ? 'Review source' : options.placed.has(tab.id) ? 'On page' : 'Place figure')
    );
    row.append(thumb, text, icon(available ? 'plus' : 'chevron-right', 16));
    row.title = (available ? 'Place ' : 'Review ') + tab.name;
    row.onclick = () => (available ? options.place(tab.id) : options.review(tab.id));
    row.draggable = !!available;
    row.ondragstart = (e) => e.dataTransfer.setData('application/x-pyfigedit-panel', tab.id);
    host.append(row);
  }
}
