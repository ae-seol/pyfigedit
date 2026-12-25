import glyphs from './vendor/glyphs.js';

const cameraGlyph = [
  ['path', { d: 'M3 6.5h4l1.6-2.4h6.8L17 6.5h4a1 1 0 0 1 1 1V19a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7.5a1 1 0 0 1 1-1Z' }],
  ['circle', { cx: 12, cy: 13, r: 4 }],
];

export function icon(name, size = 16) {
  const namespace = 'http://www.w3.org/2000/svg';
  const el = document.createElementNS(namespace, 'svg');
  const attrs = {
    xmlns: namespace,
    viewBox: '0 0 24 24',
    width: size,
    height: size,
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 1.8,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    'aria-hidden': 'true',
    focusable: 'false',
  };
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  el.classList.add('glyph');
  const parts = name === 'camera' ? cameraGlyph : glyphs[name] || glyphs.square;
  for (const [tag, properties] of parts) {
    const child = document.createElementNS(namespace, tag);
    for (const [key, value] of Object.entries(properties)) child.setAttribute(key, value);
    el.append(child);
  }
  return el;
}
