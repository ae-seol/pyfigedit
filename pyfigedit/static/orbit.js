// Only camera movement uses this view. The committed Matplotlib canvas and
// its full-resolution printed result remain independent of the preview.
const radians = Math.PI / 180;
const bound = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const dot = (v, p) => v[0] * p[0] + v[1] * p[1] + v[2] * p[2];

export function basis({ azimuth, elevation, roll = 0, verticalAxis = 2 }) {
  const a = azimuth * radians,
    e = elevation * radians,
    r = roll * radians;
  const ca = Math.cos(a),
    sa = Math.sin(a),
    ce = Math.cos(e),
    se = Math.sin(e);
  const cr = Math.cos(r),
    sr = Math.sin(r);
  const axes = [
    [-sa * cr + ca * se * sr, ca * cr + sa * se * sr, -ce * sr],
    [-sa * sr - ca * se * cr, ca * sr - sa * se * cr, ce * cr],
    [ca * ce, sa * ce, se],
  ];
  // Match Axes3D._roll_to_vertical while keeping the input geometry in XYZ.
  if (verticalAxis === 0) return axes.map(([x, y, z]) => [z, x, y]);
  if (verticalAxis === 1) return axes.map(([x, y, z]) => [y, z, x]);
  return axes;
}

function bytes(raw) {
  if (typeof Uint8Array.fromBase64 === 'function') return Uint8Array.fromBase64(raw);
  const s = atob(raw),
    data = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) data[i] = s.charCodeAt(i);
  return data;
}
function rgba(data, i = 0) {
  const k = data.length === 4 ? 0 : 4 * i;
  return 'rgba(' + data[k] + ',' + data[k + 1] + ',' + data[k + 2] + ',' + data[k + 3] / 255 + ')';
}
function decode(spec) {
  for (const part of spec.batches) {
    part.xyz = new Float32Array(bytes(part.xyz).buffer);
    part.colors = bytes(part.colors);
    if (part.starts) part.starts = bytes(part.starts);
    if (part.colors.length === 4) part.color = rgba(part.colors);
    part.width = part.width || 1;
  }
  return spec;
}

export function projection(spec, pose) {
  const axes = basis(pose);
  const aspect = [...spec.aspect];
  const oldLength = Math.hypot(...aspect);
  if (pose.zAspect != null) aspect[2] = aspect[0] * pose.zAspect;
  const scale = oldLength / Math.hypot(...aspect);
  const [u, v, w] = axes.map((axis) => axis.map((x, i) => x * aspect[i] * scale));
  const invFocal = pose.projection === 'ortho' ? 0 : 1 / spec.focal;
  return { u, v, w, d: spec.distance, invFocal };
}

function projectBatch(part, camera, area) {
  const { u, v, w, d, invFocal } = camera;
  const { cx, cy, sx, sy } = area;
  const xyz = part.xyz;
  const output = (part.screen ||= new Float32Array(xyz.length));
  let sum = 0;
  for (let i = 0; i < xyz.length; i += 3) {
    const x = xyz[i],
      y = xyz[i + 1],
      z = xyz[i + 2];
    const depth = w[0] * x + w[1] * y + w[2] * z;
    const divisor = 1 / Math.max(0.01, d - depth * invFocal);
    output[i] = cx + (u[0] * x + u[1] * y + u[2] * z) * divisor * sx;
    output[i + 1] = cy - (v[0] * x + v[1] * y + v[2] * z) * divisor * sy;
    output[i + 2] = depth;
    sum += depth;
  }
  part.depth = sum / xyz.length;
}

function paintBox(ctx, spec, camera, area) {
  if (!spec.frame) return;
  const { cx, cy, sx, sy, w, h } = area;
  const { u, v, w: look, d, invFocal } = camera;
  const project = (p) => {
    const k = 1 / (d - dot(look, p) * invFocal);
    return [cx + dot(u, p) * k * sx, cy - dot(v, p) * k * sy];
  };
  const far = look.map((x) => (x > 0 ? -0.5 : 0.5));
  const near = far.map((x) => -x);
  const colors = ['#cb4c4c', '#16845d', '#3665c5'];
  const size = bound(Math.min(w, h) * 0.023, 10, 22);
  ctx.font = '600 ' + size + 'px Inter, sans-serif';
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'center';
  ctx.lineWidth = bound(size / 13, 0.7, 2);
  for (let axis = 0; axis < 3; axis++) {
    const a = (axis + 1) % 3,
      b = (axis + 2) % 3;
    const corner = (x, y) => {
      const p = [...far];
      p[a] = x;
      p[b] = y;
      return project(p);
    };
    ctx.beginPath();
    ctx.moveTo(...corner(-0.5, -0.5));
    ctx.lineTo(...corner(0.5, -0.5));
    ctx.lineTo(...corner(0.5, 0.5));
    ctx.lineTo(...corner(-0.5, 0.5));
    ctx.closePath();
    ctx.fillStyle = ['#f1f4f8', '#f6f8fb', '#eaf0f7'][axis];
    ctx.fill();
    ctx.strokeStyle = '#bcc8d7';
    ctx.stroke();
    if (spec.grid) {
      ctx.beginPath();
      for (let i = 1; i < 5; i++) {
        const x = i / 5 - 0.5;
        ctx.moveTo(...corner(x, -0.5));
        ctx.lineTo(...corner(x, 0.5));
        ctx.moveTo(...corner(-0.5, x));
        ctx.lineTo(...corner(0.5, x));
      }
      ctx.strokeStyle = '#d1dae6';
      ctx.stroke();
    }
  }
  for (let axis = 0; axis < 3; axis++) {
    const p = [...near];
    p[axis] = far[axis];
    const q = [...p];
    q[(axis + 1) % 3] = far[(axis + 1) % 3];
    const t = [...q];
    t[axis] = near[axis];
    const from = project(q),
      to = project(t);
    ctx.strokeStyle = colors[axis];
    ctx.beginPath();
    ctx.moveTo(...from);
    ctx.lineTo(...to);
    ctx.stroke();
    const x = (from[0] + to[0]) / 2,
      y = (from[1] + to[1]) / 2;
    const length = Math.max(1, Math.hypot(x - cx, y - cy));
    ctx.fillStyle = colors[axis];
    ctx.fillText(
      'XYZ'[axis],
      bound(x + (size * 1.25 * (x - cx)) / length, size, w - size),
      bound(y + (size * 1.25 * (y - cy)) / length, size, h - size)
    );
  }
}

function paintPath(ctx, part, unit) {
  const xy = part.screen;
  if (part.mode === 'points') {
    const radius = bound((part.width * unit) / 2, 1.1, 24);
    if (part.color) {
      ctx.fillStyle = part.color;
      ctx.beginPath();
    }
    for (let i = 0; i < xy.length; i += 3) {
      if (!part.color) {
        ctx.fillStyle = rgba(part.colors, i / 3);
        ctx.beginPath();
      }
      ctx.moveTo(xy[i] + radius, xy[i + 1]);
      ctx.arc(xy[i], xy[i + 1], radius, 0, 2 * Math.PI);
      if (!part.color) ctx.fill();
    }
    if (part.color) ctx.fill();
    return;
  }
  ctx.beginPath();
  for (let i = 0, j = 0; i < xy.length; i += 3, j++) {
    if (!i || part.starts[j]) ctx.moveTo(xy[i], xy[i + 1]);
    else ctx.lineTo(xy[i], xy[i + 1]);
  }
  if (part.mode === 'fill') {
    ctx.fillStyle = part.color;
    ctx.fill('nonzero');
  } else {
    ctx.strokeStyle = part.color;
    ctx.lineWidth = bound(unit * part.width, 0.65, 20);
    ctx.stroke();
  }
}

// WebGL depth testing keeps intersecting surfaces and point clouds fast.
// Positions and colors are uploaded once. Rotating only replaces uniforms.
function upload(canvas, batches) {
  if (!batches.length) return null;
  const gl = canvas.getContext('webgl2', { alpha: true, preserveDrawingBuffer: false, antialias: true });
  if (!gl) return null;
  const program = gl.createProgram();
  function shader(kind, src) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    gl.attachShader(program, s);
    gl.deleteShader(s);
  }
  shader(
    gl.VERTEX_SHADER,
    [
      '#version 300 es',
      'layout(location=0) in vec3 p;',
      'layout(location=1) in vec4 color;',
      'uniform mat3 cam;',
      'uniform vec4 view;',
      'uniform vec2 lens;',
      'uniform float size;',
      'out vec4 tint;',
      'void main(){',
      ' vec3 r=cam*p;',
      ' float q=max(0.01,lens.x-lens.y*r.z);',
      ' gl_Position=vec4(view.xy*q+view.zw*r.xy,-r.z,q);',
      ' gl_PointSize=size;',
      ' tint=color;',
      '}',
    ].join('\n')
  );
  shader(
    gl.FRAGMENT_SHADER,
    [
      '#version 300 es',
      'precision mediump float;',
      'uniform bool points;',
      'in vec4 tint;',
      'out vec4 pixel;',
      'void main(){',
      ' if(points && distance(gl_PointCoord,vec2(0.5))>0.5)discard;',
      ' pixel=tint;',
      '}',
    ].join('\n')
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }
  const params = {};
  for (const key of ['cam', 'lens', 'view', 'size', 'points'])
    params[key] = gl.getUniformLocation(program, key);
  const buffers = [],
    draws = [];
  function attribute(index, values, n, type) {
    const buffer = gl.createBuffer();
    buffers.push(buffer);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, values, gl.STATIC_DRAW);
    gl.vertexAttribPointer(index, n, type, index === 1, 0, 0);
    gl.enableVertexAttribArray(index);
  }
  for (const part of batches) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    attribute(0, part.xyz, 3, gl.FLOAT);
    let colors = part.colors;
    const n = part.xyz.length / 3;
    if (colors.length > 4 && part.mode === 'mesh') {
      const expanded = new Uint8Array(4 * n);
      for (let i = 0; i < n; i++) {
        const k = Math.floor(i / 3) * 4;
        expanded[i * 4] = colors[k];
        expanded[i * 4 + 1] = colors[k + 1];
        expanded[i * 4 + 2] = colors[k + 2];
        expanded[i * 4 + 3] = colors[k + 3];
      }
      colors = expanded;
    }
    if (colors.length > 4) attribute(1, colors, 4, gl.UNSIGNED_BYTE);
    draws.push({ part, vao, n, tint: colors.length === 4 ? Array.from(colors, (x) => x / 255) : null });
  }
  gl.enable(gl.DEPTH_TEST);
  gl.depthFunc(gl.LEQUAL);
  gl.enable(gl.BLEND);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  return {
    draw({ u, v, w, d, invFocal }, a) {
      if (gl.isContextLost()) return false;
      gl.viewport(0, 0, a.w, a.h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(program);
      gl.uniformMatrix3fv(params.cam, false, [u[0], v[0], w[0], u[1], v[1], w[1], u[2], v[2], w[2]]);
      gl.uniform4f(
        params.view,
        (2 * a.cx) / a.w - 1,
        1 - (2 * a.cy) / a.h,
        (2 * a.sx) / a.w,
        (2 * a.sy) / a.h
      );
      gl.uniform2f(params.lens, d, invFocal);
      for (const { part, vao, n, tint } of draws) {
        gl.bindVertexArray(vao);
        if (tint) gl.vertexAttrib4fv(1, tint);
        const points = part.mode === 'points';
        gl.uniform1i(params.points, points);
        gl.uniform1f(params.size, bound(part.width * a.unit, 2, 50));
        gl.drawArrays(points ? gl.POINTS : gl.TRIANGLES, 0, n);
      }
      gl.bindVertexArray(null);
      return true;
    },
    destroy() {
      for (const { vao } of draws) gl.deleteVertexArray(vao);
      for (const buffer of buffers) gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
    },
  };
}

// Raster fallback for browsers with GPU rendering disabled. Each row of a
// triangle has an affine depth increment. No per-pixel canvas API calls.
function raster(part, rgbaData, zbuffer, w, h) {
  const a = part.screen,
    colors = part.colors;
  for (let k = 0; k < a.length; k += 9) {
    const x0 = a[k],
      y0 = a[k + 1],
      z0 = a[k + 2];
    const x1 = a[k + 3],
      y1 = a[k + 4],
      z1 = a[k + 5],
      x2 = a[k + 6],
      y2 = a[k + 7],
      z2 = a[k + 8];
    const det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (Math.abs(det) < 0.0001) continue;
    const dx = ((z1 - z0) * (y2 - y0) - (z2 - z0) * (y1 - y0)) / det;
    const dy = ((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / det;
    const top = Math.max(0, Math.ceil(Math.min(y0, y1, y2))),
      bottom = Math.min(h - 1, Math.floor(Math.max(y0, y1, y2)));
    const c = colors.length === 4 ? 0 : (k / 9) * 4;
    for (let y = top; y <= bottom; y++) {
      const e0 = y0 > y !== y1 > y ? x0 + ((x1 - x0) * (y - y0)) / (y1 - y0) : NaN;
      const e1 = y1 > y !== y2 > y ? x1 + ((x2 - x1) * (y - y1)) / (y2 - y1) : NaN;
      const e2 = y2 > y !== y0 > y ? x2 + ((x0 - x2) * (y - y2)) / (y0 - y2) : NaN;
      const xa = Number.isNaN(e0) ? e1 : e0,
        xb = Number.isNaN(e2) ? e1 : e2;
      const left = Math.max(0, Math.ceil(Math.min(xa, xb))),
        right = Math.min(w - 1, Math.floor(Math.max(xa, xb)));
      let z = z0 + (left - x0) * dx + (y - y0) * dy;
      for (let i = y * w + left; i <= y * w + right; i++, z += dx) {
        if (z < zbuffer[i]) continue;
        zbuffer[i] = z;
        rgbaData[i * 4] = colors[c];
        rgbaData[i * 4 + 1] = colors[c + 1];
        rgbaData[i * 4 + 2] = colors[c + 2];
        rgbaData[i * 4 + 3] = colors[c + 3];
      }
    }
  }
}

function makeStage(host) {
  const paper = host.querySelector('.pfe-vp-paper');
  const doc = host.ownerDocument;
  const root = doc.createElement('div');
  root.className = 'orbit-preview';
  root.hidden = true;
  root.setAttribute('aria-hidden', 'true');
  const background = doc.createElement('img');
  background.alt = '';
  background.draggable = false;
  const [back, gpu, front] = Array.from({ length: 3 }, () => doc.createElement('canvas'));
  const base = back.getContext('2d'),
    pen = front.getContext('2d');
  const badge = doc.createElement('span');
  badge.className = 'orbit-readout';
  root.append(background, back, gpu, front, badge);
  paper.append(root);
  let active = null,
    renderer = null,
    area = null,
    bitmap = null,
    zbuffer = null;
  function set(data) {
    if (active === data) return;
    renderer?.destroy();
    const solid = data.batches.filter(
      (b) => b.mode === 'mesh' || (b.mode === 'points' && b.xyz.length > 15000)
    );
    for (const b of solid) b.accelerated = true;
    try {
      renderer = upload(gpu, solid);
    } catch {
      renderer = null;
    }
    root.dataset.renderer = renderer ? 'webgl2' : 'canvas';
    gpu.hidden = !renderer;
    background.hidden = !data.backdrop;
    if (data.backdrop) background.src = data.backdrop;
    active = data;
    area = null;
  }
  function resize() {
    const s = active;
    const [x, y, bw, bh] = s.box;
    const [left, top, width, height] = s.crop || [x, y, bw, bh];
    const b = paper.getBoundingClientRect();
    const ratio = Math.min(
      1.55,
      doc.defaultView.devicePixelRatio || 1,
      (renderer ? 1150 : 780) / Math.max(1, b.width * width, b.height * height)
    );
    const w = Math.max(1, Math.round(b.width * width * ratio)),
      h = Math.max(1, Math.round(b.height * height * ratio));
    Object.assign(root.style, {
      left: left * 100 + '%',
      top: top * 100 + '%',
      width: width * 100 + '%',
      height: height * 100 + '%',
    });
    for (const target of [back, gpu, front]) {
      if (target.width !== w) target.width = w;
      if (target.height !== h) target.height = h;
    }
    const unit = (s.units * w) / Math.max(1, paper.offsetWidth * width);
    badge.style.left = (100 * (x - left)) / width + '%';
    badge.style.bottom = (100 * (top + height - y - bh)) / height + '%';
    badge.style.fontSize = Math.min(34, Math.max(12, (11 * paper.offsetWidth) / Math.max(1, b.width))) + 'px';
    area = {
      cx: ((s.origin[0] - left) * w) / width,
      cy: ((s.origin[1] - top) * h) / height,
      sx: (s.scale[0] * w) / width,
      sy: (s.scale[1] * h) / height,
      w,
      h,
      unit,
    };
    bitmap = zbuffer = null;
  }
  function draw(pose) {
    if (!active || !host.isConnected) return;
    if (!area || root.hidden) resize();
    const { w, h, unit } = area;
    const cam = projection(active, pose);
    root.hidden = false;
    base.clearRect(0, 0, w, h);
    if (!active.backdrop) {
      base.fillStyle = active.background[3] === 255 ? rgba(active.background) : 'white';
      base.fillRect(0, 0, w, h);
    }
    paintBox(base, active, cam, area);
    const useGL = renderer?.draw(cam, area);
    pen.clearRect(0, 0, w, h);
    pen.lineJoin = 'round';
    const paths = [];
    let hasMesh = false;
    for (const part of active.batches) {
      if (useGL && part.accelerated) continue;
      projectBatch(part, cam, area);
      if (part.mode === 'mesh') {
        if (!hasMesh) {
          bitmap ||= pen.createImageData(w, h);
          zbuffer ||= new Float32Array(w * h);
          bitmap.data.fill(0);
          zbuffer.fill(-Infinity);
          hasMesh = true;
        }
        raster(part, bitmap.data, zbuffer, w, h);
      } else paths.push(part);
    }
    if (hasMesh) pen.putImageData(bitmap, 0, 0);
    paths.sort((a, b) => a.depth - b.depth);
    for (const part of paths) paintPath(pen, part, unit);
    badge.textContent = 'AZ ' + Math.round(pose.azimuth) + '°   EL ' + Math.round(pose.elevation) + '°';
    host.dispatchEvent(new doc.defaultView.Event('orbitframe'));
  }
  return {
    set,
    draw,
    hide() {
      root.hidden = true;
      area = null;
    },
    destroy() {
      renderer?.destroy();
      root.remove();
    },
  };
}

export function createOrbitPreview(load) {
  const assets = new Map();
  let current = null,
    stage = null,
    drawing = null,
    pending = null;
  let clock = null,
    frame = 0,
    generation = 0;
  function stop() {
    if (frame) clock.cancelAnimationFrame(frame);
    frame = 0;
    drawing = null;
    pending = null;
    stage?.hide();
  }
  function repaint() {
    if (frame || !current || !drawing || !current.data) return;
    clock = current.host.ownerDocument.defaultView;
    frame = clock.requestAnimationFrame(() => {
      frame = 0;
      if (drawing && current?.data) stage.draw(drawing);
    });
  }
  function prepare(host, scene, session, id) {
    const info = scene?.orbit;
    const key = info?.panels.includes(id) ? session + '/' + info.version + '/' + id : null;
    if (current?.host !== host || current?.key !== key) {
      stop();
      if (current?.host) {
        delete current.host.dataset.orbitReady;
        if (current.host !== host) {
          stage?.destroy();
          stage = null;
        }
      }
      current = null;
      if (!key) return;
      stage ||= makeStage(host);
      const next = (current = { key, host, id, scene });
      let asset = assets.get(key);
      if (!asset) {
        asset = load(session, id, info.version).then(decode);
        assets.set(key, asset);
        if (assets.size > 6) assets.delete(assets.keys().next().value);
      }
      asset
        .then((data) => {
          if (current !== next) return;
          next.data = data;
          stage.set(data);
          host.dataset.orbitReady = id;
          repaint();
        })
        .catch(() => {
          // A changed tab or a failing preview must not prevent editing the
          // exact camera. The orientation sphere remains available.
          assets.delete(key);
        });
    }
    if (!current) return;
    if (current.scene !== scene) {
      current.scene = scene;
      if (pending && pending !== scene) {
        const ticket = generation;
        const target = current;
        const image = host.querySelector('.pfe-vp-image');
        const finish = () => {
          if (ticket === generation && target === current && current.scene === scene && pending) stop();
        };
        if (image.complete) finish();
        else {
          image.addEventListener('load', finish, { once: true });
          image.addEventListener('error', finish, { once: true });
        }
      }
    }
  }
  function show(id, props, commit = false) {
    if (!current || id !== current.id) return;
    generation++;
    drawing = props;
    pending = commit ? current.scene : null;
    repaint();
  }
  return { prepare, show, cancel: stop };
}
