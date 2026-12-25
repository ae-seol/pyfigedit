import { basis } from './orbit.js';

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const wrap = (x) => Math.round((((((x + 180) % 360) + 360) % 360) - 180) * 10) / 10;
const rad = Math.PI / 180;
const names = ['X', 'Y', 'Z'];
const colors = ['#c73542', '#168258', '#155bc6'];

function paint(canvas, pose) {
  const ctx = canvas.getContext('2d');
  const [right, up, front] = basis(pose);
  const W = canvas.width,
    R = 51;
  ctx.setTransform(W / 132, 0, 0, W / 132, W / 2, W / 2);
  ctx.clearRect(-66, -66, 132, 132);
  const circle = (x, y, r) => {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
  };
  circle(0, 0, 60);
  ctx.lineWidth = 1;
  ctx.strokeStyle = '#bdcce2';
  ctx.stroke();
  for (let i = 0; i < 36; i++) {
    const a = (i * 10 + pose.roll) * rad;
    const length = i % 9 === 0 ? 6 : i % 3 === 0 ? 4 : 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * 58, Math.sin(a) * 58);
    ctx.lineTo(Math.cos(a) * (58 - length), Math.sin(a) * (58 - length));
    ctx.stroke();
  }
  const light = ctx.createRadialGradient(-18, -21, 2, 0, 0, 55);
  light.addColorStop(0, '#ffffff');
  light.addColorStop(0.62, '#edf4ff');
  light.addColorStop(1, '#c8d9f3');
  circle(0, 0, R);
  ctx.fillStyle = light;
  ctx.fill();
  ctx.strokeStyle = '#93adcf';
  ctx.stroke();
  const project = (x, y, z) => [
    R * (right[0] * x + right[1] * y + right[2] * z),
    -R * (up[0] * x + up[1] * y + up[2] * z),
    front[0] * x + front[1] * y + front[2] * z,
  ];
  ctx.lineWidth = 0.8;
  for (let i = 0; i < 3; i++) {
    ctx.beginPath();
    for (let deg = 0; deg <= 360; deg += 5) {
      const p = [0, 0, 0];
      p[(i + 1) % 3] = Math.cos(deg * rad);
      p[(i + 2) % 3] = Math.sin(deg * rad);
      const [x, y, z] = project(...p);
      if (deg === 0 || z < 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = '#9cb6d7';
    ctx.stroke();
  }
  const axes = names.map((name, i) => ({ name, i, x: R * 0.8 * right[i], y: -R * 0.8 * up[i], z: front[i] }));
  axes.sort((a, b) => a.z - b.z);
  ctx.font = 'bold 10px Inter, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (const { name, i, x, y, z } of axes) {
    const color = colors[i];
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(-x, -y);
    ctx.lineTo(0, 0);
    ctx.lineWidth = 1;
    ctx.strokeStyle = color + '80';
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(x, y);
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = color;
    ctx.stroke();
    circle(x, y, 7.5 + z * 0.65);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.fillText(name, x, y + 0.6);
  }
  const roll = pose.roll * rad;
  circle(60 * Math.sin(roll), -60 * Math.cos(roll), 3.5);
  ctx.fillStyle = '#3267cd';
  ctx.fill();
}

export function createTrackball(host, read, send, cancel) {
  const canvas = host.ownerDocument.createElement('canvas');
  canvas.width = canvas.height = 320;
  canvas.className = 'camera-ball';
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'group');
  canvas.setAttribute('aria-label', 'Rotate 3D view');
  canvas.title = 'Drag to rotate · Outer ring or Shift-drag to roll · Arrow keys to rotate · Esc to cancel';
  host.append(canvas);
  let gesture = null,
    lastPose = '';
  function update(pose) {
    const next = [pose.azimuth, pose.elevation, pose.roll, pose.verticalAxis].join('/');
    if (lastPose === next) return;
    lastPose = next;
    paint(canvas, pose);
    canvas.setAttribute(
      'aria-description',
      'Azimuth ' +
        Math.round(pose.azimuth) +
        '°, elevation ' +
        Math.round(pose.elevation) +
        '°, roll ' +
        Math.round(pose.roll) +
        '°'
    );
  }
  function delta(e) {
    const { start, x, y, ring, cx, cy, radius } = gesture;
    if (ring) {
      const a = Math.atan2(e.clientY - cy, e.clientX - cx) - Math.atan2(y - cy, x - cx);
      return { roll: wrap(start.roll + a / rad) };
    }
    return {
      azimuth: wrap(start.azimuth + ((e.clientX - x) * 90) / radius),
      elevation: clamp(Math.round((start.elevation - ((e.clientY - y) * 90) / radius) * 10) / 10, -90, 90),
    };
  }
  canvas.onpointerdown = (e) => {
    if (gesture || e.button !== 0) return;
    const bounds = canvas.getBoundingClientRect(),
      radius = bounds.width / 2;
    const cx = bounds.left + radius,
      cy = bounds.top + radius;
    const ring = e.shiftKey || Math.hypot(e.clientX - cx, e.clientY - cy) > radius * 0.79;
    gesture = { id: e.pointerId, x: e.clientX, y: e.clientY, cx, cy, radius, ring, start: { ...read() } };
    canvas.focus({ preventScroll: true });
    canvas.setPointerCapture(e.pointerId);
    canvas.classList.add('turning');
    e.preventDefault();
  };
  canvas.onpointermove = (e) => {
    if (gesture?.id !== e.pointerId) return;
    if (Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) > 1) gesture.moved = true;
    if (gesture.moved) send(delta(e), true);
  };
  function finish(e, commit) {
    if (!gesture || (e.pointerId != null && gesture.id !== e.pointerId)) return;
    const original = gesture;
    const result = commit && gesture.moved ? delta(e) : null;
    gesture = null;
    canvas.classList.remove('turning');
    if (canvas.hasPointerCapture(original.id)) canvas.releasePointerCapture(original.id);
    if (result) send(result, false);
    else if (original.moved) cancel();
  }
  canvas.onpointerup = (e) => finish(e, true);
  canvas.onpointercancel = canvas.onlostpointercapture = () => finish({}, false);
  canvas.onkeydown = (e) => {
    const pose = read(),
      step = e.shiftKey ? 10 : 1;
    if (e.key === 'Escape' && gesture) finish({}, false);
    else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft')
      send({ azimuth: wrap(pose.azimuth + (e.key === 'ArrowRight' ? step : -step)) }, false);
    else if (e.key === 'ArrowUp' || e.key === 'ArrowDown')
      send({ elevation: clamp(pose.elevation + (e.key === 'ArrowUp' ? step : -step), -90, 90) }, false);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };
  update(read());
  return { update, cancel: () => finish({}, false) };
}
