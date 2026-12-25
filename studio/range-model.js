/** Data limits are Matplotlib axis endpoints. Positions are never sample edits. */
export const rangeTools = [
  ['rangeX', 'move-horizontal', 'Zoom X', 'X', 'Drag horizontally or use Alt + wheel.'],
  ['rangeY', 'move-vertical', 'Zoom Y', 'Y', 'Drag vertically or use Alt + wheel.'],
  ['rangeXY', 'square-dashed', 'Box zoom', 'Z', 'Drag a box or use Alt + wheel at the pointer.'],
  ['rangePan', 'move', 'Pan axes', 'P', 'Drag inside a panel. Hold Shift for one axis.'],
];
export const annotationTools = [
  ['inset', 'panels-top-left', 'Zoom inset', 'I', 'Drag the source region.'],
  ['pointlabel', 'crosshair', 'Point label', '', 'Hold Shift to preview the nearest sample. Click to label it.'],
  ['scalebar', 'ruler', 'Scale bar', '', 'Click the start point. Check length and units in Properties.'],
  ['vline', 'align-center-vertical', 'Vertical guide', '', 'Click an X position.'],
  ['hline', 'align-center-horizontal', 'Horizontal guide', '', 'Click a Y position.'],
  ['vspan', 'move-horizontal', 'X band', '', 'Drag an X interval.'],
  ['hspan', 'move-vertical', 'Y band', '', 'Drag a Y interval.'],
];
export const dataTools = [...rangeTools, ...annotationTools];

export function panelFor(nodes, id) {
  let node = nodes.get(id);
  const visited = new Set();
  while (node && !visited.has(node.id)) {
    if (node.kind === 'axes' || node.kind === 'inset') return node;
    visited.add(node.id);
    node = nodes.get(node.parent || node.props?.panel);
  }
  return null;
}

export function selectedPanels(nodes, ids) {
  return [...new Set(ids.map((id) => panelFor(nodes, id)?.id).filter(Boolean))];
}

export function dimensions(node) {
  return node?.rangeInfo?.projection === '3d' || node?.props?.native3D || node?.props?.surface
    ? ['x', 'y', 'z']
    : ['x', 'y'];
}
export function supportsFits(node) {
  return (
    node?.kind === 'axes' &&
    ['rectilinear', '3d'].includes(node.rangeInfo?.projection || 'rectilinear') &&
    hasLimits(node)
  );
}
export function hasLimits(node) {
  return dimensions(node).every((dim) => {
    const { min, max } = axisInfo(node, dim);
    return Number.isFinite(min) && Number.isFinite(max);
  });
}
export function axisInfo(node, dim) {
  const info = node?.rangeInfo?.[dim] || {};
  return {
    ...info,
    scale: info.scale || node?.props?.[dim + 'scale'] || 'linear',
    min: info.min ?? node?.props?.[dim + 'min'],
    max: info.max ?? node?.props?.[dim + 'max'],
  };
}
export function sharedIds(node, dim) {
  return [node.id, ...(node['shared' + dim.toUpperCase()] || [])];
}
export function fitRule(node, dim, edits) {
  const owner = sharedIds(node, dim).find((id) => edits[id]?.[dim + 'fit']);
  return owner ? { mode: edits[owner][dim + 'fit'], margin: edits[owner][dim + 'margin'] ?? 0.05 } : null;
}

const DAY_MS = 86400000;

export function numberOrDate(text, axis) {
  const str = String(text).trim().replaceAll('−', '-');
  if (axis.unit === 'date' && /^\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,3})?)?Z?)?$/.test(str)) {
    const iso = str.replace(' ', 'T').replace(/Z$/, '');
    const stamp = Date.parse(iso + (iso.includes('T') ? 'Z' : 'T00:00:00Z'));
    if (Number.isFinite(stamp) && new Date(stamp).toISOString().slice(0, 10) === iso.slice(0, 10))
      return stamp / DAY_MS + axis.epoch;
    throw new Error('Check date and time in UTC.');
  }
  if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(str) || !Number.isFinite(Number(str)))
    throw new Error(
      axis.unit === 'date'
        ? 'Enter YYYY-MM-DD or a number.'
        : 'Enter both limits. Scientific notation such as 1.5e-4 works.'
    );
  return Number(str);
}

export function showEndpoint(value, axis) {
  if (axis.unit === 'date' && Number.isFinite(value)) {
    const millis = (value - axis.epoch) * DAY_MS;
    if (Math.abs(millis) < 8.64e15 && Math.round(millis) / DAY_MS + axis.epoch === value)
      return new Date(Math.round(millis)).toISOString().replace('.000Z', 'Z').replace('T00:00:00Z', '');
  }
  return String(value);
}

function valid(value, scale) {
  return (
    Number.isFinite(value) &&
    (scale !== 'log' || value > 0) &&
    (scale !== 'logit' || (value > 0 && value < 1))
  );
}

export function dataAt(axis, t) {
  const { min, max, scale } = axis;
  let forward = (x) => x,
    inverse = (x) => x;
  if (scale === 'log') {
    forward = Math.log;
    inverse = Math.exp;
  } else if (scale === 'asinh') {
    const width = axis.linearWidth || 1;
    forward = x => Math.asinh(x / width);
    inverse = x => width * Math.sinh(x);
  } else if (scale === 'symlog') {
    const { linthresh: l, linscale, base } = axis;
    const a = linscale / (1 - 1 / base);
    forward = (x) =>
      Math.abs(x) <= l ? a * x : Math.sign(x) * l * (a + Math.log(Math.abs(x) / l) / Math.log(base));
    inverse = (x) => (Math.abs(x) <= l * a ? x / a : Math.sign(x) * l * base ** (Math.abs(x) / l - a));
  } else if (scale === 'logit') {
    forward = (x) => Math.log(x / (1 - x));
    inverse = (x) => 1 / (1 + Math.exp(-x));
  } else if (scale !== 'linear') return null;
  const value = inverse((1 - t) * forward(min) + t * forward(max));
  return valid(value, scale) ? value : null;
}

export function cursorText(panel, point) {
  if (!panel?.box || panel?.rangeInfo?.projection !== 'rectilinear') return '';
  const [x, y, w, h] = panel.box;
  const output = [];
  for (const [dim, t] of [
    ['x', (point.x - x) / w],
    ['y', 1 - (point.y - y) / h],
  ]) {
    const axis = axisInfo(panel, dim);
    const value = dataAt(axis, t);
    if (value === null || t < -1e-6 || t > 1.000001) return '';
    const shown =
      axis.unit === 'date'
        ? showEndpoint(Math.round((value - axis.epoch) * 86400) / 86400 + axis.epoch, axis)
        : value && (Math.abs(value) < 0.0001 || Math.abs(value) >= 1e7)
          ? value.toExponential(4).replace(/\.?0+e/, 'e')
          : String(Number(value.toFixed(4)));
    output.push(dim.toUpperCase() + ' ' + shown);
  }
  return output.join('   ');
}

/** Construct one atomic change. No edits for a dimension the user didn't touch. */
export function limitPatch(nodes, ids, referenceId, rules, locked = []) {
  const targetIds = [...new Set(ids)];
  const patch = {},
    anchor = nodes.get(referenceId);
  if (!anchor || !targetIds.length) throw new Error('Choose panels to modify.');
  if (
    [referenceId, ...targetIds].some(
      (id) => dimensions(nodes.get(id)).length === 3 && !hasLimits(nodes.get(id))
    )
  )
    throw new Error(
      'This plot predates XYZ controls. Review the source and run it again to refresh the axes.'
    );
  const dims = dimensions(anchor);
  if (dims.filter((d) => rules[d]?.mode === 'window').length > 1)
    throw new Error('Fit to visible data applies to one axis at a time.');
  if (!dims.includes('z') && rules.z?.mode && rules.z.mode !== 'keep')
    throw new Error('Z limits need a 3D reference panel.');
  for (const dim of dims) {
    const rule = rules[dim] || {};
    if ((!rule.mode || rule.mode === 'keep') && !rule.scale && rule.threshold == null) continue;
    const source = axisInfo(anchor, dim);
    if (rule.scale) source.scale = rule.scale;
    const seen = new Set();
    for (const id of targetIds) {
      const node = nodes.get(id);
      if (!node || seen.has(id)) continue;
      if (!dimensions(node).includes(dim)) throw new Error('Select only 3D panels to edit Z limits.');
      const group = sharedIds(node, dim);
      if (group.some((item) => locked.includes(item))) throw new Error('A panel or shared axis is locked.');
      for (const item of group) seen.add(item);
      const axis = axisInfo(node, dim);
      if (rule.scale || rule.threshold != null) {
        const name = dim + 'scale';
        if (node.kind !== 'axes' || axis.unit || !node.props?.[name])
          throw new Error('Choose numeric axes with editable scales.');
        const scale = rule.scale || axis.scale;
        if (!['linear','log','symlog',...(dimensions(node).length === 2 ? ['logit','asinh'] : [])].includes(scale))
          throw new Error('Unsupported scale for these axes.');
        if (axis.scale !== scale) (patch[id] ||= {})[name] = scale;
        if (scale === 'symlog' && rule.threshold != null) {
          const threshold = Number(rule.threshold);
          if (!(Number.isFinite(threshold) && threshold > 0)) throw new Error('SymLog needs a positive threshold.');
          (patch[id] ||= {})[dim + 'linthresh'] = threshold;
        }
        axis.scale = scale;
      }
      if (!rule.mode || rule.mode === 'keep') continue;
      const min = dim + 'min',
        max = dim + 'max',
        fit = dim + 'fit',
        margin = dim + 'margin';
      if (node.kind === 'inset' && ['data', 'window', 'reset'].includes(rule.mode))
        throw new Error('Set the source range explicitly for insets.');
      if (rule.mode === 'reset') {
        Object.assign((patch[id] ||= {}), { [min]: null, [max]: null, [fit]: null, [margin]: null });
        continue;
      }
      if (['data', 'window'].includes(rule.mode)) {
        if (!supportsFits(node)) throw new Error('Automatic fitting needs a Cartesian or 3D panel.');
        const pad = numberOrDate(rule.margin ?? 5, {}) / 100;
        if (pad < 0 || pad > 2) throw new Error('Enter margins from 0 to 200%.');
        Object.assign((patch[id] ||= {}), { [fit]: rule.mode, [margin]: pad });
        continue;
      }
      let a = axis.min,
        b = axis.max;
      if (rule.mode === 'flip') [a, b] = [b, a];
      else if (rule.mode === 'symmetric') {
        if (!['linear', 'symlog'].includes(axis.scale) || axis.unit)
          throw new Error('Symmetry needs linear or symmetric-log numeric axes.');
        const r = Math.max(Math.abs(a), Math.abs(b));
        [a, b] = a > b ? [r, -r] : [-r, r];
      } else if (['match', 'manual'].includes(rule.mode)) {
        if (
          id !== referenceId &&
          (source.scale !== axis.scale || source.unit !== axis.unit || axis.unit === 'category')
        )
          throw new Error('Cannot match panels with different scales or unit types.');
        if (rule.mode === 'match') {
          if (group.includes(referenceId)) continue;
          [a, b] = [source.min, source.max];
          if (a > b !== axis.min > axis.max) [a, b] = [b, a];
        } else {
          a = numberOrDate(rule.min, source);
          b = numberOrDate(rule.max, source);
          if (id !== referenceId && axis.min > axis.max !== source.min > source.max) [a, b] = [b, a];
        }
      } else throw new Error('Check the range mode.');
      if (!Number.isFinite(a) || !Number.isFinite(b))
        throw new Error('Check the ' + dim.toUpperCase() + ' limits.');
      if (!valid(a, axis.scale) || !valid(b, axis.scale))
        throw new Error(
          axis.scale === 'logit' ? 'Logit limits must lie between 0 and 1.' : 'Log values must be positive.'
        );
      if (a === b) throw new Error('Enter distinct ' + dim.toUpperCase() + ' limits.');
      Object.assign((patch[id] ||= {}), { [min]: a, [max]: b });
    }
  }
  return patch;
}

/** Apply a worker-proposed interval to selected axes with one undo step. */
export function selectedRangePatch(nodes, sourceId, ids, endpoints, locked = []) {
  const panels = selectedPanels(nodes, ids);
  if (panels.length < 2 || !panels.includes(sourceId))
    throw new Error('Shift-select panels and adjust inside one of them.');
  if (
    panels.some(
      (id) =>
        nodes.get(id)?.props?.visible === false || nodes.get(id)?.rangeInfo?.projection !== 'rectilinear'
    )
  )
    throw new Error('Choose visible Cartesian panels.');
  const rules = {};
  for (const dim of ['x', 'y']) {
    const min = endpoints?.[dim + 'min'],
      max = endpoints?.[dim + 'max'];
    if (min == null && max == null) continue;
    if (!Number.isFinite(min) || !Number.isFinite(max)) throw new Error('Check the axis limits.');
    rules[dim] = { mode: 'manual', min, max };
  }
  return limitPatch(nodes, panels, sourceId, rules, locked);
}

/** Immediate guides. A committed gesture always uses Matplotlib's inverse. */
export function gestureText(panel, g) {
  if (panel?.rangeInfo?.projection !== 'rectilinear' || !panel?.box) return '';
  const [x, y, w, h] = panel.box;
  const tool = g.tool || g.node?.kind;
  const start = g.startFigure;
  const end = g.currentFigure || start;
  const details = [];
  for (const dim of ['x', 'y']) {
    if (dim === 'x' && ['hline', 'hspan', 'rangeY'].includes(tool)) continue;
    if (dim === 'y' && ['vline', 'vspan', 'rangeX'].includes(tool)) continue;
    const axis = axisInfo(panel, dim);
    const fraction = (point) => (dim === 'x' ? (point[0] - x) / w : 1 - (point[1] - y) / h);
    const a = fraction(start),
      b = fraction(end);
    const inputs =
      g.hovering || ['vline', 'hline', 'scalebar', 'pointlabel'].includes(tool) || g.type === 'dataMove'
        ? [b]
        : tool === 'rangePan'
          ? [a - b, 1 + a - b]
          : [Math.min(a, b), Math.max(a, b)];
    const values = inputs.map((t) => dataAt(axis, t));
    if (values.some((v) => v === null)) continue;
    const strings = values.map((value) =>
      axis.unit === 'date'
        ? showEndpoint(Math.round(value * 86400) / 86400, axis)
        : String(Number(value.toPrecision(5)))
    );
    details.push(dim.toUpperCase() + ' ' + strings.join(' → '));
  }
  return details.join('  ·  ');
}
