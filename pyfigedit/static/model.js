/** Sparse, absolute document edits. Browser state never carries raw sample arrays. */
import { expandIds, normalizeGroups } from './geometry.js';

export function uid(prefix) {
  return (
    prefix +
    Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, '0')).join('')
  );
}

export function indexScene(scene) {
  return new Map((scene?.nodes || []).map((n) => [n.id, n]));
}

// Compact UI captions only. Preserve the source for the inspector's editable
// fields, generated code, canvas, identity checks and complex formulas.
const symbols = {
  alpha: 'α',
  beta: 'β',
  gamma: 'γ',
  delta: 'δ',
  Delta: 'Δ',
  eta: 'η',
  theta: 'θ',
  lambda: 'λ',
  mu: 'μ',
  pi: 'π',
  rho: 'ρ',
  sigma: 'σ',
  tau: 'τ',
  phi: 'ϕ',
  varphi: 'φ',
  omega: 'ω',
  ge: '≥',
  geq: '≥',
  le: '≤',
  leq: '≤',
  pm: '±',
  times: '×',
  cdot: '·',
};
export function layerCaption(text) {
  if (typeof text !== 'string' || !text.includes('$')) return text;
  return text.replace(/(?<!\\)\$([^$\n]+)\$/g, (raw, value) => {
    const caption = value.replace(/\\([a-zA-Z]+)/g, (token, key) =>
      Object.hasOwn(symbols, key) ? symbols[key] : token
    );
    return /[\\{}^_]/.test(caption) ? raw : caption;
  });
}

function shown(nodes, node) {
  const visited = new Set();
  while (node && !visited.has(node.id)) {
    if (node.props?.visible === false || node.props?.alpha === 0) return false;
    visited.add(node.id);
    node = nodes.get(node.parent);
  }
  return true;
}

export function outsidePage(scene) {
  const nodes = indexScene(scene);
  const results = [];
  for (const node of nodes.values()) {
    if (!node.move || !node.box || node.move === 'data' || !shown(nodes, node)) continue;
    const ex = 1 / Math.max(1, scene.width || 1000),
      ey = 1 / Math.max(1, scene.height || 1000);
    if (
      [node.box, ...(node.labelBoxes || [])].some(
        ([x, y, w, h]) => w > 0 && h > 0 && (x < -ex || y < -ey || x + w > 1 + ex || y + h > 1 + ey)
      )
    )
      results.push(node);
  }
  return results;
}

/** A reversible geometry change for a single ordinary axes. Avoid disturbing
 * coupled panels, insets, colorbars or deliberately placed annotations. */
export function labelMargins(scene, locked = []) {
  if (!scene?.nodes) return null;
  const panels = scene.nodes.filter((n) => ['axes', 'inset', 'colorbar'].includes(n.kind));
  if (panels.length !== 1) return null;
  const axis = panels[0],
    p = axis.props;
  if (
    axis.kind !== 'axes' ||
    p?.native3D ||
    p?.surface ||
    locked.includes(axis.id) ||
    (axis.rangeInfo?.projection && axis.rangeInfo.projection !== 'rectilinear')
  )
    return null;
  const labels = outsidePage(scene).filter(
    (n) => n.parent === axis.id && ['xlabel', 'ylabel', 'title', 'ticks'].includes(n.kind)
  );
  if (!labels.length) return null;
  let left = 0,
    right = 0,
    top = 0,
    bottom = 0;
  for (const label of labels) {
    const [x, y, w, h] = label.box;
    if (x < 0) left = Math.max(left, 0.014 - x);
    if (y < 0) top = Math.max(top, 0.018 - y);
    if (x + w > 1) right = Math.max(right, x + w - 1 + 0.014);
    if (y + h > 1) bottom = Math.max(bottom, y + h - 1 + 0.018);
  }
  const box = { x: p.x + left, y: p.y + top, w: p.w - left - right, h: p.h - top - bottom };
  if (!Object.values(box).every(Number.isFinite) || box.w < 0.15 || box.h < 0.15) return null;
  return { names: labels.map((n) => n.name), patch: { [axis.id]: box } };
}

// Compare visible text extents at the actual preview resolution. Blank space
// between successive ticks is not a label, and a plotted line is not text.
export function labelOverlaps(scene) {
  const nodes = indexScene(scene),
    boxes = [],
    found = new Map();
  const text = new Set([
    'text',
    'title',
    'xlabel',
    'ylabel',
    'zlabel',
    'annotation',
    'pointlabel',
    'note',
    'legend',
    'ticks',
    'inset',
    'scalebar',
  ]);
  const width = scene?.width || 1000,
    height = scene?.height || 1000;
  for (const n of nodes.values()) {
    if (!text.has(n.kind) || !shown(nodes, n) || (n.props?.text === '' && n.kind !== 'scalebar')) continue;
    const rects = ['ticks', 'inset', 'scalebar'].includes(n.kind) ? n.labelBoxes || [] : [n.box];
    for (const box of rects) {
      if (!box?.every(Number.isFinite)) continue;
      const [x, y, w, h] = box;
      if (w <= 0 || h <= 0 || x >= 1 || y >= 1 || x + w <= 0 || y + h <= 0) continue;
      boxes.push({ n, x: x * width, y: y * height, right: (x + w) * width, bottom: (y + h) * height });
    }
  }
  boxes.sort((a, b) => a.x - b.x);
  for (let i = 0; i < boxes.length; i++) {
    const a = boxes[i];
    for (let j = i + 1; j < boxes.length; j++) {
      const b = boxes[j];
      if (a.right <= b.x + 1) break;
      const x = Math.min(a.right, b.right) - b.x;
      const y = Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y);
      if (x <= 1 || y <= 1) continue;
      const pair = a.n.id === b.n.id ? [a.n] : [a.n, b.n];
      const key = JSON.stringify(pair.map((n) => n.id).sort());
      if (!found.has(key)) found.set(key, pair);
      if (found.size >= 100) return [...found.values()];
    }
  }
  return [...found.values()];
}

/** Non-blocking checks. The author decides whether a crop or clipping is intentional. */
export function printReport(scene, doc = {}) {
  const nodes = indexScene(scene);
  const issues = [],
    rasters = [],
    rasterized = [],
    fonts = [],
    strokes = [];
  const compare = (a, b) =>
    Number.isFinite(a) && Number.isFinite(b) && a < b - 1e-12 * Math.max(Math.abs(a), Math.abs(b));
  const pointOutside = (parent, axis, v) => {
    const a = parent?.props?.[axis + 'min'],
      b = parent?.props?.[axis + 'max'];
    return compare(v, Math.min(a, b)) || compare(Math.max(a, b), v);
  };
  const small = (v) => (Number.isFinite(v) ? String(Number(v.toPrecision(4))) : '—');
  const check = (n, description) => issues.push({ node: n, description });
  for (const n of nodes.values()) {
    if (n.sampleWarning && shown(nodes, nodes.get(n.parent))) check(n, n.sampleWarning);
    if (!shown(nodes, n)) continue;
    const p = n.props || {},
      parent = nodes.get(n.parent);
    if (p.rasterized === true) rasterized.push(n);
    else if (n.axesRasterization) check(n, 'Source rasterization_zorder may rasterize this layer.');
    else if (n.vectorElements >= (n.kind === 'line' ? 100000 : 10000)) {
      const unit = n.kind === 'image' ? 'cells' : n.kind === 'bar' ? 'Bar' : 'samples';
      check(
        n,
        unit +
          ' ' +
          n.vectorElements.toLocaleString('en-US') +
          '· For smaller vector files, turn on Rasterize in Properties.'
      );
    }
    if (
      [
        'title',
        'xlabel',
        'ylabel',
        'zlabel',
        'text',
        'annotation',
        'pointlabel',
        'legend',
        'note',
        'ticks',
        'scalebar',
        'inset',
      ].includes(n.kind)
    ) {
      const printed =
        (!Object.hasOwn(p, 'text') || p.text || n.renderedLabel) &&
        (!['ticks', 'scalebar', 'inset'].includes(n.kind) || n.labelBoxes?.length);
      if (printed && p.size > 0 && Number.isFinite(p.size)) {
        fonts.push(p.size);
        if (p.size < 5) check(n, 'Text ' + small(p.size) + ' pt · Check readability at final size.');
      }
    }
    if (
      ['line', 'segment', 'arrow', 'vline', 'hline', 'scalebar', 'inset'].includes(n.kind) &&
      p.linewidth > 0 &&
      p.linestyle !== 'none'
    ) {
      strokes.push(p.linewidth);
      if (p.linewidth < 0.25) check(n, 'Line width ' + small(p.linewidth) + ' pt · May be faint in print.');
    }
    if (n.sampleSize) {
      rasters.push(n);
      if (n.rgbImage && n.sourcePpi && Math.min(...n.sourcePpi) < 300)
        check(
          n,
          'Image density approx. ' +
            Math.round(Math.min(...n.sourcePpi)) +
            ' ppi · Higher dpi cannot add source detail.'
        );
    }
    if (n.colorInfo?.eligible && n.kind !== 'colorbar') {
      const i = n.colorInfo;
      if (compare(i.min, p.vmin) || compare(p.vmax, i.max))
        check(
          n,
          'Scalar values ' + small(i.min) + ' ~ ' + small(i.max) + ' outside color limits. Check clipping.'
        );
    }
    if (n.kind === 'pointlabel' && (pointOutside(parent, 'x', p.dataX) || pointOutside(parent, 'y', p.dataY)))
      check(n, 'The linked sample lies outside the view.');
    if (['vline', 'hline'].includes(n.kind) && pointOutside(parent, n.kind === 'vline' ? 'x' : 'y', p.value))
      check(n, 'Guide is outside the current limits.');
    if (['vspan', 'hspan'].includes(n.kind)) {
      const dim = n.kind === 'vspan' ? 'x' : 'y';
      if (pointOutside(parent, dim, p.start) || pointOutside(parent, dim, p.end))
        check(n, 'Part or all of the band is outside the axes.');
    }
    if (
      n.kind === 'inset' &&
      (p.connectors || p.showBox) &&
      ['x', 'y'].some((d) => pointOutside(parent, d, p[d + 'min']) || pointOutside(parent, d, p[d + 'max']))
    )
      check(n, 'Inset region is partly outside the view. Check limits and connectors.');
    if (n.kind === 'scalebar') {
      if (n.barBox && parent?.box) {
        const [u, v, a, b] = n.barBox,
          [x, y, w, h] = parent.box;
        const eps = 1 / Math.max(1, scene.width || 1000);
        if (u < x - eps || v < y - eps || u + a > x + w + eps || v + b > y + h + eps)
          check(n, 'Scale bar extends beyond the panel. Check position and length.');
      }
      if (doc.preset === 'nature-communications' && n.renderedLabel)
        check(
          n,
          'For Nature Communications, check whether to put the scale in the caption and hide the label.'
        );
    }
  }
  return {
    issues,
    rasters,
    rasterized,
    minimumFont: fonts.length ? Math.min(...fonts) : null,
    minimumStroke: strokes.length ? Math.min(...strokes) : null,
  };
}

export function members(doc, scene, ids, nodeIndex) {
  return expandIds(ids, normalizeGroups(doc.groups), nodeIndex ?? indexScene(scene));
}

export function meta(doc) {
  const { name, locked, groups, names, preset, palette, customColors } = doc;
  return { name, locked, groups, names, preset, palette, customColors };
}

export function emptyLayout(doc) {
  return {
    ...doc,
    groups: [],
    names: {},
    locked: [],
    preset: '',
    palette: '',
    customColors: [],
    anchors: {},
    edits: {},
  };
}

// Use visual row order instead of assuming that axes were created in order.
// Overlaid axes (e.g. twinx) share a single panel label.
export function panelLabels(scene, selected, format) {
  const nodes = scene?.nodes || [];
  const panels = nodes.filter(
    (n) => ['axes', 'panel'].includes(n.kind) && n.box && n.props.visible !== false
  );
  const targets = new Set(panels.filter((n) => selected.includes(n.id)).map((n) => n.id));
  const groups = [];
  for (const n of panels.sort((a, b) => a.box[1] - b.box[1])) {
    let row = groups.at(-1);
    if (!row || Math.abs(row[0].box[1] - n.box[1]) > 0.025) groups.push((row = []));
    row.push(n);
  }
  const ordered = [];
  for (const row of groups)
    for (const n of row.sort((a, b) => a.box[0] - b.box[0])) {
      const other = ordered.findIndex((m) => m.box.every((x, i) => Math.abs(x - n.box[i]) < 0.001));
      if (other === -1) ordered.push(n);
      else if (targets.has(n.id) && !targets.has(ordered[other].id)) ordered[other] = n;
    }
  const result = [],
    usedLabels = new Set();
  ordered.forEach((n, i) => {
    if (targets.size && !targets.has(n.id)) return;
    let index = i + 1,
      letter = '';
    while (index > 0) {
      index--;
      letter = String.fromCharCode(97 + (index % 26)) + letter;
      index = Math.floor(index / 26);
    }
    const text = format.replace(/[aA1]/, (t) =>
      t === '1' ? String(i + 1) : t === 'A' ? letter.toUpperCase() : letter
    );
    const match =
      nodes.find(
        (m) =>
          m.kind === 'note' &&
          m.props.panel === n.id &&
          m.props.visible !== false &&
          !usedLabels.has(m.id) &&
          /^(?:\([a-z0-9]{1,3}\)|[a-z]|\d{1,3})$/i.test(m.props.text?.trim())
      ) ||
      nodes.find(
        (m) =>
          ['text', 'note', 'annotation'].includes(m.kind) &&
          [n.id, 'fig'].includes(m.parent) &&
          !usedLabels.has(m.id) &&
          m.props.visible !== false &&
          m.props.text?.trim() === text
      );
    if (match) usedLabels.add(match.id);
    result.push({ panel: n.id, text, existing: match?.id });
  });
  return result;
}

export function same(a, b) {
  return a === b || JSON.stringify(a) === JSON.stringify(b);
}

// The colorbar's compact controls and its individually selectable axis
// artists address the same Matplotlib properties.
const barAliases = {
  ticks: { family: 'tickfamily', size: 'ticksize', color: 'tickcolor', pad: 'tickpad', step: 'step' },
  xlabel: { text: 'label', size: 'labelsize', family: 'family' },
  ylabel: { text: 'label', size: 'labelsize', family: 'family' },
};

const scaleFields = ['vmin', 'vmax', 'normMode', 'vcenter', 'linthresh', 'cfit', 'cgroup'];
export function scaleOwner(nodes, id) {
  const node = nodes.get(id);
  if (node?.linkedId && nodes.get(node.linkedId)?.colorInfo?.eligible) return node.linkedId;
  return id;
}
export function scaleAliases(nodes, id) {
  const members = new Set(expandScales(nodes, [id]));
  for (const node of nodes.values()) if (members.has(node.linkedId)) members.add(node.id);
  return [...members];
}

/** Resolve each colour-mapped artist once, even if its bar or a group is selected. */
export function scaleTargets(nodes, ids = null) {
  const targets = new Set();
  const accept = (node) => {
    if (
      node?.colorInfo?.eligible &&
      node.props?.visible !== false &&
      nodes.get(node.parent)?.props?.visible !== false
    )
      targets.add(scaleOwner(nodes, node.id));
  };
  if (!ids) {
    for (const node of nodes.values()) accept(node);
  } else {
    for (const id of ids) {
      const node = nodes.get(id);
      if (node?.kind === 'axes') {
        for (const child of nodes.values()) if (child.parent === id) accept(child);
      } else if (nodes.get(node?.parent)?.kind === 'colorbar') accept(nodes.get(node.parent));
      else accept(node);
    }
  }
  return [...targets];
}

export function expandScales(nodes, ids) {
  const all = new Set(ids.map((id) => scaleOwner(nodes, id)));
  for (const id of all)
    for (const peer of nodes.get(id)?.colorInfo?.shared || []) {
      if (nodes.get(peer)?.colorInfo?.eligible) all.add(scaleOwner(nodes, peer));
    }
  return [...all];
}

export function colorScalePatch(nodes, ids, anchor, rule) {
  const targets = expandScales(nodes, ids);
  if (!targets.length || !nodes.get(anchor)?.colorInfo?.eligible)
    throw new Error('Select scalar data first.');
  const mode = rule.mode;
  const origin = nodes.get(anchor);
  const lookup = targets.map((id) => nodes.get(id));
  if (lookup.some((n) => !n?.colorInfo?.eligible))
    throw new Error('Some scales cannot be adjusted together.');
  if (mode === 'reset')
    return Object.fromEntries(
      targets.map((id) => [id, Object.fromEntries(scaleFields.map((k) => [k, null]))])
    );
  const change = {};
  const norm = rule.norm;
  const current = lookup.map((n) => n.colorInfo);
  const normalize = (i) => [i.norm, i.vcenter, i.linthresh, i.base, i.linscale].join('/');
  if (
    mode !== 'keep' &&
    norm === 'keep' &&
    (new Set(current.map(normalize)).size > 1 ||
      (mode === 'match' && normalize(origin.colorInfo) !== normalize(current[0])))
  )
    throw new Error('Choose one scale for all panels.');
  const type = norm === 'keep' ? current[0].norm : norm;
  if (norm !== 'keep') {
    if (!['linear', 'log', 'symlog', 'twoslope'].includes(norm)) throw new Error('Unsupported color scale.');
    if (norm === 'log' && current.some((i) => i.nonpositive > 0))
      throw new Error('Nonpositive data. Use symmetric log or explicitly mask the source.');
    change.normMode = norm;
    if (norm === 'twoslope') {
      if (!Number.isFinite(rule.vcenter)) throw new Error('Enter a center value.');
      change.vcenter = rule.vcenter;
    }
    if (norm === 'symlog') {
      if (!(Number.isFinite(rule.linthresh) && rule.linthresh > 0))
        throw new Error('Enter a positive linear threshold.');
      change.linthresh = rule.linthresh;
    }
  }
  if (mode === 'data' || mode === 'symmetric') {
    if (mode === 'symmetric' && type === 'log') throw new Error('Log scales cannot be symmetric about zero.');
    if (current.every((i) => !i.count)) throw new Error('No valid scalar data to fit.');
    change.cfit = mode;
    if (targets.length > 1) change.cgroup = rule.group;
  } else if (mode === 'manual' || mode === 'match') {
    const [low, high] = mode === 'match' ? [origin.props.vmin, origin.props.vmax] : [rule.vmin, rule.vmax];
    if (!Number.isFinite(low) || !Number.isFinite(high) || low >= high)
      throw new Error('Minimum must be below maximum.');
    if (type === 'log' && low <= 0) throw new Error('Log limits must be positive.');
    const center = change.vcenter ?? current[0].vcenter ?? 0;
    if (type === 'twoslope' && !(low < center && center < high))
      throw new Error('Center must lie between the limits.');
    change.vmin = low;
    change.vmax = high;
  } else if (mode !== 'keep') throw new Error('Choose a range mode.');
  if (rule.copyMap) change.cmap = origin.props.cmap;
  if (!Object.keys(change).length) return {};
  return Object.fromEntries(targets.map((id) => [id, { ...change }]));
}

// Match presentation.py at the commit boundary. Keep the pointer math, sample
// positions, limits, color values and native camera parameters at full precision.
const visualNumbers = new Set([
  'x', 'y', 'w', 'h', 'dx', 'dy', 'width', 'height', 'ratio', 'pad', 'size',
  'fontsize', 'labelsize', 'titlesize', 'markersize', 'markeredgewidth',
  'linewidth', 'spinewidth', 'gridwidth', 'meshWidth', 'ticksize', 'tickpad',
  'rotation', 'headSize', 'labelpad', 'borderaxespad', 'borderpad', 'labelspacing',
  'handlelength', 'handleheight', 'handletextpad', 'columnspacing',
]);
const relativeFields = new Set(['x', 'y', 'w', 'h', 'dx', 'dy', 'ratio']);

export function mergeEdits(previous, patch, scene) {
  const next = { ...previous };
  const items = indexScene(scene);
  function set(id, k, v) {
    if (
      !id ||
      typeof id !== 'string' ||
      ['constructor', 'prototype', '__proto__'].includes(id) ||
      ['constructor', 'prototype', '__proto__'].includes(k)
    )
      return;
    if (v === null) {
      if (!Object.hasOwn(next[id] || {}, k)) return;
      const fields = { ...next[id] };
      delete fields[k];
      if (Object.keys(fields).length) next[id] = fields;
      else delete next[id];
    } else {
      if (visualNumbers.has(k) && Number.isFinite(v) && !Number.isInteger(v)) {
        // A 0.01 mm nudge can be much smaller than a displayed four-place
        // increment. Remove floating point noise only, never snap the gesture.
        const rounded = Number(v.toFixed(4)) || Number(v.toPrecision(4));
        if (!relativeFields.has(k) || Math.abs(v - rounded) <= 4 * Number.EPSILON * Math.abs(v))
          v = rounded;
        else if (k !== 'ratio') {
          // Opposite nudges can differ by a few ULPs after conversion back
          // to figure fractions. Snap only arithmetic noise in mm.
          const size = items.get('fig')?.props?.[k.endsWith('x') || k === 'w' ? 'width' : 'height'];
          if (size > 0) {
            const mm = v * size;
            const exact = Number(mm.toFixed(4));
            if (Math.abs(mm - exact) <= 4 * Number.EPSILON * Math.abs(mm)) v = exact / size;
          }
        }
      }
      next[id] = { ...next[id], [k]: v };
    }
  }
  // One effective owner per shared value. Otherwise a previous colorbar edit
  // could win over a later image edit merely due to artist ordering.
  for (const [id, props] of Object.entries(patch)) {
    const node = items.get(id);
    if (node?.kind === 'pointlabel') {
      if (node.props?.followSample) {
        if (props.dataY != null && props.followSample === undefined) set(id, 'followSample', false);
        if (props.followSample === false && props.dataY === undefined) set(id, 'dataY', node.props.dataY);
      }
      if (node.props?.autoText) {
        if (props.text != null && props.autoText === undefined) set(id, 'autoText', false);
        if (props.autoText === false && props.text === undefined) set(id, 'text', node.props.text);
      }
    }
    const editScale = node?.colorInfo?.eligible && scaleFields.some((field) => Object.hasOwn(props, field));
    if (editScale) {
      const owner = scaleOwner(items, id);
      const aliases = scaleAliases(items, id);
      const scale = {};
      for (const target of aliases) {
        for (const k of scaleFields) {
          if (next[target]?.[k] != null) scale[k] = next[target][k];
          set(target, k, null);
        }
      }
      if (props.cfit != null) {
        delete scale.vmin;
        delete scale.vmax;
        delete scale.cgroup;
      } else if (props.vmin != null || props.vmax != null) {
        if (scale.cfit) {
          for (const bound of ['vmin', 'vmax'])
            if (!Object.hasOwn(props, bound) && Number.isFinite(node?.props?.[bound]))
              scale[bound] = node.props[bound];
        }
        delete scale.cfit;
        delete scale.cgroup;
      }
      if (Object.hasOwn(props, 'normMode')) {
        if (props.normMode !== 'twoslope') delete scale.vcenter;
        if (props.normMode !== 'symlog') delete scale.linthresh;
      }
      for (const k of scaleFields) {
        if (Object.hasOwn(props, k)) scale[k] = props[k];
        if (scale[k] != null) set(owner, k, scale[k]);
      }
    }
    if (node?.kind === 'inset') {
      const parent = items.get(node.parent);
      for (const dim of ['x', 'y']) {
        const min = dim + 'min',
          max = dim + 'max';
        if (
          (props[min] != null || props[max] != null) &&
          Number.isFinite(parent?.props?.[min]) &&
          Number.isFinite(parent?.props?.[max])
        ) {
          const reverse = (props[min] ?? node.props[min]) > (props[max] ?? node.props[max]);
          set(id, dim + 'reverse', reverse !== parent.props[min] > parent.props[max]);
        }
      }
    }
    if (node?.kind === 'axes') {
      const dimensions =
        node.props?.native3D || node.props?.surface || props.surface ? ['x', 'y', 'z'] : ['x', 'y'];
      if (props.surface === false && !node.props?.native3D)
        for (const k of [
          'zmin',
          'zmax',
          'zfit',
          'zmargin',
          'zscale',
          'zLabel',
          'box3D',
          'grid3D',
          'zAspect',
          'meshSize',
          'elevation',
          'azimuth',
          'roll',
          'projection',
        ])
          set(id, k, null);
      if (Object.hasOwn(props, 'zLabel')) {
        for (const child of items.values())
          if (child.parent === id && child.kind === 'zlabel') set(child.id, 'text', null);
      }
      for (const dim of dimensions) {
        const group = [id, ...(node['shared' + dim.toUpperCase()] || [])];
        const fit = dim + 'fit',
          margin = dim + 'margin';
        const bounds = [dim + 'min', dim + 'max'];
        if (Object.hasOwn(props, dim + 'scale')) {
          const scale = props[dim + 'scale'];
          for (const owner of group) {
            if (owner !== id) set(owner, dim + 'scale', null);
            if (scale !== 'symlog' || owner !== id) set(owner, dim + 'linthresh', null);
            for (const name of bounds) {
              const old = next[owner]?.[name];
              if ((scale === 'log' && old <= 0) || (scale === 'logit' && (old <= 0 || old >= 1)))
                set(owner, name, null);
            }
          }
        }
        if (props[fit] != null) {
          for (const owner of group) for (const name of bounds) set(owner, name, null);
          if (!Object.hasOwn(props, margin)) {
            const old = group.find((owner) => next[owner]?.[margin] != null);
            if (old && old !== id) {
              set(id, margin, next[old][margin]);
              set(old, margin, null);
            }
          }
          // A pair of mutually dependent fits has no unique solution. A
          // new visible-window fit freezes any existing one in the other
          // direction at the range that is actually on the canvas.
          if (props[fit] === 'window') {
            for (const other of dimensions.filter((axis) => axis !== dim)) {
              for (const owner of group) {
                const peer = items.get(owner);
                const others = [owner, ...(peer?.['shared' + other.toUpperCase()] || [])];
                if (others.some((o) => next[o]?.[other + 'fit'] === 'window')) {
                  for (const o of others) {
                    set(o, other + 'fit', null);
                    set(o, other + 'margin', null);
                  }
                  for (const suffix of ['min', 'max']) {
                    const key = other + suffix;
                    if (Number.isFinite(peer?.props?.[key])) set(owner, key, peer.props[key]);
                  }
                }
              }
            }
          }
        } else if (bounds.some((name) => props[name] != null) || props[fit] === null) {
          const wasFitted = group.some((owner) => next[owner]?.[fit]);
          for (const owner of group) {
            set(owner, fit, null);
            set(owner, margin, null);
          }
          if (wasFitted && bounds.some((name) => props[name] != null)) {
            for (const name of bounds)
              if (!Object.hasOwn(props, name) && Number.isFinite(node.props?.[name])) {
                set(id, name, node.props[name]);
              }
          }
        }
      }
    }
    for (const [k, v] of Object.entries(props)) {
      if (node?.kind === 'panel' && !node.authored && v === null && ['x', 'y', 'w', 'h'].includes(k))
        continue;
      if (editScale && scaleFields.includes(k)) continue;
      if (node && ['cmap', 'vmin', 'vmax'].includes(k)) {
        const linked = node.linkedId || id;
        if (linked !== id) set(linked, k, null);
        for (const n of items.values()) if (n.id !== id && n.linkedId === linked) set(n.id, k, null);
      }
      if (node?.kind === 'zlabel' && k === 'text') set(node.parent, 'zLabel', null);
      if (node?.kind === 'axes' && /^[xyz](min|max|scale|fit|margin)$/.test(k)) {
        for (const peer of node['shared' + k[0].toUpperCase()] || []) set(peer, k, null);
      }
      if (node?.kind === 'colorbar') {
        for (const n of items.values())
          if (n.parent === id) {
            const alias = Object.entries(barAliases[n.kind] || {}).find(([, barKey]) => barKey === k);
            if (alias) set(n.id, alias[0], null);
            if (k === 'step' && v !== null && n.kind === 'ticks') {
              set(n.id, 'values', null);
              set(n.id, 'labels', null);
            }
          }
      }
      const parent = items.get(node?.parent);
      if (parent?.kind === 'colorbar') {
        const alias = barAliases[node.kind]?.[k];
        if (alias) set(parent.id, alias, null);
        if (k === 'values' && v !== null) set(parent.id, 'step', null);
      }
      if (node?.kind === 'ticks' && ['step', 'format', 'values', 'labels', 'minor'].includes(k)) {
        const axis = items.get(node.parent);
        const peers = axis?.['shared' + node.props.axis?.toUpperCase()] || [];
        for (const n of items.values())
          if (
            n.id === id ||
            (n.kind === 'ticks' && peers.includes(n.parent) && n.props.axis === node.props.axis)
          ) {
            if (n.id !== id) set(n.id, k, null);
            if (v !== null) {
              if (k === 'step') {
                set(n.id, 'values', null);
                set(n.id, 'labels', null);
              }
              if (k === 'values') set(n.id, 'step', null);
              if (k === 'format') set(n.id, 'labels', null);
              if (k === 'labels') set(n.id, 'format', null);
            }
          }
      }
      set(id, k, v);
    }
  }
  return next;
}

export function groupSelection(doc, selection, name, id = uid('group:')) {
  const parents = new Map();
  for (const g of doc.groups) for (const child of g.children) parents.set(child, g.id);
  // If both a group and one of its descendants were selected, keep the group.
  const selected = new Set(selection.filter((k) => k !== 'fig'));
  const roots = [...selected].filter((k) => {
    let p = parents.get(k);
    while (p) {
      if (selected.has(p)) return false;
      p = parents.get(p);
    }
    return true;
  });
  if (roots.length < 2) return null;
  const parent = parents.get(roots[0]);
  const sharedParent = roots.every((k) => parents.get(k) === parent) ? parent : null;
  const groups = doc.groups.map((g) => {
    const children = g.children.filter((k) => !roots.includes(k));
    if (g.id === sharedParent) children.push(id);
    return { ...g, children };
  });
  // Splitting and rebuilding several groups leaves the count unchanged.
  // Pick the first unused label without renaming existing or custom groups.
  if (!name) {
    const used = new Set(doc.groups.flatMap((g) => [g.name, doc.names?.[g.id]]));
    let number = 1;
    while (used.has('Group ' + number)) number++;
    name = 'Group ' + number;
  }
  groups.push({ id, name, children: roots });
  return { doc: pruneGroups({ ...doc, groups }), selection: [id] };
}

export function ungroupSelection(doc, selection) {
  const targets = new Set(selection),
    map = normalizeGroups(doc.groups),
    locked = new Set(doc.locked);
  const names = { ...doc.names };
  const replace = (id) => (targets.has(id) && map.has(id) ? map.get(id).children.flatMap(replace) : [id]);
  const groups = [];
  for (const g of doc.groups) {
    if (targets.has(g.id)) {
      if (locked.delete(g.id)) for (const id of replace(g.id)) locked.add(id);
      delete names[g.id];
    } else groups.push({ ...g, children: g.children.flatMap(replace) });
  }
  return {
    doc: { ...doc, groups, names, locked: [...locked] },
    selection: [...new Set(selection.flatMap(replace))],
  };
}

export function pruneGroups(doc, removed = []) {
  const deleting = new Set(removed);
  let groups = doc.groups;
  while (true) {
    const changed = [];
    for (const g of groups) {
      const children = g.children.filter((id) => !deleting.has(id));
      if (children.length !== 0) changed.push({ ...g, children });
      else deleting.add(g.id);
    }
    if (changed.length === groups.length) {
      groups = changed;
      break;
    }
    groups = changed;
  }
  const names = Object.fromEntries(Object.entries(doc.names).filter(([id]) => !deleting.has(id)));
  return { ...doc, names, groups, locked: doc.locked.filter((id) => !deleting.has(id)) };
}

export function toggleLock(doc, scene, ids) {
  const leaves = members(doc, scene, ids);
  const set = new Set(doc.locked);
  const unlock = leaves.some((k) => set.has(k)) || ids.some((k) => set.has(k));
  if (unlock) {
    for (const id of [...ids, ...leaves]) set.delete(id);
  } else for (const id of leaves) set.add(id);
  return { ...doc, locked: [...set] };
}

const STYLE_FIELDS = new Set(
  (
    'family mathfamily titlefamily entryfamilies tickfamily size weight style color alpha rotation ha va linewidth linestyle marker ' +
    'markersize markevery markerfacecolor markeredgecolor facecolor edgecolor hatch frame framealpha titlesize labelsize ' +
    'ticksize tickcolor tickpad direction pad length width spinecolor spinewidth gridalpha gridstyle gridwidth ' +
    'gridcolor gridX gridY spines interpolation cmap'
  ).split(' ')
);
const TEXT_KINDS = new Set([
  'text',
  'xlabel',
  'ylabel',
  'zlabel',
  'title',
  'note',
  'annotation',
  'pointlabel',
]);
export function extractStyle(node) {
  if (!node) return null;
  const safe = ([k, v]) =>
    STYLE_FIELDS.has(k) &&
    v != null &&
    (k !== 'width' || node.kind === 'ticks') &&
    (k !== 'length' || node.kind !== 'scalebar');
  return { kind: node.kind, props: Object.fromEntries(Object.entries(node.props).filter(safe)) };
}
export function transferStyle(record, targets) {
  if (!record) return {};
  const patch = {};
  for (const node of targets) {
    if (!node) continue;
    const fontPair = TEXT_KINDS.has(node.kind) && TEXT_KINDS.has(record.kind);
    const attrs = {};
    for (const [key, val] of Object.entries(record.props)) {
      if (!Object.hasOwn(node.props, key) || same(node.props[key], val)) continue;
      if (key === 'size' && !fontPair && (record.kind === 'scatter') !== (node.kind === 'scatter')) continue;
      if (key === 'width' && node.kind !== 'ticks') continue;
      if (key === 'length' && node.kind === 'scalebar') continue;
      attrs[key] = val;
    }
    if (Object.keys(attrs).length) patch[node.id] = attrs;
  }
  return patch;
}

export function removeSelection(doc, scene, selection) {
  const nodes = indexScene(scene),
    edits = { ...doc.edits },
    removed = [];
  const deleting = new Set(members(doc, scene, selection));
  for (const id of deleting) {
    const n = nodes.get(id);
    if (id.startsWith('new:') && !n?.authored) {
      if (['inset', 'panel'].includes(n?.kind)) {
        for (const child of nodes.values()) if (child.parent === id) deleting.add(child.id);
      }
      delete edits[id];
      removed.push(id);
    } else if (n && 'visible' in n.props) {
      edits[id] = { ...edits[id], visible: false };
    }
  }
  return pruneGroups({ ...doc, edits }, removed);
}
