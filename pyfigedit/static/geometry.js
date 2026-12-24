/* Pure figure-coordinate geometry. No browser or plotting dependencies. */
export const EPSILON = 1e-9;
export const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
export function rect(box) {
  const [x = 0, y = 0, w = 0, h = 0] = box || [];
  return [w < 0 ? x + w : x, h < 0 ? y + h : y, Math.abs(w), Math.abs(h)];
}
export function union(boxes) {
  let x = Infinity, y = Infinity, right = -Infinity, bottom = -Infinity;
  for (const box of boxes) {
    if (!box) continue;
    const [a, b, w, h] = rect(box);
    x = Math.min(x, a);
    y = Math.min(y, b);
    right = Math.max(right, a + w);
    bottom = Math.max(bottom, b + h);
  }
  return x === Infinity ? null : [x, y, right - x, bottom - y];
}
export function contains(box, point, padding = [0, 0]) {
  const [x, y, w, h] = rect(box);
  return (
    point[0] >= x - padding[0] &&
    point[0] <= x + w + padding[0] &&
    point[1] >= y - padding[1] &&
    point[1] <= y + h + padding[1]
  );
}
export function intersects(a, b) {
  const [x, y, w, h] = rect(a),
    [u, v, p, q] = rect(b);
  return x <= u + p && x + w >= u && y <= v + q && y + h >= v;
}
export function distanceToSegment(point, a, b, scale = [1, 1]) {
  const px = point[0] * scale[0],
    py = point[1] * scale[1];
  const ax = a[0] * scale[0],
    ay = a[1] * scale[1];
  const bx = b[0] * scale[0],
    by = b[1] * scale[1];
  const dx = bx - ax,
    dy = by - ay;
  const t = clamp(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1), 0, 1);
  return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}
export function hitDistance(node, point, scale, tolerance = 6) {
  if (node.props?.visible === false || !node.box) return Infinity;
  if (node.clipBox && !contains(node.clipBox, point, [0.5 / scale[0], 0.5 / scale[1]])) return Infinity;
  const padding = [tolerance / scale[0], tolerance / scale[1]];
  if (!contains(node.box, point, padding)) return Infinity;
  if (node._markerPairs?.length) {
    let nearest = Infinity;
    const points = node._markerPairs;
    for (let i = 0; i < points.length; i += 2) {
      const p = [points[i], points[i + 1]];
      nearest = Math.min(nearest, distanceToSegment(point, p, p, scale));
    }
    return nearest <= tolerance ? nearest : Infinity;
  }
  if (node.paths?.length) {
    let nearest = Infinity;
    for (const path of node.paths) {
      if (path.length === 1) nearest = Math.min(nearest, distanceToSegment(point, path[0], path[0], scale));
      for (let i = 1; i < path.length; i++)
        nearest = Math.min(nearest, distanceToSegment(point, path[i - 1], path[i], scale));
    }
    return nearest <= tolerance ? nearest : Infinity;
  }
  if (node.points?.length) {
    let nearest = Infinity;
    for (const p of node.points) nearest = Math.min(nearest, distanceToSegment(point, p, p, scale));
    return nearest <= tolerance ? nearest : Infinity;
  }
  return contains(node.box, point) ? 0 : Infinity;
}

// A short marker series can span an entire panel even though the pointer
// misses every dot. Build a bounded grid in figure space once per scene.
// This only rejects impossible hits. The normal distance and priority tests
// still visit all remaining rows in their original order, including ties.
export function pointIndex(rows) {
  if (rows.length < 512) return null;
  const side = 128, maxPoints = 1000000;
  const cell = n => Math.max(0, Math.min(side - 1, Math.floor(n * side)));
  const starts = new Uint32Array(side * side + 1);
  const indexed = new Uint8Array(rows.length);
  function visit(node, put) {
    const points = node._markerPairs;
    if (points) {
      for (let j = 0; j < points.length; j += 2)
        put(cell(points[j + 1]) * side + cell(points[j]));
    } else {
      for (const [p] of node.paths) put(cell(p[1]) * side + cell(p[0]));
    }
  }
  let count = 0, maxStroke = 0;
  for (let i = 0; i < rows.length; i++) {
    const { node, stroke } = rows[i];
    if (node.kind !== 'line' || node.props?.linestyle !== 'none' || !Number.isFinite(stroke)) continue;
    const size = node._markerPairs ? node._markerPairs.length / 2 :
      (node.paths?.every(p => p.length === 1) ? node.paths.length : 0);
    if (!size) continue;
    if (count + size > maxPoints) break;
    indexed[i] = 1;
    count += size;
    maxStroke = Math.max(maxStroke, stroke);
    visit(node, slot => starts[slot + 1]++);
  }
  if (count < 512) return null;
  for (let i = 1; i < starts.length; ++i) starts[i] += starts[i - 1];
  const slots = new Uint32Array(count), next = starts.slice(), skip = indexed.slice();
  for (let i = 0; i < rows.length; ++i) {
    if (!indexed[i]) continue;
    visit(rows[i].node, slot => { slots[next[slot]++] = i; });
  }
  return ([x, y], scale, halfPoint) => {
    const r = Math.max(5, maxStroke * halfPoint + 3);
    const dx = r / scale[0], dy = r / scale[1];
    const left = cell(x - dx), right = cell(x + dx);
    const top = cell(y - dy), bottom = cell(y + dy);
    skip.set(indexed);
    for (let j = top; j <= bottom; ++j) {
      const end = starts[j * side + right + 1];
      for (let k = starts[j * side + left]; k < end; ++k) skip[slots[k]] = 0;
    }
    return skip;
  };
}
export function normalizeGroups(groups) {
  if (Array.isArray(groups))
    return new Map(groups.map((g) => [g.id, { ...g, children: g.children || g.members || [] }]));
  return new Map(
    Object.entries(groups || {}).map(([id, group]) => [
      id,
      {
        ...(Array.isArray(group) ? {} : group),
        id,
        children: Array.isArray(group) ? group : group.children || group.members || [],
      },
    ])
  );
}
export function expandIds(ids, groups, nodes, visited = new Set()) {
  const result = [];
  for (const id of ids || []) {
    if (visited.has(id)) continue;
    visited.add(id);
    if (groups.has(id)) result.push(...expandIds(groups.get(id).children, groups, nodes, visited));
    else if (nodes.has(id)) result.push(id);
  }
  return result;
}
export function groupBounds(id, groups, nodes, overrides = new Map()) {
  return union(expandIds([id], groups, nodes).map((child) => overrides.get(child) || nodes.get(child)?.box));
}
export function movableNodes(ids, groups, nodes) {
  const expanded = expandIds(ids, groups, nodes)
    .map((id) => nodes.get(id))
    .filter((n) => n.move && n.props?.visible !== false && !n.locked);
  const chosen = new Set(expanded.map((n) => n.id));
  return expanded.filter((node) => {
    let parent = node.parent;
    const seen = new Set();
    while (parent && !seen.has(parent)) {
      if (chosen.has(parent) && ['position', 'inset'].includes(nodes.get(parent)?.move)) return false;
      seen.add(parent);
      parent = nodes.get(parent)?.parent;
    }
    return true;
  });
}
export function movePatch(node, dx, dy, parentBox = null) {
  // Data guides require an inverse axes transform on the server. Never convert
  // their screen displacement into an unrelated page offset.
  if (node.move === 'data') return null;
  if (node.move === 'inset') {
    if (!parentBox || Math.abs(parentBox[2]) < EPSILON || Math.abs(parentBox[3]) < EPSILON) return null;
    return {
      x: (Number(node.props?.x) || 0) + dx / parentBox[2],
      y: (Number(node.props?.y) || 0) + dy / parentBox[3],
    };
  }
  if (node.moveAxis === 'x') return dx ? { dx: (Number(node.props?.dx) || 0) + dx } : null;
  if (node.moveAxis === 'y') return dy ? { dy: (Number(node.props?.dy) || 0) + dy } : null;
  if (node.move === 'offset')
    return { dx: (Number(node.props?.dx) || 0) + dx, dy: (Number(node.props?.dy) || 0) + dy };
  if (node.move === 'position')
    return { x: (Number(node.props?.x) || 0) + dx, y: (Number(node.props?.y) || 0) + dy };
  return null;
}
export function resizePatch(node, before, after, parentBox = null) {
  if (node.move === 'data') return null;
  const sx = Math.abs(before[2]) > EPSILON ? after[2] / before[2] : 1;
  const sy = Math.abs(before[3]) > EPSILON ? after[3] / before[3] : 1;
  const p = node.props || {},
    b = rect(node.box);
  const x = after[0] + (b[0] - before[0]) * sx,
    y = after[1] + (b[1] - before[1]) * sy;
  let patch;
  if (node.move === 'inset') {
    if (!parentBox || Math.abs(parentBox[2]) < EPSILON || Math.abs(parentBox[3]) < EPSILON) return null;
    const anchorX = parentBox[0] + Number(p.x) * parentBox[2],
      anchorY = parentBox[1] + Number(p.y) * parentBox[3];
    patch = {
      x: (after[0] + (anchorX - before[0]) * sx - parentBox[0]) / parentBox[2],
      y: (after[1] + (anchorY - before[1]) * sy - parentBox[1]) / parentBox[3],
    };
  } else if (node.move === 'position' && Number.isFinite(Number(p.x)) && Number.isFinite(Number(p.y))) {
    // An arrow's native start can be its bounding box's right/bottom edge.
    // Apply the affine transform to its anchor, preserving signed direction.
    patch = {
      x: after[0] + (Number(p.x) - before[0]) * sx,
      y: after[1] + (Number(p.y) - before[1]) * sy,
    };
  } else if (node.move === 'offset' && 'size' in p) {
    const hx = p.ha === 'right' ? 1 : p.ha === 'center' ? 0.5 : 0;
    const vy = p.va === 'top' ? 0 : p.va === 'center' || p.va === 'center_baseline' ? 0.5 : 1;
    const ax = b[0] + b[2] * hx,
      ay = b[1] + b[3] * vy;
    patch = movePatch(node, after[0] + (ax - before[0]) * sx - ax, after[1] + (ay - before[1]) * sy - ay);
  } else patch = movePatch(node, x - b[0], y - b[1]);
  if (!patch) return null;
  if (node.resize) {
    if ('w' in p) patch.w = Number(p.w) * sx;
    if ('h' in p) patch.h = Number(p.h) * sy;
  }
  if ('size' in p && node.move && !node.resize)
    patch.size = Math.max(1, Number(p.size) * Math.sqrt(Math.abs(sx * sy)));
  return patch;
}

export function owningPanel(id, nodes) {
  const seen = new Set();
  let node = nodes.get(id);
  while (node && !seen.has(node.id)) {
    seen.add(node.id);
    if (
      node.kind === 'axes' ||
      (node.kind === 'inset' &&
        ['xmin', 'xmax', 'ymin', 'ymax'].every((key) => Number.isFinite(Number(node.props?.[key]))))
    )
      return node;
    node = nodes.get(node.parent || node.props?.panel);
  }
  return null;
}

export function resolveDataPanel(point, selection, groups, nodes, candidates = nodes.values()) {
  const drawable = (node) => {
    if (!node?.box || node.box[2] <= EPSILON || node.box[3] <= EPSILON || !contains(node.box, point))
      return false;
    const seen = new Set();
    while (node && !seen.has(node.id)) {
      if (node.props?.visible === false) return false;
      seen.add(node.id);
      node = nodes.get(node.parent);
    }
    return true;
  };
  const selected = expandIds(selection, groups, nodes);
  for (const id of [...selected].reverse()) {
    const panel = owningPanel(id, nodes);
    if (drawable(panel)) return panel;
  }
  // Explicit panel choice handles twinx. Otherwise later, higher-zorder native
  // axes win; a parent axes stays the default over an incidental inset.
  let best = null, bestZ = -Infinity, inset = null;
  for (const node of candidates) {
    if (node.kind === 'axes' && drawable(node)) {
      const z = Number(node.props?.zorder ?? node.zorder) || 0;
      if (z >= bestZ) {
        best = node;
        bestZ = z;
      }
    } else if (node.kind === 'inset' && owningPanel(node.id, nodes)?.id === node.id && drawable(node))
      inset = node;
  }
  return best || inset;
}

export function dataGestureEnd(tool, start, point, panelBox, screenScale, constrain = false) {
  let end = [...point];
  if (tool === 'rangePan') {
    if (constrain) {
      if (Math.abs((end[0] - start[0]) * screenScale[0]) >= Math.abs((end[1] - start[1]) * screenScale[1]))
        end[1] = start[1];
      else end[0] = start[0];
    }
  } else {
    const box = rect(panelBox);
    end = [clamp(end[0], box[0], box[0] + box[2]), clamp(end[1], box[1], box[1] + box[3])];
  }
  return end;
}

export function meaningfulDataGesture(tool, start, end, screenScale, minimum = 5) {
  const dx = Math.abs(end[0] - start[0]) * screenScale[0],
    dy = Math.abs(end[1] - start[1]) * screenScale[1];
  if (['rangeX', 'vspan'].includes(tool)) return dx >= minimum;
  if (['rangeY', 'hspan'].includes(tool)) return dy >= minimum;
  if (['rangeXY', 'inset'].includes(tool)) return dx >= minimum && dy >= minimum;
  return Math.hypot(dx, dy) >= 3;
}
export function resizeBox(box, handle, delta, constrain = false, centered = false, minimum = [0.001, 0.001]) {
  const [x, y, w, h] = rect(box);
  let l = x,
    t = y,
    r = x + w,
    b = y + h;
  const [dx, dy] = delta;
  if (handle.includes('w')) l += dx;
  if (handle.includes('e')) r += dx;
  if (handle.includes('n')) t += dy;
  if (handle.includes('s')) b += dy;
  if (centered) {
    if (handle.includes('w')) r -= dx;
    if (handle.includes('e')) l -= dx;
    if (handle.includes('n')) b -= dy;
    if (handle.includes('s')) t -= dy;
  }
  if (constrain && w > EPSILON && h > EPSILON) {
    const ratio = w / h;
    let nw = Math.max(minimum[0], r - l),
      nh = Math.max(minimum[1], b - t);
    if (!/[ew]/.test(handle)) nw = nh * ratio;
    else if (!/[ns]/.test(handle)) nh = nw / ratio;
    else if (Math.abs(nw / w - 1) > Math.abs(nh / h - 1)) nh = nw / ratio;
    else nw = nh * ratio;
    if (centered || !/[ew]/.test(handle)) {
      l = x + w / 2 - nw / 2;
      r = l + nw;
    } else if (handle.includes('w')) l = r - nw;
    else r = l + nw;
    if (centered || !/[ns]/.test(handle)) {
      t = y + h / 2 - nh / 2;
      b = t + nh;
    } else if (handle.includes('n')) t = b - nh;
    else b = t + nh;
  }
  if (r - l < minimum[0]) {
    if (handle.includes('w')) l = r - minimum[0];
    else r = l + minimum[0];
  }
  if (b - t < minimum[1]) {
    if (handle.includes('n')) t = b - minimum[1];
    else b = t + minimum[1];
  }
  return [l, t, r - l, b - t];
}

/* Snap in physical screen pixels; figure x/y scales may be different. */
// Call once at drag start and pass the result to snapMove: a packed [x, y, width, height, ...] snapshot.
export function prepareSnap(candidates) {
  if (candidates instanceof Float64Array) return candidates;
  const count = candidates.length,
    packed = new Float64Array(count * 4);
  for (let i = 0, k = 0; i < count; i++, k += 4) {
    const item = candidates[i],
      target = rect(item.box || item);
    packed[k] = target[0];
    packed[k + 1] = target[1];
    packed[k + 2] = target[2];
    packed[k + 3] = target[3];
  }
  return packed;
}

// Takes prepareSnap() output or a plain array; plain arrays are re-read on every call, never cached.
export function snapMove(box, candidates, scale, tolerance = 5) {
  const packed = prepareSnap(candidates),
    length = packed.length,
    moving = rect(box),
    corrections = [0, 0],
    guides = [];
  for (let axis = 0; axis < 2; axis++) {
    const cross = 1 - axis,
      origin = moving[axis],
      size = moving[axis + 2],
      anchors = [origin, origin + size / 2, origin + size],
      crossStart = moving[cross],
      crossEnd = crossStart + moving[cross + 2],
      reach = tolerance / scale[axis],
      leftLimit = origin + reach,
      rightLimit = origin + size - reach;
    let best = reach + EPSILON,
      delta = 0,
      value = 0,
      hit = -1,
      leftEnd = -Infinity,
      rightStart = Infinity;
    for (let k = 0; k < length; k += 4) {
      const start = packed[k + axis],
        extent = packed[k + axis + 2],
        middle = start + extent / 2,
        end = start + extent,
        side = packed[k + cross];
      // Original visiting order with strict <, so the first of any tie still wins.
      for (let i = 0; i < 3; i++) {
        const anchor = anchors[i];
        let d = start - anchor;
        if (Math.abs(d) < best) {
          best = Math.abs(d);
          delta = d;
          value = start;
          hit = k;
        }
        d = middle - anchor;
        if (Math.abs(d) < best) {
          best = Math.abs(d);
          delta = d;
          value = middle;
          hit = k;
        }
        d = end - anchor;
        if (Math.abs(d) < best) {
          best = Math.abs(d);
          delta = d;
          value = end;
          hit = k;
        }
      }
      if (side <= crossEnd && side + packed[k + cross + 2] >= crossStart) {
        // The closest boundaries on each side are sufficient, irrespective of input order.
        if (end <= leftLimit && end > leftEnd) leftEnd = end;
        if (start >= rightLimit && start < rightStart) rightStart = start;
      }
    }
    // An object centered in an open interval gives exactly equal adjacent gaps.
    // A missing side is still infinite here, so its delta is infinite or NaN and never wins.
    const gapStart = (leftEnd + rightStart - size) / 2,
      gapDelta = gapStart - origin;
    if (Math.abs(gapDelta) < best) {
      corrections[axis] = gapDelta;
      guides.push({
        axis,
        kind: 'gap',
        value: crossStart + moving[cross + 2] / 2,
        spans: [
          [leftEnd, gapStart],
          [gapStart + size, rightStart],
        ],
        gap: Math.max(0, (rightStart - leftEnd - size) / 2),
      });
    } else if (hit >= 0) {
      corrections[axis] = delta;
      guides.push({
        axis,
        value,
        from: Math.min(crossStart, packed[hit + cross]),
        to: Math.max(crossEnd, packed[hit + cross] + packed[hit + cross + 2]),
        kind: 'align',
      });
    }
  }
  return { delta: corrections, guides };
}

export function alignmentDeltas(boxes, mode, reference = null) {
  const bounds = reference || union(boxes.map((item) => item.box));
  if (!bounds) return new Map();
  const result = new Map();
  for (const { id, box } of boxes) {
    const [x, y, w, h] = rect(box),
      [rx, ry, rw, rh] = bounds;
    let dx = 0,
      dy = 0;
    if (mode === 'left') dx = rx - x;
    if (mode === 'cx' || mode === 'center' || mode === 'center-x' || mode === 'horizontal-center')
      dx = rx + rw / 2 - x - w / 2;
    if (mode === 'right') dx = rx + rw - x - w;
    if (mode === 'top') dy = ry - y;
    if (mode === 'cy' || mode === 'middle' || mode === 'center-y' || mode === 'vertical-center')
      dy = ry + rh / 2 - y - h / 2;
    if (mode === 'bottom') dy = ry + rh - y - h;
    result.set(id, [dx, dy]);
  }
  return result;
}
/** Align rigid selection boxes and expose the exact target for the SVG preview. */
export function alignmentPlan(boxes, mode, relative = 'selection') {
  if (!boxes.length) return null;
  const page = [0, 0, 1, 1];
  const area = (item) => Math.abs(item.box[2] * item.box[3]);
  let fixed;
  if (relative === 'first') fixed = boxes[0];
  if (relative === 'last') fixed = boxes.at(-1);
  if (relative === 'largest' || relative === 'smallest')
    fixed = boxes.reduce((a, b) =>
      (relative === 'largest' ? area(b) > area(a) : area(b) < area(a)) ? b : a
    );
  if (fixed && boxes.length < 2) return null;
  const target = rect(
    fixed?.box || (relative === 'page' || boxes.length === 1 ? page : union(boxes.map((item) => item.box)))
  );
  const deltas = alignmentDeltas(boxes, mode, target);
  if (fixed) deltas.delete(fixed.id);
  const moved = boxes.map(({ id, box }) => {
    const [dx, dy] = deltas.get(id) || [0, 0];
    const [x, y, w, h] = rect(box);
    return [x + dx, y + dy, w, h];
  });
  const axis = ['left', 'cx', 'right'].includes(mode) ? 0 : 1;
  const fraction = { left: 0, top: 0, cx: 0.5, cy: 0.5, right: 1, bottom: 1 }[mode];
  const value = target[axis] + fraction * target[axis + 2];
  const extent = union([...moved, target]);
  return {
    deltas,
    moved,
    target,
    fixed: fixed?.id,
    guide: { kind: 'align', axis, value, from: extent[1 - axis], to: extent[1 - axis] + extent[3 - axis] },
  };
}

export function distributionDeltas(boxes, axis = 'x') {
  const index = axis === 'y' || axis === 'vertical' ? 1 : 0,
    extent = index + 2;
  const sorted = boxes
    .map((item) => ({ ...item, box: rect(item.box) }))
    .sort((a, b) => a.box[index] - b.box[index]);
  const result = new Map();
  if (sorted.length < 3) return result;
  const start = sorted[0].box[index],
    last = sorted.at(-1).box;
  const total = sorted.reduce((sum, item) => sum + item.box[extent], 0);
  const gap = (last[index] + last[extent] - start - total) / (sorted.length - 1);
  let cursor = start;
  for (const item of sorted) {
    const delta = [0, 0];
    delta[index] = cursor - item.box[index];
    result.set(item.id, delta);
    cursor += item.box[extent] + gap;
  }
  return result;
}
