import glyphs from './vendor/glyphs.js';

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
  const parts = glyphs[name] || glyphs.square;
  for (const [tag, properties] of parts) {
    const child = document.createElementNS(namespace, tag);
    for (const [key, value] of Object.entries(properties)) child.setAttribute(key, value);
    el.append(child);
  }
  return el;
}
