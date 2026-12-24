import {
  clamp,
  rect,
  union,
  contains,
  intersects,
  hitDistance,
  pointIndex,
  normalizeGroups,
  expandIds,
  groupBounds,
  movableNodes,
  movePatch,
  resizePatch,
  resizeBox,
  prepareSnap,
  snapMove,
  alignmentPlan,
  distributionDeltas,
  owningPanel,
  resolveDataPanel,
  dataGestureEnd,
  meaningfulDataGesture,
} from './geometry.js';

const SVG = 'http://www.w3.org/2000/svg';
const TEXT_KINDS = new Set([
  'text',
  'note',
  'annotation',
  'title',
  'xlabel',
  'ylabel',
  'zlabel',
  'pointlabel',
]);
const DRAW_TOOLS = new Set(['segment', 'arrow', 'rect', 'ellipse']);
const DATA_TOOLS = new Set([
  'rangeX',
  'rangeY',
  'rangeXY',
  'rangePan',
  'vline',
  'hline',
  'vspan',
  'hspan',
  'pointlabel',
  'scalebar',
  'inset',
]);
const DATA_CLICK_TOOLS = new Set(['vline', 'hline', 'pointlabel', 'scalebar']);
const DATA_LABELS = {
  rangeX: 'Set X limits',
  rangeY: 'Set Y limits',
  rangeXY: 'Set XY limits',
  rangePan: 'Pan data',
  vline: 'Vertical guide',
  hline: 'Horizontal guide',
  vspan: 'X band',
  hspan: 'Y band',
  pointlabel: 'Point annotation',
  scalebar: 'Scale bar',
  inset: 'Inset',
};
let viewportSequence = 0;
// Matches the .pfe-vp-snap.is-entering animation in viewport.css.
const SNAP_FADE_MS = 140;
const HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];
const CURSORS = {
  nw: 'nwse-resize',
  se: 'nwse-resize',
  ne: 'nesw-resize',
  sw: 'nesw-resize',
  n: 'ns-resize',
  s: 'ns-resize',
  e: 'ew-resize',
  w: 'ew-resize',
};
const isInput = (target) => target?.closest?.('input,textarea,select,[contenteditable="true"]');
const svg = (name, attributes = {}) => {
  const element = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  return element;
};
const finite = (value) => Number.isFinite(Number(value));

export function createViewport(host, callbacks = {}) {
  const document = host.ownerDocument || globalThis.document;
  const owner = document.defaultView || window;
  const scheduler = owner === window ? globalThis : owner;
  host.classList.add('pfe-viewport');
  host.tabIndex = host.tabIndex < 0 ? 0 : host.tabIndex;
  host.setAttribute('role', 'region');
  host.setAttribute('aria-label', 'Canvas. Middle-drag or Space-drag to pan, wheel to zoom.');
  const paper = document.createElement('div');
  paper.className = 'pfe-vp-paper';
  const image = document.createElement('img');
  image.className = 'pfe-vp-image';
  image.alt = 'Current Matplotlib figure';
  image.draggable = false;
  paper.append(image);
  const ghostLayer = document.createElement('div');
  ghostLayer.className = 'pfe-vp-ghosts';
  const overlay = svg('svg', { class: 'pfe-vp-overlay', 'aria-hidden': 'true' });
  const dataClipId = `pfe-data-clip-${++viewportSequence}`;
  const dataTip = document.createElement('div');
  dataTip.className = 'pfe-vp-data-tip';
  dataTip.hidden = true;
  dataTip.setAttribute('aria-hidden', 'true');
  const empty = document.createElement('div');
  empty.className = 'pfe-vp-empty';
  empty.textContent = 'Open a figure to begin';
  host.append(paper, ghostLayer, overlay, empty, dataTip);

  let state = {
    scene: null,
    selection: [],
    groups: [],
    drill: null,
    tool: 'select',
    snap: true,
    locked: [],
  };
  let nodes = new Map(),
    groups = new Map(),
    groupParents = new Map();
  let indexedNodes, hitRows = [], dataPanels = [], children = new Map(), filterPoints;
  let width = Math.max(1, host.clientWidth),
    height = Math.max(1, host.clientHeight);
  let view = { zoom: 1, x: 0, y: 0, fit: true };
  let gesture = null,
    hover = null,
    space = false,
    pointerInside = false;
  let dataHover = null;
  let samplePending = false;
  let pickSerial = 0, lastPick = null;
  let frame = 0,
    destroyed = false,
    editor = null,
    awaitingScene = false,
    previews = new Map(),
    guides = [];
  // The alignment last drawn on each axis, so redraws do not restart its fade.
  let shownSnaps = [];
  let lastImage = null,
    imageReady = false,
    ghostRecords = [],
    mask = null;
  const cleanup = [];
  let detailTimer, detailJob, detailImage, detailRevision = 0;
  // Keep just the two most recent decoded crops of this exact scene.
  // A large monitor can exhaust the pixel budget with one crop.
  const details = [];
  function showDetail(img) {
    if (img === detailImage) return;
    detailImage?.remove();
    detailImage = img;
    if (img) paper.append(img);
  }
  function clearDetail() {
    if (!callbacks.onDetail) return;
    detailRevision++;
    owner.clearTimeout(detailTimer);
    showDetail(null);
    for (const tile of details) owner.URL.revokeObjectURL(tile.img.src);
    details.length = 0;
  }
  function coversDetail({ box: [a, b, u, v], resolution }, visible, target) {
    const [x, y, w, h] = visible;
    return a <= x + 1e-9 && b <= y + 1e-9 && a + u >= x + w - 1e-9 &&
      b + v >= y + h - 1e-9 && resolution >= target - 1;
  }
  function reuseDetail(visible, target) {
    const i = details.findIndex(tile => coversDetail(tile, visible, target));
    if (i < 0) return false;
    if (i) details.unshift(details.splice(i, 1)[0]);
    showDetail(details[0].img);
    return true;
  }
  function queueDetail(attempt = 0) {
    if (!callbacks.onDetail) return;
    const version = ++detailRevision;
    owner.clearTimeout(detailTimer);
    if (!state.scene?.image || state.scene.preview || gesture || awaitingScene || destroyed) return;
    const ratio = Math.min(3, owner.devicePixelRatio || 1);
    if (view.zoom * ratio <= 1.04) return showDetail(null);
    const [sw, sh] = scale();
    const crop = pad => {
      const left = Math.max(0, -view.x - pad), top = Math.max(0, -view.y - pad);
      return [left / sw, top / sh, (Math.min(sw, width - view.x + pad) - left) / sw,
        (Math.min(sh, height - view.y + pad) - top) / sh];
    };
    const visible = crop(0), target = sw * ratio;
    if (visible[2] * sw < 2 || visible[3] * sh < 2) return showDetail(null);
    if (reuseDetail(visible, target)) return;
    // The previous crop moves with the paper until its replacement has
    // decoded. Overscan also covers small pans without another Agg render.
    const box = crop(80);
    detailTimer = owner.setTimeout(async () => {
      const detailId = owner.crypto?.randomUUID?.();
      if (detailJob && (!detailId || coversDetail(detailJob, visible, target)))
        await detailJob.promise;
      if (version !== detailRevision || gesture || destroyed || reuseDetail(visible, target)) return;
      const job = { detailId, box, resolution: Math.ceil(target * 1.2) };
      const supersedes = detailJob?.detailId;
      detailJob = job;
      job.promise = loadDetail(box, job.resolution, state.scene, version, attempt, { detailId, supersedes });
      await job.promise;
      if (detailJob === job) detailJob = null;
    }, 76 * 2 ** Math.min(attempt, 4));
  }
  async function loadDetail(box, resolution, scene, version, attempt, request) {
    let url;
    try {
      const blob = await callbacks.onDetail(box, resolution, scene, request);
      if (state.scene !== scene || destroyed || blob === false) return;
      if (!blob || blob.size === 0) {
        // A busy worker can yield several times. Back off without stalling
        // for many seconds once it is ready. Failed draws are not retried.
        if (attempt < 7 && version === detailRevision && !gesture) queueDetail(attempt + 1);
        return;
      }
      const img = document.createElement('img');
      img.className = 'pfe-vp-detail';
      img.alt = '';
      img.draggable = false;
      img.src = url = owner.URL.createObjectURL(blob);
      await img.decode();
      if (state.scene !== scene || destroyed || (version !== detailRevision && detailImage)) return;
      for (const [i, prop] of ['left', 'top', 'width', 'height'].entries())
        img.style[prop] = box[i] * 100 + '%';
      const pixels = img.naturalWidth * img.naturalHeight;
      // The server caps high-DPI crops. An identical request cannot
      // improve a capped tile, even if its physical pixel ratio is lower.
      details.unshift({ img, box, pixels, resolution });
      if (version === detailRevision && !gesture) showDetail(img);
      while (details.length > 2 || (details.length > 1 && details[0].pixels + details[1].pixels > 12000000)) {
        const old = details.pop();
        if (old.img === detailImage) showDetail(null);
        owner.URL.revokeObjectURL(old.img.src);
      }
      url = null;
    } catch {
      // The base frame remains usable after a canceled or unsupported detail draw.
    } finally {
      if (url) owner.URL.revokeObjectURL(url);
    }
  }
  const listen = (target, name, handler, options) => {
    target.addEventListener(name, handler, options);
    cleanup.push(() => target.removeEventListener(name, handler, options));
  };
  const emit = (name, ...args) => callbacks[name]?.(...args);
  const sceneSize = () => [Number(state.scene?.width) || 1, Number(state.scene?.height) || 1];
  const scale = () => sceneSize().map((value) => value * view.zoom);
  const screenPoint = (p) => {
    const s = scale();
    return [view.x + p[0] * s[0], view.y + p[1] * s[1]];
  };
  const figurePoint = (p) => {
    const s = scale();
    return [(p[0] - view.x) / s[0], (p[1] - view.y) / s[1]];
  };
  const localPoint = (event) => {
    const b = host.getBoundingClientRect();
    return [event.clientX - b.left, event.clientY - b.top];
  };
  const isLocked = (id) => state.locked?.includes(id) || nodes.get(id)?.locked;
  let alignmentPreview = null;
  const lockedWithin = (id) => isLocked(id) || expandIds([id], groups, nodes).some(isLocked);
  const getBox = (id) => {
    if (groups.has(id))
      return union(
        expandIds([id], groups, nodes)
          .filter((child) => isVisible(nodes.get(child)))
          .map(getBox)
      );
    const node = nodes.get(id);
    const box = previews.get(id) || node?.box;
    if (!node?.clipBox || !box) return box;
    const [x, y, w, h] = rect(box),
      [u, v, p, q] = rect(node.clipBox);
    if (!intersects(box, node.clipBox)) return null;
    return [
      Math.max(x, u),
      Math.max(y, v),
      Math.min(x + w, u + p) - Math.max(x, u),
      Math.min(y + h, v + q) - Math.max(y, v),
    ];
  };
  const selectionBounds = () => union(state.selection.map(getBox));
  const activeNodes = (ids) =>
    movableNodes(ids, groups, nodes).filter(
      (node) =>
        isVisible(node) &&
        !isLocked(node.id) &&
        !ids.some(
          (id) => groups.has(id) && lockedWithin(id) && expandIds([id], groups, nodes).includes(node.id)
        )
    );
  const layoutEligible = (id) => {
    const moving = activeNodes([id]);
    return moving.length && moving.every((node) => node.move !== 'data');
  };
  const nativeMove = (node, dx, dy) => movePatch(node, dx, dy, nodes.get(node.parent)?.box);
  const nativeResize = (node, before, after) => resizePatch(node, before, after, nodes.get(node.parent)?.box);
  const requestDraw = () => {
    if (!frame && !destroyed) frame = scheduler.requestAnimationFrame(draw);
  };
  const notifyView = () => {
    dataHover = null;
    emit('onView', { zoom: view.zoom, fit: view.fit });
    queueDetail();
  };
  function toolCursor() {
    if (gesture?.type === 'pan') return 'panning';
    if (space || state.tool === 'pan') return 'pan';
    if (state.tool === 'camera') return 'camera';
    if (state.tool === 'note') return 'text';
    return DRAW_TOOLS.has(state.tool) || DATA_TOOLS.has(state.tool) ? 'draw' : 'locked';
  }

  function setSelection(ids) {
    const next = [...new Set(ids)].filter((id) => nodes.has(id) || groups.has(id));
    state = { ...state, selection: next };
    emit('onSelect', next);
    requestDraw();
  }
  function updateMaps(nodeIndex) {
    // Preview images and selection changes normally share the same geometry.
    // Keep scale-independent bounds so panning needs no new spatial index.
    if (indexedNodes !== state.scene?.nodes) {
      indexedNodes = state.scene?.nodes;
      nodes = nodeIndex ?? new Map();
      children = new Map();
      hitRows = [];
      dataPanels = [];
      for (const node of indexedNodes || []) {
        if (!nodeIndex) nodes.set(node.id, node);
        if (node.parent) {
          if (!children.has(node.parent)) children.set(node.parent, []);
          children.get(node.parent).push(node.id);
        }
        if (node.kind === 'axes' || node.kind === 'inset') dataPanels.push(node);
        if (!node.box || node.kind === 'figure') continue;
        const [x, y, w, h] = rect(node.box);
        const marker = node.kind === 'scatter'
          ? Math.sqrt(Math.max(0, Number(node.props?.size) || 0))
          : node.props?.marker && node.props.marker !== 'none' ? Number(node.props.markersize) || 0 : 0;
        hitRows.push({ node, x, y, right: x + w, bottom: y + h, marker,
          stroke: Math.max(marker, Number(node.props?.linewidth) || 0) });
      }
      filterPoints = pointIndex(hitRows);
    }
    groups = normalizeGroups(state.groups);
    groupParents = new Map();
    for (const group of groups.values()) for (const id of group.children) groupParents.set(id, group.id);
  }
  const dataPanelAt = point => resolveDataPanel(point, state.selection, groups, nodes, dataPanels);
  function descendants(id, result = new Set()) {
    for (const child of children.get(id) || []) {
      if (result.has(child)) continue;
      result.add(child);
      descendants(child, result);
    }
    return result;
  }
  function promote(id) {
    let result = id,
      parent = groupParents.get(result),
      seen = new Set();
    while (parent && parent !== state.drill && !seen.has(parent)) {
      seen.add(parent);
      result = parent;
      parent = groupParents.get(result);
    }
    if (state.drill && parent !== state.drill && result !== state.drill) return null;
    return result === state.drill ? null : result;
  }
  function isVisible(node) {
    const seen = new Set();
    while (node && !seen.has(node.id)) {
      if (node.props?.visible === false) return false;
      seen.add(node.id);
      node = nodes.get(node.parent);
    }
    return true;
  }
  function insetROI() {
    if (state.tool !== 'select' || state.selection.length !== 1 || editor || space || awaitingScene)
      return null;
    if (gesture && gesture.type !== 'insetROI') return null;
    const node = nodes.get(state.selection[0]),
      parent = nodes.get(node?.parent);
    if (
      node?.kind !== 'inset' ||
      !['axes', 'inset'].includes(parent?.kind) ||
      node.props?.showBox === false ||
      !isVisible(node) ||
      !isVisible(parent) ||
      isLocked(node.id) ||
      isLocked(parent.id)
    )
      return null;
    const source = node.roiBox,
      panel = parent.box;
    if (
      !Array.isArray(source) ||
      source.length !== 4 ||
      !source.every(Number.isFinite) ||
      !Array.isArray(panel) ||
      panel.length !== 4 ||
      !panel.every(Number.isFinite) ||
      source[2] <= 0 ||
      source[3] <= 0 ||
      panel[2] <= 0 ||
      panel[3] <= 0
    )
      return null;
    // Do not send pathological transformed coordinates to SVG, even when a
    // source ROI was far outside the current axes limits (e.g. logarithms).
    if (
      source.some((value) => Math.abs(value) > 100) ||
      source[2] > panel[2] * 100 ||
      source[3] > panel[3] * 100 ||
      !intersects(source, panel)
    )
      return null;
    const s = scale(),
      minimum = [6 / s[0], 6 / s[1]],
      epsilon = 1e-10;
    const contained =
      source[0] >= panel[0] - epsilon &&
      source[1] >= panel[1] - epsilon &&
      source[0] + source[2] <= panel[0] + panel[2] + epsilon &&
      source[1] + source[3] <= panel[1] + panel[3] + epsilon;
    return {
      node,
      parent,
      box: [...source],
      panel: [...panel],
      minimum,
      editable: contained && source[2] >= minimum[0] && source[3] >= minimum[1],
    };
  }
  function roiAfter(g, world) {
    const [x, y, w, h] = g.before,
      [px, py, pw, ph] = g.panelBox;
    const dx = world[0] - g.startFigure[0],
      dy = world[1] - g.startFigure[1];
    if (g.action === 'move') return [clamp(x + dx, px, px + pw - w), clamp(y + dy, py, py + ph - h), w, h];
    let left = x,
      top = y,
      right = x + w,
      bottom = y + h;
    if (g.action.includes('w')) left = clamp(x + dx, px, right - g.minimum[0]);
    if (g.action.includes('e')) right = clamp(right + dx, left + g.minimum[0], px + pw);
    if (g.action.includes('n')) top = clamp(y + dy, py, bottom - g.minimum[1]);
    if (g.action.includes('s')) bottom = clamp(bottom + dy, top + g.minimum[1], py + ph);
    return [left, top, right - left, bottom - top];
  }
  const isPanel = (node) => ['axes', 'colorbar', 'inset', 'panel'].includes(node?.kind);
  const isText = (node) => TEXT_KINDS.has(node?.kind) || ['legend', 'ticks'].includes(node?.kind);
  function selectable(node) {
    if (!node?.box || node.kind === 'figure' || !isVisible(node)) return false;
    if (TEXT_KINDS.has(node.kind) && node.props?.text === '') return false;
    if (state.selectKind === 'labels')
      return (
        TEXT_KINDS.has(node.kind) && /^\s*(?:\([a-z0-9]{1,3}\)|[a-z]\.?\s*$)/i.test(node.props?.text || '')
      );
    if (state.selectKind === 'text') return isText(node);
    if (state.selectKind === 'panels') return isPanel(node);
    return true;
  }
  function hitAt(point) {
    if (!state.scene) return null;
    const s = scale(), fig = nodes.get('fig')?.props;
    const halfPoint = (Number(fig?.width) > 0
      ? (s[0] * 25.4) / (Number(fig.width) * 72)
      : ((Number(fig?.dpi) || 100) / 72) * view.zoom) / 2;
    let best = null;
    const skip = filterPoints?.(point, s, halfPoint);
    for (let i = 0; i < hitRows.length; ++i) {
      if (skip?.[i]) continue;
      const row = hitRows[i];
      const tolerance = Math.max(5, row.stroke * halfPoint + 3);
      const px = tolerance / s[0], py = tolerance / s[1];
      if (point[0] < row.x - px || point[0] > row.right + px ||
          point[1] < row.y - py || point[1] > row.bottom + py) continue;
      const node = row.node;
      if (!selectable(node)) continue;
      if (
        node.kind === 'ticks' &&
        node.labelBoxes?.length &&
        !node.labelBoxes.some((b) => contains(b, point, [2 / s[0], 2 / s[1]]))
      )
        continue;
      const markerRadius = row.marker * halfPoint;
      let distance = hitDistance(node, point, s, tolerance);
      if (
        !Number.isFinite(distance) &&
        TEXT_KINDS.has(node.kind) &&
        contains(node.box, point, [3 / s[0], 3 / s[1]])
      )
        distance = 3;
      if (!Number.isFinite(distance)) continue;
      const id = promote(node.id);
      if (!id) continue;
      const b = rect(node.box),
        area = b[2] * b[3];
      // A hand-drawn key can be a marker placed directly on a separate stroke.
      const markerHit = node.kind === 'line' && node.move === 'offset' &&
        node.props.linestyle === 'none' && markerRadius > 0 && distance <= markerRadius + 1;
      const priority =
        TEXT_KINDS.has(node.kind) || node.kind === 'legend' || node.kind === 'ticks'
          ? 4
          : markerHit ? 3.75
          : node.move === 'data' && ['vline', 'hline'].includes(node.kind)
            ? 3.5
            : (node._markerPairs?.length ?? node.paths?.length) || node.points?.length
              ? 3
              : node.kind === 'axes' || node.kind === 'colorbar' || node.kind === 'inset'
                ? 1
                : 2;
      if (!best || priority > best.priority ||
          (priority === best.priority && (distance < best.distance ||
            (distance === best.distance && area < best.area))))
        best = { id, distance, area, priority };
    }
    return best?.id || null;
  }
  function eligibleIds() {
    return [
      ...new Set(
        [...nodes.keys()]
          .filter((id) => selectable(nodes.get(id)))
          .map(promote)
          .filter(Boolean)
      ),
    ];
  }
  function marqueeIds(g) {
    const box = rect([
      g.startFigure[0],
      g.startFigure[1],
      g.currentFigure[0] - g.startFigure[0],
      g.currentFigure[1] - g.startFigure[1],
    ]);
    const crosses = g.currentFigure[0] < g.startFigure[0];
    const matches = eligibleIds().filter((id) => {
      const node = nodes.get(id),
        b = getBox(id);
      if (!b || (b[2] === 0 && b[3] === 0)) return false;
      const center = [b[0] + b[2] / 2, b[1] + b[3] / 2];
      // A narrow sweep over labels must not select the underlying axes/image.
      if (isPanel(node) || groups.has(id)) return contains(box, center);
      if (node.kind === 'ticks' && node.labelBoxes?.length)
        return node.labelBoxes.some((t) => contains(box, [t[0] + t[2] / 2, t[1] + t[3] / 2]));
      if (isText(node)) return crosses ? intersects(box, b) : contains(box, center);
      if (node.move && node.move !== 'data') return crosses ? intersects(box, b) : contains(box, center);
      return false;
    });
    // Linked text stays in the selection. movableNodes moves it only once.
    return [...new Set([...g.initialSelection, ...matches])];
  }
  function selectedAncestor(id) {
    const seen = new Set();
    while (id && !seen.has(id)) {
      seen.add(id);
      const promoted = promote(id);
      if (state.selection.includes(promoted)) return promoted;
      if (state.selection.includes(id)) return id;
      id = nodes.get(id)?.parent;
    }
    return null;
  }
  function canResize() {
    if (!state.selection.length || state.selection.some(lockedWithin)) return false;
    const moving = activeNodes(state.selection);
    if (!moving.length) return false;
    if (state.selection.length === 1 && !groups.has(state.selection[0])) return !!moving[0].resize;
    // Text scales with a group; fixed data artists must remain inside their axes.
    const expanded = expandIds(state.selection, groups, nodes);
    return expanded.every((id) => {
      const node = nodes.get(id);
      if (node.resize || (TEXT_KINDS.has(node.kind) && node.move && finite(node.props?.size))) return true;
      let parent = node.parent,
        seen = new Set();
      while (parent && !seen.has(parent)) {
        seen.add(parent);
        if (moving.some((n) => n.id === parent && n.resize)) return true;
        parent = nodes.get(parent)?.parent;
      }
      return false;
    });
  }

  function drawRect(box, className, attributes = {}) {
    if (!box) return null;
    const [x, y, w, h] = rect(box),
      [sx, sy] = screenPoint([x, y]),
      s = scale();
    const element = svg('rect', {
      x: sx,
      y: sy,
      width: Math.max(0, w * s[0]),
      height: Math.max(0, h * s[1]),
      class: className,
      ...attributes,
    });
    overlay.append(element);
    return element;
  }
  // Only the current two axes can produce guides. Reuse their SVG even when
  // the main selection overlay is rebuilt or the closest target changes.
  const snapLayers = [];
  function snapLayer(axis, kind) {
    const previous = snapLayers[axis];
    if (previous?.kind === kind) return previous;
    const group = svg('g');
    const path = svg('path', { class: 'pfe-vp-snap-marks' });
    const item = { kind, group, path };
    if (kind === 'align') {
      item.halo = svg('line', { class: 'pfe-vp-guide-halo' });
      item.line = svg('line', { class: 'pfe-vp-guide' });
      group.append(item.halo, item.line, path);
    } else {
      group.append(path);
      item.badges = [0, 1].map(() => {
        const badge = svg('g');
        const rect = svg('rect', { y: -8, height: 16, rx: 4 });
        const text = svg('text', { y: 3.5, 'text-anchor': 'middle' });
        badge.append(rect, text);
        group.append(badge);
        return { badge, rect, text };
      });
    }
    snapLayers[axis] = item;
    return item;
  }
  function drawAlignment(guide, layer, sizes) {
    const cross = 1 - guide.axis;
    let { from, to } = guide;
    if (gesture?.type === 'resize') {
      from = Math.min(from, gesture.after[cross]);
      to = Math.max(to, gesture.after[cross] + gesture.after[cross + 2]);
    }
    const vertical = guide.axis === 0;
    const origin = vertical ? view.y : view.x;
    const length = sizes[cross];
    const a = origin + length * from, b = origin + length * to;
    const reach = Math.max(48, (200 - (b - a)) / 2);
    const start = Math.max(a - reach, Math.min(a, origin));
    const end = Math.min(b + reach, Math.max(b, origin + length));
    const at = (vertical ? view.x : view.y) + sizes[guide.axis] * guide.value;
    // The red crosses identify the actual aligned extents, not the extended ends.
    const mark = pos => vertical
      ? 'M' + (at - 3) + ' ' + (pos - 3) + 'l6 6m0 -6l-6 6'
      : 'M' + (pos - 3) + ' ' + (at - 3) + 'l6 6m0 -6l-6 6';
    layer.path.setAttribute('d', b - a < 10 ? mark((a+b)/2) : mark(a) + mark(b));
    for (const line of [layer.halo, layer.line]) {
      line.setAttribute('x1', vertical ? at : start);
      line.setAttribute('x2', vertical ? at : end);
      line.setAttribute('y1', vertical ? start : at);
      line.setAttribute('y2', vertical ? end : at);
    }
  }
  function drawSpacing(guide, layer, sizes) {
    const vertical = guide.axis === 1;
    const at = (vertical ? view.x : view.y) + sizes[1-guide.axis] * guide.value;
    const label = String(Math.round(guide.gap * sizes[guide.axis]));
    const badgeWidth = label.length * 7 + 10;
    let path = '';
    guide.spans.forEach(([a,b], i) => {
      const start = (vertical ? view.y : view.x) + a * sizes[guide.axis];
      const end = (vertical ? view.y : view.x) + b * sizes[guide.axis];
      path += vertical
        ? 'M'+at+' '+start+'V'+end+'M'+(at-3)+' '+start+'h6M'+(at-3)+' '+end+'h6'
        : 'M'+start+' '+at+'H'+end+'M'+start+' '+(at-3)+'v6M'+end+' '+(at-3)+'v6';
      const { badge, rect, text } = layer.badges[i];
      const fits = end - start >= (vertical ? 24 : badgeWidth + 8);
      badge.setAttribute('display', fits ? 'inline' : 'none');
      if (!fits) return;
      const center = (start + end) / 2;
      const x = vertical ? at : center;
      const y = vertical ? center : at;
      badge.setAttribute('transform', 'translate(' + clamp(x, badgeWidth/2, width-badgeWidth/2) +
        ' ' + clamp(y, 8, height-8) + ')');
      rect.setAttribute('x', -badgeWidth / 2);
      rect.setAttribute('width', badgeWidth);
      if (text.textContent !== label) text.textContent = label;
    });
    layer.path.setAttribute('d', path);
  }
  function drawSnapGuides() {
    if (!guides.length) {
      shownSnaps.length = 0;
      return;
    }
    const now = owner.performance?.now() ?? Date.now(), sizes = scale(), shown = [];
    for (const guide of guides) {
      const { axis, kind } = guide;
      const v = kind === 'gap' ? guide.spans[0][0] : guide.value;
      const w = kind === 'gap' ? guide.spans[1][1] : v;
      const previous = shownSnaps[axis];
      const same = previous?.kind === kind && Math.abs(v-previous.v) < 1e-6 && Math.abs(w-previous.w) < 1e-6;
      const since = same ? previous.since : now;
      shown[axis] = { kind, v, w, since };
      const layer = snapLayer(axis, kind), group = layer.group;
      const entering = now - since < SNAP_FADE_MS;
      group.setAttribute('class', entering ? 'pfe-vp-snap is-entering' : 'pfe-vp-snap');
      if (entering) group.style.animationDelay = '-' + (now - since) + 'ms';
      else group.style.animationDelay = '';
      if (kind === 'align') drawAlignment(guide, layer, sizes);
      else drawSpacing(guide, layer, sizes);
      // Paint the distance badges last so a perpendicular guide cannot cover the number.
      if (kind === 'align') overlay.append(group);
    }
    for (const guide of guides)
      if (guide.kind === 'gap') overlay.append(snapLayers[guide.axis].group);
    shownSnaps = shown;
  }
  function drawGuide(guide, layer = overlay) {
    const a = screenPoint(guide.axis === 0 ? [guide.value, guide.from] : [guide.from, guide.value]);
    const b = screenPoint(guide.axis === 0 ? [guide.value, guide.to] : [guide.to, guide.value]);
    layer.append(
      svg('line', {
        x1: a[0] - (guide.axis ? 8 : 0),
        y1: a[1] - (guide.axis ? 0 : 8),
        x2: b[0] + (guide.axis ? 8 : 0),
        y2: b[1] + (guide.axis ? 0 : 8),
        class: 'pfe-vp-guide',
      })
    );
  }
  function draw() {
    frame = 0;
    const [iw, ih] = sceneSize();
    paper.hidden = !state.scene;
    empty.hidden = !!state.scene;
    paper.style.width = `${iw}px`;
    paper.style.height = `${ih}px`;
    paper.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.zoom})`;
    overlay.replaceChildren();
    dataTip.hidden = true;
    if (!state.scene) return;
    if (hover && !state.selection.includes(hover) && !gesture && state.tool === 'select' && !editor)
      drawRect(getBox(hover), 'pfe-vp-hover');
    for (const id of state.selection) {
      let className = 'pfe-vp-selection';
      if (groups.has(id)) className += ' is-group';
      if (lockedWithin(id) || !activeNodes([id]).length) className += ' is-locked';
      drawRect(getBox(id), className);
    }
    const bounds = selectionBounds();
    if (state.selection.length > 1) drawRect(bounds, 'pfe-vp-selection');
    drawInsetROI();
    if (
      bounds &&
      canResize() &&
      !editor &&
      !DATA_TOOLS.has(state.tool) &&
      (!gesture || gesture.type === 'resize')
    ) {
      const [x, y, w, h] = rect(bounds),
        points = [
          [x, y],
          [x + w / 2, y],
          [x + w, y],
          [x + w, y + h / 2],
          [x + w, y + h],
          [x + w / 2, y + h],
          [x, y + h],
          [x, y + h / 2],
        ];
      const sizes = scale(),
        slim = w * sizes[0] < 34 || h * sizes[1] < 34;
      const textOnly = activeNodes(state.selection).every((n) => TEXT_KINDS.has(n.kind));
      points.forEach((point, index) => {
        const p = screenPoint(point),
          handle = HANDLES[index];
        // A line of panel tags can be only 14 px tall. Opposing edge hit
        // areas otherwise cover the entire draggable center of the selection.
        if ((slim || textOnly) && handle.length === 1) return;
        if (slim || textOnly) {
          p[0] += handle.includes('w') ? -5 : 5;
          p[1] += handle.includes('n') ? -5 : 5;
        }
        const hit = svg('rect', {
          x: p[0] - 7,
          y: p[1] - 7,
          width: 14,
          height: 14,
          class: 'pfe-vp-handle-hit',
          'data-handle': handle,
        });
        hit.style.cursor = CURSORS[handle];
        overlay.append(hit);
        const visible = svg('rect', {
          x: Math.round(p[0]) - 3.5,
          y: Math.round(p[1]) - 3.5,
          width: 7,
          height: 7,
          rx: 0.3,
          class: 'pfe-vp-handle',
          'data-handle': handle,
        });
        visible.style.cursor = CURSORS[handle];
        overlay.append(visible);
      });
    }
    if (gesture?.type === 'marquee' && gesture.moved) {
      const ids = marqueeIds(gesture);
      for (const id of ids) drawRect(getBox(id), 'pfe-marquee-candidate');
      if (ids.length) {
        const [x, y] = screenPoint(gesture.currentFigure);
        dataTip.textContent = ids.length + ' selected';
        dataTip.style.left = Math.max(4, Math.min(width - 105, x + 10)) + 'px';
        dataTip.style.top = Math.max(4, Math.min(height - 32, y + 10)) + 'px';
        dataTip.hidden = false;
      }
    }
    if (gesture?.type === 'marquee')
      drawRect(
        [
          gesture.startFigure[0],
          gesture.startFigure[1],
          gesture.currentFigure[0] - gesture.startFigure[0],
          gesture.currentFigure[1] - gesture.startFigure[1],
        ],
        `pfe-vp-marquee${gesture.currentFigure[0] < gesture.startFigure[0] ? ' is-crossing' : ''}`
      );
    if (gesture?.type === 'draw') drawNewElement(gesture);
    if (gesture?.type === 'data' || gesture?.type === 'dataMove') drawDataGesture(gesture);
    else if (dataHover && DATA_TOOLS.has(state.tool) && !space && !gesture) {
      if (dataHover.snapSample && !samplePending && !('sample' in dataHover))
        previewSample(dataHover);
      drawDataGesture({
        tool: state.tool,
        panel: dataHover.panel,
        startFigure: dataHover.point,
        currentFigure: dataHover.point,
        snapSample: dataHover.snapSample,
        sample: dataHover.sample,
        hovering: true,
      });
    }
    drawSnapGuides();
    if (alignmentPreview && !gesture) {
      for (const box of alignmentPreview.moved) drawRect(box, 'pfe-align-preview');
      drawRect(alignmentPreview.target, 'pfe-align-target');
      drawGuide(alignmentPreview.guide);
    }
    updateGhostPositions();
  }
  function drawInsetROI() {
    const roi = insetROI();
    if (!roi) return;
    const box = gesture?.type === 'insetROI' ? gesture.after : roi.box;
    const [px, py, pw, ph] = roi.panel,
      right = Math.min(box[0] + box[2], px + pw),
      bottom = Math.min(box[1] + box[3], py + ph);
    const visible = [
      Math.max(px, box[0]),
      Math.max(py, box[1]),
      right - Math.max(px, box[0]),
      bottom - Math.max(py, box[1]),
    ];
    drawRect(visible, `pfe-vp-roi-outline${gesture?.type === 'insetROI' ? ' is-editing' : ''}`, {
      'data-roi-id': roi.node.id,
    });
    if (!roi.editable) return;
    const [x, y, w, h] = box,
      s = scale(),
      controls = svg('g', { class: 'pfe-vp-roi-controls', 'data-roi-id': roi.node.id });
    overlay.append(controls);
    const hit = drawRect(box, 'pfe-vp-roi-border', { 'data-roi-action': 'move', 'data-roi-id': roi.node.id });
    controls.append(hit);
    const p = screenPoint([x, y]),
      tabWidth = Math.min(30, w * s[0]),
      tabHeight = Math.min(15, h * s[1]);
    const tab = svg('g', { class: 'pfe-vp-roi-grab', 'data-roi-action': 'move', 'data-roi-id': roi.node.id });
    tab.append(
      svg('rect', {
        x: p[0] + (w * s[0]) / 2 - tabWidth / 2,
        y: p[1],
        width: tabWidth,
        height: tabHeight,
        rx: 2,
      })
    );
    if (tabWidth >= 24 && tabHeight >= 12) {
      const text = svg('text', { x: p[0] + (w * s[0]) / 2, y: p[1] + 10.5, 'text-anchor': 'middle' });
      text.textContent = 'ROI';
      tab.append(text);
    }
    const title = svg('title');
    title.textContent = 'Move the source region or drag a corner to resize';
    tab.append(title);
    controls.append(tab);
    for (const [handle, point] of [
      ['nw', [x, y]],
      ['ne', [x + w, y]],
      ['se', [x + w, y + h]],
      ['sw', [x, y + h]],
    ]) {
      const q = screenPoint(point),
        area = svg('rect', {
          x: q[0] - 9,
          y: q[1] - 9,
          width: 18,
          height: 18,
          class: 'pfe-vp-roi-handle-hit',
          'data-roi-action': handle,
          'data-roi-id': roi.node.id,
        });
      area.style.cursor = CURSORS[handle];
      controls.append(area);
      const dot = svg('rect', {
        x: Math.round(q[0]) - 3.5,
        y: Math.round(q[1]) - 3.5,
        width: 7,
        height: 7,
        rx: 0.5,
        class: 'pfe-vp-roi-handle',
        'data-roi-action': handle,
        'data-roi-id': roi.node.id,
      });
      dot.style.cursor = CURSORS[handle];
      controls.append(dot);
    }
  }
  // One read-only query at a time. A completed query wakes only the latest hover.
  async function previewSample(target) {
    samplePending = true;
    try {
      target.sample = await emit('onSamplePreview', target.panel, target.point, state.scene);
    } catch {
      // A tab switch or redraw can invalidate the frame while the worker is busy.
      target.sample = undefined;
    } finally {
      samplePending = false;
      if (!destroyed && dataHover?.snapSample) requestDraw();
    }
  }
  function sampleModifier(pressed) {
    if (state.tool !== 'pointlabel' || !dataHover || dataHover.snapSample === pressed) return;
    dataHover = { panel: dataHover.panel, point: dataHover.point, snapSample: pressed };
    requestDraw();
  }
  function drawDataGesture(g) {
    const panel = nodes.get(g.panel);
    if (!panel?.box) return;
    const box = rect(panel.box),
      a = g.startFigure,
      b = g.currentFigure || a,
      s = scale();
    const p = screenPoint([box[0], box[1]]),
      q = screenPoint([box[0] + box[2], box[1] + box[3]]);
    const defs = svg('defs'),
      clip = svg('clipPath', { id: dataClipId, clipPathUnits: 'userSpaceOnUse' });
    clip.append(svg('rect', { x: p[0], y: p[1], width: q[0] - p[0], height: q[1] - p[1] }));
    defs.append(clip);
    overlay.append(defs);
    const layer = svg('g', { 'clip-path': `url(#${dataClipId})`, class: 'pfe-vp-data-preview' });
    overlay.append(layer);
    drawRect(box, 'pfe-vp-data-panel');
    const line = (u, v, className = 'pfe-vp-data-crosshair') => {
      const c = screenPoint(u),
        d = screenPoint(v);
      layer.append(svg('line', { x1: c[0], y1: c[1], x2: d[0], y2: d[1], class: className }));
    };
    const band = (region) => {
      const element = drawRect(region, 'pfe-vp-data-band');
      layer.append(element);
    };
    const tool = g.tool;
    if (g.type === 'dataMove') {
      const moved = previews.get(g.node.id);
      if (moved) band(moved);
      line(a, b, 'pfe-vp-data-motion');
    } else if (['rangeX', 'vspan'].includes(tool) && !g.hovering)
      band([Math.min(a[0], b[0]), box[1], Math.abs(b[0] - a[0]), box[3]]);
    else if (['rangeY', 'hspan'].includes(tool) && !g.hovering)
      band([box[0], Math.min(a[1], b[1]), box[2], Math.abs(b[1] - a[1])]);
    else if (['rangeXY', 'inset'].includes(tool) && !g.hovering)
      band([Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])]);
    else if (tool === 'rangePan' && !g.hovering) {
      line(a, b, 'pfe-vp-data-motion');
      const start = screenPoint(a);
      layer.append(svg('circle', { cx: start[0], cy: start[1], r: 3, class: 'pfe-vp-data-origin' }));
    }
    const snapping = tool === 'pointlabel' && g.snapSample;
    const sample = snapping && g.sample;
    const guidePoint = sample ? sample.point : DATA_CLICK_TOOLS.has(tool) ? a : b;
    if (!['hline', 'rangeY', 'hspan'].includes(tool))
      line(
        [guidePoint[0], box[1]],
        [guidePoint[0], box[1] + box[3]],
        tool === 'vline' ? 'pfe-vp-data-reference' : undefined
      );
    if (!['vline', 'rangeX', 'vspan'].includes(tool))
      line(
        [box[0], guidePoint[1]],
        [box[0] + box[2], guidePoint[1]],
        tool === 'hline' ? 'pfe-vp-data-reference' : undefined
      );
    if (sample) {
      const [cx, cy] = screenPoint(sample.point);
      // Draw outside the panel clip so markers on a boundary still have a full ring.
      overlay.append(
        svg('circle', { cx, cy, r: 7, class: 'pfe-vp-sample-halo' }),
        svg('circle', { cx, cy, r: 7, class: 'pfe-vp-sample-ring' })
      );
    } else if (tool === 'pointlabel' && !snapping) {
      const c = screenPoint(a);
      layer.append(svg('circle', { cx: c[0], cy: c[1], r: 3.5, class: 'pfe-vp-data-origin' }));
    }
    if (tool === 'scalebar') {
      const c = [a[0] + box[2] * 0.18, a[1]];
      line(a, c, 'pfe-vp-data-reference');
      for (const k of [a, c]) line([k[0], k[1] - 4 / s[1]], [k[0], k[1] + 4 / s[1]], 'pfe-vp-data-reference');
    }
    const current = screenPoint(sample ? sample.point : b);
    const title = snapping ? 'Shift' : g.type === 'dataMove' ? 'Move guide' : DATA_LABELS[tool];
    const details = snapping
      ? sample ? [sample.label, sample.text].filter(Boolean).join('  ')
        : g.sample === null ? 'No visible samples' : 'Nearest sample'
      : emit('onDataReadout', panel, g);
    dataTip.classList.toggle?.('is-snapped', !!sample);
    dataTip.textContent =
      title +
      ' · ' +
      (details ||
        (panel.name || 'Panel') +
          (g.hovering ? (DATA_CLICK_TOOLS.has(tool) ? ' · Click' : ' · Drag') : ' · Esc to cancel'));
    dataTip.hidden = false;
    dataTip.style.left = `${clamp(current[0] + 14, 8, Math.max(8, width - 250))}px`;
    dataTip.style.top = `${clamp(current[1] + 18, 8, Math.max(8, height - 38))}px`;
  }
  function drawNewElement(g) {
    const a = screenPoint(g.startFigure),
      b = screenPoint(g.currentFigure);
    if (g.tool === 'segment' || g.tool === 'arrow') {
      overlay.append(svg('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], class: 'pfe-vp-drawing' }));
      if (g.tool === 'arrow') {
        const angle = Math.atan2(b[1] - a[1], b[0] - a[0]);
        const p1 = [b[0] - 9 * Math.cos(angle - 0.45), b[1] - 9 * Math.sin(angle - 0.45)],
          p2 = [b[0] - 9 * Math.cos(angle + 0.45), b[1] - 9 * Math.sin(angle + 0.45)];
        overlay.append(
          svg('path', {
            d: `M${p1[0]},${p1[1]} L${b[0]},${b[1]} L${p2[0]},${p2[1]}`,
            class: 'pfe-vp-drawing',
            fill: 'none',
          })
        );
      }
    } else if (g.tool === 'ellipse')
      overlay.append(
        svg('ellipse', {
          cx: (a[0] + b[0]) / 2,
          cy: (a[1] + b[1]) / 2,
          rx: Math.abs(a[0] - b[0]) / 2,
          ry: Math.abs(a[1] - b[1]) / 2,
          class: 'pfe-vp-drawing',
        })
      );
    else
      drawRect(
        [
          g.startFigure[0],
          g.startFigure[1],
          g.currentFigure[0] - g.startFigure[0],
          g.currentFigure[1] - g.startFigure[1],
        ],
        'pfe-vp-drawing'
      );
  }
  function fit(notify = true) {
    if (!state.scene) return;
    const [iw, ih] = sceneSize(),
      padding = Math.min(48, Math.max(20, Math.min(width, height) * 0.075));
    view.zoom = clamp(Math.min((width - padding * 2) / iw, (height - padding * 2) / ih), 0.03, 16);
    view.x = (width - iw * view.zoom) / 2;
    view.y = (height - ih * view.zoom) / 2;
    view.fit = true;
    if (notify) notifyView();
    requestDraw();
  }
  function zoomTo(value, anchor = [width / 2, height / 2]) {
    if (!state.scene || (gesture && gesture.type !== 'pan')) return;
    const at = figurePoint(anchor),
      s = sceneSize();
    view.zoom = clamp(value, 0.03, 16);
    view.x = anchor[0] - at[0] * s[0] * view.zoom;
    view.y = anchor[1] - at[1] * s[1] * view.zoom;
    view.fit = false;
    notifyView();
    requestDraw();
  }
  function resize() {
    const oldWidth = width,
      oldHeight = height;
    if (!host.clientWidth || !host.clientHeight) return;
    width = Math.max(1, host.clientWidth);
    height = Math.max(1, host.clientHeight);
    if (view.fit) fit();
    else {
      view.x += (width - oldWidth) / 2;
      view.y += (height - oldHeight) / 2;
      queueDetail();
      requestDraw();
    }
  }
  function clearGhosts() {
    ghostLayer.replaceChildren();
    ghostRecords = [];
    if (mask) {
      mask.remove();
      mask = null;
      image.style.visibility = '';
    }
  }
  async function nativeLayers(moving, activeGesture) {
    // Until the isolated Agg layers arrive, the local crop follows the cursor.
    // When ready, composite transparent artists locally with no per-frame RPC.
    if (!callbacks.onLayers || !activeGesture || moving.length > 24) return;
    // A drag can outlive the frame these layers were separated from.
    const source = state.scene;
    const stale = () => gesture !== activeGesture || state.scene !== source || destroyed;
    try {
      const result = await callbacks.onLayers(moving.map((n) => n.id));
      if (stale() || !result?.background || !result.layers?.length) return;
      const decode = async (src) => {
        const img = document.createElement('img');
        img.src = src;
        img.draggable = false;
        img.alt = '';
        await img.decode();
        return img;
      };
      const [background, ...bitmaps] = await Promise.all([
        decode(result.background),
        ...result.layers.map((layer) => decode(layer.image)),
      ]);
      if (stale()) return;
      clearGhosts();
      showDetail(null);
      mask = background;
      mask.className = 'pfe-vp-mask';
      paper.append(mask);
      image.style.visibility = 'hidden';
      result.layers.forEach((layer, index) => {
        const canvas = bitmaps[index],
          node = nodes.get(layer.id);
        canvas.className = 'pfe-vp-ghost is-native';
        ghostLayer.append(canvas);
        ghostRecords.push({ canvas, node, box: layer.box });
      });
      updateGhostPositions();
    } catch {
      /* A custom artist may not support separate drawing. The full render is authoritative. */
    }
  }
  function visualBox(node) {
    const boxes = [node.box];
    if (isPanel(node)) {
      for (const id of descendants(node.id))
        if (nodes.get(id)?.props?.visible !== false) boxes.push(getBox(id));
    }
    return union(boxes);
  }
  function createGhosts(moving) {
    clearGhosts();
    if (!imageReady) return;
    const activeGesture = gesture;
    // Separating layers redraws the full background. On very dense plots
    // let the local raster follow the pointer and reserve Agg for the commit.
    if (callbacks.onLayers && activeGesture && !activeGesture.continuation && nodes.size < 2000) {
      const source = state.scene;
      const request = () => {
        if (gesture === activeGesture && state.scene === source) nativeLayers(moving, activeGesture);
      };
      // A quick multi-panel gesture can finish before a native background
      // arrives. Keep its commit ahead of any unnecessary layer requests.
      if (moving.length > 1 || state.scene.nodes.length >= 100) scheduler.setTimeout(request, 160);
      else scheduler.requestAnimationFrame(request);
    }
    const [iw, ih] = sceneSize();
    for (const node of moving) {
      const box = visualBox(node);
      if (!box || box[2] <= 0 || box[3] <= 0) continue;
      const pad = 2 / Math.max(iw, ih),
        x = Math.max(0, box[0] - pad),
        y = Math.max(0, box[1] - pad);
      const right = Math.min(1, box[0] + box[2] + pad),
        bottom = Math.min(1, box[1] + box[3] + pad);
      if (right <= x || bottom <= y) continue;
      const canvas = document.createElement('canvas');
      canvas.className = 'pfe-vp-ghost';
      // Prefer a decoded high-DPI crop when it contains the whole object.
      // Bound the temporary raster independently of the figure zoom.
      const tile = moving.length === 1 && details.find(({ img, box: [a, b, w, h] }) =>
        img === detailImage && a <= x && b <= y && a + w >= right && b + h >= bottom);
      const [a, b, w, h] = tile ? tile.box : [0, 0, 1, 1];
      const sx = tile ? tile.img.naturalWidth / w : iw;
      const sy = tile ? tile.img.naturalHeight / h : ih;
      const cw = (right - x) * sx, ch = (bottom - y) * sy;
      const factor = Math.min(1, Math.sqrt(4000000 / (cw * ch)));
      canvas.width = Math.max(1, Math.ceil(cw * factor));
      canvas.height = Math.max(1, Math.ceil(ch * factor));
      const context = canvas.getContext('2d');
      if (!context) continue;
      context.drawImage(
        tile ? tile.img : image,
        (x - a) * sx,
        (y - b) * sy,
        cw,
        ch,
        0,
        0,
        canvas.width,
        canvas.height
      );
      ghostLayer.append(canvas);
      ghostRecords.push({ canvas, node, box: [x, y, right - x, bottom - y] });
    }
  }
  function updateGhostPositions() {
    const s = scale();
    for (const record of ghostRecords) {
      const before = rect(record.node.box),
        after = previews.get(record.node.id) || before;
      const sx = before[2] ? after[2] / before[2] : 1,
        sy = before[3] ? after[3] / before[3] : 1;
      const x = after[0] + (record.box[0] - before[0]) * sx,
        y = after[1] + (record.box[1] - before[1]) * sy,
        p = screenPoint([x, y]);
      record.canvas.style.left = `${p[0]}px`;
      record.canvas.style.top = `${p[1]}px`;
      record.canvas.style.width = `${record.box[2] * s[0] * sx}px`;
      record.canvas.style.height = `${record.box[3] * s[1] * sy}px`;
    }
  }
  function snapCandidates(ids) {
    const excluded = new Set(expandIds(ids, groups, nodes));
    // Child artist geometry follows an axes move and cannot snap to its old location.
    for (const id of [...excluded]) descendants(id, excluded);
    // A group competes as one snap candidate. Its internal edges would
    // otherwise pull the moving group away from the intended outer edge.
    const grouped = [];
    for (const [id] of groups) {
      if (groupParents.has(id) && groupParents.get(id) !== state.drill) continue;
      const children = expandIds([id], groups, nodes);
      if (id === state.drill || children.some((child) => excluded.has(child))) continue;
      const box = getBox(id);
      if (!box) continue;
      grouped.push({ id, box });
      children.forEach((child) => excluded.add(child));
    }
    const result = [...nodes.values()]
      .filter(
        (node) => !excluded.has(node.id) && node.id !== 'fig' && node.box && node.move && isVisible(node)
      )
      .map((node) => ({ id: node.id, box: node.box }));
    result.unshift(...grouped);
    result.push({ id: '__page', box: [0, 0, 1, 1] });
    return prepareSnap(result);
  }
  function setMovePreview(g, delta) {
    previews = new Map();
    for (const node of g.moving) {
      const b = rect(node.box);
      const dx = node.moveAxis === 'y' ? 0 : delta[0],
        dy = node.moveAxis === 'x' ? 0 : delta[1];
      previews.set(node.id, [b[0] + dx, b[1] + dy, b[2], b[3]]);
    }
    // Outline all selected children, including implicit artist descendants.
    for (const id of expandIds(g.ids, groups, nodes)) {
      if (previews.has(id)) continue;
      const b = nodes.get(id)?.box;
      if (b) previews.set(id, [b[0] + delta[0], b[1] + delta[1], b[2], b[3]]);
    }
    g.delta = delta;
  }
  function capture(event, data) {
    // Keep the current raster under a click, pan or local drag ghost.
    // A native drag mask or a new scene replaces it when ready.
    if (callbacks.onDetail) {
      detailRevision++;
      owner.clearTimeout(detailTimer);
    }
    gesture = { pointerId: event.pointerId, startScreen: localPoint(event), moved: false, ...data };
    try {
      host.setPointerCapture(event.pointerId);
    } catch {
      /* Synthetic pointer events have no active pointer. */
    }
    event.preventDefault();
    requestDraw();
  }
  function pointerDown(event) {
    if (!state.scene || isInput(event.target)) return;
    pickSerial++;
    const middle = event.button === 1 || (event.buttons & 4) !== 0;
    if (middle) {
      // Take precedence over object selection, handles, drawing tools and orbit.
      event.preventDefault();
      event.stopPropagation();
      if (gesture?.middle) return;
      if (gesture) cancel();
    } else if (gesture || event.button !== 0) return;
    host.focus({ preventScroll: true });
    const p = localPoint(event),
      world = figurePoint(p);
    if (middle || space || state.tool === 'pan') {
      hover = dataHover = null;
      capture(event, { type: 'pan', middle, initialView: { ...view } });
      host.dataset.cursor = 'panning';
      if (gesture.middle) emit('onPanHold', true);
      return;
    }
    if (awaitingScene) {
      // Continue dragging the same selection immediately from its last
      // requested positions while Python finishes the preceding frame.
      const before = selectionBounds();
      const moving = activeNodes(state.selection);
      if (state.tool === 'select' && !event.shiftKey && !event.ctrlKey && !event.metaKey &&
          before && contains(before, world) && moving.length &&
          moving.every(n => n.move !== 'data' && previews.has(n.id))) {
        capture(event, {
          type: 'move',
          continuation: true,
          ids: [...state.selection],
          moving: moving.map(n => ({
            ...n, box: previews.get(n.id), props: { ...n.props, ...state.edits?.[n.id] },
          })),
          startFigure: world, before, delta: [0, 0], candidates: snapCandidates(state.selection),
        });
        return;
      }
      emit('onStatus', 'Updating figure');
      return;
    }
    const roiControl = event.target.closest?.('[data-roi-action]'),
      roi = roiControl ? insetROI() : null;
    if (roi?.editable && roiControl.dataset.roiId === roi.node.id) {
      const action = roiControl.dataset.roiAction;
      if (['move', 'nw', 'ne', 'se', 'sw'].includes(action)) {
        capture(event, {
          type: 'insetROI',
          id: roi.node.id,
          panel: roi.parent.id,
          action,
          startFigure: world,
          before: roi.box,
          after: roi.box,
          panelBox: roi.panel,
          minimum: roi.minimum,
        });
        hover = null;
        host.dataset.cursor = action === 'move' ? 'panning' : `roi-${action}`;
        return;
      }
    }
    if (DATA_TOOLS.has(state.tool)) {
      const panel = dataPanelAt(world);
      if (!panel) {
        emit('onStatus', 'Start inside a data panel');
        event.preventDefault();
        return;
      }
      const sample = dataHover?.panel === panel.id && dataHover.point.every((v, i) => v === world[i])
        ? dataHover.sample : undefined;
      dataHover = null;
      capture(event, {
        type: 'data',
        sample,
        tool: state.tool,
        panel: panel.id,
        startFigure: world,
        currentFigure: world,
        snapSample: !!event.shiftKey,
        useSelection: state.tool.startsWith('range') && !!(event.ctrlKey || event.metaKey),
      });
      host.dataset.cursor = state.tool === 'rangePan' ? 'panning' : 'draw';
      return;
    }
    if (state.tool === 'note') {
      if (contains([0, 0, 1, 1], world))
        emit('onCreate', 'note', {
          x: world[0],
          y: world[1],
          text: 'Text',
          size: 12,
          color: '#182331',
          ha: 'left',
          va: 'top',
        });
      event.preventDefault();
      return;
    }
    if (DRAW_TOOLS.has(state.tool)) {
      if (contains([0, 0, 1, 1], world))
        capture(event, {
          type: 'draw',
          tool: state.tool,
          startFigure: world,
          currentFigure: world,
        });
      return;
    }
    if (event.ctrlKey || event.metaKey) {
      capture(event, {
        type: 'marquee',
        startFigure: world,
        currentFigure: world,
        initialSelection: event.shiftKey ? [...state.selection] : [],
        toggle: hitAt(world),
      });
      return;
    }
    const handle = event.target.closest?.('[data-handle]')?.dataset.handle;
    if (handle && canResize()) {
      const moving = activeNodes(state.selection);
      capture(event, {
        type: 'resize',
        handle,
        ids: [...state.selection],
        moving,
        startFigure: world,
        before: selectionBounds(),
        after: selectionBounds(),
        candidates: snapCandidates(state.selection),
      });
      createGhosts(moving);
      return;
    }
    const foreground = hitAt(world);
    const precise = callbacks.onPick3D && !event.altKey && !state.drill &&
      (!state.selectKind || state.selectKind === 'all') && !groups.has(foreground);
    if (precise && state.tool === 'select' && !isText(nodes.get(foreground))) {
      const inset = [...nodes.values()].reverse().find(n =>
        n.kind === 'inset' && isVisible(n) && contains(n.box,world));
      const parent = nodes.get(nodes.get(foreground)?.parent);
      const local = inset || (parent?.kind==='axes' ? parent : nodes.get(foreground));
      if (local && !local.props.native3D && !local.props.surface &&
          (inset || ['axes','scatter'].includes(nodes.get(foreground)?.kind)) &&
          [...nodes.values()].some(n=>n.kind==='scatter' && n.parent===(inset ? inset.parent : local.id)) &&
          !isLocked(local.id) && !event.shiftKey && state.selection.length<2) {
        const ids=[local.id];
        capture(event, {type:'move', pickDots:true, id:local.id, point:world,
          ids, moving:activeNodes(ids), startFigure:world, before:local.box,
          delta:[0,0], candidates:snapCandidates(ids)});
        return;
      }
    }
    if (callbacks.onOrbit && !event.altKey &&
        (state.tool === 'camera' || (!state.drill && !isText(nodes.get(foreground)) && !groups.has(foreground)))) {
      const panel = [...nodes.values()].find(
        (n) =>
          n.kind === 'axes' && isVisible(n) && (n.props.native3D || n.props.surface) && contains(n.box, world)
      );
      if (panel && !isLocked(panel.id) && (!event.shiftKey || panel.props.native3D)) {
        const pick = state.tool === 'select' && panel.props.native3D && callbacks.onPick3D &&
          (!state.selectKind || state.selectKind === 'all');
        const rotate = state.tool === 'camera' && !event.shiftKey;
        if (!rotate && !event.shiftKey) {
          const id = promote(panel.id);
          const ids = state.selection.includes(id) ? [...state.selection] : [id];
          const moving = activeNodes(ids);
          if (moving.length && moving.every(n => n.move !== 'data')) {
            capture(event, {
              type: 'move', pickPanel: true, pick, id: panel.id, point: world,
              ids, moving, startFigure: world, before: union(ids.map(getBox)),
              delta: [0, 0], candidates: snapCandidates(ids),
            });
            return;
          }
        }
        if (rotate || !pick) {
          setSelection([panel.id]);
          emit('onCamera', panel.id);
        }
        capture(event, {
          type: 'orbit',
          id: panel.id,
          pick,
          point: world,
          additive: event.shiftKey,
          rotate,
          azimuth: state.edits?.[panel.id]?.azimuth ?? panel.props.azimuth,
          elevation: state.edits?.[panel.id]?.elevation ?? panel.props.elevation,
          current: null,
        });
        if (gesture.rotate) host.dataset.cursor = 'panning';
        return;
      }
    }
    if (state.tool === 'camera') return;
    let hit = foreground;
    if (hit && event.altKey) {
      const parent = nodes.get(hit)?.parent;
      if (nodes.get(parent)?.kind === 'axes') hit = promote(parent) || hit;
    }
    const rawHit = hit;
    // Keep an established multi-selection draggable even between its glyphs.
    // A click without motion still selects the actual object underneath.
    const bounds = selectionBounds();
    if (
      !event.shiftKey &&
      !event.altKey &&
      state.selection.length > 1 &&
      bounds &&
      contains(bounds, world) &&
      !state.selection.includes(hit)
    ) {
      const moving = activeNodes(state.selection);
      if (moving.length && moving.every((n) => n.move !== 'data')) {
        capture(event, {
          type: 'move',
          clickTarget: hit,
          clearOnClick: !hit,
          ids: [...state.selection],
          moving,
          startFigure: world,
          before: bounds,
          delta: [0, 0],
          candidates: snapCandidates(state.selection),
        });
        return;
      }
    }
    const ancestor = hit && !event.shiftKey && !event.altKey ? selectedAncestor(hit) : null;
    if (ancestor) hit = ancestor;
    // Heatmaps cover their axes. A click selects the image, a drag moves
    // its movable parent. Never change individual sample coordinates.
    const imageParent = nodes.get(hit)?.kind === 'image' ? nodes.get(hit)?.parent : null;
    if (
      imageParent &&
      !event.altKey &&
      !event.shiftKey &&
      isPanel(nodes.get(imageParent)) &&
      !isLocked(imageParent) &&
      !isLocked(hit)
    )
      hit = promote(imageParent);
    if (hit) {
      let ids = [...state.selection];
      if (event.shiftKey) {
        if (ids.includes(hit)) {
          setSelection(ids.filter((id) => id !== hit));
          event.preventDefault();
          return;
        }
        ids.push(hit);
        setSelection(ids);
      } else if (!ids.includes(hit)) {
        ids = [hit];
        setSelection(ids);
      }
      const moving = activeNodes(ids);
      if (moving.length) {
        const dataNodes = moving.filter((node) => node.move === 'data');
        if (dataNodes.length) {
          if (moving.length !== 1 || expandIds(ids, groups, nodes).length !== 1) {
            emit('onStatus', 'Move one data guide at a time');
            event.preventDefault();
            return;
          }
          const node = dataNodes[0],
            panel = owningPanel(node.parent || node.props?.panel, nodes);
          if (!panel) {
            emit('onStatus', 'Cannot find the panel for this guide');
            event.preventDefault();
            return;
          }
          capture(event, {
            type: 'dataMove',
            panel: panel.id,
            node,
            tool: node.kind,
            startFigure: world,
            currentFigure: world,
            delta: [0, 0],
          });
          return;
        }
        capture(event, {
          type: 'move',
          clickTarget: !event.shiftKey && hit !== rawHit ? rawHit : null,
          ids,
          moving,
          startFigure: world,
          before: union(ids.map(getBox)),
          delta: [0, 0],
          candidates: snapCandidates(ids),
        });
      } else {
        if (lockedWithin(hit)) emit('onStatus', 'Unlock the object in Layers');
        else emit('onStatus', 'Data coordinates stay fixed. Edit the style in Properties.');
        event.preventDefault();
      }
    } else {
      if (!event.shiftKey) setSelection([]);
      capture(event, {
        type: 'marquee',
        startFigure: world,
        currentFigure: world,
        initialSelection: event.shiftKey ? [...state.selection] : [],
      });
    }
  }
  function orbitPosition(g, p) {
    return {
      azimuth:
        Math.round(10 * (((((g.azimuth + (p[0] - g.startScreen[0]) * 0.5 + 540) % 360) + 360) % 360) - 180)) /
        10,
      elevation: clamp(Math.round(10 * (g.elevation - (p[1] - g.startScreen[1]) * 0.44)) / 10, -90, 90),
    };
  }
  function pointerMove(event) {
    pointerInside = true;
    // Mouse button chords produce pointermove, not a second pointerdown.
    if ((event.buttons & 4) && !gesture?.middle && !isInput(event.target)) {
      pointerDown(event);
      return;
    }
    const p = localPoint(event),
      world = figurePoint(p);
    if (!gesture) {
      const pointerPanel = callbacks.onPointer || DATA_TOOLS.has(state.tool) ? dataPanelAt(world) : null;
      emit(
        'onPointer',
        contains([0, 0, 1, 1], world) ? { x: world[0], y: world[1], panel: pointerPanel?.id || null } : null
      );
      if (DATA_TOOLS.has(state.tool) && !space) {
        const panel = pointerPanel;
        dataHover = panel ? {
          panel: panel.id, point: world, snapSample: state.tool === 'pointlabel' && !!event.shiftKey,
        } : null;
        hover = null;
        host.dataset.cursor = panel ? (state.tool === 'rangePan' ? 'pan' : 'draw') : 'locked';
        requestDraw();
        return;
      }
      if (dataHover) {
        dataHover = null;
        requestDraw();
      }
      const roiControl = event.target.closest?.('[data-roi-action]');
      if (roiControl && insetROI()?.editable) {
        if (hover) {
          hover = null;
          requestDraw();
        }
        host.dataset.cursor =
          roiControl.dataset.roiAction === 'move' ? 'move' : `roi-${roiControl.dataset.roiAction}`;
        return;
      }
      const hit = state.tool === 'select' && !space ? hitAt(world) : null;
      if (hover !== hit) {
        hover = hit;
        requestDraw();
      }
      const movablePlot = state.tool === 'select' && nodes.get(nodes.get(hit)?.parent)?.props?.native3D &&
        !isText(nodes.get(hit)) && !isLocked(nodes.get(hit)?.parent);
      const cursor =
        space || state.tool === 'pan'
          ? 'pan'
          : DRAW_TOOLS.has(state.tool)
            ? 'draw'
            : state.tool === 'camera'
              ? 'camera'
            : state.tool === 'note'
              ? 'text'
              : movablePlot || (hit && activeNodes([hit]).length)
                ? 'move'
                : 'locked';
      if (host.dataset.cursor !== cursor) host.dataset.cursor = cursor;
      return;
    }
    const g = gesture;
    if (event.pointerId !== g.pointerId) return;
    if (g.type === 'move' || g.type === 'resize') g.last = event;
    // Releasing the wheel while another button is down sends pointermove.
    if (g.middle && event.button === 1 && !(event.buttons & 4)) return pointerUp(event);
    if (!g.moved && Math.hypot(p[0] - g.startScreen[0], p[1] - g.startScreen[1]) < 3) return;
    if (!g.moved) {
      g.moved = true;
      if (g.pickDots || g.pickPanel) setSelection(g.ids);
      if (g.type === 'move' && !(g.continuation && ghostRecords.length)) createGhosts(g.moving);
    }
    if (g.type === 'orbit') {
      if (!g.rotate) return;
      const next = orbitPosition(g, p);
      if (!g.current || g.current.azimuth !== next.azimuth || g.current.elevation !== next.elevation) {
        g.current = next;
        emit('onOrbit', g.id, next, true);
      }
      event.preventDefault();
      return;
    } else if (g.type === 'insetROI') {
      g.after = roiAfter(g, world);
    } else if (g.type === 'data') {
      const panel = nodes.get(g.panel);
      g.currentFigure = dataGestureEnd(g.tool, g.startFigure, world, panel.box, scale(), event.shiftKey);
      g.snapSample = !!event.shiftKey;
    } else if (g.type === 'dataMove') {
      const axis = g.node.moveAxis || (g.node.kind === 'vline' || g.node.kind === 'vspan' ? 'x' : 'y');
      g.currentFigure = [
        axis === 'y' ? g.startFigure[0] : world[0],
        axis === 'x' ? g.startFigure[1] : world[1],
      ];
      g.delta = [g.currentFigure[0] - g.startFigure[0], g.currentFigure[1] - g.startFigure[1]];
      const box = rect(g.node.box);
      previews = new Map([[g.node.id, [box[0] + g.delta[0], box[1] + g.delta[1], box[2], box[3]]]]);
    } else if (g.type === 'pan') {
      view.x = g.initialView.x + p[0] - g.startScreen[0];
      view.y = g.initialView.y + p[1] - g.startScreen[1];
      view.fit = false;
    } else if (g.type === 'marquee') g.currentFigure = world;
    else if (g.type === 'draw') {
      let current = [...world];
      if (event.shiftKey) {
        const s = scale(),
          dx = (world[0] - g.startFigure[0]) * s[0],
          dy = (world[1] - g.startFigure[1]) * s[1];
        if (g.tool === 'arrow' || g.tool === 'segment') {
          const angle = (Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * Math.PI) / 4,
            length = Math.hypot(dx, dy);
          current = [
            g.startFigure[0] + (Math.cos(angle) * length) / s[0],
            g.startFigure[1] + (Math.sin(angle) * length) / s[1],
          ];
        } else {
          const side = Math.max(Math.abs(dx), Math.abs(dy));
          current = [
            g.startFigure[0] + (Math.sign(dx || 1) * side) / s[0],
            g.startFigure[1] + (Math.sign(dy || 1) * side) / s[1],
          ];
        }
      }
      g.currentFigure = current;
    } else if (g.type === 'move') {
      let delta = [world[0] - g.startFigure[0], world[1] - g.startFigure[1]];
      if (event.shiftKey) {
        const s = scale();
        if (Math.abs(delta[0] * s[0]) >= Math.abs(delta[1] * s[1])) delta[1] = 0;
        else delta[0] = 0;
      }
      guides = [];
      if (state.snap && !event.altKey) {
        const proposed = [g.before[0] + delta[0], g.before[1] + delta[1], g.before[2], g.before[3]],
          snapped = snapMove(proposed, g.candidates, scale());
        if (!event.shiftKey || delta[0] !== 0) delta[0] += snapped.delta[0];
        if (!event.shiftKey || delta[1] !== 0) delta[1] += snapped.delta[1];
        guides = snapped.guides.filter((guide) => !event.shiftKey || delta[guide.axis] !== 0);
      }
      if (g.moving.every((n) => n.moveAxis === 'x')) {
        delta[1] = 0;
        guides = guides.filter((x) => x.axis === 0);
      }
      if (g.moving.every((n) => n.moveAxis === 'y')) {
        delta[0] = 0;
        guides = guides.filter((x) => x.axis === 1);
      }
      setMovePreview(g, delta);
    } else if (g.type === 'resize') {
      const constrain =
        event.shiftKey ||
        g.moving.some((node) => node.kind === 'panel' || (!node.resize && TEXT_KINDS.has(node.kind)));
      let after = resizeBox(
        g.before,
        g.handle,
        [world[0] - g.startFigure[0], world[1] - g.startFigure[1]],
        constrain,
        false,
        scale().map((s) => 5 / s)
      );
      guides = [];
      if (state.snap && !event.altKey && !constrain) {
        const edge = [
          g.handle.includes('w') ? after[0] : after[0] + after[2],
          g.handle.includes('n') ? after[1] : after[1] + after[3],
        ];
        const snapped = snapMove([edge[0], edge[1], 0, 0], g.candidates, scale());
        const correction = [
          /[ew]/.test(g.handle) ? snapped.delta[0] : 0,
          /[ns]/.test(g.handle) ? snapped.delta[1] : 0,
        ];
        after = resizeBox(
          after,
          g.handle,
          correction,
          false,
          false,
          scale().map((s) => 5 / s)
        );
        guides = snapped.guides.filter((guide) => correction[guide.axis] !== 0);
      }
      g.after = after;
      previews = new Map();
      const sx = g.before[2] ? after[2] / g.before[2] : 1,
        sy = g.before[3] ? after[3] / g.before[3] : 1;
      for (const id of expandIds(g.ids, groups, nodes)) {
        const b = rect(nodes.get(id).box);
        previews.set(id, [
          after[0] + (b[0] - g.before[0]) * sx,
          after[1] + (b[1] - g.before[1]) * sy,
          b[2] * sx,
          b[3] * sy,
        ]);
      }
    }
    requestDraw();
    event.preventDefault();
  }
  function releasePointer(g) {
    try {
      if (host.hasPointerCapture(g.pointerId)) host.releasePointerCapture(g.pointerId);
    } catch {
      /* Detached host. */
    }
    if (g.middle) emit('onPanHold', false);
  }
  function commitPatches(patches, label) {
    const clean = Object.fromEntries(
      Object.entries(patches).filter(
        ([, values]) => values && Object.values(values).some((value) => value !== undefined)
      )
    );
    if (!Object.keys(clean).length) {
      previews.clear();
      clearGhosts();
      requestDraw();
      return;
    }
    // Arrow keys and alignment commands have no drag gesture to create their
    // previews. Move the selected artwork locally on the next animation frame.
    if (!ghostRecords.length && previews.size && state.scene.nodes.length >= 100) {
      const moving = Object.keys(clean).filter(id => previews.has(id)).map(id => nodes.get(id)).filter(Boolean);
      if (moving.length) createGhosts(moving);
    }
    awaitingScene = true;
    emit('onCommit', clean, label);
    requestDraw();
  }
  async function pickSpatial(g) {
    const serial = ++pickSerial, prior = state.scene, selected = [...state.selection];
    const s = scale();
    try {
      const response = await emit('onPick3D', g.id, g.point, s);
      if (destroyed || serial !== pickSerial || prior !== state.scene || !response ||
          state.selection.length !== selected.length || selected.some((v, i) => v !== state.selection[i])) return;
      const ids = [...new Set(response.ids.filter(id => selectable(nodes.get(id))).map(promote))];
      const repeated = !g.additive && lastPick?.scene === prior && lastPick.id === g.id &&
        Math.hypot(...g.point.map((v,i) => (v-lastPick.point[i])*s[i])) <= 3;
      const index = repeated && ids.length ? (ids.indexOf(selected[0]) + 1) % ids.length : 0;
      const id = ids[index] || g.id;
      lastPick = { scene: prior, point: g.point, id: g.id };
      setSelection(g.additive ? (selected.includes(id) ? selected.filter(k => k !== id) : [...selected,id]) : [id]);
      if (!g.pickDots) emit('onCamera', g.id);
      if (g.pickDots && id !== g.id && nodes.get(g.id)?.kind === 'inset')
        emit('onStatus', 'Linked scatter selected. Changes apply to the source and its inset.');
      if (ids.length > 1) emit('onStatus', 'Click again to cycle through overlapping objects');
    } catch (err) {
      if (serial !== pickSerial || prior !== state.scene) return;
      if (err.status === 404) {
        setSelection([hitAt(g.point) || g.id]);
        emit('onStatus','Using local selection. Open the project in a new editor for precise picking.');
      } else emit('onStatus', err.message);
    }
  }
  function pointerUp(event) {
    const g = gesture;
    if (!g || event.pointerId !== g.pointerId) return;
    if (g.type === 'insetROI') {
      const current = insetROI();
      if (!current?.editable || current.node.id !== g.id || current.parent.id !== g.panel) {
        cancel();
        event.preventDefault();
        return;
      }
      g.after = roiAfter(g, figurePoint(localPoint(event)));
      g.moved ||= Math.hypot(...localPoint(event).map((value, i) => value - g.startScreen[i])) >= 3;
    } else if (g.type === 'data') {
      g.currentFigure = dataGestureEnd(
        g.tool,
        g.startFigure,
        figurePoint(localPoint(event)),
        nodes.get(g.panel).box,
        scale(),
        event.shiftKey
      );
      g.snapSample = !!event.shiftKey;
    } else if (g.type === 'marquee') {
      g.currentFigure = figurePoint(localPoint(event));
      g.moved ||= Math.hypot(...localPoint(event).map((v, i) => v - g.startScreen[i])) >= 3;
    } else if (g.type === 'dataMove') {
      const world = figurePoint(localPoint(event)),
        axis = g.node.moveAxis || (g.node.kind === 'vline' || g.node.kind === 'vspan' ? 'x' : 'y');
      g.currentFigure = [
        axis === 'y' ? g.startFigure[0] : world[0],
        axis === 'x' ? g.startFigure[1] : world[1],
      ];
    }
    gesture = null;
    releasePointer(g);
    guides = [];
    host.dataset.cursor = toolCursor();
    if (g.type === 'orbit') {
      if (g.moved && g.current && g.rotate) emit('onOrbit', g.id, orbitPosition(g, localPoint(event)), false);
      else if (!g.moved && g.pick) pickSpatial(g);
    } else if (g.type === 'insetROI') {
      const changed = g.after.some((value, i) => Math.abs(value - g.before[i]) * scale()[i % 2] >= 0.5);
      if (g.moved && changed && g.after[2] >= g.minimum[0] - 1e-10 && g.after[3] >= g.minimum[1] - 1e-10)
        emit('onDataGesture', {
          tool: 'insetROI',
          panel: g.panel,
          id: g.id,
          start: [g.after[0], g.after[1]],
          end: [g.after[0] + g.after[2], g.after[1] + g.after[3]],
        });
    } else if (g.type === 'data') {
      const click = DATA_CLICK_TOOLS.has(g.tool),
        distance = Math.hypot(...g.currentFigure.map((value, i) => (value - g.startFigure[i]) * scale()[i]));
      if (click ? distance < 5 : meaningfulDataGesture(g.tool, g.startFigure, g.currentFigure, scale())) {
        emit('onDataGesture', {
          tool: g.tool,
          panel: g.panel,
          start: [...g.startFigure],
          end: click ? [...g.startFigure] : [...g.currentFigure],
          ...(g.tool === 'pointlabel' ? { snapSample: g.snapSample } : {}),
          ...(g.useSelection ? { useSelection: true } : {}),
        });
      }
      previews.clear();
    } else if (g.type === 'dataMove') {
      if (meaningfulDataGesture('rangePan', g.startFigure, g.currentFigure, scale()))
        emit('onDataMove', {
          panel: g.panel,
          id: g.node.id,
          start: [...g.startFigure],
          end: [...g.currentFigure],
        });
      previews.clear();
    } else if (g.type === 'pan') notifyView();
    else if ((g.pickDots || g.pickPanel) && !g.moved) {
      if (g.pickDots || g.pick) pickSpatial(g);
      else setSelection(g.ids);
    }
    else if (g.type === 'move' && g.moved) {
      const patches = Object.fromEntries(g.moving.map((node) => [node.id, nativeMove(node, ...g.delta)]));
      commitPatches(patches, 'Move');
    } else if (g.type === 'move' && !g.moved && g.clearOnClick) {
      setSelection([]);
    } else if (g.type === 'move' && g.clickTarget && !g.moved) {
      setSelection([g.clickTarget]);
    } else if (g.type === 'resize' && g.moved) {
      const patches = Object.fromEntries(
        g.moving.map((node) => [node.id, nativeResize(node, g.before, g.after)])
      );
      commitPatches(patches, 'Resize');
    } else if (g.type === 'marquee' && g.moved) {
      setSelection(marqueeIds(g));
    } else if (g.type === 'marquee' && g.toggle) {
      const found = state.selection.includes(g.toggle);
      setSelection(found ? state.selection.filter((id) => id !== g.toggle) : [...state.selection, g.toggle]);
    } else if (g.type === 'draw') {
      let [x, y] = g.startFigure,
        w = g.currentFigure[0] - x,
        h = g.currentFigure[1] - y;
      if (!g.moved) {
        const s = scale();
        w = 100 / s[0];
        h = g.tool === 'segment' || g.tool === 'arrow' ? 0 : 64 / s[1];
      }
      if (g.tool === 'rect' || g.tool === 'ellipse') [x, y, w, h] = rect([x, y, w, h]);
      emit('onCreate', g.tool, {
        x,
        y,
        w,
        h,
        color: '#182331',
        linewidth: 1.2,
        facecolor: 'none',
        alpha: 1,
      });
    }
    if (!awaitingScene) {
      previews.clear();
      clearGhosts();
      if (g.type !== 'pan') queueDetail();
    }
    requestDraw();
    event.preventDefault();
  }
  function cancel() {
    if (editor) {
      closeEditor(false);
      return true;
    }
    if (!gesture && !awaitingScene) return false;
    if (gesture) {
      const g = gesture;
      gesture = null;
      releasePointer(g);
      if (g.type === 'orbit') emit('onOrbitCancel');
      if (g.type === 'pan') {
        view = g.initialView;
        host.dataset.cursor = toolCursor();
        notifyView();
      }
      if (g.type === 'insetROI') host.dataset.cursor = 'locked';
    }
    previews.clear();
    dataHover = null;
    guides = [];
    clearGhosts();
    queueDetail();
    requestDraw();
    return true;
  }
  function closeEditor(commit) {
    if (!editor) return;
    const current = editor;
    editor = null;
    current.element.remove();
    if (commit && current.element.value !== current.original)
      emit('onText', current.id, current.element.value);
    host.focus({ preventScroll: true });
    requestDraw();
  }
  function editText(id) {
    const node = nodes.get(id);
    if (!node || !TEXT_KINDS.has(node.kind) || !('text' in (node.props || {})) || isLocked(id)) return;
    closeEditor(false);
    const element = document.createElement('textarea'),
      b = rect(node.box),
      p = screenPoint([b[0], b[1]]),
      s = scale();
    element.className = 'pfe-vp-text-editor';
    element.value = String(node.props.text ?? '');
    element.setAttribute('aria-label', 'Edit figure text');
    const dpi = Number(nodes.get('fig')?.props?.dpi) || 100;
    element.style.fontSize = `${clamp((((Number(node.props.size) || 12) * dpi) / 72) * view.zoom, 12, 80)}px`;
    element.style.fontFamily = node.props.family || 'Arial, sans-serif';
    element.style.left = `${clamp(p[0] - 5, 8, Math.max(8, width - 100))}px`;
    element.style.top = `${clamp(p[1] - 4, 8, Math.max(8, height - 50))}px`;
    element.style.width = `${Math.min(Math.max(120, b[2] * s[0] + 30), Math.max(120, width - Math.max(8, p[0]) - 12))}px`;
    element.style.height = `${Math.max(36, b[3] * s[1] + 18)}px`;
    editor = { id, element, original: element.value };
    host.append(element);
    element.focus();
    element.select();
    element.addEventListener('blur', () => {
      if (editor?.element === element) closeEditor(true);
    });
    element.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        closeEditor(false);
      } else if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        event.stopPropagation();
        closeEditor(true);
      } else event.stopPropagation();
    });
    emit('onStatus', 'Edit text · Ctrl+Enter to apply · Esc to cancel');
    requestDraw();
  }
  function doubleClick(event) {
    if (isInput(event.target) || !state.scene || gesture || state.tool !== 'select') return;
    const hit = hitAt(figurePoint(localPoint(event)));
    if (hit && nodes.get(hit)?.kind === 'panel') {
      emit('onOpenPanel', nodes.get(hit).props.sourceTab);
    } else if (hit && groups.has(hit)) {
      state = { ...state, drill: hit };
      emit('onDrill', hit);
      setSelection([]);
      hover = null;
      emit('onStatus', 'Editing group · double-click outside to exit');
    } else if (hit) editText(hit);
    else if (state.drill) {
      state = { ...state, drill: null };
      emit('onDrill', null);
      setSelection([]);
    }
    event.preventDefault();
  }
  function applyDeltas(deltas, label) {
    if (!state.scene || awaitingScene || !deltas.size) return;
    const patches = {};
    previews = new Map();
    const active = new Set(activeNodes([...deltas.keys()]).map((n) => n.id));
    for (const [id, delta] of deltas) {
      if (delta.every((v) => Math.abs(v) < 1e-10)) continue;
      for (const node of activeNodes([id])) {
        if (!active.has(node.id) || patches[node.id]) continue;
        const change = nativeMove(node, ...delta);
        if (!change) continue;
        patches[node.id] = change;
        const b = rect(node.box);
        previews.set(node.id, [b[0] + delta[0], b[1] + delta[1], b[2], b[3]]);
      }
    }
    commitPatches(patches, label);
  }
  function layoutBoxes(asGroups = true) {
    const ids = asGroups ? state.selection : expandIds(state.selection, groups, nodes);
    const members = new Set();
    for (const id of ids)
      if (groups.has(id)) expandIds([id], groups, nodes).forEach((child) => members.add(child));
    return [...new Set(ids)]
      .filter((id) => !members.has(id))
      .map((id) => ({ id, box: getBox(id) }))
      .filter((item) => item.box);
  }
  function planAlignment(mode, relative, asGroups) {
    if (typeof relative === 'boolean') relative = relative ? 'first' : 'selection';
    const boxes = layoutBoxes(asGroups);
    const result = alignmentPlan(boxes, mode, relative);
    if (!result) return null;
    for (const [id, delta] of result.deltas) {
      if (delta.every((v) => Math.abs(v) < 1e-10)) continue;
      if (!layoutEligible(id)) return null;
      // Moving only part of a group would break its internal geometry.
      if (activeNodes([id]).some((n) => n.moveAxis && Math.abs(delta[n.moveAxis === 'x' ? 1 : 0]) > 1e-10))
        return null;
    }
    return result;
  }
  function previewAlignment(mode, relative = 'selection', asGroups = true) {
    alignmentPreview = mode ? planAlignment(mode, relative, asGroups) : null;
    requestDraw();
  }
  function align(mode, relative = 'selection', asGroups = true) {
    previewAlignment(null);
    const plan = planAlignment(mode, relative, asGroups);
    if (!plan) return emit('onStatus', 'Choose movable objects or use a locked group as the reference.');
    applyDeltas(plan.deltas, 'Align objects');
  }
  function sizeTargets() {
    const items = activeNodes(state.selection).filter(
      (n) => n.resize && ['axes', 'panel', 'colorbar', 'rect', 'ellipse'].includes(n.kind)
    );
    const first = nodes.get(state.selection[0]);
    if (
      first?.resize &&
      !items.includes(first) &&
      ['axes', 'panel', 'colorbar', 'rect', 'ellipse'].includes(first.kind)
    )
      items.unshift(first);
    return items;
  }
  function matchSize(dimensions) {
    if (!state.scene || awaitingScene) return;
    const [key, ...rest] = sizeTargets();
    if (!key || !rest.length) {
      emit('onStatus', 'Select two or more panels, colorbars or shapes.');
      return;
    }
    const patches = {};
    for (const node of rest) {
      const patch = {};
      for (const dim of dimensions) {
        const value = Math.abs(key.props[dim]) * Math.sign(node.props[dim] || 1);
        if (Number.isFinite(value) && value && Math.abs(value - node.props[dim]) > 1e-8) patch[dim] = value;
      }
      if (Object.keys(patch).length) patches[node.id] = patch;
    }
    if (!Object.keys(patches).length) {
      emit('onStatus', 'Sizes already match.');
      return;
    }
    commitPatches(patches, 'Match size');
  }
  function distribute(axis, asGroups = true) {
    const boxes = layoutBoxes(asGroups).filter((item) => layoutEligible(item.id));
    if (boxes.length < 3) {
      emit('onStatus', 'Select at least three objects to distribute');
      return;
    }
    applyDeltas(distributionDeltas(boxes, axis), 'Distribute evenly');
  }
  function nudge(dx, dy) {
    if (isInput(document.activeElement) || !state.scene || gesture) return;
    const fig = nodes.get('fig')?.props || {},
      [iw, ih] = sceneSize(),
      dpi = Number(fig.dpi) || 100;
    const delta = [
      dx / (Number(fig.width) || (iw / dpi) * 25.4),
      dy / (Number(fig.height) || (ih / dpi) * 25.4),
    ];
    // A held arrow key can generate many steps before Agg has rendered one
    // frame. Accumulate from the most recent document values, not stale pixels.
    const patches = {};
    for (const node of activeNodes(state.selection.filter(layoutEligible))) {
      const current = awaitingScene ? { ...node, props: { ...node.props, ...state.edits?.[node.id] } } : node;
      const change = nativeMove(current, ...delta);
      if (!change) continue;
      patches[node.id] = change;
      const [x, y, w, h] = rect(previews.get(node.id) || node.box);
      previews.set(node.id, [
        x + (node.moveAxis === 'y' ? 0 : delta[0]),
        y + (node.moveAxis === 'x' ? 0 : delta[1]),
        w,
        h,
      ]);
    }
    if (!Object.keys(patches).length) return false;
    commitPatches(patches, 'Nudge');
    return true;
  }
  function positionInfo() {
    if (!state.scene || !state.selection.length || state.selection.some(lockedWithin)) return null;
    const moving=activeNodes(state.selection);
    if (!moving.length || moving.some(n=>n.move==='data')) return null;
    const box=union(moving.map(n=>n.box));
    const ignore=new Set(expandIds(state.selection, groups, nodes));
    const refs=[];
    for (const n of nodes.values()) {
      if (!n.box || n.kind==='figure' || !isVisible(n) || ignore.has(n.id)) continue;
      if (!n.box[2] && !n.box[3]) continue;
      let parent=n.parent, linked=false;
      while (parent && !linked) {
        linked=ignore.has(parent);
        parent=nodes.get(parent)?.parent;
      }
      if (!linked) refs.push({id:n.id, box:n.box,
        name:state.names?.[n.id] || n.props?.text || n.name || n.id});
    }
    for (const group of groups.values()) {
      if (expandIds([group.id],groups,nodes).some(k=>ignore.has(k))) continue;
      const box = getBox(group.id);
      if (box) refs.push({id:group.id,name:group.name || group.id,box});
    }
    return {box,refs, figure:nodes.get('fig').props,
      x: moving.every(n=>n.moveAxis!=='y'), y:moving.every(n=>n.moveAxis!=='x')};
  }
  function positionBy(dx,dy) {
    if (!Number.isFinite(dx) || !Number.isFinite(dy) || gesture || awaitingScene || !positionInfo()) return;
    if (Math.max(Math.abs(dx),Math.abs(dy)) < 1e-12) return;
    const patches={};
    for (const node of activeNodes(state.selection)) {
      const patch=nativeMove(node,dx,dy);
      if (patch) patches[node.id]=patch;
    }
    commitPatches(patches,'Set precise position');
  }
  // Pressing the canvas first commits an open Inspector field or label, so that
  // frame lands during the drag the same press began. Measure the drag again on
  // the new geometry. Gestures that name data positions still have to restart.
  function carryGesture(g) {
    if (g.type === 'marquee' || g.type === 'draw') return true;
    // Python applies a data pan as a displacement from the current limits.
    if (g.type === 'data') {
      const panel = nodes.get(g.panel);
      return g.tool === 'rangePan' && panel?.box && isVisible(panel) && !isLocked(panel.id) &&
        contains(panel.box, g.startFigure);
    }
    if (g.type !== 'move' && g.type !== 'resize') return false;
    const moving = activeNodes(g.ids);
    if (
      !moving.length || moving.length !== g.moving.length ||
      moving.some((n, i) => ['id', 'kind', 'parent', 'move', 'resize'].some((key) => n[key] !== g.moving[i][key]))
    )
      return false;
    if (g.continuation) return true;
    previews.clear();
    const before = union(g.ids.map(getBox));
    if (!before) return false;
    Object.assign(g, { moving, before, after: before, candidates: snapCandidates(g.ids) });
    return true;
  }
  function setState(patch) {
    if (destroyed) return;
    if ('documentId' in patch && patch.documentId !== state.documentId) dataHover = null;
    if ('documentId' in patch && patch.documentId !== state.documentId && gesture) cancel();
    const oldScene = state.scene,
      oldTool = state.tool;
    state = { ...state, ...patch };
    if (state.scene !== oldScene) {
      clearDetail();
      updateMaps(patch.nodeIndex);
      const continuing = gesture && state.scene && oldScene &&
        state.scene.width === oldScene.width && state.scene.height === oldScene.height &&
        carryGesture(gesture);
      if (
        gesture && !continuing &&
        (gesture.type !== 'pan' || !state.scene) &&
        !(gesture.type === 'orbit' && state.scene?.orbit?.panels.includes(gesture.id))
      )
        cancel();
      awaitingScene = false;
      if (!continuing) {
        previews.clear();
        clearGhosts();
      }
      dataHover = null;
      guides = [];
      if (state.scene?.image !== lastImage) {
        lastImage = state.scene?.image;
        imageReady = false;
        if (lastImage) image.src = lastImage;
        else image.removeAttribute('src');
      }
      if (!oldScene || oldScene.width !== state.scene?.width || oldScene.height !== state.scene?.height) {
        if (view.fit || !oldScene) fit();
      }
      queueDetail();
      if (continuing && gesture.last && !gesture.continuation) pointerMove(gesture.last);
    } else if ('groups' in patch) updateMaps();
    if (state.tool !== oldTool) {
      if (gesture && !gesture.middle) cancel();
      dataHover = null;
    }
    if (!gesture) host.dataset.cursor = toolCursor();
    requestDraw();
  }
  listen(image, 'load', () => {
    imageReady = true;
    // The drag image was cut from the previous frame. Cut it from this one with
    // no preview offsets applied, then return it to the pointer.
    if (gesture?.type === 'resize' || (gesture?.type === 'move' && gesture.moved && !gesture.continuation)) {
      previews.clear();
      createGhosts(gesture.moving);
      if (gesture.last) pointerMove(gesture.last);
    }
    requestDraw();
  });
  listen(host, 'pointerdown', pointerDown, { capture: true });
  // Track the physical wheel button at the window, including when a DOM
  // redraw, an SVG handle or the edge of a pane interrupts pointer capture.
  listen(owner, 'pointermove', event => {
    if (!gesture?.middle || event.pointerId !== gesture.pointerId) return;
    event.stopImmediatePropagation?.();
    event.preventDefault();
    pointerMove(event);
  }, { capture: true, passive: false });
  listen(owner, 'pointerup', event => {
    if (!gesture?.middle || event.pointerId !== gesture.pointerId || (event.buttons & 4)) return;
    event.stopImmediatePropagation?.();
    pointerUp(event);
  }, true);
  listen(owner, 'mouseup', event => {
    if (event.button === 1 && gesture?.middle)
      pointerUp({pointerId:gesture.pointerId, preventDefault:()=>event.preventDefault()});
  }, true);
  listen(host, 'pointermove', pointerMove);
  listen(host, 'pointerup', pointerUp);
  listen(host, 'auxclick', (event) => {
    if (event.button === 1 && state.scene && !isInput(event.target)) event.preventDefault();
  });
  listen(host, 'pointercancel', () => {
    if (gesture) cancel();
  });
  listen(host, 'lostpointercapture', (event) => {
    if (gesture?.middle && ((event.buttons & 4) || event.isTrusted)) return;
    if (gesture && event.pointerId === gesture.pointerId) cancel();
  });
  listen(host, 'pointerleave', () => {
    pointerInside = false;
    emit('onPointer', null);
    if (!gesture) {
      hover = null;
      dataHover = null;
      requestDraw();
    }
  });
  listen(host, 'dblclick', doubleClick);
  listen(host, 'contextmenu', (event) => {
    if (isInput(event.target)) return;
    event.preventDefault();
    const hit = hitAt(figurePoint(localPoint(event)));
    if (hit && !state.selection.includes(hit)) setSelection([hit]);
    emit('onContext', event, [...state.selection]);
  });
  listen(
    host,
    'wheel',
    (event) => {
      if (isInput(event.target) || !state.scene) return;
      event.preventDefault();
      if (gesture) return;
      const multiplier = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? height : 1;
      if (event.altKey && !event.ctrlKey && !event.metaKey && callbacks.onDataWheel) {
        const point = figurePoint(localPoint(event));
        const panel = dataPanelAt(point);
        if (!panel) return;
        const dims = state.tool === 'rangeX' ? 'x' : state.tool === 'rangeY' ? 'y' : 'xy';
        const step = event.deltaY || event.deltaX;
        if (step)
          emit('onDataWheel', {
            panel: panel.id,
            start: point,
            dims,
            step: step * multiplier,
            ...(event.shiftKey ? { useSelection: true } : {}),
          });
        return;
      }
      if (event.shiftKey && !event.ctrlKey && !event.metaKey) {
        view.x -= (event.deltaY + event.deltaX) * multiplier;
        view.fit = false;
        notifyView();
        requestDraw();
      } else {
        // Keep small trackpad pinch steps responsive. A full Ctrl+wheel
        // notch should zoom at the same rate as the ordinary mouse wheel.
        const delta = event.deltaY * multiplier,
          limit = Math.max(0.15, Math.abs(delta) * 0.0015);
        zoomTo(
          view.zoom * Math.exp(-clamp(delta * (event.ctrlKey ? 0.008 : 0.0015), -limit, limit)),
          localPoint(event)
        );
      }
    },
    { passive: false }
  );
  listen(host, 'keydown', (event) => {
    if (isInput(event.target)) return;
    if (event.key === 'Escape' && cancel()) {
      event.preventDefault();
      event.stopPropagation();
    } else if (event.code === 'Space') {
      space = true;
      host.dataset.cursor = gesture?.type === 'pan' ? 'panning' : 'pan';
      event.preventDefault();
      event.stopPropagation();
    } else if (
      event.key === 'Enter' &&
      state.selection.length === 1 &&
      TEXT_KINDS.has(nodes.get(state.selection[0])?.kind)
    ) {
      editText(state.selection[0]);
      event.preventDefault();
      event.stopPropagation();
    }
  });
  listen(owner, 'keydown', (event) => {
    if (event.key === 'Shift' && !event.repeat && !isInput(event.target)) sampleModifier(true);
  });
  listen(owner, 'keyup', (event) => {
    if (event.key === 'Shift') sampleModifier(false);
    if (event.code === 'Space' && space) {
      space = false;
      host.dataset.cursor = toolCursor();
    }
  });
  listen(owner, 'blur', () => {
    space = false;
    sampleModifier(false);
    if (gesture) cancel();
  });
  let observer = null;
  const Observer = owner.ResizeObserver ?? globalThis.ResizeObserver;
  if (Observer) {
    observer = new Observer(resize);
    observer.observe(host);
  }
  listen(owner, 'resize', resize);
  requestDraw();
  return {
    setState,
    positionInfo,
    positionBy,
    get middlePan() {
      return !!gesture?.middle;
    },
    viewState: () => ({ ...view, width, height }),
    restoreView: (value) => {
      if (!value || value.fit) return fit();
      const { width: oldWidth, height: oldHeight, ...saved } = value;
      view = { ...saved };
      if (oldWidth && oldHeight) {
        view.x += (width - oldWidth) / 2;
        view.y += (height - oldHeight) / 2;
      }
      notifyView();
      requestDraw();
    },
    selectByKind: (kind) => {
      const matches = [...nodes.values()].filter(
        (node) =>
          isVisible(node) &&
          node.box &&
          (node.box[2] > 0 || node.box[3] > 0) &&
          (kind === 'labels'
            ? TEXT_KINDS.has(node.kind) && /^\s*(?:\([a-z0-9]{1,3}\)|[a-z]\.?$)/i.test(node.props?.text || '')
            : kind === 'panels'
              ? ['axes', 'panel'].includes(node.kind)
              : kind === 'text'
                ? isText(node)
                : node.move && node.move !== 'data')
      );
      setSelection(matches.map((n) => n.id));
    },
    fit,
    setZoom: (value) => zoomTo(value),
    zoomBy: (factor) => zoomTo(view.zoom * factor),
    align,
    previewAlignment,
    distribute,
    nudge,
    cancel,
    matchSize,
    sizeCount: () => sizeTargets().length,
    destroy() {
      destroyed = true;
      clearDetail();
      if (frame) scheduler.cancelAnimationFrame(frame);
      if (gesture) {
        const active = gesture;
        gesture = null;
        releasePointer(active);
      }
      observer?.disconnect();
      cleanup.forEach((fn) => fn());
      editor?.element.remove();
      paper.remove();
      ghostLayer.remove();
      overlay.remove();
      empty.remove();
      dataTip.remove();
      host.classList.remove('pfe-viewport');
      delete host.dataset.cursor;
    },
  };
}
