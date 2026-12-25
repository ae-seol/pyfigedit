import { transferGallery } from './transfer-cases.js';
import { icon } from './icons.js';
import { $, el, button, modal, checkbox, field, setPressed, stem, copyText } from './ui.js';

// Group by the visible layout, independent of subplot creation order. Overlaid
// axes belong to the same row. A tall side panel must not join two rows.
export function axisRows(axes) {
  const rows = [];
  const mid = (n) => n.box[1] + n.box[3] / 2;
  for (const axis of [...axes].sort((a,b) => mid(a) - mid(b))) {
    const row = rows.at(-1);
    if (row && mid(axis) - mid(row[0]) <= 0.35 * Math.min(row[0].box[3], axis.box[3]))
      row.push(axis);
    else rows.push([axis]);
  }
  return rows.map(row => row.sort((a,b) => a.box[0] - b.box[0]).map(n => n.id));
}

export function splitAxesDialog(scene, doc, ids, expand, capacity, objectMode=false) {
  return modal(objectMode ? 'Split objects' : 'Split by axes', (body, actions, done) => {
    body.classList.add('axes-split');
    const included = new Set(ids);
    const axes = scene.nodes.filter(n => included.has(n.id));
    const outside = scene.nodes.filter(n => n.kind === 'axes' && n.parent === 'fig' && !included.has(n.id)).length;
    const texts = scene.nodes.filter(n => n.parent === 'fig' && ['note','text'].includes(n.kind) &&
      n.props.visible !== false && n.props.text && n.box);
    const byId = new Map(scene.nodes.map(n=>[n.id,n]));
    const titles = scene.nodes.filter(n=>included.has(n.parent) && n.kind==='title' &&
      n.props.visible !== false && n.props.text && n.box);
    const bars = scene.nodes.filter(n=>n.kind==='colorbar' && n.box && n.props.visible !== false);
    const home = new Map(titles.map(n=>[n.id,n.parent]));
    for(const bar of bars) {
      const owner = byId.get(bar.colorSource || bar.linkedId)?.parent;
      const [x,y,w,h] = bar.box;
      const dist = ([u,v,a,b]) => Math.hypot(u+a/2-x-w/2,v+b/2-y-h/2);
      home.set(bar.id,owner || [...axes].sort((a,b)=>dist(a.box)-dist(b.box))[0]?.id);
    }
    const extras = [...texts,...titles,...bars];
    const measurements = new Set(scene.nodes.filter(n=>n.typeName==='Measurements').map(n=>n.errorSeries));
    const series = scene.nodes.filter(n => included.has(n.parent) && !n.id.startsWith('new:') &&
      ['line','scatter','bar','patch','image','legend','text','annotation'].includes(n.kind) &&
      (!n.errorSeries || n.typeName === 'Measurements' || !measurements.has(n.errorSeries)));
    const objects = [...axes, ...extras, ...series.filter(n=>n.kind==='legend' && n.box)];
    const childrenByAxis = new Map(axes.map(n => [n.id, []]));
    for (const item of series) childrenByAxis.get(item.parent).push(item);
    const titleByAxis = new Map(titles.map(n => [n.parent, n.props.text]));
    const names = new Map([...objects,...series].map(n => [n.id, doc.names[n.id] || n.props.text ||
      titleByAxis.get(n.id) || n.name || n.id]));
    const selected = new Set(), excluded = new Set(), onPage = new Set();
    const group = (keys, layers=[]) => ({
      ids: keys, layers, texts: [], name: (keys.length ? keys : layers).map(k => names.get(k)).join(' + ').slice(0,100)
    });
    const groupOf = id => groups.find(g => g.ids.includes(id) || g.texts.includes(id) || g.layers.includes(id));
    const locked = id => !!groupOf(id);
    let groups = [], choosing = objectMode, drag = null;
    const keep = checkbox('Keep page layout', true);
    keep.input.onchange = paint;
    const left = el('div','split-preview'), preview = el('div','split-image');
    const stage = el('div', 'split-stage');
    const img = el('img'), band = el('div','split-marquee');
    img.draggable = false;
    img.alt = 'Current figure';
    img.src = scene.image;
    preview.style.aspectRatio = scene.width + '/' + scene.height;
    preview.style.maxWidth = (54 * scene.width / scene.height) + 'vh';
    band.hidden = true;
    const hint = el('div','split-hint');
    stage.append(preview);
    left.append(stage, hint);
    const right = el('div','split-settings'), list = el('div','split-groups');
    const tools = el('div','split-tools'), count = el('strong');
    const reset = button('Reset groups','btn quiet',() => {
      choosing = false;
      groups = [];
      selected.clear();
      excluded.clear();
      onPage.clear();
      paint();
    },'rotate-ccw',13);
    const add = button('Add group','icon-btn',() => { choosing=true; paint(); },'plus',16);
    const options = el('div','split-tools split-options');
    const submit = button('Create page and tabs','btn primary',() => {
      const owner = n => groupOf(n.id) || groupOf(home.get(n.id));
      const detached = titles.filter(n => excluded.has(n.id) || onPage.has(n.id) ||
        (groupOf(n.id) && groupOf(n.id)!==groupOf(n.parent))).map(n => n.id);
      done({
        linked:keep.input.checked, detached, routeBars:true,
        excludedLayers:series.filter(n=>excluded.has(n.id)).map(n=>n.id),
        groups:groups.map(g => ({
          name:g.name.trim() || names.get(g.ids[0] || g.layers[0]), ids:g.ids, layers:g.layers,
          texts:g.texts.filter(k=>!home.has(k) || detached.includes(k)),
          scales:bars.filter(n=>!excluded.has(n.id) && owner(n)===g).map(n=>n.id),
        })),
        pageTexts:[...texts,...titles].filter(n => !excluded.has(n.id) && !groupOf(n.id) &&
          (onPage.has(n.id) || (!home.has(n.id) && keep.input.checked))).map(n=>n.id),
      });
    });
    tools.append(count,reset,add);
    right.append(tools,list,options);
    body.append(left,right);
    actions.append(keep.holder,button('Cancel','btn secondary',()=>done(null)),submit);
    function assign(id,target) {
      const old = groupOf(id);
      if (old) old.texts = old.texts.filter(k => k !== id);
      excluded.delete(id);
      onPage.delete(id);
      if (target) target.texts.push(id);
      else if (byId.get(id)?.kind !== 'colorbar') onPage.add(id);
    }
    function addRemaining(remaining) {
      const slots = capacity - groups.length;
      if (slots <= 0 || !remaining.length) return;
      const size = Math.ceil(remaining.length / slots);
      for (let i=0; i<remaining.length; i+=size)
        groups.push(group(remaining.slice(i,i+size).flat()));
      for (const g of doc.groups || []) {
        const keys = expand([g.id]);
        const owner = groups.find(item => item.ids.some(k=>keys.includes(k)));
        if (owner) for (const n of texts)
          if (keys.includes(n.id) && !groupOf(n.id) && !excluded.has(n.id) && !onPage.has(n.id))
            assign(n.id,owner);
      }
      finishSelection();
    }
    function finishSelection() {
      choosing=false;
      selected.clear();
      paint();
    }
    function combine() {
      const keys = ids.filter(id=>selected.has(id) && !locked(id));
      const layers = series.filter(n=>selected.has(n.id) && !locked(n.id)).map(n=>n.id);
      if (!keys.length && !layers.length) return;
      const next = group(keys,layers);
      groups.push(next);
      for (const n of extras) if (selected.has(n.id)) assign(n.id,next);
      for (const k of [...keys, ...layers]) excluded.delete(k);
      finishSelection();
    }
    function ungroup(g) {
      groups = groups.filter(old => old!==g);
      finishSelection();
    }
    function omit() {
      for (const k of selected) {
        if (!ids.includes(k)) assign(k,null);
        excluded.add(k);
      }
      groups=groups.filter(g=>!g.ids.some(k=>selected.has(k)));
      finishSelection();
    }
    function toggle(id) {
      if (locked(id)) return;
      if (selected.has(id)) selected.delete(id);
      else selected.add(id);
      sync();
    }
    function sync() {
      const hasAxis = ids.some(k => selected.has(k)) || series.some(n=>selected.has(n.id));
      const remaining = ids.filter(id => !locked(id) && !excluded.has(id)).length;
      const kept = outside + remaining;
      for (const hit of preview.querySelectorAll('button')) setPressed(hit,selected.has(hit.dataset.id));
      for (const input of list.querySelectorAll('input[type=checkbox]')) input.checked=selected.has(input.value);
      options.replaceChildren();
      if (choosing || selected.size) {
        const create = button('Create group','btn secondary',combine);
        create.disabled=!hasAxis;
        options.append(create);
        if (selected.size) options.append(button('Exclude','btn quiet',omit));
        options.append(button('Back','btn quiet',finishSelection));
      }
      hint.textContent = capacity < 1 ? 'Close tabs to make room for a page and a source.' :
        groups.length > capacity ? 'Choose up to ' + capacity + ' groups.' :
        groups.length && kept && !choosing && !objectMode
          ? kept + (kept === 1 ? ' axis stays' : ' axes stay') +
            ' in the original. Merge to return to the full figure with your edits.' :
        objectMode ? 'Pick objects for a tab. Keep the remaining plot in another tab.' :
        'Drag to group axes or split automatically. Edit each tab beside the page.';
      submit.disabled = choosing || !!selected.size || !groups.length || groups.length > capacity ||
        (objectMode && !groups.some(g=>g.layers.length));
    }
    function paint() {
      const old = list.scrollTop;
      count.textContent = choosing ? 'Select objects' : 'Tabs ('+groups.length+')';
      add.hidden = choosing;
      reset.hidden=!groups.length && !selected.size;
      add.disabled = ids.every(locked) && series.every(n=>locked(n.id));
      preview.replaceChildren(img,band);
      list.replaceChildren();
      const pending = axes.filter(n => !locked(n.id) && !excluded.has(n.id));
      const remaining = pending.length;
      const slots = capacity - groups.length;
      if (remaining && slots > 0 && ids.length > 1) {
        const groupSize = Math.ceil(remaining / slots);
        const label = groupSize > 1 ? 'Group remaining axes into ' + Math.ceil(remaining/groupSize) + ' tabs' :
          !choosing && !groups.length ? 'One tab per axis' : 'One tab per remaining axes';
        list.append(button(label,'btn quiet split-remaining',
          () => addRemaining(pending.map(n => n.id)), 'grid-2x2'));
        const rows = axisRows(pending);
        if (rows.length > 1 && rows.length < remaining && rows.length <= slots) {
          const perRow = button('One tab per row', 'btn quiet split-remaining', () => addRemaining(rows), 'panels-top-left');
          perRow.title = rows.length + ' tabs · ' + rows.map(row => row.length).join(' + ') + ' axes';
          list.append(perRow);
        }
      }
      for (const n of objects) {
        const isText = !ids.includes(n.id);
        const g = groupOf(n.id);
        const accessory=home.has(n.id) || n.kind==='legend';
        const hit=button(names.get(n.id),accessory?'split-accessory':isText?'split-label':'split-hit',
          e=>{ if(!e.detail) toggle(n.id); });
        hit.dataset.id=n.id;
        if(accessory) {
          hit.dataset.kind=n.kind;
          hit.title=n.kind==='colorbar' ? 'Drag to a tab. A moved colorbar keeps an independent copy of its scale.' : 'Drag this title to another panel or tab.';
        }
        hit.classList.toggle('is-used',locked(n.id));
        hit.classList.toggle('is-excluded',excluded.has(n.id));
        hit.disabled=(!isText || n.kind==='legend') && locked(n.id);
        const [x,y,w,h]=n.box;
        Object.assign(hit.style,{left:x*100+'%',top:(y+h/2)*100+'%',width:w*100+'%',height:h*100+'%'});
        hit.replaceChildren();
        if (g) {
          hit.dataset.dest=groups.indexOf(g);
          hit.append(el('b','',String(groups.indexOf(g)+1)));
        }
        preview.append(hit);
        if(choosing && n.kind!=='legend') {
          const prefix = n.kind === 'title' ? 'Title · ' : n.kind === 'axes' ? 'Axes · ' : '';
          const {holder,input}=checkbox(prefix + names.get(n.id));
          holder.classList.add('split-option');
          input.value=n.id;
          input.disabled=locked(n.id);
          input.onchange=()=>toggle(n.id);
          holder.prepend(icon(n.kind==='colorbar'?'palette':isText?'type':'chart-no-axes-combined',13));
          list.append(holder);
        }
      }
      if(choosing) for (const ax of axes) {
        const children=childrenByAxis.get(ax.id);
        if(!children.length) continue;
        const detail=el('details','split-object-list');
        detail.open=axes.length===1;
        detail.append(el('summary','',names.get(ax.id)+' · '+children.length+' objects'));
        const appendOptions = (items, target) => {
          for (const n of items) {
            const {holder,input}=checkbox(names.get(n.id));
            holder.classList.add('split-option','split-layer');
            holder.classList.toggle('is-excluded', excluded.has(n.id));
            input.value=n.id;
            input.disabled=locked(n.id);
            input.checked=selected.has(n.id);
            input.onchange=()=>toggle(n.id);
            holder.title=names.get(ax.id)+' · '+names.get(n.id);
            target.append(holder);
          }
        };
        if (children.length <= 120) appendOptions(children, detail);
        else {
          // Do not construct thousands of checkboxes just to open the split dialog.
          const page = el('div');
          let first = 0;
          const show = (offset) => {
            first = offset;
            page.replaceChildren();
            const nav = el('div','split-tools');
            const prev = button('Previous','btn quiet',()=>show(first-100));
            const next = button('Next','btn quiet',()=>show(first+100));
            prev.disabled = first === 0;
            next.disabled = first+100 >= children.length;
            nav.append(prev,el('span','', (first+1)+'–'+Math.min(first+100,children.length)+' / '+children.length),next);
            page.append(nav);
            appendOptions(children.slice(first,first+100),page);
          };
          detail.append(page);
          detail.ontoggle = () => {
            if (detail.open) show(first);
            else page.replaceChildren();
          };
          if (detail.open) show(0);
        }
        list.append(detail);
      }
      if(!choosing) for(const [i,g] of groups.entries()) {
        const row=el('div','split-row');
        row.dataset.dest=i;
        const name=el('input');
        name.value=g.name;
        name.maxLength=100;
        name.setAttribute('aria-label','Tab '+(i+1)+' name');
        name.oninput=()=>{g.name=name.value;};
        const badge=button('Select tab '+(i+1),'split-badge',()=>toggle(g.ids[0]));
        badge.textContent=String(i+1);
        badge.disabled=true;
        row.append(badge,name);
        row.append(button('Ungroup '+(i+1),'icon-btn',()=>ungroup(g),'ungroup',14));
        if(g.texts.length || g.layers.length) {
          const labels=el('div','split-assigned');
          for(const id of [...g.texts,...g.layers]) {
            const release=button(names.get(id),'split-tag',()=>{
              if (g.layers.includes(id)) {
                g.layers=g.layers.filter(k=>k!==id);
                if (!g.ids.length && !g.layers.length) return ungroup(g);
              } else assign(id,null);
              paint();
            });
            release.title=byId.get(id)?.kind==='colorbar'?'Return colorbar to source':'Move '+names.get(id)+' to the page';
            release.append(icon('x',11));
            labels.append(release);
          }
          row.append(labels);
        }
        list.append(row);
      }
      list.scrollTop = choosing ? 0 : old;
      sync();
    }
    const coords = e => {
      const b = preview.getBoundingClientRect();
      return [(e.clientX-b.left)/b.width,(e.clientY-b.top)/b.height];
    };
    function dropAt(event) {
      const dest=document.elementFromPoint(event.clientX,event.clientY)?.closest('[data-dest]');
      return dest && body.contains(dest) ? groups[Number(dest.dataset.dest)] : null;
    }
    function clearDrag() {
      band.hidden=true;
      band.textContent='';
      band.classList.remove('is-tag');
      for(const item of body.querySelectorAll('.is-drop')) item.classList.remove('is-drop');
      drag=null;
    }
    stage.addEventListener('pointerdown',e=>{
      if(e.button!==0 || drag) return;
      const target = e.target.closest('button');
      drag={pointer:e.pointerId, start:coords(e), id:target?.dataset.id,
            text:target?.matches('.split-label,.split-accessory:not([data-kind=legend])'), previous:new Set(selected)};
      stage.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    stage.addEventListener('pointermove',e=>{
      if(!drag || drag.pointer!==e.pointerId) return;
      const [a,b]=drag.start,[x,y]=coords(e),w=Math.abs(x-a),h=Math.abs(y-b);
      if(!drag.moved && Math.hypot(w*preview.clientWidth,h*preview.clientHeight)<4) return;
      drag.moved=true;
      band.hidden=false;
      if(drag.text) {
        const target=dropAt(e);
        band.textContent=names.get(drag.id);
        band.classList.add('is-tag');
        Object.assign(band.style,{left:x*100+'%',top:y*100+'%',width:'auto',height:'auto'});
        for(const hit of body.querySelectorAll('[data-dest]'))
          hit.classList.toggle('is-drop',!!target && groups[Number(hit.dataset.dest)]===target);
        return;
      }
      const l=Math.min(x,a),t=Math.min(y,b);
      Object.assign(band.style,{left:l*100+'%',top:t*100+'%',width:w*100+'%',height:h*100+'%'});
      selected.clear();
      if(choosing || e.shiftKey) for(const id of drag.previous) selected.add(id);
      for (const n of objects) {
        const [u,v,p,q]=n.box;
        if (!locked(n.id) && u+p/2>=l && u+p/2<=l+w && v+q/2>=t && v+q/2<=t+h)
          selected.add(n.id);
      }
      sync();
    });
    stage.addEventListener('pointerup',e=>{
      if(!drag || drag.pointer!==e.pointerId) return;
      const { moved,text,id }=drag;
      const target = dropAt(e);
      clearDrag();
      if(!moved) {
        if(id && !locked(id)) toggle(id);
      } else if(text) {
        assign(id,target);
        selected.delete(id);
        paint();
      } else if(!choosing && (ids.some(k=>selected.has(k)) || series.some(n=>selected.has(n.id)))) combine();
    });
    stage.addEventListener('pointercancel',clearDrag);
    // The context menu already identifies the single panel to work on.
    if (ids.length === 1 && !objectMode && outside && capacity > 0) addRemaining(ids);
    else paint();
  },{wide:true});
}

function referenceLink(label, url) {
  const link = el('a', '', label);
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.append(icon('external-link', 11));
  return link;
}

function sources(credit) {
  const details = el('details', 'example-source');
  const summary = el('summary', '', credit.by);
  summary.append(icon('chevron-down', 13));
  const description = el('div', 'source-details');
  description.append(el('strong', '', credit.title), el('p', '', credit.authors), el('p', '', credit.note));
  details.append(summary, description);
  const links = el('div', 'source-links');
  if (credit.paper) links.append(referenceLink('Paper', credit.paper));
  if (credit.data) links.append(referenceLink('Data', credit.data));
  if (credit.terms) links.append(referenceLink(credit.license, credit.terms));
  const host = el('div', 'source-credit');
  for (const [label, url] of credit.additionalTerms || []) links.append(referenceLink(label, url));
  host.append(
    el(
      'div',
      'gallery-authorship',
      credit.license ? 'PyFigEdit code · External data' : 'PyFigEdit · Original calculation'
    ),
    details,
    links
  );
  return host;
}

export function exampleDialog(demos, showTransfer = false, paperCount = 0) {
  return modal(
    'Examples',
    (body, actions, done) => {
      body.classList.add('gallery');
      const filters = el('div', 'gallery-filters');
      const gallery = el('div', 'gallery-grid');
      const categories = [
        ['All', () => true],
        ['3D', (item) => item.spatial],
        ['Research data', (item) => item.credit?.research],
      ];
      let dispose;
      const cleanup = () => {
        dispose?.();
        dispose = null;
      };
      $('modal').addEventListener('close', cleanup, { once: true });
      const legacy = demos.length && !('spatial' in demos[0]);
      if (legacy)
        body.append(
          el(
            'p',
            'callout caution',
            'This Python session predates the current gallery. Save your tabs and reopen the project in a new PyFigEdit session to see every example.'
          )
        );
      for (const [name, match] of categories) {
        const rows = demos.filter(match);
        if (!rows.length) continue;
        const filter = button(name, 'btn quiet', () => {
          for (const b of filters.querySelectorAll('button')) setPressed(b, b === filter);
          cleanup();
          gallery.replaceChildren();
          for (const item of rows) {
            const card = el('div', 'gallery-card');
            const row = el('button', 'example-row');
            row.dataset.example = item.id;
            row.setAttribute('aria-label', item.title + ' · ' + item.detail);
            if (!legacy) {
              const preview = el('img');
              preview.alt = '';
              preview.onerror = () => preview.replaceWith(el('span', 'no-preview', 'Preview unavailable'));
              preview.src = '/static/sample-' + item.id + '.png';
              row.append(preview);
            }
            const label = el('span', '', item.title);
            label.append(el('small', '', item.detail));
            row.append(label);
            row.onclick = () => done(item.id);
            card.append(row);
            if (item.credit) card.append(sources(item.credit));
            else card.append(el('div', 'gallery-authorship', 'PyFigEdit · Original example'));
            gallery.append(card);
          }
          body.scrollTop = 0;
        });
        const count = el('span', 'gallery-count', String(rows.length));
        count.setAttribute('aria-hidden', 'true');
        filter.append(count);
        filters.append(filter);
      }
      const transfer = button(
        'Code transfer',
        'btn quiet',
        () => {
          for (const b of filters.querySelectorAll('button')) setPressed(b, b === transfer);
          cleanup();
          dispose = transferGallery(gallery, done, showTransfer);
          body.scrollTop = 0;
        },
        'code-xml'
      );
      if (paperCount) {
        const count = el('span', 'gallery-count', String(paperCount));
        count.setAttribute('aria-hidden', 'true');
        transfer.append(count);
        transfer.title = paperCount + ' research papers and a PyFigEdit tutorial';
      }
      filters.append(transfer, el('span', 'gallery-host', location.host));
      body.append(filters, gallery);
      (showTransfer ? transfer : filters.firstChild).click();
    },
    { wide: true }
  );
}

let last = { format: 'pdf', dpi: 300, transparent: false, tight: false, text: true };
export function exportDialog(
  doc,
  figure,
  dirty,
  proof,
  measure,
  initial = 'figure',
  hasPoints = false,
  plotKind = '',
  clippedLabels = false
) {
  return modal('Export', (body, actions, done) => {
    let output = initial,
      fmt = last.format,
      bounds = null,
      error = '',
      pending = false;
    const toggle = el('div', 'output-switch');
    const option = (kind, label, glyph) => {
      const item = button(label, '', () => {
        output = kind;
        update();
      }, glyph);
      item.dataset.output = kind;
      toggle.append(item);
    };
    option('figure', 'Figure', 'image');
    option('function', 'Function + DB', 'code-xml');
    option('notebook', 'Notebook + DB', 'book-open');
    if ((plotKind || hasPoints) && !doc.sheet) {
      toggle.classList.add('with-data');
      option('database', 'SQLite data', 'database');
    }
    const panel = el('div', 'export-figure');
    const formats = el('div', 'format-grid');
    const name = field('File name', stem(doc.name));
    const downloadName = el('div', 'output-name');
    downloadName.setAttribute('aria-live', 'polite');
    const dpi = field('Resolution (dpi)', last.dpi, 'number');
    Object.assign(dpi.input, { min: '36', max: '2400', step: '1', required: true });
    const transparent = checkbox('Transparent background', last.transparent);
    const tight = checkbox('Crop to content', last.tight || clippedLabels);
    let changedCrop = false;
    const text = checkbox('Keep text editable', last.text);
    const dimensions = el('div', 'export-sizes');
    dimensions.setAttribute('aria-live', 'polite');
    const note = el('p', 'note');
    const codeOptions = el('div', 'export-pair');
    const notebookOptions = el('div', 'export-pair');
    const dataOptions = el('div', 'export-pair');
    dataOptions.append(
      el('strong', '', 'SQLite database'),
      el(
        'p',
        'note',
        plotKind
          ? 'Open the measurements table in a spreadsheet or SQL tool. It contains the selected values with your column names, including any filter or group. Exact arrays are in results.'
          : 'Open the plot_points table to read X, Y and optional Z for numeric lines and scatter. Missing values are NULL. Exact arrays are in results.'
      )
    );
    dataOptions.append(
      el('p', 'note', 'This file contains data only. Save a project for Python, styling and edit history.')
    );
    const fileRow = (file, label, glyph) => {
      const row = el('div', 'export-type-icon');
      row.append(icon(glyph), el('span', '', file), el('small', '', label));
      return row;
    };
    const dbRow = () => fileRow('results.sqlite', 'Plotted values by panel', 'database');
    codeOptions.append(fileRow('figure.py', 'One plotting function', 'file-code'), dbRow());
    notebookOptions.append(
      fileRow('figure.ipynb', 'Jupyter notebook', 'book-open'),
      dbRow(),
      el('p', 'note', doc.sheet
        ? 'Each source plot gets its own function and preview, including hidden series in the database. For the combined page, choose Function + DB.'
        : 'Each plot gets a function, a run cell and a preview. The database includes hidden series.'),
      el('p', 'note', 'Extract the ZIP and keep both files together. Open figure.ipynb in Jupyter and choose Run All.')
    );
    codeOptions.append(
      el(
        'p',
        'note',
        doc.sheet
          ? 'One ZIP for the combined page. Requires PyFigEdit. Save the project for separate tabs and history.'
          : plotKind
            ? 'ZIP with the drawing function and selected data. The source table, selection and original column names are recorded. Unselected rows stay in your original file.'
            : 'ZIP with the drawing function and plotted arrays, including hidden series. Save a project to keep staged files and edit history.'
      )
    );
    if (!doc.sheet)
      codeOptions.append(
        el('p', 'note', 'Opening this ZIP starts a new history with your exported edits as the baseline.')
      );
    const readable = checkbox('Also include readable rows for lines and scatter', false);
    if (hasPoints && !doc.sheet) {
      codeOptions.append(
        readable.holder,
        el(
          'p',
          'note',
          plotKind
            ? 'Adds plot_points in long format. The measurements table is included automatically up to 100,000 points.'
            : 'Adds a plot_points table with X, Y and optional Z. Missing values are NULL. Large datasets take more space.'
        )
      );
    }
    const submit = button(
      'Export',
      'btn primary',
      () => {
        if (output === 'notebook') return done({ name: outputName(), code: true, options: { notebook: true } });
        if (output === 'database') return done({ name: outputName(), code: true, options: { database: true } });
        if (output === 'function')
          return done({ name: outputName(), code: true, options: { points: readable.input.checked } });
        if (!dpi.input.reportValidity() || (tight.input.checked && (pending || error))) return;
        const chosen = {
          format: fmt,
          dpi: Number(dpi.input.value),
          tight: tight.input.checked,
          transparent: fmt !== 'eps' && transparent.input.checked,
          text: text.input.checked,
        };
        last = { ...chosen, tight: clippedLabels && !changedCrop ? last.tight : chosen.tight };
        done({ name: outputName(), options: chosen });
      },
      'download'
    );
    const outputName = () => {
      const base = stem(name.input.value.trim().replace(/\.(?:sqlite|ipynb|png|pdf|tiff|svg|eps|zip)$/i, ''));
      if (output === 'database') return base + '.sqlite';
      if (output === 'notebook') return base + (/_notebook$/i.test(base) ? '.zip' : '_notebook.zip');
      if (output === 'function') return base + (/_results$/i.test(base) ? '.zip' : '_results.zip');
      return base + '.' + fmt;
    };
    const update = () => {
      downloadName.textContent = outputName();
      for (const item of toggle.children) setPressed(item, item.dataset.output === output);
      codeOptions.hidden = output !== 'function';
      notebookOptions.hidden = output !== 'notebook';
      dataOptions.hidden = output !== 'database';
      panel.hidden = output !== 'figure';
      if (panel.hidden) {
        submit.disabled = false;
        return;
      }
      for (const el of formats.children) setPressed(el, el.dataset.value === fmt);
      text.holder.hidden = fmt !== 'svg';
      const vector = ['pdf', 'svg', 'eps'].includes(fmt);
      dpi.holder.firstChild.textContent = vector ? 'Raster layers (dpi)' : 'Resolution (dpi)';
      dpi.input.title = vector
        ? 'Only images and rasterized objects use this resolution. Vector lines and text remain scalable.'
        : 'Output pixels per inch';
      transparent.holder.hidden = fmt === 'eps';
      submit.disabled = tight.input.checked && (pending || !!error);
      note.textContent = proof
        ? 'Exports use the original colors.'
        : fmt === 'svg' && text.input.checked
          ? 'Editable text needs matching fonts.'
          : '';
      if (vector)
        note.textContent +=
          (note.textContent ? ' ' : '') + 'DPI applies only to embedded images and rasterized layers.';
      if (clippedLabels)
        note.textContent =
          (tight.input.checked
            ? 'Crop includes labels beyond the original page. Output dimensions may change. '
            : 'Some labels extend past the page and may be cut off. ') + note.textContent;
      note.hidden = !note.textContent;
      dimensions.replaceChildren();
      if (tight.input.checked && !bounds) {
        if (error) {
          dimensions.textContent = error;
          return;
        }
        dimensions.textContent = 'Measuring content…';
        submit.disabled = true;
        if (!pending) {
          pending = true;
          measure()
            .then((data) => {
              bounds = data;
            })
            .catch((e) => {
              error = e.message;
            })
            .finally(() => {
              pending = false;
              update();
            });
        }
        return;
      }
      const { width: w, height: h } = tight.input.checked && bounds ? bounds : figure;
      const dpiValue = Number(dpi.input.value) || 300;
      dimensions.append(el('strong', '', w.toFixed(2) + ' × ' + h.toFixed(2) + ' mm'));
      if (['png', 'tiff'].includes(fmt))
        dimensions.append(
          el(
            'span',
            '',
            Math.floor((w / 25.4) * dpiValue) + ' × ' + Math.floor((h / 25.4) * dpiValue) + ' px'
          )
        );
    };
    for (const type of ['pdf', 'svg', 'png', 'tiff', 'eps']) {
      const item = button(type.toUpperCase(), '', () => {
        fmt = type;
        update();
      });
      item.dataset.value = type;
      formats.append(item);
    }
    dpi.input.oninput = update;
    name.input.oninput = () => {
      downloadName.textContent = outputName();
    };
    tight.input.onchange = () => {
      changedCrop = true;
      if (!tight.input.checked) error = '';
      update();
    };
    text.input.onchange = update;
    panel.append(formats, dpi.holder, tight.holder, transparent.holder, text.holder, dimensions, note);
    body.append(toggle, name.holder, downloadName, panel, codeOptions, notebookOptions, dataOptions);
    if (dirty)
      body.append(el('p', 'callout caution compact-caution', 'Export uses the last successful run.'));
    actions.append(
      button('Cancel', 'btn secondary', () => done(null)),
      submit
    );
    update();
  });
}

export function helpDialog(config) {
  return modal(
    'Help',
    (body, actions, done) => {
      body.classList.add('docs-guide');
      const request = 'Here are my plotting code and data. Install PyFigEdit, convert the figure and open it for editing.';
      const card = el('div', 'agent-request');
      const copy = button('Copy prompt','btn secondary',async () => {
        if (await copyText(request)) copy.querySelector('span').textContent='Copied';
      },'copy');
      card.append(el('p','',request),copy);
      body.append(el('h3','','Tell your agent'), card,
        el('p','note','For complex plots, we recommend asking your agent to handle the conversion.'));
      const topic = (label, description, example) => {
        const panel = el('details');
        panel.append(el('summary', '', label), el('p', '', description));
        if (example) panel.append(el('pre', '', example));
        body.append(panel);
        return panel;
      };
      const old = topic(
        'Or open an existing figure yourself',
        'Choose a Python script (.py) or notebook (.ipynb) together with its data, or reopen a project (.pyfig.zip). Open keeps your work in its own tab. Only the untouched starter is replaced. Review the source before clicking Run.'
      );
      old.classList.add('manual-guide');
      old.append(
        el(
          'p',
          '',
          'For a notebook, select the imports, loaders and plotting cells in file order. Review Python opens a copy without outputs or Markdown. Files with distinct names are matched to paths such as results/data.csv.'
        ),
        el(
          'p',
          '',
          'Open CSV, TSV, SQLite, NPY or NPZ to choose columns and preview a plot. PNG, TIFF and JPEG each open as a single image layer.'
        )
      );
      old.append(
        el('p', '', 'From an existing Python session, pass the original Matplotlib Figure.'),
        el(
          'code',
          '',
          'import pyfigedit as pfe\neditor = pfe.edit(fig, block=False)\n# After editing\nresult = editor.get_figure()'
        ),
        el(
          'p',
          '',
          'For legacy analysis, ask Codex to convert the final results into a PyFigEdit function and database. Open the pair together or open the exported ZIP.'
        )
      );
      topic(
        'Compare figures',
        'Drag a figure tab to an edge to split the view. Drag it to New window for a detached canvas. Click a canvas to activate its tools, layers and undo history. Use Arrange views next to + to tile all tabs or return to one view.'
      );
      topic(
        'Compose a page',
        'Click + for a blank page. Drag a tab to the center or use Add panel. Visible pages refresh when you edit a source. Double-click a panel to edit its source. Arrange it using Grid, Row, Column or Align.'
      );
      topic(
        'Select and position',
        'Drag across labels, Shift-click to extend, or Ctrl/Cmd-drag from inside a panel. Use the arrow beside Select to pick labels, panels or text. Arrow keys move 0.1 mm. Ctrl/Cmd moves 0.01 mm and Shift moves 1 mm.'
      );
      topic(
        'Save and export',
        'Ctrl+S pins the current layout and preview in History without downloading a file. Pinned checkpoints stay separate from the last 100 edits and eight recent previews. Use Save to keep checkpoints in a project after closing. Ctrl+Shift+S downloads the active tab and its linked sources. Export writes artwork or a function with data.'
      );
      topic(
        'Paper preview',
        'Open Preflight beside the grayscale icon. Pick the journal width and edit the sample caption. This is a typesetting preview, separate from the exported artwork.'
      );
      topic(
        'Type and math',
        'Style → Fonts & defaults adds trusted TTF or OTF files and sets new figure defaults. Paste math such as ' +
          String.raw`r"$\alpha_i$"` +
          ' into text or legend entries.'
      );
      topic(
        'Surface and camera',
        'Drag a 3D plot to move its panel. Turn on Camera to rotate it, then press Esc or click Camera again to move it. The sphere and its outer roll ring are always available. Hold the middle mouse button to pan the canvas.'
      );
      const shortcuts = topic('Shortcuts', '');
      const table = el('div', 'shortcut-list');
      for (const [text, key] of [
        ['Open · Export', 'Ctrl O / Ctrl E'],
        ['Pin checkpoint', 'Ctrl S'],
        ['Save this tab', 'Ctrl Shift S'],
        ['Source · Run', 'Ctrl K / Enter'],
        ['Select · Pan · Text', 'V · H · T'],
        ['Group · Ungroup', 'Ctrl G / Ctrl Shift G'],
        ['Copy selection as PNG', 'Ctrl C'],
        ['Align', 'Ctrl Shift A'],
        ['Undo · Redo', 'Ctrl Z / Ctrl Shift Z'],
        ['X · Y · Box zoom · Pan', 'X · Y · Z · P'],
        ['Limits · Fit data · Color scale', 'D · F · C'],
        ['Inset · Grayscale', 'I · B'],
        ['Snap · Fit view', 'S · 0'],
        ['Pan canvas', 'Middle-drag / Space-drag'],
        ['Zoom canvas', 'Wheel'],
      ])
        table.append(el('span', '', text), el('kbd', '', key));
      shortcuts.append(table);
      const licenses = el('a', 'note', 'Notices');
      licenses.href = '/static/vendor/NOTICE.txt';
      licenses.target = '_blank';
      licenses.rel = 'noopener noreferrer';
      old.append(el('p','note','PyFigEdit ' + config.version + ' · Python ' + config.python +
        ' · Matplotlib ' + config.matplotlib + (config.build ? ' · '+config.build : '')));
      actions.append(licenses);
      actions.append(button('Close', 'btn primary', () => done(null)));
    },
    { wide: true }
  );
}

export function saveAsDialog(name, tabs, linked) {
  return modal('Save project as', (body, actions, done) => {
    const filename = field('File name', stem(name));
    filename.input.maxLength = 100;
    filename.input.autofocus = true;
    const options = el('select');
    options.setAttribute('aria-label', 'Include');
    options.append(new Option(linked.length > 1 ? 'This page and linked figures' : 'This tab only', 'one'));
    if (tabs.length > linked.length) options.append(new Option('All tabs (' + tabs.length + ')', 'all'));
    const heading = el('label', 'field', 'Include');
    heading.append(options);
    const summary = el('div', 'project-list');
    const downloadName = el('div', 'output-name');
    downloadName.setAttribute('aria-live', 'polite');
    const note = el(
      'p',
      'note',
      'Includes the selected source files, staged inputs and editing history. Review the list before sharing.'
    );
    const submit = button(
      'Save project',
      'btn primary',
      () => {
        const text = filename.input.value.trim().replace(/(?:\.pyfig)?\.zip$/i, '');
        if (text) done({ name: stem(text) + '.pyfig.zip', all: options.value === 'all' });
      },
      'save'
    );
    const update = () => {
      const titles = options.value === 'all' ? tabs : tabs.filter((t) => linked.includes(t.id));
      summary.replaceChildren(...titles.map((t) => el('div', '', t.name)));
      submit.disabled = !filename.input.value.trim().replace(/(?:\.pyfig)?\.zip$/i, '');
      downloadName.textContent = submit.disabled
        ? ''
        : stem(filename.input.value.trim().replace(/(?:\.pyfig)?\.zip$/i, '')) + '.pyfig.zip';
    };
    options.onchange = filename.input.oninput = update;
    filename.input.onkeydown = (e) => {
      if (e.key === 'Enter' && !e.isComposing && !submit.disabled) {
        e.preventDefault();
        submit.click();
      }
    };
    body.append(filename.holder, downloadName, heading, summary, note);
    actions.append(
      button('Cancel', 'btn secondary', () => done(null)),
      submit
    );
    update();
  });
}

export function reopenDialog(name, canSwitch) {
  return modal('Open project again?', (body, actions, done) => {
    body.append(
      el(
        'p',
        '',
        name +
          ' has the same file name and size as a project already opened or saved here. Opening a copy adds tabs and keeps your current work.'
      )
    );
    actions.append(button('Cancel', 'btn secondary', () => done('cancel')));
    if (canSwitch) actions.append(button('Show existing tab', 'btn secondary', () => done('show')));
    actions.append(button('Open a copy', 'btn primary', () => done('copy')));
  });
}
