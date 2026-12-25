import { icon } from './icons.js';
import { normalizeGroups, expandIds } from './geometry.js';

const NAMES = {
  figure: 'Figure',
  axes: 'Panel',
  panel: 'Placed figure',
  colorbar: 'Colorbar',
  line: 'Line',
  scatter: 'Scatter',
  image: 'Image',
  bar: 'Bar',
  patch: 'Shape',
  legend: 'Legend',
  ticks: 'Ticks',
  title: 'Title',
  xlabel: 'X label',
  ylabel: 'Y label',
  zlabel: 'Z label',
  text: 'Text',
  annotation: 'Annotation',
  note: 'Text',
  arrow: 'Arrow',
  segment: 'Segment',
  rect: 'Rectangle',
  ellipse: 'Ellipse',
  group: 'Group',
  vline: 'Vertical guide',
  hline: 'Horizontal guide',
  vspan: 'X band',
  hspan: 'Y band',
  pointlabel: 'Point annotation',
  scalebar: 'Scale bar',
  inset: 'Inset',
};
const ICONS = {
  figure: 'frame',
  axes: 'chart-no-axes-combined',
  panel: 'panels-top-left',
  colorbar: 'palette',
  line: 'minus',
  scatter: 'scatter-chart',
  image: 'image',
  bar: 'chart-no-axes-combined',
  patch: 'square',
  legend: 'list',
  ticks: 'list',
  title: 'type',
  xlabel: 'type',
  ylabel: 'type',
  zlabel: 'type',
  text: 'type',
  annotation: 'type',
  note: 'type',
  arrow: 'move-up-right',
  segment: 'minus',
  rect: 'square',
  ellipse: 'circle',
  group: 'folder',
  vline: 'minus',
  hline: 'minus',
  vspan: 'square',
  hspan: 'square',
  pointlabel: 'type',
  scalebar: 'minus',
  inset: 'frame',
};
const DATA = new Set(['line', 'scatter', 'image', 'bar', 'patch']);
const fixedData = (node) => DATA.has(node.kind) && !node.move;
const TEXT = new Set(['title', 'xlabel', 'ylabel', 'zlabel', 'text', 'annotation', 'note', 'pointlabel']);
const ORDER = {
  group: 0,
  axes: 1,
  panel: 1,
  colorbar: 2,
  line: 3,
  scatter: 3,
  image: 3,
  bar: 3,
  patch: 3,
  legend: 4,
  text: 5,
  note: 5,
  annotation: 5,
  title: 6,
  xlabel: 7,
  ylabel: 7,
  zlabel: 7,
  ticks: 8,
  vline: 4,
  hline: 4,
  vspan: 4,
  hspan: 4,
  pointlabel: 5,
  scalebar: 5,
  inset: 2,
};
const safeColor = (value) => (/^#[\da-f]{3,8}$/i.test(String(value)) ? value : '#687d99');
const el = (name, className, text) => {
  const element = document.createElement(name);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = String(text);
  return element;
};
const svg = (name, attrs = {}) => {
  const element = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, String(value));
  return element;
};

// Explicit groups can contain native parents. Reconcile both trees without
// duplicating artists or inferring ancestry from artist identifiers.
export function buildLayerTree(scene, groupValues = [], names = {}, index) {
  const source = scene?.nodes || [],
    groups = normalizeGroups(groupValues);
  const nodes = new Map(
    source.map((node, order) => {
      const renameLabel = names[node.id] || node.name || NAMES[node.kind] || node.id;
      const caption = names[node.id] || node.displayName || renameLabel;
      const actualText = TEXT.has(node.kind)
        ? String(node.displayText ?? node.props?.text ?? '')
            .replace(/\s+/g, ' ')
            .trim()
        : '';
      const label =
        actualText && caption !== actualText && !caption.endsWith(` · ${actualText}`)
          ? `${caption} · ${actualText}`
          : caption;
      return [
        node.id,
        {
          // Copy only list metadata. Spreading a node asks its lazy paths
          // getter to turn every marker in the figure into nested arrays.
          id: node.id,
          parent: node.parent,
          kind: node.kind,
          props: node.props,
          name: node.name,
          move: node.move,
          errorSeries: node.errorSeries,
          order,
          typeName: node.typeName || NAMES[node.kind] || node.kind,
          label,
          renameLabel,
          children: [],
        },
      ];
    })
  );
  const native = index ?? new Map(source.map((node) => [node.id, node]));
  const membership = new Map();
  for (const group of groups.values()) {
    const label = names[group.id] || group.name || 'Group';
    nodes.set(group.id, {
      ...group,
      kind: 'group',
      order: source.length + nodes.size,
      typeName: NAMES.group,
      label,
      renameLabel: label,
      children: [],
    });
    for (const id of group.children) membership.set(id, group.id);
  }
  const nativeAncestors = (id) => {
    const path = [],
      seen = new Set();
    let current = native.get(id)?.parent;
    while (current && !seen.has(current)) {
      seen.add(current);
      path.push(current);
      current = native.get(current)?.parent;
    }
    return path;
  };
  const commonParent = (group) => {
    const members = expandIds([group.id], groups, native);
    if (!members.length) return nodes.has('fig') ? 'fig' : null;
    const paths = members.map(nativeAncestors);
    return (
      paths[0].find((id) => !members.includes(id) && paths.every((path) => path.includes(id))) ||
      (nodes.has('fig') ? 'fig' : null)
    );
  };
  const parents = new Map();
  const measurements = new Map();
  for (const node of nodes.values()) {
    if (node.errorSeries && node.typeName === 'Measurements' && !membership.has(node.id))
      measurements.set(node.errorSeries, node);
  }
  for (const node of nodes.values()) {
    let parent = membership.get(node.id) || (node.kind === 'group' ? commonParent(node) : node.parent);
    // Group only in the layer tree. All parts retain their Matplotlib Axes,
    // stable ids and independent visibility, style and selection.
    const series = measurements.get(node.errorSeries);
    if (series && series !== node && parent === series.parent && !membership.has(node.id)) parent = series.id;
    if (!nodes.has(parent) || parent === node.id) parent = null;
    parents.set(node.id, parent);
  }
  // Malformed imported metadata must not create an infinitely recursive tree.
  for (const id of parents.keys()) {
    let parent = parents.get(id),
      seen = new Set([id]);
    while (parent) {
      if (seen.has(parent)) {
        parents.set(id, null);
        break;
      }
      seen.add(parent);
      parent = parents.get(parent);
    }
  }
  const roots = [];
  for (const node of nodes.values()) {
    node.treeParent = parents.get(node.id);
    if (node.treeParent) nodes.get(node.treeParent).children.push(node.id);
    else roots.push(node.id);
  }
  for (const node of nodes.values()) {
    if (node.kind === 'group') {
      const original = groups.get(node.id).children;
      node.children.sort((a, b) => original.indexOf(a) - original.indexOf(b));
    } else if (node.children.length > 1) {
      // Matplotlib stores stems separately from its lines and end caps.
      // Display each series together without reordering artists in the plot.
      const series = new Map();
      for (const id of node.children) {
        const item = nodes.get(id);
        if (item.errorSeries && !series.has(item.errorSeries)) series.set(item.errorSeries, item.order);
      }
      const rank = (item) => series.get(item.errorSeries) ?? item.order;
      const part = (item) => (item.typeName === 'Error bars' ? 1 : item.typeName === 'Error cap' ? 2 : 0);
      node.children.sort((a, b) => {
        const first = nodes.get(a),
          second = nodes.get(b);
        return (
          (ORDER[first.kind] ?? 5) - (ORDER[second.kind] ?? 5) ||
          rank(first) - rank(second) ||
          part(first) - part(second) ||
          first.order - second.order
        );
      });
    }
  }
  return { nodes, roots, groups, native };
}

export function flattenLayerTree(tree, expanded, query = '') {
  const term = query.trim().toLocaleLowerCase(),
    matches = new Set(),
    allowed = new Set();
  if (term) {
    for (const node of tree.nodes.values()) {
      const content = [node.label, node.typeName, node.kind, node.id, node.props?.text, node.props?.label]
        .join(' ')
        .toLocaleLowerCase();
      if (!content.includes(term)) continue;
      matches.add(node.id);
      allowed.add(node.id);
      let parent = node.treeParent;
      while (parent && !allowed.has(parent)) {
        allowed.add(parent);
        parent = tree.nodes.get(parent)?.treeParent;
      }
    }
  }
  const result = [];
  const visit = (ids, depth) => {
    const shown = term ? ids.filter((id) => allowed.has(id)) : ids;
    shown.forEach((id, index) => {
      const node = tree.nodes.get(id);
      if (!node) return;
      result.push({
        ...node,
        depth,
        matched: matches.has(id),
        position: index + 1,
        siblings: shown.length,
      });
      if (node.children.length && (term || expanded.has(id))) visit(node.children, depth + 1);
    });
  };
  visit(tree.roots, 0);
  return result;
}

// Large line ensembles still need complete search, selection and keyboard
// order. Build DOM nodes only for rows around the visible scroll window.
export function layerWindow(offsets, top, height) {
  const count = offsets.length - 1;
  const locate = (y) => {
    let left = 0, right = count;
    while (left < right) {
      const mid = Math.floor((left + right + 1) / 2);
      if (offsets[mid] <= y) left = mid;
      else right = mid - 1;
    }
    return left;
  };
  const start = Math.max(0, locate(top) - 16);
  const end = Math.min(count, locate(top + height) + 17);
  return { start, end, above: offsets[start], below: offsets[count] - offsets[end] };
}

export function createLayers(host, callbacks = {}) {
  host.classList.add('pfe-layers');
  let state = {
    scene: null,
    selection: [],
    groups: [],
    drill: null,
    locked: [],
    names: {},
    edits: {},
    documentId: null,
  };
  let tree = buildLayerTree(null),
    expanded = new Set(),
    seen = new Set(),
    rows = [],
    rowElements = new Map(),
    query = '',
    focusedId = null,
    anchorId = null,
    rename = null,
    destroyed = false;
  let rendered = null;
  const emit = (name, ...args) => callbacks[name]?.(...args);
  const button = (name, title, className, action) => {
    const b = el('button', className);
    b.type = 'button';
    b.title = title;
    b.setAttribute('aria-label', title);
    b.append(icon(name, 14));
    b.addEventListener('click', (event) => {
      event.stopPropagation();
      action(event);
    });
    return b;
  };
  const header = el('div', 'pfe-layers-header');
  const title = el('div', 'pfe-layers-title', 'Layers'),
    count = el('span', 'pfe-layers-count', '0');
  title.append(count);
  const headerActions = el('div', 'pfe-layers-header-actions');
  const groupButton = button('group', 'Group selection (Ctrl+G)', 'pfe-layers-icon-button', () =>
    emit('onGroup')
  );
  const ungroupButton = button('ungroup', 'Ungroup (Ctrl+Shift+G)', 'pfe-layers-icon-button', () =>
    emit('onUngroup')
  );
  groupButton.hidden = !callbacks.onGroup;
  ungroupButton.hidden = !callbacks.onUngroup;
  const foldButton = button('chevrons-up-down', 'Collapse / expand all', 'pfe-layers-icon-button', () => {
    const containers = [...tree.nodes.values()].filter((node) => node.children.length);
    const allOpen = containers.every((node) => expanded.has(node.id));
    expanded = allOpen ? new Set(tree.roots) : new Set(containers.map((node) => node.id));
    renderTree();
  });
  const openView = button('panels-top-left', 'Open as windowed view', 'pfe-layers-icon-button', () =>
    emit('onWindow')
  );
  openView.hidden = true;
  headerActions.append(openView, groupButton, ungroupButton, foldButton);
  header.append(title, headerActions);
  const searchWrap = el('div', 'pfe-layers-search');
  searchWrap.append(icon('search', 14));
  const search = el('input', 'pfe-layers-search-input');
  search.type = 'search';
  search.placeholder = 'Search names or types';
  search.setAttribute('aria-label', 'Search layers');
  search.autocomplete = 'off';
  search.spellcheck = false;
  const clearSearch = button('x', 'Clear search', 'pfe-layers-search-clear', () => {
    search.value = '';
    query = '';
    renderTree();
    search.focus();
  });
  clearSearch.hidden = true;
  searchWrap.append(search, clearSearch);
  const context = el('div', 'pfe-layers-context');
  const list = el('div', 'pfe-layers-tree');
  // An inspector blur can commit an edit between pointerdown and click.
  // Keep the original DOM target until the browser dispatches the click.
  const owner = list.ownerDocument?.defaultView;
  let press = null, deferred = false;
  list.addEventListener('pointerdown', event => {
    const id = event.target.closest?.('[role="treeitem"]')?.dataset.id;
    if (id && event.button === 0 && event.isPrimary) press = { id, pointer: event.pointerId };
  }, true);
  function releaseRow(event) {
    if (!press || (event.pointerId != null && event.pointerId !== press.pointer)) return;
    press = null;
    if (deferred) owner.setTimeout(() => { if (deferred) renderTree(); }, 0);
  }
  owner?.addEventListener('pointerup', releaseRow, true);
  owner?.addEventListener('pointercancel', releaseRow, true);
  owner?.addEventListener('blur', releaseRow);
  let offsets = null, mounted = null;
  const surfaceRow = (node) => {
    if (node.kind !== 'ylabel' || query || !callbacks.onSurfaceLabel) return false;
    const parent = tree.native.get(node.parent);
    return parent?.props?.surface && !parent.props.native3D;
  };
  function revealRow(id) {
    if (!offsets || rowElements.has(id)) return;
    const index = rows.findIndex((node) => node.id === id);
    if (index < 0) return;
    list.scrollTop = offsets[index];
    renderTree(true);
  }
  function spacer(height) {
    if (!height) return;
    const space = el('div', 'pfe-layer-spacer');
    space.style.height = height + 'px';
    space.setAttribute('aria-hidden', 'true');
    list.append(space);
  }
  list.addEventListener('scroll', () => {
    if (!offsets || !mounted) return;
    const { start, end } = mounted;
    if ((start && offsets[start + 5] > list.scrollTop) ||
        (end < rows.length && offsets[end - 5] < list.scrollTop + list.clientHeight))
      renderTree(true);
  }, { passive: true });
  const observeSize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => {
    if (!offsets || destroyed) return;
    rendered = null;
    renderTree();
  });
  observeSize?.observe(list);
  list.setAttribute('role', 'tree');
  list.setAttribute('aria-label', 'Figure objects');
  list.setAttribute('aria-multiselectable', 'true');
  const footer = el('div', 'pfe-layers-footer'),
    summary = el('span', 'pfe-layers-summary', 'No objects'),
    hint = el('span', 'pfe-layers-data-hint');
  hint.title = 'Coordinates are locked. Edit line, markers, colors and formatting.';
  hint.append(icon('anchor', 11), document.createTextNode('Data locked'));
  footer.append(summary, hint);
  host.append(header, searchWrap, context, list, footer);

  function memberIds(id) {
    return tree.groups.has(id) ? expandIds([id], tree.groups, tree.native) : tree.native.has(id) ? [id] : [];
  }
  const visibilityIds = (id) =>
    memberIds(id).filter((child) => Object.hasOwn(tree.native.get(child)?.props || {}, 'visible'));
  const canShow = (id) => visibilityIds(id).length > 0;
  const canLock = (id) => memberIds(id).some((child) => {
    const node = tree.native.get(child);
    return node?.kind === 'figure' || !!node?.move;
  });
  const actionIds = (id, supported) =>
    (state.selection.includes(id) ? state.selection : [id]).filter(supported);
  function visible(id) {
    const ids = visibilityIds(id);
    return ids.length
      ? ids.some(
          (child) => (state.edits?.[child]?.visible ?? tree.native.get(child)?.props?.visible) !== false
        )
      : true;
  }
  function locked(id) {
    return state.locked.includes(id) || memberIds(id).some((child) => state.locked.includes(child));
  }
  function parentHidden(id) {
    let node = tree.native.get(tree.native.get(id)?.parent);
    const seen = new Set();
    while (node && !seen.has(node.id)) {
      if ((state.edits?.[node.id]?.visible ?? node.props?.visible) === false) return true;
      seen.add(node.id);
      node = tree.native.get(node.parent);
    }
    return false;
  }
  function select(ids, anchor = ids.at(-1)) {
    state = { ...state, selection: [...new Set(ids)] };
    if (anchor) anchorId = anchor;
    emit('onSelect', state.selection);
    render();
  }
  function focusRow(id) {
    focusedId = id;
    revealRow(id);
    for (const [key, element] of rowElements) {
      element.tabIndex = key === id ? 0 : -1;
      for (const action of element.querySelectorAll?.('.pfe-layer-action') || [])
        action.tabIndex = key === id ? 0 : -1;
    }
    rowElements.get(id)?.focus({ preventScroll: true });
    rowElements.get(id)?.scrollIntoView?.({ block: 'nearest' });
  }
  function clickRow(id, event) {
    focusedId = id;
    if (event.shiftKey && anchorId && rows.some((row) => row.id === anchorId)) {
      const a = rows.findIndex((row) => row.id === anchorId),
        b = rows.findIndex((row) => row.id === id);
      const range = rows.slice(Math.min(a, b), Math.max(a, b) + 1).map((row) => row.id);
      select(event.ctrlKey || event.metaKey ? [...state.selection, ...range] : range, anchorId);
    } else if (event.ctrlKey || event.metaKey)
      select(
        state.selection.includes(id)
          ? state.selection.filter((child) => child !== id)
          : [...state.selection, id],
        id
      );
    else select([id], id);
    focusRow(id);
  }
  function drill(id) {
    state = { ...state, drill: id };
    emit('onDrill', id);
    if (id) {
      expanded.add(id);
      select([]);
    }
    render();
  }
  function glyph(node) {
    const wrap = el(
      'span',
      `pfe-layer-glyph${fixedData(node) ? ' is-data' : ''}${node.kind === 'vline' ? ' is-vertical' : ''}`
    );
    const color = safeColor(node.props?.color || node.props?.facecolor);
    if (node.errorSeries && ['Error bars', 'Error cap'].includes(node.typeName)) {
      const cap = node.typeName === 'Error cap';
      const horizontal = cap ? node.props.marker === '_' : node.name?.startsWith('X ');
      const stroke = safeColor(cap ? node.props.markeredgecolor : node.props.edgecolor);
      const shape = svg('svg', { width: 17, height: 15, viewBox: '0 0 17 15', 'aria-hidden': 'true' });
      const path = cap ? 'M3 7.5H14' : 'M2.5 4.5V10.5 M2.5 7.5H14.5 M14.5 4.5V10.5';
      shape.append(
        svg('path', {
          d: path,
          transform: horizontal ? '' : 'rotate(90 8.5 7.5)',
          fill: 'none',
          stroke,
          'stroke-width': 1.6,
          'stroke-linecap': 'round',
        })
      );
      wrap.append(shape);
    } else if (node.kind === 'line' || node.kind === 'segment') {
      const shape = svg('svg', {
        width: 17,
        height: 15,
        viewBox: '0 0 17 15',
        'aria-hidden': 'true',
      });
      const path = svg('path', {
        d: 'M1 11 L6 6 L10 9 L16 3',
        fill: 'none',
        stroke: color,
        'stroke-width': 1.6,
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      });
      const dash = { '--': '4 2', ':': '1 2', '-.': '4 2 1 2' }[node.props?.linestyle];
      if (dash) path.setAttribute('stroke-dasharray', dash);
      shape.append(path);
      wrap.append(shape);
    } else if (node.kind === 'scatter') {
      const shape = svg('svg', {
        width: 17,
        height: 15,
        viewBox: '0 0 17 15',
        'aria-hidden': 'true',
      });
      for (const [cx, cy] of [
        [3, 10],
        [8, 5],
        [13, 8],
        [15, 2],
      ])
        shape.append(svg('circle', { cx, cy, r: 1.6, fill: color }));
      wrap.append(shape);
    } else if (['vspan', 'hspan'].includes(node.kind)) {
      const shape = svg('svg', {
        width: 17,
        height: 15,
        viewBox: '0 0 17 15',
        'aria-hidden': 'true',
      });
      shape.append(
        svg('rect', {
          x: node.kind === 'vspan' ? 5 : 1,
          y: node.kind === 'hspan' ? 5 : 1,
          width: node.kind === 'vspan' ? 7 : 15,
          height: node.kind === 'hspan' ? 5 : 13,
          fill: color,
          'fill-opacity': 0.18,
          stroke: color,
          'stroke-width': 1,
        })
      );
      wrap.append(shape);
    } else {
      wrap.append(
        icon(
          node.kind === 'group' && expanded.has(node.id)
            ? 'folder-open'
            : node.typeName === '3D surface'
              ? 'layers'
              : ICONS[node.kind] || 'square',
          15
        )
      );
      if ((node.kind === 'bar' || node.kind === 'patch') && node.props?.facecolor) wrap.style.color = color;
    }
    if (fixedData(node)) {
      const pin = el('span', 'pfe-layer-data-pin');
      pin.append(icon('anchor', 7));
      wrap.append(pin);
    }
    return wrap;
  }
  function toggleExpanded(id) {
    if (expanded.has(id)) expanded.delete(id);
    else expanded.add(id);
    renderTree();
    focusRow(id);
  }
  function finishRename(commit) {
    if (!rename) return;
    const current = rename;
    rename = null;
    const name = current.input.value.trim();
    if (commit && name && name !== current.original) emit('onRename', current.id, name);
    render();
    focusRow(current.id);
  }
  function beginRename(id) {
    const node = tree.nodes.get(id);
    if (!node) return;
    if (rename) finishRename(false);
    focusedId = id;
    const input = el('input', 'pfe-layer-name-input');
    input.type = 'text';
    input.value = node.renameLabel;
    input.setAttribute('aria-label', 'Object name');
    rename = { id, input, original: node.renameLabel };
    const label = rowElements.get(id)?.querySelector?.('.pfe-layer-label');
    if (!label) {
      rename = null;
      return;
    }
    label.replaceChildren(input);
    input.focus();
    input.select();
    input.addEventListener('click', (event) => event.stopPropagation());
    input.addEventListener('dblclick', (event) => event.stopPropagation());
    input.addEventListener('keydown', (event) => {
      event.stopPropagation();
      if (event.key === 'Enter') {
        event.preventDefault();
        finishRename(true);
      } else if (event.key === 'Escape') {
        event.preventDefault();
        finishRename(false);
      }
    });
    input.addEventListener('blur', () => {
      if (rename?.input === input) finishRename(true);
    });
  }
  function renderContext() {
    context.replaceChildren();
    context.hidden = false;
    if (state.drill && tree.groups.has(state.drill)) {
      const back = button('corner-up-left', 'Exit group', 'pfe-layers-back', () => drill(null));
      back.append(el('span', '', tree.nodes.get(state.drill)?.label || 'Group'));
      context.append(back, el('span', 'pfe-layers-context-badge', 'Editing'));
    } else if (state.selection.length === 1 && tree.groups.has(state.selection[0])) {
      context.append(el('span', 'pfe-layers-context-label', 'Select group'));
      const enter = button('folder-open', 'Enter selected group (Enter)', 'pfe-layers-enter', () =>
        drill(state.selection[0])
      );
      enter.append(document.createTextNode('Enter group'));
      context.append(enter);
    } else if (!query) {
      context.hidden = true;
    } else {
      context.append(
        el('span', 'pfe-layers-context-label', 'Search results'),
        el('span', 'pfe-layers-context-number', rows.filter((row) => row.matched).length)
      );
    }
  }
  function renderTree(scrolling = false) {
    if (rename || destroyed) return;
    if (!scrolling && press && tree.nodes.has(press.id)) {
      deferred = true;
      return;
    }
    deferred = false;
    const expansionKey = JSON.stringify([...expanded].sort());
    // Selection changes must preserve the same label DOM target between native
    // click/click/dblclick events, and preserve the row receiving keyboard input.
    if (
      !scrolling && rendered &&
      rendered.tree === tree &&
      rendered.expansionKey === expansionKey &&
      rendered.query === query &&
      rendered.locked === state.locked &&
      rendered.edits === state.edits &&
      rendered.drill === state.drill
    ) {
      refreshSelection();
      renderContext();
      return;
    }
    const previous = rendered;
    rendered = {
      tree,
      expansionKey,
      query,
      groups: state.groups,
      names: state.names,
      locked: state.locked,
      edits: state.edits,
      drill: state.drill,
    };
    const activeId = [...rowElements].find(
        ([, element]) => element === document.activeElement || element.contains?.(document.activeElement)
      )?.[0],
      scrollTop = list.scrollTop;
    const oldRows = rows;
    if (!scrolling) {
      rows = flattenLayerTree(tree, expanded, query);
      offsets = null;
      if (rows.length > 700) {
        const height = globalThis.matchMedia?.('(max-height: 760px)').matches ? 27 : 30;
        offsets = [0];
        for (const node of rows)
          offsets.push(offsets.at(-1) + height + (surfaceRow(node) ? 28 : 0));
      }
    }
    const top = previous?.query !== query ? 0 : offsets
      ? Math.min(scrollTop, Math.max(0, offsets.at(-1) - list.clientHeight)) : scrollTop;
    mounted = offsets ? layerWindow(offsets, top, list.clientHeight) : null;
    clearSearch.hidden = !query;
    // Local style changes leave the hierarchy intact. Preserve keyboard focus,
    // scroll position and the DOM (including SVG icons) for untouched rows.
    const patchRows =
      !mounted && rows.length >= 100 &&
      previous?.expansionKey === expansionKey &&
      previous.query === query &&
      previous.groups === state.groups &&
      previous.names === state.names &&
      previous.locked === state.locked &&
      previous.drill === state.drill &&
      oldRows.length === rows.length &&
      rows.every((node, i) => {
        const old = oldRows[i];
        return (
          old.id === node.id && old.kind === node.kind && old.treeParent === node.treeParent &&
          !node.props?.surface && !old.props?.surface &&
          old.props?.visible === node.props?.visible &&
          previous.edits?.[node.id]?.visible === state.edits?.[node.id]?.visible
        );
      });
    if (!patchRows) {
      rowElements = new Map();
      list.replaceChildren();
    }
    const selected = new Set(state.selection),
      selectedMembers = new Set(
        expandIds(
          state.selection.filter((id) => tree.groups.has(id)),
          tree.groups,
          tree.native
        )
      );
    if (!rows.length) {
      const empty = el('div', 'pfe-layers-empty');
      empty.append(
        icon(query ? 'search' : 'layers', 24),
        el('span', '', query ? 'No matching objects' : 'Open a figure to begin')
      );
      if (query) empty.append(el('small', '', 'Search by name, text or type'));
      list.append(empty);
    }
    if (mounted) spacer(mounted.above);
    const visibleRows = mounted ? rows.slice(mounted.start, mounted.end) : rows;
    for (const node of visibleRows) {
      if (
        patchRows &&
        previous.tree.native.get(node.id) === tree.native.get(node.id) &&
        previous.edits?.[node.id] === state.edits?.[node.id]
      ) continue;
      const isSelected = selected.has(node.id),
        isVisible = visible(node.id),
        isLocked = locked(node.id),
        inheritedHidden = parentHidden(node.id);
      const row = el(
        'div',
        `pfe-layer-row${isSelected ? ' is-selected' : selectedMembers.has(node.id) ? ' is-group-member' : ''}${!isVisible ? ' is-hidden' : ''}${inheritedHidden ? ' is-parent-hidden' : ''}${state.drill === node.id ? ' is-drilled' : ''}`
      );
      row.dataset.id = node.id;
      row.style.setProperty('--depth', Math.min(node.depth, 10));
      row.tabIndex = node.id === (focusedId || state.selection[0] || rows[0]?.id) ? 0 : -1;
      row.setAttribute('role', 'treeitem');
      row.setAttribute(
        'aria-label',
        `${node.label}, ${node.typeName}${fixedData(node) ? ', data locked' : ''}${isLocked ? ', locked' : ''}${!isVisible ? ', hidden' : ''}${inheritedHidden ? ', parent hidden' : ''}`
      );
      row.setAttribute('aria-level', node.depth + 1);
      row.setAttribute('aria-posinset', node.position);
      row.setAttribute('aria-setsize', node.siblings);
      row.setAttribute('aria-selected', isSelected);
      if (node.children.length) row.setAttribute('aria-expanded', !!query || expanded.has(node.id));
      const expander = button(
        'chevron-right',
        expanded.has(node.id) || query ? 'Collapse children' : 'Expand children',
        `pfe-layer-expander${expanded.has(node.id) || query ? ' is-expanded' : ''}`,
        () => toggleExpanded(node.id)
      );
      expander.tabIndex = -1;
      expander.disabled = !node.children.length;
      expander.setAttribute('aria-hidden', !node.children.length);
      row.append(expander);
      const mark = glyph(node);
      mark.addEventListener('dblclick', (event) => {
        if (node.kind === 'group') {
          event.stopPropagation();
          drill(node.id);
        }
      });
      row.append(mark);
      const nestedPart = node.errorSeries && tree.nodes.get(node.treeParent)?.typeName === 'Measurements';
      const caption = nestedPart && !state.names?.[node.id] ? node.label.split(' · ')[0] : node.label;
      const label = el('span', 'pfe-layer-label', caption);
      label.title = `${node.label} · ${node.typeName}\n${inheritedHidden ? 'Parent is hidden\n' : ''}${node.move === 'data' ? 'Drag in data coordinates\n' : ''}Double-click to rename`;
      label.addEventListener('dblclick', (event) => {
        event.stopPropagation();
        beginRename(node.id);
      });
      row.append(label);
      if (node.props?.text === '' && ['title', 'xlabel', 'ylabel', 'zlabel'].includes(node.kind))
        row.classList.add('is-empty-text');
      if (state.edits?.[node.id] && Object.keys(state.edits[node.id]).length) {
        const dot = el('span', 'pfe-layer-edited');
        dot.title = 'Edited object';
        row.append(dot);
      }
      const actions = el('span', 'pfe-layer-actions');
      const movable = canLock(node.id);
      const lock = button(
        isLocked ? 'lock' : movable ? 'lock-open' : 'anchor',
        movable
          ? isLocked
            ? 'Unlock object'
            : node.kind === 'figure' ? 'Lock figure size' : 'Lock position'
          : fixedData(node)
            ? 'Data coordinates are fixed'
            : 'This object cannot move',
        `pfe-layer-action${isLocked ? ' is-on' : ''}${!movable ? ' is-fixed' : ''}`,
        () => emit('onLock', actionIds(node.id, canLock))
      );
      lock.tabIndex = row.tabIndex;
      lock.disabled = !movable;
      actions.append(lock);
      if (canShow(node.id)) {
        const eye = button(
          isVisible ? 'eye' : 'eye-off',
          isVisible ? 'Hide object' : 'Show object',
          `pfe-layer-action${!isVisible ? ' is-on' : ''}`,
          () => emit('onVisible', actionIds(node.id, canShow), !visible(node.id))
        );
        eye.tabIndex = row.tabIndex;
        actions.append(eye);
      }
      row.append(actions);
      row.addEventListener('click', (event) => clickRow(node.id, event));
      row.addEventListener('focus', () => {
        focusedId = node.id;
      });
      row.addEventListener('contextmenu', (event) => {
        event.preventDefault();
        if (!state.selection.includes(node.id)) select([node.id]);
        emit('onContext', event, [...state.selection]);
      });
      if (patchRows) rowElements.get(node.id).replaceWith(row);
      else list.append(row);
      rowElements.set(node.id, row);
      if (node.kind === 'ylabel' && !query && callbacks.onSurfaceLabel) {
        const parent = tree.native.get(node.parent);
        if (parent?.props?.surface && !parent.props.native3D) {
          const text = state.edits?.[parent.id]?.zLabel ?? parent.props.zLabel;
          const caption = 'Z label' + (text ? ' · ' + text : '');
          const z = button('type', caption, 'pfe-surface-label', () => emit('onSurfaceLabel', parent.id));
          z.style.setProperty('--depth', Math.min(node.depth, 10));
          z.append(el('span', 'pfe-layer-label', caption));
          list.append(z);
        }
      }
    }
    if (mounted) spacer(mounted.below);
    if (patchRows) refreshSelection();
    // Keyboard users can still enter the tree after scrolling the focused
    // row out of the mounted window.
    if (mounted && !rowElements.has(focusedId || state.selection[0] || rows[0]?.id))
      rowElements.get(visibleRows[0]?.id)?.setAttribute('tabindex', '0');
    list.scrollTop = top;
    if (activeId && rowElements.has(activeId)) rowElements.get(activeId).focus({ preventScroll: true });
    renderContext();
  }
  function refreshSelection() {
    const selected = new Set(state.selection),
      selectedMembers = new Set(
        expandIds(
          state.selection.filter((id) => tree.groups.has(id)),
          tree.groups,
          tree.native
        )
      );
    const focus = rowElements.has(focusedId)
      ? focusedId
      : rowElements.has(state.selection[0]) ? state.selection[0] : rows[mounted?.start || 0]?.id;
    for (const [id, row] of rowElements) {
      if (
        row.tabIndex === (id === focus ? 0 : -1) &&
        row.classList.contains('is-selected') === selected.has(id) &&
        row.classList.contains('is-group-member') === (!selected.has(id) && selectedMembers.has(id))
      ) continue;
      row.classList.toggle('is-selected', selected.has(id));
      row.classList.toggle('is-group-member', !selected.has(id) && selectedMembers.has(id));
      row.setAttribute('aria-selected', selected.has(id));
      row.tabIndex = id === focus ? 0 : -1;
      for (const action of row.querySelectorAll?.('.pfe-layer-action') || []) action.tabIndex = row.tabIndex;
    }
  }
  function render() {
    if (destroyed) return;
    count.textContent = String(tree.native.size ? tree.native.size - (tree.native.has('fig') ? 1 : 0) : 0);
    groupButton.disabled = state.selection.length < 2;
    openView.hidden = !state.canWindow || !callbacks.onWindow;
    ungroupButton.disabled = !state.selection.some(
      (id) => tree.groups.has(id) || tree.native.get(id)?.legendParts?.length
    );
    summary.textContent = state.selection.length ? `${state.selection.length} selected` : '';
    hint.hidden = !!state.selection.length && !state.selection.some((id) =>
      memberIds(id).some((k) => tree.native.has(k) && fixedData(tree.native.get(k)))
    );
    renderTree();
  }
  function setState(patch) {
    if (destroyed) return;
    const old = state;
    const replacement =
      patch.fresh === true ||
      (Object.hasOwn(patch, 'documentId') && patch.documentId !== old.documentId) ||
      (Object.hasOwn(patch, 'scene') && patch.scene === null);
    if (replacement) {
      // Document-local UI state must not leak through stable artist IDs.
      press = null;
      rename = null;
      expanded = new Set();
      seen = new Set();
      focusedId = null;
      anchorId = null;
      query = '';
      search.value = '';
      rendered = null;
      rowElements = new Map();
      list.scrollTop = 0;
    }
    state = { ...state, ...patch };
    if (
      replacement ||
      state.scene !== old.scene ||
      state.groups !== old.groups ||
      state.names !== old.names
    ) {
      tree = buildLayerTree(state.scene, state.scene ? state.groups : [], state.names, patch.nodeIndex);
      for (const node of tree.nodes.values()) {
        if (!seen.has(node.id) && node.children.length) {
          if (['figure', 'axes', 'panel', 'inset', 'group', 'colorbar'].includes(node.kind))
            expanded.add(node.id);
          seen.add(node.id);
        }
      }
      for (const id of expanded) if (!tree.nodes.has(id)) expanded.delete(id);
      for (const id of seen) if (!tree.nodes.has(id)) seen.delete(id);
    }
    if (replacement || state.selection !== old.selection) {
      for (const id of state.selection) {
        let parent = tree.nodes.get(id)?.treeParent;
        while (parent) {
          expanded.add(parent);
          parent = tree.nodes.get(parent)?.treeParent;
        }
      }
    }
    if (focusedId && !tree.nodes.has(focusedId)) focusedId = null;
    if (anchorId && !tree.nodes.has(anchorId)) anchorId = null;
    render();
    // Canvas selection should reveal the row without stealing input focus.
    const target = state.selection.at(-1);
    if (target && (replacement || target !== old.selection.at(-1))) {
      revealRow(target);
      const row = rowElements.get(target);
      if (row && list.clientHeight) {
        const area = list.getBoundingClientRect();
        const rect = row.getBoundingClientRect();
        if (rect.top < area.top) list.scrollTop += rect.top - area.top;
        else if (rect.bottom > area.bottom) list.scrollTop += rect.bottom - area.bottom;
      }
    }
  }
  search.addEventListener('input', () => {
    query = search.value;
    renderTree();
  });
  search.addEventListener('keydown', (event) => {
    event.stopPropagation();
    if (event.key === 'Escape') {
      search.value = '';
      query = '';
      renderTree();
      search.blur();
      event.preventDefault();
    }
  });
  list.addEventListener('keydown', (event) => {
    if (event.target?.closest?.('input,button')) return;
    const id = focusedId || state.selection[0] || rows[0]?.id,
      index = rows.findIndex((row) => row.id === id),
      node = tree.nodes.get(id);
    if (!node) return;
    if (state.selection.includes(id) && event.key.startsWith('Arrow') && callbacks.onNudge?.(event)) return;
    let next = null;
    if (event.key === 'ArrowDown') next = rows[Math.min(rows.length - 1, index + 1)]?.id;
    else if (event.key === 'ArrowUp') next = rows[Math.max(0, index - 1)]?.id;
    else if (event.key === 'Home') next = rows[0]?.id;
    else if (event.key === 'End') next = rows.at(-1)?.id;
    else if (event.key === 'ArrowRight') {
      if (node.children.length && !expanded.has(id)) toggleExpanded(id);
      else next = node.children[0];
    } else if (event.key === 'ArrowLeft') {
      if (node.children.length && expanded.has(id)) toggleExpanded(id);
      else next = node.treeParent;
    } else if (event.key === 'Enter') {
      if (node.kind === 'group') drill(id);
      else select([id]);
    } else if (event.key === 'F2') beginRename(id);
    else if (event.code === 'Space') {
      select(
        state.selection.includes(id)
          ? state.selection.filter((child) => child !== id)
          : [...state.selection, id]
      );
    } else return;
    event.preventDefault();
    event.stopPropagation();
    if (next) {
      if (!(event.ctrlKey || event.metaKey)) clickRow(next, event);
      focusRow(next);
    }
  });
  render();
  return {
    setState,
    reset() {
      setState({ fresh: true });
    },
    destroy() {
      destroyed = true;
      owner?.removeEventListener('pointerup', releaseRow, true);
      owner?.removeEventListener('pointercancel', releaseRow, true);
      owner?.removeEventListener('blur', releaseRow);
      observeSize?.disconnect();
      host.replaceChildren();
      host.classList.remove('pfe-layers');
    },
  };
}
