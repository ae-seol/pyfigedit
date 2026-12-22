import { createTrackball } from './trackball.js';
import { el, button, setPressed } from './ui.js';

// One control set per selected axes. Position, range and data keep their
// existing editors. Only the view parameters change during an orbit.
export function createCamera(host, actions) {
  let collapsed = false;
  let compactSelection = false;
  let target = null,
    pattern = '',
    ball,
    pose,
    allow;
  const fields = {};
  const doc = host.ownerDocument;
  function update(changes) {
    if (!target) return;
    pose = { ...pose, ...changes };
    for (const [key, value] of Object.entries(changes)) {
      for (const item of fields[key] || []) {
        const shown = typeof value === 'number' && item.type === 'number' ? Number(value.toFixed(4)) : value;
        if (item !== doc.activeElement && item.value !== String(shown)) item.value = shown;
      }
    }
    ball?.update(pose);
    if (allow) setPressed(allow, Boolean(actions.direct()));
  }
  function send(id, props, live = false) {
    actions.change(id, props, live);
  }
  function cancel() {
    actions.cancel();
  }
  function paint(node) {
    const opts = node.props;
    target = node.id;
    pose = { ...opts };
    ball = allow = null;
    host.replaceChildren();
    for (const key in fields) delete fields[key];
    const head = el('div', 'camera-head');
    const label = opts.native3D ? '3D view' : opts.brightness ? 'Image height' : 'Map view';
    const spatial = Boolean(opts.surface || opts.native3D);
    const collapse = button(
      label,
      'camera-toggle',
      () => {
        controls.hidden = !controls.hidden;
        if (!compactSelection) collapsed = controls.hidden;
        collapse.setAttribute('aria-expanded', String(!controls.hidden));
        collapse.title = controls.hidden ? 'Show camera controls' : 'Hide camera controls';
      },
      'chevron-down',
      14
    );
    collapse.setAttribute('aria-expanded', String(!collapsed && !compactSelection));
    collapse.title = collapsed || compactSelection ? 'Show camera controls' : 'Hide camera controls';
    head.append(spatial ? collapse : el('strong', '', label));
    if (spatial) {
      allow = button('Camera', 'btn camera-action', () => actions.direct(!actions.direct()), 'camera', 14);
      allow.title = 'Turn on to rotate by dragging the plot. Turn off to move the panel.';
      setPressed(allow, Boolean(actions.direct()));
      head.append(allow);
    }
    if (!opts.native3D) {
      const mode = el('div', 'camera-mode');
      for (const [value, label] of [
        [false, '2D'],
        [true, '3D surface'],
      ]) {
        const b = button(label, '', () =>
          actions.commit({ [node.id]: { surface: value } }, value ? 'Show surface' : 'Show map')
        );
        setPressed(b, !!opts.surface === value);
        mode.append(b);
      }
      head.append(mode);
    }
    host.append(head);
    if (!opts.surface && !opts.native3D) return;
    const controls = el('div', 'camera-controls');
    controls.hidden = collapsed || compactSelection;
    const buttons = el('div', 'camera-shots');
    const presets = [
      ['Top', 90, -90],
      ['Front', 0, -90],
      ['Side', 0, 0],
      ['Iso', 35, -45],
    ];
    for (const [name, elevation, azimuth] of presets)
      buttons.append(button(name, '', () => send(node.id, { azimuth, elevation, roll: 0 })));
    const main = el('div', 'camera-orientation');
    const sphere = el('div', 'camera-orbit');
    main.append(sphere, buttons);
    ball = createTrackball(
      sphere,
      () => pose,
      (values, live) => send(node.id, values, live),
      cancel
    );
    controls.append(main);
    function slider(key, label, min, max, step = 0.1) {
      const row = el('label', 'camera-slider', label),
        range = el('input'),
        value = el('input');
      Object.assign(range, { type: 'range', min, max, step, value: opts[key] });
      Object.assign(value, { type: 'number', min, max, step, value: Number(opts[key].toFixed(4)) });
      range.setAttribute('aria-label', label + ' slider');
      value.setAttribute('aria-label', label);
      fields[key] = [range, value];
      range.oninput = () => {
        value.value = range.value;
        send(node.id, { [key]: +range.value }, true);
      };
      range.onchange = () => send(node.id, { [key]: +range.value });
      range.onpointercancel = cancel;
      range.onkeydown = (event) => {
        if (event.key === 'Escape') {
          event.stopPropagation();
          event.preventDefault();
          cancel();
        }
      };
      value.onchange = () => {
        if (!value.value || !value.reportValidity()) return;
        range.value = value.value;
        send(node.id, { [key]: +value.value });
      };
      value.onkeydown = (e) => {
        if (e.key === 'Enter') value.blur();
        if (e.key === 'Escape') {
          value.value = Number(pose[key].toFixed(4));
          value.blur();
        }
      };
      row.append(range, value);
      controls.append(row);
    }
    slider('azimuth', 'Azimuth', -180, 180);
    slider('elevation', 'Elevation', -90, 90);
    slider('roll', 'Roll', -180, 180);
    slider('zAspect', 'Z aspect', 0.1, 3, 0.05);
    function choice(key, label, list) {
      const row = el('label', 'camera-field', label),
        select = el('select');
      select.setAttribute('aria-label', label);
      for (const [v, title] of list) select.add(new Option(title, v));
      select.value = String(opts[key]);
      fields[key] = [select];
      select.onchange = () => send(node.id, { [key]: key === 'meshSize' ? +select.value : select.value });
      row.append(select);
      controls.append(row);
    }
    choice('projection', 'Projection', [
      ['persp', 'Perspective'],
      ['ortho', 'Orthographic'],
    ]);
    if (!opts.native3D)
      choice('meshSize', 'Mesh', [
        [32, '32 · Fast'],
        [64, '64 · Normal'],
        [112, '112 · Fine'],
        [160, '160 · Print'],
      ]);
    const z = el('label', 'camera-field', 'Z label'),
      text = el('input');
    text.type = 'text';
    text.value = opts.zLabel || '';
    text.setAttribute('aria-label', 'Z label');
    fields.zLabel = [text];
    text.onchange = () => send(node.id, { zLabel: text.value });
    text.onkeydown = (e) => {
      if (e.key === 'Enter') text.blur();
    };
    z.append(text);
    controls.append(z);
    const bottom = el('div', 'camera-bottom');
    bottom.append(
      el('span', 'note', opts.brightness ? 'Height = brightness' : 'Outer ring adjusts roll'),
      button('Reset', 'btn quiet', () =>
        send(node.id, {
          azimuth: null,
          elevation: null,
          roll: null,
          projection: null,
          zAspect: null,
          meshSize: null,
          zLabel: null,
        })
      )
    );
    controls.append(bottom);
    host.append(controls);
  }
  function sync(nodes, ids, edits = {}, locked = []) {
    const available = [...nodes.values()].filter((n) => n.props?.canSurface || n.props?.native3D);
    let node = ids.length === 1 ? nodes.get(ids[0]) : null;
    compactSelection = Boolean(
      host.id === 'camera' &&
      node &&
      (node.kind === 'patch' || node.kind === 'axes') &&
      doc.defaultView.innerHeight < 780
    );
    if (node && ['image', 'scatter', 'line', 'patch'].includes(node.kind)) node = nodes.get(node.parent);
    if ((!ids.length || node?.kind === 'figure') && available.length === 1) node = available[0];
    if (!available.includes(node)) node = null;
    host.hidden = !node;
    host.inert = !!node && locked.includes(node.id);
    if (node) node = { ...node, props: { ...node.props, ...edits[node.id] } };
    const key = node
      ? [node.id, node.props.surface, node.props.native3D, node.props.brightness, compactSelection].join(':')
      : '';
    if (!node) {
      target = null;
      pattern = '';
      ball = allow = null;
      return;
    }
    if (key !== pattern) {
      pattern = key;
      paint(node);
    } else update(node.props);
  }
  function focusZ() {
    if (host.querySelector('.camera-controls')?.hidden) host.querySelector('.camera-toggle')?.click();
    const input = host.querySelector('input[aria-label="Z label"]');
    if (input) {
      input.focus({ preventScroll: true });
      input.scrollIntoView({ block: 'nearest' });
      input.select();
    }
  }
  return { sync, update, focusZ, active: () => target };
}
