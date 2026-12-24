import { $, button, el, field, setPressed } from './ui.js';

const sampleCaption =
  'Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer varius, dolor in volutpat finibus, tellus nisi volutpat nisl, et consequat mauris enim non ipsum.';
const paragraphs = [
  'Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.',
  'Praesent vitae erat sit amet sapien placerat maximus. Curabitur sit amet tincidunt lorem. Phasellus finibus augue sed dui viverra, sed mollis augue pretium. Maecenas dapibus turpis eu est hendrerit, at auctor augue lacinia. Morbi a tellus sed purus porta luctus vitae non arcu. Phasellus ultrices ante eu sapien dictum, in iaculis libero fermentum.',
  'Nullam finibus orci sed felis tincidunt sodales. Fusce id urna eleifend, vestibulum libero vel, sodales mauris. Nam congue, nibh in dapibus tristique, ante neque venenatis ipsum, a imperdiet metus risus vel lectus. Aenean nec leo ac risus scelerisque pharetra. Vivamus sagittis ornare ligula, id ultricies arcu fringilla at.',
  'Aliquam vitae imperdiet erat. Donec tincidunt, enim sed ullamcorper convallis, ligula felis aliquet dolor, ac elementum eros metus et augue. Suspendisse potenti. Integer congue magna vitae nisl vulputate, eget ullamcorper dolor ultricies. Quisque a tristique augue, ut dictum dolor. Vestibulum lacinia turpis nec turpis cursus commodo.',
  'Nunc sit amet sapien arcu. Pellentesque id ligula felis. Ut pharetra vulputate ligula vitae porttitor. Vivamus gravida id neque sit amet interdum. Etiam eget turpis urna. Aenean tempus, elit at lacinia fringilla, nibh nisi ultrices dolor, at congue nisi lacus et enim. Morbi ut ligula quis erat varius egestas non ut dolor.',
];

// Keep a single continuous story across the available column slots. Measure
// the final font and wrap at word boundaries so no partial line is painted.
function flowCopy(slots) {
  let paragraph = 0, rest = [];
  for (const slot of slots) {
    const bottom = slot.getBoundingClientRect().bottom;
    if (slot.clientHeight < 15) continue;
    for (let i=0; i<30; i++) {
      const continuation = rest.length > 0;
      if (!continuation) rest = paragraphs[paragraph++ % paragraphs.length].split(' ');
      const p = el('p', continuation ? 'continued' : '', rest.join(' '));
      slot.append(p);
      const fits = () => p.getBoundingClientRect().bottom <= bottom + 0.01;
      if (fits()) { rest = []; continue; }
      let lo = 0, hi = rest.length;
      while (hi - lo > 1) {
        const cut = Math.floor((lo+hi)/2);
        p.textContent = rest.slice(0,cut).join(' ');
        if (fits()) lo = cut;
        else hi = cut;
      }
      if (!lo) p.remove();
      else {
        p.textContent = rest.slice(0,lo).join(' ');
        p.classList.add('carries');
        rest = rest.slice(lo);
      }
      break;
    }
  }
}

export function createPaper(events) {
  const viewport = $('paper-preview'),
    controls = $('paper-controls'),
    studio = $('studio');
  const frame = el('div', 'paper-frame'),
    stack = el('div','paper-stack'),
    page = el('article', 'printed-page');
  viewport.append(frame);
  frame.append(stack);
  stack.append(page);
  let printable;
  window.addEventListener('beforeprint', () => {
    if (!shown) return;
    printable?.remove();
    printable = stack.cloneNode(true);
    printable.className = 'proof-print';
    printable.removeAttribute('style');
    printable.classList.toggle('is-gray',viewport.classList.contains('is-gray'));
    document.body.append(printable);
  });
  window.addEventListener('afterprint', () => printable?.remove());
  document.fonts?.addEventListener('loadingdone', () => { if(shown) compose(); });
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
    frame.style.height = stack.offsetHeight * scale + 'px';
    stack.style.transform = 'scale(' + scale + ')';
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
    const sheet = (number) => {
      const leaf = number===1 ? page : el('article','printed-page');
      leaf.replaceChildren();
      leaf.dataset.journal = profile.id;
      leaf.classList.toggle('aps', aps);
      leaf.style.width = paperWidth*mm+'px';
      leaf.style.height = paperHeight*mm+'px';
      leaf.style.paddingInline = ((paperWidth-profile.double)*mm)/2+'px';
      leaf.style.setProperty('--gutter', gap*mm+'px');
      const header = el('header','press-head');
      const footer = el('footer','press-footer');
      if (aps) {
        header.append(el('span','','Vol. 1'),el('strong','','Physical Review Letters'),el('span','','No. 1'));
        footer.append(el('span','',String(number)));
      } else {
        header.append(el('strong','','Article'),el('span','','Lorem ipsum dolor sit amet'));
        footer.append(el('strong','',profile.name),el('span','',String(number)));
      }
      const content=el('div','press-content');
      leaf.append(header,content,footer);
      if (number!==1) stack.append(leaf);
      return content;
    };
    stack.replaceChildren(page);
    const content = sheet(1);
    const chart = el('figure','press-figure'), image = el('img'), caption = el('figcaption');
    image.alt = 'Figure at the selected print width';
    image.src=scene.image;
    image.style.width=width*mm+'px';
    image.style.height=height*mm+'px';
    chart.append(image,caption);
    const columns=el('div','press-columns');
    const slots=[];
    const cell = () => {
      const col=el('div','press-column');
      const slot=el('div','press-text');
      slots.push(slot);
      col.append(slot);
      columns.append(col);
      return col;
    };
    const a=cell(), b=cell();
    content.append(columns);
    const target = two ? content : settings.position==='right' ? b : a;
    if (settings.position==='bottom') target.append(chart);
    else target.prepend(chart);
    const tag = aps ? 'FIG. ' + settings.number + '. ' : 'Fig. ' + settings.number + ' | ';
    const putCaption = (host, text, continued=false) => {
      host.replaceChildren();
      if(text.trim()) host.append(el('strong','',continued ? tag.trim()+' (continued) ' : tag),document.createTextNode(text));
    };
    const room = content.clientHeight-18;
    const limit = Math.max(32,room-(settings.caption.trim()?54:0));
    const ratio = Math.min(1,limit/(height*mm));
    if(ratio<1) {
      image.style.width=width*ratio*mm+'px';
      image.style.height=height*ratio*mm+'px';
    }
    let remaining = settings.caption;
    let number=1;
    let host=caption;
    while (remaining.trim()) {
      const next = number>1;
      const box = next ? sheet(number) : content;
      if(next) {
        host = el('figcaption','continued-caption');
        const wrap=el('figure','press-figure');
        wrap.append(host);
        box.append(wrap);
      }
      putCaption(host,remaining,next);
      if(host.parentNode.offsetHeight <= box.clientHeight-18) break;
      // A long caption continues on the next sheet instead of covering the
      // footer. Count Unicode characters, not UTF-16 code units.
      const chars=Array.from(remaining);
      let lo=0, hi=chars.length;
      while(hi-lo>1) {
        const cut=Math.floor((hi+lo)/2);
        putCaption(host,chars.slice(0,cut).join(''),next);
        if(host.parentNode.offsetHeight<=box.clientHeight-18) lo=cut;
        else hi=cut;
      }
      const head=chars.slice(0,lo).join('');
      const space=head.lastIndexOf(' ');
      const cut=space>head.length*0.8 ? space : head.length;
      putCaption(host,remaining.slice(0,cut),next);
      remaining=remaining.slice(cut).trimStart();
      number++;
      if (!cut && next) break;
    }
    flowCopy(slots);
    const sizes = controls.querySelector('.press-measure');
    sizes.replaceChildren(
      el('strong', '', Number((width*ratio).toFixed(1)) + ' × ' + (height*ratio).toFixed(1) + ' mm'),
      el('span', '', Math.round((100 * width * ratio) / figure.width) + '% of source width')
    );
    const sizeInfo = controls.querySelector('.press-size');
    sizeInfo.textContent = font.length ? 'Smallest text ≈ ' + (Math.min(...font)*ratio).toFixed(1) + ' pt' : '';
    sizeInfo.classList.toggle('caution', font.length > 0 && Math.min(...font)*ratio < 5);
    const warning=controls.querySelector('.press-overflow');
    warning.hidden=ratio===1 && number===1;
    warning.textContent=[ratio<1?'Scaled to fit the proof.':'',number>1?'Caption continues on the next page.':''].join(' ').trim();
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
    profiles = ['prl', 'nature', 'nature-communications', 'pnas']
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
      button('Print / PDF', 'btn secondary', () => window.print(), 'file-down'),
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
