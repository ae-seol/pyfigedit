import { createCamera } from './camera.js';
import { $, button, el, menu, modal, setPressed, toast } from './ui.js';
import { icon } from './icons.js';
import { createViewport } from './viewport.js';
import { createInspector } from './inspector.js';

// A view owns its camera and DOM only. The editor owns the tab, worker and history.
// Splitters form a tree so a view can be split or removed without moving its siblings.
export function createViews(events) {
  const tree = $('view-tree'),
    root = $('views'),
    overlays = $('view-overlays');
  const hint = $('view-drop'),
    outside = $('window-drop');
  const panes = new Set(),
    windows = new Map();
  // Layouts reference existing tabs. Switching layouts never copies a plot
  // or starts another Python session.
  const layouts = new Set();
  let lastClosed;
  let current,
    lastMain,
    splitPage,
    dragging = '';
  const local = (key) => [...panes].find((p) => p.key === key);
  const remote = (p) => !!p.win;
  const shown = (key) => local(key) || windows.get(key);
  const alternative = (key) => events.tabs().find((t) => t.id !== key && !shown(t.id) && !stored(t.id))?.id;
  const stored = key => [...layouts].find(layout => layout.keys.includes(key));
  const visibleKeys = () => [...new Set([...panes].map(p=>p.key).concat(splitPage?.sources || []))];
  function describe() {
    if (panes.size < 2) return null;
    function read(node) {
      const p = [...panes].find(item=>item.section===node);
      if (p) return {key:p.key};
      return {
        vertical:node.classList.contains('stacked'),
        ratio:parseFloat(node.style.getPropertyValue('--share')) || 50,
        first:read(node.firstElementChild), second:read(node.lastElementChild)
      };
    }
    return {
      tree:read(tree.firstElementChild), keys:visibleKeys(), focus:current?.key || lastMain.key,
      count:panes.size, page:splitPage?.page, sources:splitPage?.sources,
      left:splitPage?.left.key, right:splitPage?.right.key,
    };
  }
  function clearTree() {
    root.append(overlays);
    for (const p of panes) p.vp.destroy();
    panes.clear();
    splitPage=null;
    lastMain=null;
    tree.replaceChildren();
  }
  function restoreLayout(layout) {
    layouts.delete(layout);
    clearTree();
    function build(node) {
      if (node.key) return makePane(node.key).section;
      return pair(build(node.first),build(node.second),node.vertical,node.ratio);
    }
    tree.append(build(layout.tree));
    if (layout.page && local(layout.left) && local(layout.right))
      sourceBar(layout.page,layout.sources,local(layout.left),local(layout.right));
    lastMain=local(layout.focus) || panes.values().next().value;
  }
  function visit(key) {
    const destination=stored(key);
    if (!destination && (panes.size<2 || visibleKeys().includes(key))) return;
    const leaving=describe();
    if (leaving) layouts.add(leaving);
    if (destination) restoreLayout(destination);
    else {
      clearTree();
      lastMain=makePane(key);
      tree.append(lastMain.section);
    }
  }
  function tabGroups(tabs, active) {
    const lookup=new Map(tabs.map(t=>[t.id,t]));
    const seen=new Set(), packed=[];
    const groups=[describe(),...layouts].filter(Boolean);
    for (const tab of tabs) {
      if (seen.has(tab.id)) continue;
      const layout=groups.find(g=>g.keys.includes(tab.id) || lookup.get(g.page)?.splitOrigin===tab.id);
      if (!layout) {
        packed.push(tab);
        continue;
      }
      const members=layout.keys.filter(id=>lookup.has(id));
      const original=lookup.get(layout.page)?.splitOrigin;
      if (original && lookup.has(original) && !members.includes(original)) members.push(original);
      for (const id of members) seen.add(id);
      const focus=lookup.get(members.includes(active)?active:layout.focus) || tab;
      const count=layout.count+members.filter(id=>windows.has(id)).length;
      packed.push({...focus, name:lookup.get(layout.page)?.name || focus.name, windowCount:count,
        windowNames:members.map(id=>lookup.get(id).name), dirty:members.some(id=>lookup.get(id).dirty)});
    }
    return packed;
  }
  function restoreClosed() {
    const layout=lastClosed;
    if (!layout) return;
    events.select(layout.focus,()=>{
      lastClosed=null;
      restoreLayout(layout);
      return local(layout.focus) || lastMain;
    });
  }
  function singlePane(key) {
    if (panes.size>1) lastClosed=describe();
    const keep=local(key) || lastMain;
    for (const p of [...panes]) if (p!==keep) removePane(p);
    return keep;
  }
  function discardLayout(key) {
    const saved=stored(key);
    if (saved) layouts.delete(saved);
    if (lastClosed?.keys.includes(key)) lastClosed=null;
  }
  const forActive = (p, handlers) =>
    Object.fromEntries(
      Object.entries(handlers).map(([name, fn]) => [
        name,
        (...args) => {
          if (p === current) return fn(...args);
        },
      ])
    );

  function drag(node, key) {
    node.draggable = true;
    node.ondragstart = (e) => {
      if (events.busy()) return e.preventDefault();
      dragging = key;
      e.dataTransfer.setData('application/x-pyfigedit-tab', key);
      e.dataTransfer.effectAllowed = 'copyMove';
      outside.hidden = false;
    };
    node.ondragend = endDrag;
  }
  function endDrag() {
    dragging = '';
    hint.hidden = outside.hidden = true;
    outside.classList.remove('over');
  }

  function makePane(key, win = null) {
    const section = el('section', 'figure-pane');
    const header = el('div', 'view-bar');
    const body = el('div', 'artboard');
    const canvas = el('div', 'view-canvas');
    const saved = el('img', 'view-saved');
    saved.alt = 'Saved preview';
    saved.hidden = true;
    body.append(canvas, saved);
    section.append(header, body);
    const p = { section, header, body, canvas, saved, key, win };
    const label = button('', 'view-label', () => focusPane(p), 'chart-no-axes-combined', 14);
    p.label = label;
    label.oncontextmenu = e => {
      e.preventDefault();
      e.stopPropagation();
      menu(e,items(p.key));
    };
    header.append(label);
    function focusPane(pane) {
      if (pane !== current && !events.busy()) events.select(pane.key, () => pane);
    }
    // Switch synchronously for a parked tab so the first pointerdown can also
    // select an artist or start dragging it. Never deliver input to a stale tab.
    function focus(e) {
      if (e.target.closest('[data-view-action]')) return;
      if (p !== current) focusPane(p);
      if (p !== current || events.busy()) {
        e.preventDefault();
        e.stopImmediatePropagation();
      }
    }
    for (const type of ['pointerdown', 'contextmenu', 'wheel', 'keydown'])
      section.addEventListener(type, focus, { capture: true, passive: false });
    const action = (name, glyph, fn) => {
      const b = button(name, 'icon-btn', fn, glyph, 14);
      b.dataset.viewAction = '';
      header.append(b);
      return b;
    };
    if (win) {
      win.document.body.append(section);
      windows.set(key, p);
    } else {
      panes.add(p);
      action('Open in new window', 'external-link', () => popout(p.key));
      action('Single view', 'maximize-2', () => single(p.key));
      p.close = action('Close view', 'x', () => closeView(p));
    }
    p.vp = createViewport(canvas, forActive(p, events.viewport));
    if (win) setupWindow(p);
    return p;
  }

  function activate(key, preferred) {
    if (current) {
      current.canvas.removeAttribute('id');
      current.section.dataset.active = 'false';
      if (current !== preferred && current.key !== key)
        current.vp.setState({ tool: 'select', selection: [], drill: null, documentId: null });
    }
    if (!preferred || preferred.win) visit(key);
    const paired = splitPage && panes.has(splitPage.left) && panes.has(splitPage.right);
    const p = preferred || local(key) || (paired ? (key === splitPage.page ? splitPage.right : splitPage.left) : lastMain);
    if (!remote(p)) lastMain = p;
    p.key = key;
    current = p;
    p.canvas.id = 'viewport';
    p.section.dataset.active = 'true';
    p.saved.hidden = true;
    p.idleScene = undefined;
    (p.win ? root : p.body).append(overlays);
    root.classList.toggle('remote-active', remote(p));
    events.focus(p.vp);
  }

  function paint(tabs, busy) {
    const byId = new Map(tabs.map((row) => [row.id, row]));
    if (splitPage && panes.has(splitPage.left) && panes.has(splitPage.right)) {
      const { left, bar, sources } = splitPage;
      const keys = sources.filter(id => byId.has(id));
      const signature = JSON.stringify(keys.map(id => [id, byId.get(id).name]));
      if (signature !== splitPage.signature) {
        splitPage.signature = signature;
        bar.replaceChildren();
        for (const id of keys) {
          const name = byId.get(id).name;
          const tab = button(name, 'source-tab', () => events.select(id, () => left));
          tab.dataset.viewAction = '';
          tab.dataset.source = id;
          tab.title = name;
          bar.append(tab);
        }
      }
      for (const tab of bar.children) {
        const active = tab.dataset.source === left.key;
        if (active && tab.getAttribute('aria-pressed') !== 'true')
          tab.scrollIntoView({block: 'nearest', inline: 'nearest'});
        setPressed(tab, active);
      }
      const sheet = events.parked(splitPage.page)?.doc;
      const pending = new Set(Object.values(sheet?.edits || {})
        .filter(p => p.kind === 'panel' && !byId.get(p.sourceTab)?.ready)
        .map(p => p.sourceTab));
      splitPage.run.hidden = !pending.size || current === splitPage.right;
      splitPage.run.disabled = busy;
      splitPage.origin = byId.get(splitPage.page)?.splitOrigin;
      const original = events.parked(splitPage.origin);
      splitPage.preview.hidden = !(original?.scene?.image || original?.sourceView);
      splitPage.run.textContent = 'Run linked figures (' + pending.size + ')';
      splitPage.run.setAttribute('aria-label', splitPage.run.textContent);
    }
    root.classList.toggle('is-split', panes.size > 1);
    $('view-menu').disabled = busy;
    for (const p of [...panes, ...windows.values()]) {
      const row = byId.get(p.key);
      if (!row) continue;
      const title = row.name + (row.dirty ? ' •' : '') +
        (row.splitOrigin && (splitPage?.page !== row.id || splitPage.preview.hidden) ? ' · Original kept' : '');
      if (p.label.textContent !== title || p.section.dataset.key !== p.key) {
        p.section.dataset.key = p.key;
        p.label.replaceChildren(
          icon(row.sheet ? 'panels-top-left' : 'chart-no-axes-combined', 14),
          el('span', '', title)
        );
        p.label.title = row.name;
        p.label.setAttribute('aria-label', 'Focus ' + row.name);
        p.section.setAttribute('aria-label', row.name);
        drag(p.label, p.key);
        if (p.win)
          p.win.document.title =
            title +
            ' · ' +
            (document.documentElement.dataset.appTitle || 'PyFigEdit') +
            ' · ' +
            location.port;
      }
      p.header.inert = busy;
      if (p.close) p.close.hidden = panes.size < 2;
      if (p === current) continue;
      const other = events.parked(p.key);
      const scene = other?.scene || null;
      if (p.idleScene !== scene || p.displayed !== p.key) {
        p.vp.setState({ scene, selection: [], tool: 'select', groups: other?.doc.groups || [] });
        if (!p.idleScene || p.displayed !== p.key) p.vp.restoreView(other?.view);
        p.displayed = p.key;
        p.idleScene = scene;
      }
      const src = !scene && (other?.sourceView || row.image);
      p.saved.hidden = !src;
      if (src && src !== p.saved.getAttribute('src')) p.saved.src = src;
      p.canvas.inert = false;
      p.canvas.dataset.proof = other?.grayProof ? 'gray' : 'color';
    }
    for (const t of $('file-tabs').querySelectorAll('[role=tab]')) {
      t.parentElement.classList.toggle('also-visible', !!shown(t.dataset.id));
      t.parentElement.classList.toggle('in-window', windows.has(t.dataset.id));
    }
  }

  function pair(first, second, vertical, initial=50) {
    const box = el('div', 'view-split' + (vertical ? ' stacked' : ''));
    const grip = el('div', 'view-divider');
    grip.setAttribute('role', 'separator');
    grip.setAttribute('aria-label', 'Resize views');
    grip.setAttribute('aria-orientation', vertical ? 'horizontal' : 'vertical');
    grip.tabIndex = 0;
    let ratio;
    function resize(percent) {
      ratio = Math.min(85, Math.max(15, percent));
      box.style.setProperty('--share', ratio + '%');
      grip.setAttribute('aria-valuenow', Math.round(ratio));
    }
    resize(initial);
    grip.onpointerdown = (e) => {
      e.preventDefault();
      grip.setPointerCapture(e.pointerId);
    };
    grip.onpointermove = (e) => {
      if (!grip.hasPointerCapture(e.pointerId)) return;
      const b = box.getBoundingClientRect();
      resize(100 * (vertical ? (e.clientY - b.top) / b.height : (e.clientX - b.left) / b.width));
    };
    grip.ondblclick = () => resize(50);
    grip.onkeydown = (e) => {
      const keys = vertical ? ['ArrowUp', 'ArrowDown'] : ['ArrowLeft', 'ArrowRight'];
      if (!keys.includes(e.key)) return;
      e.preventDefault();
      e.stopPropagation();
      resize(ratio + (e.key === keys[0] ? -5 : 5));
    };
    box.append(first, grip, second);
    return box;
  }

  function removePane(p) {
    const parent = p.section.parentElement;
    if (parent === tree || !parent) return;
    const other = parent.firstElementChild === p.section ? parent.lastElementChild : parent.firstElementChild;
    parent.replaceWith(other);
    if (p.body.contains(overlays)) root.append(overlays);
    p.vp.destroy();
    panes.delete(p);
    if (lastMain === p) lastMain = panes.values().next().value;
    if (splitPage && (p === splitPage.left || p === splitPage.right)) {
      splitPage.bar.remove();
      splitPage.run.remove();
      splitPage.preview.remove();
      splitPage = null;
    }
  }

  function axesPair(page, sources) {
    for (const key of [page,...sources]) discardLayout(key);
    clearTree();
    const left = makePane(sources[0]), right = makePane(page);
    sourceBar(page, sources, left, right);
    tree.replaceChildren(pair(left.section, right.section, false));
    return left;
  }
  function sourceBar(page, sources, left, right) {
    const bar = el('div', 'source-tabs');
    bar.setAttribute('aria-label', 'Split figures');
    bar.addEventListener('wheel', event => {
      if (event.ctrlKey || bar.scrollWidth <= bar.clientWidth) return;
      event.preventDefault();
      bar.scrollLeft += event.deltaX || event.deltaY;
    }, { passive: false });
    left.header.prepend(bar);
    const run = button('Run linked figures', 'btn primary split-run', () => events.runPage(page));
    run.dataset.viewAction = '';
    run.title = 'Run the remaining linked figures after reviewing their Python';
    const preview = button('View original', 'btn secondary split-run', () => {
      const original = events.parked(splitPage?.origin);
      const image = original?.scene?.image || original?.sourceView;
      if (!image) return;
      modal('Original figure · ' + original.doc.name, (body, actions, done) => {
        const img = el('img');
        img.src = image;
        img.alt = 'Full figure before splitting';
        img.style.cssText = 'width:100%;max-height:58vh;object-fit:contain';
        body.append(img, el('p', 'note',
          'This is the full figure before splitting. Merge applies your edits and brings back the other panels.'));
        actions.append(button('Back to editing', 'btn primary', () => done(null)));
      }, { wide: true });
    }, 'eye', 14);
    preview.title = 'See the full figure before splitting. Merge to return with your edits.';
    preview.dataset.viewAction = '';
    preview.hidden = true;
    right.label.after(preview, run);
    splitPage = { page, sources, left, right, bar, run, preview };
  }

  function split(key, edge, target = lastMain) {
    if (events.busy()) return;
    const existing = local(key);
    const fallback = existing === target && alternative(key);
    if (existing === target && !fallback) {
      if (panes.size < 2) return toast('Open a second tab to split the view.');
      target = [...panes].find((p) => p !== existing);
    }
    events.select(key, () => {
      discardLayout(key);
      if (existing === target) target.key = fallback;
      else if (existing) removePane(existing);
      const next = makePane(key);
      const slot = el('div');
      target.section.replaceWith(slot);
      const before = edge === 'left' || edge === 'top';
      slot.replaceWith(
        pair(
          before ? next.section : target.section,
          before ? target.section : next.section,
          edge === 'top' || edge === 'bottom'
        )
      );
      return next;
    });
  }

  function single(key) {
    if (stored(key)) {
      discardLayout(key);
      events.repaint();
    } else events.select(key, () => singlePane(key));
  }
  function closeView(p) {
    if (panes.size < 2 || events.busy()) return;
    lastClosed=describe();
    if (p !== current) {
      removePane(p);
      events.repaint();
      return;
    }
    const next = [...panes].find((v) => v !== p);
    events.select(next.key, () => {
      removePane(p);
      return next;
    });
  }
  function tile() {
    const tabs = events.tabs();
    const key = current.key;
    events.select(key, () => {
      // Keep the current overlay controls alive when rebuilding the tree.
      layouts.clear();
      lastClosed=null;
      clearTree();
      const build = (rows, vertical) => {
        if (rows.length === 1) return makePane(rows[0].id).section;
        const mid = Math.ceil(rows.length / 2);
        return pair(build(rows.slice(0, mid), !vertical), build(rows.slice(mid), !vertical), vertical);
      };
      tree.replaceChildren(build(tabs, tree.clientWidth < tree.clientHeight));
      return local(key);
    });
  }

  function items(key) {
    const only = events.tabs().length < 2;
    return [
      ['panel-right', 'Split right', () => split(key, 'right'), null, only],
      ['panel-bottom', 'Split below', () => split(key, 'bottom'), null, only],
      ['external-link', 'Open in new window', () => popout(key)],
    ];
  }
  $('view-menu').onclick = () =>
    menu($('view-menu'), [
      ...items(current.key),
      null,
      ['grid-2x2', 'Tile all tabs', tile, null, events.tabs().length < 2],
      ['maximize-2', 'Single view', () => single(current.key), null, panes.size < 2],
      ...(lastClosed ? [['panels-top-left','Restore window layout',restoreClosed]] : []),
    ]);

  function setupWindow(p) {
    const { win, section, header, body } = p;
    const doc = win.document;
    doc.documentElement.lang = 'en';
    for (const link of document.querySelectorAll('link[rel=stylesheet],link[rel=icon]')) {
      const copy = link.cloneNode();
      copy.href = link.href;
      doc.head.append(copy);
    }
    section.classList.add('window-view');
    const side = el('aside', 'window-inspector side-scroll');
    const props = el('div', 'window-properties');
    const cameraPanel = el('section', 'window-camera');
    cameraPanel.hidden = true;
    p.side = side;
    side.append(el('strong', 'window-props-title', 'Properties'), props);
    section.append(side);
    const controls = el('div', 'view-tools');
    header.append(controls);
    const localButton = (text, glyph, click) => {
      const b = button(text, 'icon-btn', click, glyph, 16);
      controls.append(b);
      return b;
    };
    p.tools = events.tools.map(([id, glyph, label]) => [
      id,
      localButton(label, glyph, () => events.tool(id)),
    ]);
    for (const [id, node] of p.tools) node.dataset.tool = id;
    p.undo = localButton('Undo', 'undo-2', () => events.history(true));
    p.redo = localButton('Redo', 'redo-2', () => events.history(false));
    localButton('Zoom out', 'minus', () => p.vp.zoomBy(0.8));
    localButton('Fit to screen', 'scan', () => p.vp.fit());
    localButton('Zoom in', 'plus', () => p.vp.zoomBy(1.25));
    localButton('Toggle properties', 'panel-right', () => {
      side.hidden = !side.hidden;
    });
    const back = button(
      'Return to editor',
      'btn secondary',
      () => {
        events.select(p.key, () => {
          disposeWindow(p);
          return local(p.key) || lastMain;
        });
        window.focus();
      },
      'panels-top-left',
      15
    );
    back.dataset.viewAction = '';
    header.append(back);
    props.before(cameraPanel);
    p.camera = createCamera(cameraPanel, forActive(p, events.camera));
    p.inspector = createInspector(props, forActive(p, events.inspector));
    p.message = el('span', 'view-message');
    p.message.hidden = true;
    body.append(p.message);
    win.addEventListener(
      'keydown',
      (e) => {
        if (p === current) events.documentCommand?.(e);
      },
      true
    );
    win.addEventListener('keydown', (e) => {
      if (p === current && !events.busy()) {
        if ((e.ctrlKey || e.metaKey) && ['e', 'o', 'k'].includes(e.key.toLowerCase())) window.focus();
        events.keydown(e);
      }
    });
    win.addEventListener(
      'pagehide',
      () => {
        if (windows.get(p.key) !== p) return;
        disposeWindow(p, false);
        if (current === p) {
          activate(p.key);
          events.restore(p.vp.viewState());
        } else events.repaint();
      },
      { once: true }
    );
    installDrop(section);
  }

  function popout(key) {
    if (events.busy()) return;
    const existing = windows.get(key);
    if (existing) {
      existing.win.focus();
      return events.select(key, () => existing);
    }
    const win = window.open('', '_blank', 'popup,width=1120,height=760,resizable=yes');
    if (!win) {
      toast('Allow pop-ups for PyFigEdit to open a separate window.', '', {
        label: 'Try again',
        action: () => popout(key),
      });
      return;
    }
    events.select(key, () => {
      const p = makePane(key, win);
      return p;
    });
  }

  function disposeWindow(p, close = true) {
    windows.delete(p.key);
    p.inspector.destroy();
    p.vp.destroy();
    if (close) p.win.close();
  }
  function closeWindows() {
    for (const p of windows.values()) disposeWindow(p);
  }
  window.addEventListener('pagehide', closeWindows);

  function target(e) {
    const fromTray = e.dataTransfer?.types.includes('application/x-pyfigedit-panel');
    if (!dragging && !fromTray) return;
    const section = e.target.closest('.figure-pane');
    const p = [...panes, ...windows.values()].find((v) => v.section === section);
    if (!p) return;
    const row = events.tabs().find((t) => t.id === p.key);
    const b = p.body.getBoundingClientRect();
    const x = (e.clientX - b.left) / b.width,
      y = (e.clientY - b.top) / b.height;
    const nearest = Math.min(x, 1 - x, y, 1 - y);
    if (!fromTray && !p.win && nearest < 0.23 && (p.key !== dragging || alternative(dragging))) {
      const edge = nearest === x ? 'left' : nearest === 1 - x ? 'right' : nearest === y ? 'top' : 'bottom';
      return { p, edge, label: 'Split ' + edge };
    }
    if (p.key === dragging) return;
    if (row?.sheet && row.ready && (fromTray || events.tabs().find((t) => t.id === dragging)?.ready))
      return { p, place: true, label: 'Place on page' };
    if (!fromTray && !p.win) return { p, label: local(dragging) ? 'Swap views' : 'Show here' };
  }
  function installDrop(node) {
    node.addEventListener('dragover', (e) => {
      const drop = target(e);
      if (!drop || events.busy()) {
        hint.hidden = true;
        return;
      }
      e.preventDefault();
      e.dataTransfer.dropEffect = drop.place ? 'copy' : 'move';
      if (drop.p.win) return;
      const r = root.getBoundingClientRect(),
        b = drop.p.body.getBoundingClientRect();
      const { edge } = drop;
      Object.assign(hint.style, {
        left: b.left - r.left + (edge === 'right' ? b.width / 2 : 0) + 'px',
        top: b.top - r.top + (edge === 'bottom' ? b.height / 2 : 0) + 'px',
        width: b.width / (edge === 'left' || edge === 'right' ? 2 : 1) + 'px',
        height: b.height / (edge === 'top' || edge === 'bottom' ? 2 : 1) + 'px',
      });
      hint.firstChild.textContent = drop.label;
      hint.hidden = false;
    });
    node.addEventListener('dragleave', (e) => {
      if (!node.contains(e.relatedTarget)) hint.hidden = true;
    });
    node.addEventListener('drop', (e) => {
      const drop = target(e);
      const key = dragging || e.dataTransfer.getData('application/x-pyfigedit-panel');
      endDrag();
      if (!drop || !key || events.busy()) return;
      e.preventDefault();
      const { p, edge, place } = drop;
      if (edge) return split(key, edge, p);
      if (place) {
        const b = p.canvas.querySelector('.pfe-vp-paper').getBoundingClientRect();
        if (b.width && b.height)
          events.place(key, p, [(e.clientX - b.x) / b.width, (e.clientY - b.y) / b.height]);
        return;
      }
      events.select(key, () => {
        // Dropping a parked tab in the center moves it out of its saved split.
        discardLayout(key);
        const source = local(key);
        if (source) source.key = p.key;
        return p;
      });
    });
  }
  installDrop(root);
  outside.ondragover = (e) => {
    if (!dragging) return;
    e.preventDefault();
    outside.classList.add('over');
    hint.hidden = true;
  };
  outside.ondragleave = () => outside.classList.remove('over');
  outside.ondrop = (e) => {
    e.preventDefault();
    const key = dragging;
    endDrag();
    if (key) popout(key);
  };
  window.addEventListener('dragend', endDrag);

  const first = makePane('main');
  tree.append(first.section);
  activate(first.key, first);
  return {
    activate,
    axesPair,
    tabGroups,
    single,
    canRestore:key => !!lastClosed?.keys.includes(key),
    restoreClosed,
    discardLayout,
    reset() {
      closeWindows();
      layouts.clear();
      lastClosed=null;
      clearTree();
      const p=makePane('main');
      tree.append(p.section);
      activate(p.key,p);
    },
    paint,
    items,
    drag,
    shown,
    closeWindows,
    get host() {
      return current.canvas;
    },
    get external() {
      return remote(current);
    },
    get pane() {
      return current;
    },
    syncCamera(...args) {
      current.camera?.sync(...args);
      const spatial = [...args[0].values()].some(n => n.props?.native3D || n.props?.surface);
      $('tool-buttons').querySelector('[data-tool="camera"]').hidden = !spatial;
      if (current.win) current.section.querySelector('[data-tool="camera"]').hidden = !spatial;
    },
    updateCamera(pose) {
      current.camera?.update(pose);
    },
    showCamera() {
      if (current.side) current.side.hidden = false;
    },
    updateInspector(state) {
      current.inspector?.setState(state);
    },
    tools(tool, undo, redo, busy, scene) {
      if (!current.win) return;
      current.undo.disabled = busy || !undo;
      current.redo.disabled = busy || !redo;
      current.message.hidden = !!scene && !busy;
      current.message.textContent = busy ? 'Working…' : 'Review and run the source in the editor.';
      for (const [id, node] of current.tools) setPressed(node, id === tool);
    },
    forget(key) {
      discardLayout(key);
      const p = local(key);
      if (p && panes.size > 1) removePane(p);
      if (p && panes.has(p)) p.key = current.key;
      const w = windows.get(key);
      if (w) disposeWindow(w);
    },
  };
}
