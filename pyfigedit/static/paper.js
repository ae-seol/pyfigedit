import { $, button, el, field, setPressed } from './ui.js';

const sampleCaption =
  'Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer varius, dolor in volutpat finibus, tellus nisi volutpat nisl, et consequat mauris enim non ipsum.';
const paragraphs = [
  'We compared the observations under two experimental conditions. The same procedure was used for every trial, with an independent estimate of the background recorded before each measurement. This comparison separates the initial response from the variation that appears at longer times.',
  'In each panel the symbols identify individual measurements and the lines indicate the corresponding model. The shaded interval gives the uncertainty in the estimated response. Identical scales make the relative amplitudes directly comparable across the two conditions.',
  'The result is insensitive to small changes in the observation window. For this reason we retain the entire interval in the main analysis. Insets resolve a narrower region where the separate contributions are difficult to distinguish on the full scale.',
  'Measurements were repeated at the same sampling interval. We used the median of the repeated observations to summarize each condition and retained individual estimates to evaluate the dispersion. Details of the procedure are given in the supplementary methods.',
  'We next consider the spatial variation across the specimen. The structure is most apparent in the central region and gradually weakens toward the boundary. A comparison at the same physical scale provides an independent check on the interpretation.',
  'To quantify these differences we evaluated the response at fixed positions and repeated the calculation for each independent trial. The resulting distribution is consistent with a slowly varying contribution superimposed on a localized signal.',
];

export function createPaper(events) {
  const viewport = $('paper-preview'),
    controls = $('paper-controls'),
    studio = $('studio');
  const frame = el('div', 'paper-frame'),
    page = el('article', 'printed-page');
  viewport.append(frame);
  frame.append(page);
  let shown = false,
    scale = 1,
    scene,
    settings,
    profiles,
    issues = [],
    follow = true;
  const mm = 96 / 25.4;

  function resize(next, anchor = null) {
    if (!shown) return;
    const old = scale;
    const px = anchor?.[0] ?? viewport.clientWidth / 2,
      py = anchor?.[1] ?? viewport.clientHeight / 2;
    const pt = [
      (viewport.scrollLeft + px - frame.offsetLeft) / old,
      (viewport.scrollTop + py - frame.offsetTop) / old,
    ];
    scale = Math.max(0.24, Math.min(5, next));
    frame.style.width = page.offsetWidth * scale + 'px';
    frame.style.height = page.offsetHeight * scale + 'px';
    page.style.transform = 'scale(' + scale + ')';
    if (anchor || !follow) {
      viewport.scrollLeft = frame.offsetLeft + pt[0] * scale - px;
      viewport.scrollTop = frame.offsetTop + pt[1] * scale - py;
    }
    events.onZoom(scale);
  }
  function zoom(amount, point) {
    follow = false;
    resize(scale * amount, point);
  }
  function fit() {
    follow = true;
    resize(
      Math.min(
        (viewport.clientWidth - 44) / page.offsetWidth,
        (viewport.clientHeight - 42) / page.offsetHeight
      )
    );
    viewport.scrollTop = viewport.scrollLeft = 0;
  }
  function fitWidth() {
    follow = false;
    resize((viewport.clientWidth - 54) / page.offsetWidth);
    viewport.scrollTop = viewport.scrollLeft = 0;
  }
  viewport.addEventListener(
    'wheel',
    (e) => {
      if (!shown || !(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      const box = viewport.getBoundingClientRect();
      zoom(Math.exp(-Math.sign(e.deltaY) * 0.14), [e.clientX - box.x, e.clientY - box.y]);
    },
    { passive: false }
  );
  viewport.addEventListener('dblclick', () => (scale > 1.2 ? fitWidth() : zoom(1.65)));
  new ResizeObserver(() => {
    if (shown && follow && viewport.clientWidth) fit();
  }).observe(viewport);

  function select(label, choices, key) {
    const holder = el('label', 'field', label),
      input = el('select');
    input.setAttribute('aria-label', label);
    for (const [value, name] of choices) input.add(new Option(name, value));
    input.value = settings[key];
    input.onchange = () => change(key, input.value);
    holder.append(input);
    return holder;
  }
  function change(key, value) {
    settings = { ...settings, [key]: value };
    events.onChange({ ...settings });
    compose();
  }
  function close() {
    if (!shown) return;
    shown = false;
    viewport.hidden = controls.hidden = true;
    studio.classList.remove('in-proof');
    setPressed($('preflight'), false);
    events.onClose();
    $('viewport')?.focus({ preventScroll: true });
  }

  function compose() {
    const profile = profiles.find((p) => p.id === settings.journal) || profiles[0];
    const aps = profile.id === 'prl',
      two = settings.columns === 'double';
    const paperWidth = aps ? 216 : 210,
      paperHeight = aps ? 279.4 : 297;
    const gap = profile.double - profile.single * 2;
    const figure = scene.nodes.find((n) => n.id === 'fig').props;
    const width = profile[two ? 'double' : 'single'],
      height = (width * figure.height) / figure.width;
    const font = scene.nodes
      .filter(
        (n) =>
          n.props?.visible !== false &&
          n.props?.size > 0 &&
          ['title', 'xlabel', 'ylabel', 'zlabel', 'ticks', 'text', 'note', 'annotation', 'legend'].includes(n.kind) &&
          n.props.text !== ''
      )
      .map((n) => (n.props.size * width) / figure.width);
    for (const n of scene.nodes) {
      if (n.kind === 'panel' && n.props.visible !== false && n.sourceSize?.minFont && n.sourceSize.width)
        font.push((n.sourceSize.minFont * width * n.box[2]) / n.sourceSize.width);
    }
    page.replaceChildren();
    page.classList.toggle('aps', aps);
    page.style.width = paperWidth * mm + 'px';
    page.style.height = paperHeight * mm + 'px';
    page.style.paddingInline = ((paperWidth - profile.double) * mm) / 2 + 'px';
    page.style.setProperty('--gutter', gap * mm + 'px');
    const header = el('header', 'press-head');
    header.append(
      el('span', '', aps ? 'RESEARCH ARTICLE' : 'Article'),
      el('strong', '', aps ? 'PHYSICAL REVIEW LETTERS' : profile.name),
      el('span', '', 'FIGURE PROOF')
    );
    const content = el('div', 'press-content');
    const chart = el('figure', 'press-figure'),
      image = el('img');
    image.alt = 'Figure at the selected print width';
    image.src = scene.image;
    image.style.width = width * mm + 'px';
    image.style.height = height * mm + 'px';
    const caption = el('figcaption');
    const tag = aps ? 'FIG. ' + settings.number + '. ' : 'Fig. ' + settings.number + ' | ';
    if (settings.caption.trim())
      caption.append(el('strong', '', tag), document.createTextNode(settings.caption));
    chart.append(image, caption);
    const column = (start) => {
      const col = el('div', 'press-text');
      for (let i = 0; i < 12; i++) {
        const p = el('p', '', paragraphs[(i + start) % paragraphs.length]);
        if (i === 0 || i === 4)
          p.prepend(el('strong', '', i === 0 ? (start ? 'Results. ' : 'Methods. ') : 'Discussion. '));
        col.append(p);
      }
      return col;
    };
    const columns = el('div', 'press-columns');
    const a = column(2),
      b = column(0);
    columns.append(a, b);
    if (two) {
      if (settings.position === 'bottom') content.append(columns, chart);
      else content.append(chart, columns);
    } else {
      const target = settings.position === 'right' ? b : a;
      if (settings.position === 'bottom') {
        const top = el('div', 'bottom-flow');
        top.append(...target.children);
        target.append(top, chart);
        target.classList.add('bottom');
      } else target.prepend(chart);
      content.append(columns);
    }
    const footer = el('footer', 'press-footer');
    footer.append(el('span', '', 'Sample typesetting'), el('span', '', aps ? '1' : '01'));
    page.append(header, content, footer);
    const sizes = controls.querySelector('.press-measure');
    sizes.replaceChildren(
      el('strong', '', width + ' × ' + height.toFixed(1) + ' mm'),
      el('span', '', Math.round((100 * width) / figure.width) + '% of source width')
    );
    const sizeInfo = controls.querySelector('.press-size');
    sizeInfo.textContent = font.length ? 'Smallest text ≈ ' + Math.min(...font).toFixed(1) + ' pt' : '';
    sizeInfo.classList.toggle('caution', font.length > 0 && Math.min(...font) < 5);
    const overflow = chart.offsetHeight > content.clientHeight;
    controls.querySelector('.press-overflow').hidden = !overflow;
    for (const b of controls.querySelectorAll('[data-columns]'))
      setPressed(b, b.dataset.columns === settings.columns);
    const right = controls.querySelector('option[value=right]');
    if (right) right.disabled = two;
    if (follow) fit();
    else resize(scale);
  }
  function show(input, values, checks, catalog) {
    scene = input;
    issues = checks;
    profiles = ['prl', 'nature', 'nature-communications']
      .map((id) => catalog.presets.find((p) => p.id === id))
      .filter(Boolean);
    settings = {
      journal: 'prl',
      columns: 'single',
      number: '1',
      caption: sampleCaption,
      position: 'top',
      ...values,
    };
    if (!profiles.some((p) => p.id === settings.journal)) settings.journal = 'prl';
    shown = true;
    studio.classList.add('in-proof');
    viewport.hidden = controls.hidden = false;
    setPressed($('preflight'), true);
    const heading = el('div', 'proof-head');
    heading.append(el('strong', '', 'Preflight'), button('Back to editor', 'btn quiet', close, 'x', 14));
    const cols = el('div', 'proof-switch');
    for (const [key, label] of [
      ['single', '1 column'],
      ['double', '2 columns'],
    ]) {
      const item = button(label, '', () => change('columns', key));
      item.dataset.columns = key;
      cols.append(item);
    }
    const number = field('Figure no.', settings.number);
    number.input.maxLength = 12;
    number.input.oninput = () => change('number', number.input.value);
    const cap = el('label', 'field', 'Caption');
    const txt = el('textarea');
    txt.rows = 4;
    txt.maxLength = 2400;
    txt.value = settings.caption;
    txt.placeholder = 'Optional caption';
    txt.oninput = () => change('caption', txt.value);
    cap.append(txt);
    const zoomTools = el('div', 'proof-zoom');
    zoomTools.append(
      button('Fit page', 'btn secondary', fit),
      button('Fit width', 'btn secondary', fitWidth),
      button('100%', 'btn secondary', () => {
        follow = false;
        resize(1);
      })
    );
    const place = el('div', 'proof-fields');
    place.append(
      number.holder,
      select(
        'Placement',
        [
          ['top', 'Top'],
          ['right', 'Right'],
          ['bottom', 'Bottom'],
        ],
        'position'
      )
    );
    const warnings = el('div', 'proof-checks');
    warnings.append(
      el('strong', '', issues.length ? 'Review (' + issues.length + ')' : 'No detected overlaps or clipping')
    );
    for (const { node, description } of issues) {
      if (!node?.id) continue;
      const item = button(node.name, 'proof-issue', () => events.onSelect([node.id]));
      item.append(el('small', '', description));
      warnings.append(item);
    }
    controls.replaceChildren(
      heading,
      select(
        'Journal',
        profiles.map((p) => [p.id, p.name]),
        'journal'
      ),
      cols,
      el('div', 'press-measure'),
      el('p', 'press-size'),
      el('p', 'press-overflow', 'Figure and caption exceed the page.'),
      place,
      cap,
      zoomTools,
      warnings,
      el('p', 'note', 'Approximate page layout. Export keeps the original figure size.')
    );
    follow = true;
    compose();
    requestAnimationFrame(() => {
      if (shown) fitWidth();
    });
  }
  return { show, close, zoom, fit, active: () => shown };
}
