import { $, button, el, modal } from './ui.js';
import { optionSelect } from './range-dialog.js';
import { numberOrDate } from './range-model.js';
import { colorScalePatch, expandScales, scaleAliases, scaleTargets, uid } from './model.js';

const modes = {
  linear: 'Linear',
  log: 'Log',
  twoslope: 'Centered',
  symlog: 'Symmetric log',
};
const fmt = (value) => (Number.isFinite(value) ? String(Number(value.toPrecision(6))) : '—');
function input(name) {
  const field = el('input');
  field.setAttribute('aria-label', name);
  field.addEventListener('focus', () => field.select());
  field.autocomplete = 'off';
  field.spellcheck = false;
  return field;
}
function labelled(name, field) {
  const wrap = el('label', '', name);
  wrap.append(field);
  return wrap;
}

export async function colorDialog({ nodes, doc, ids, preview, cancelPreview }) {
  const dialog = $('modal');
  const eligible = scaleTargets(nodes);
  if (!eligible.length) throw new Error('Select a visible scalar image, scatter plot or mesh.');
  const selected = scaleTargets(nodes, ids);
  const reference = selected[0] || eligible[0];
  const group = uid('scale:');
  let timeout,
    serial = 0;
  dialog.classList.add('range-dialog', 'color-dialog');
  try {
    return await modal('Color range', (body, actions, done) => {
      const title = document.querySelector('.range-dialog .dialog-head');
      title.insertBefore(
        button(
          'Move dialog',
          'icon-btn range-side',
          () => dialog.classList.toggle('on-left'),
          'arrow-left-right'
        ),
        title.lastChild
      );
      const record = (id) => Object.assign({}, ...scaleAliases(nodes, id).map((key) => doc.edits[key] || {}));
      const source = optionSelect(
        'Color reference',
        eligible.map((id, index) => {
          const n = nodes.get(id),
            p = nodes.get(n.parent);
          const name = p?.kind === 'axes' ? (doc.names[p.id] || p.name) + ' · ' : '';
          return [id, index + 1 + ' · ' + name + (doc.names[id] || n.name)];
        }),
        reference
      );
      const scopes = [['one', 'This object']];
      if (selected.length > 1) scopes.push(['selected', 'Selected ' + selected.length + 'items']);
      if (eligible.length > 1) scopes.push(['all', 'All ' + eligible.length + 'items']);
      const scope = optionSelect('Color scale targets', scopes, selected.length > 1 ? 'selected' : 'one');
      function idsToApply() {
        return scope.value === 'all' ? eligible : scope.value === 'selected' ? selected : [source.value];
      }
      const chooser = el('div', 'range-chooser');
      chooser.append(labelled('Reference', source), labelled('Apply to', scope));
      const scale = el('div', 'range-block color-block');
      const summary = el('div', 'color-scale-summary');
      const strip = el('div', 'color-scale-strip');
      const numbers = el('div', 'color-scale-numbers');
      const norm = optionSelect('Color scale', [['keep', 'Keep scale'], ...Object.entries(modes)], 'keep');
      const mode = optionSelect(
        'Color limits',
        [
          ['keep', 'Keep limits'],
          ['manual', 'Manual'],
          ['data', 'Fit all data'],
          ['symmetric', 'Symmetric about zero'],
          ['match', 'Freeze reference limits'],
          ['reset', 'Restore source limits and scale'],
        ],
        'keep'
      );
      const low = input('vmin'),
        high = input('vmax');
      const endpoints = el('div', 'color-scale-pair');
      endpoints.append(labelled('Minimum · vmin', low), labelled('Maximum · vmax', high));
      const mid = input('Color center'),
        lin = input('Linear threshold');
      const center = labelled('Center', mid);
      const threshold = labelled('Linear threshold ±', lin);
      const check = el('input');
      check.type = 'checkbox';
      const sync = el('label', 'check');
      sync.append(check, el('span', '', 'Copy reference colormap'));
      scale.append(
        summary,
        strip,
        numbers,
        labelled('Range', mode),
        endpoints,
        labelled('Scale', norm),
        center,
        threshold
      );
      const hint = el('div', 'range-help'),
        status = el('div', 'range-status');
      status.setAttribute('role', 'status');
      const ok = button('Apply', 'btn primary', submit);
      body.append(chooser, scale, sync, hint, status);
      actions.append(
        button('Cancel', 'btn secondary', () => done(null)),
        ok
      );
      let current = null;
      function showValues(values) {
        const [a, b] = values;
        numbers.replaceChildren(el('span', '', fmt(a)), el('span', '', fmt(b)));
      }
      function update() {
        const token = ++serial;
        clearTimeout(timeout);
        const sourceNode = nodes.get(source.value),
          info = sourceNode.colorInfo;
        const selection = idsToApply();
        const all = expandScales(nodes, selection);
        const paired = all.some((id) => id !== source.value);
        mode.querySelector('[value="match"]').disabled = !paired;
        if (!paired && mode.value === 'match') mode.value = 'keep';
        const reset = mode.value === 'reset';
        sync.hidden = reset || !paired;
        norm.disabled = reset;
        mid.disabled = lin.disabled = reset;
        center.hidden = norm.value !== 'twoslope' || reset;
        threshold.hidden = norm.value !== 'symlog' || reset;
        for (const field of [low, high]) field.disabled = reset;
        const samples = sourceNode.mapSample || [];
        strip.style.background = samples.length
          ? 'linear-gradient(to right, ' + samples.join(', ') + ')'
          : '#c9d5e8';
        strip.title = sourceNode.props.cmap;
        const list = all.map((id) => nodes.get(id).colorInfo);
        const present = list.filter((i) => i.count && Number.isFinite(i.min) && Number.isFinite(i.max));
        const count = list.reduce((a, b) => a + (b.count || 0), 0);
        summary.textContent = present.length
          ? 'Data ' +
            fmt(Math.min(...present.map((i) => i.min))) +
            ' ~ ' +
            fmt(Math.max(...present.map((i) => i.max))) +
            ' · ' +
            count.toLocaleString('en-US') +
            'items'
          : 'No valid values.';
        const notes = [];
        if (all.length > selection.length) notes.push('Shared color scales update together.');
        if (paired) notes.push('Check for matching quantities and units.');
        if (mode.value === 'data' || mode.value === 'symmetric')
          notes.push('Recomputes shared limits on each data load.');
        if (mode.value === 'match') notes.push('Saves the current numeric limits.');
        if (norm.value === 'twoslope') notes.push('Maps the chosen value to the color midpoint.');
        if (norm.value === 'symlog') notes.push('Linear near zero and logarithmic outside the threshold.');
        if (norm.value !== 'keep' && !reset) notes.push('Changing the scale refreshes colorbar ticks.');
        if (!notes.length)
          notes.push('Out-of-range values may share a color. Arrays stay unchanged.');
        hint.textContent = notes.join(' ');
        norm.querySelector('[value="keep"]').textContent =
          'Keep scale · ' + (modes[info.norm] || info.norm);
        ok.disabled = true;
        current = null;
        status.className = 'range-status';
        const fail = (err) => {
          current = null;
          ok.disabled = true;
          status.className = 'range-status error';
          status.textContent = err.message;
          cancelPreview();
        };
        try {
          const rule = {
            mode: mode.value,
            norm: norm.value,
            group,
            copyMap: paired && check.checked && !reset,
          };
          if (!center.hidden) rule.vcenter = numberOrDate(mid.value, {});
          if (!threshold.hidden) rule.linthresh = numberOrDate(lin.value, {});
          if (rule.mode === 'manual') {
            rule.vmin = numberOrDate(low.value, {});
            rule.vmax = numberOrDate(high.value, {});
          }
          const patch = colorScalePatch(nodes, selection, source.value, rule);
          if (!Object.keys(patch).length) {
            cancelPreview();
            showValues([sourceNode.props.vmin, sourceNode.props.vmax]);
            if (document.activeElement !== low) low.value = String(sourceNode.props.vmin);
            if (document.activeElement !== high) high.value = String(sourceNode.props.vmax);
            status.textContent = 'Change limits or scale to preview.';
            return;
          }
          status.textContent = 'Preparing preview…';
          current = { patch, ids: all };
          ok.disabled = false;
          timeout = setTimeout(() => {
            if (token !== serial) return;
            preview(patch, (err, _ranges, colorLimits) => {
              if (token !== serial) return;
              if (err) return fail(err);
              const values = colorLimits?.[all[0]];
              if (values?.every(Number.isFinite)) {
                showValues(values);
                if (mode.value !== 'manual') {
                  if (document.activeElement !== low) low.value = String(values[0]);
                  if (document.activeElement !== high) high.value = String(values[1]);
                }
              }
              status.className = 'range-status ready';
              status.textContent = 'Preview active';
            });
          }, 150);
        } catch (err) {
          fail(err);
        }
      }
      function choose() {
        const n = nodes.get(source.value),
          info = n.colorInfo;
        const currentRule = record(source.value);
        low.value = String(n.props.vmin);
        high.value = String(n.props.vmax);
        mid.value = String(info.vcenter ?? 0);
        lin.value = String(
          info.linthresh ??
            Number((Math.max(Math.abs(n.props.vmin), Math.abs(n.props.vmax)) * 0.01 || 0.01).toPrecision(4))
        );
        norm.value = 'keep';
        mode.value = 'keep';
        mode.querySelector('[value="keep"]').textContent =
          'Keep limits' +
          (currentRule.cfit === 'symmetric'
            ? ' · symmetric'
            : currentRule.cfit === 'data'
              ? ' · auto'
              : currentRule.vmin != null || currentRule.vmax != null
                ? ' · manual'
                : ' · source');
        showValues([n.props.vmin, n.props.vmax]);
        update();
      }
      function submit() {
        if (!ok.disabled && current) done(current);
      }
      for (const field of [low, high]) {
        field.oninput = () => {
          mode.value = 'manual';
          update();
        };
        field.onpaste = (e) => {
          const text = e.clipboardData?.getData('text')?.trim();
          if (!text) return;
          const values = text.replace(/^[[(]|[\])]$/g, '').split(/\s*[,;\t]\s*|\s+/);
          if (values.length !== 2) return;
          e.preventDefault();
          [low.value, high.value] = values;
          mode.value = 'manual';
          update();
        };
      }
      source.onchange = choose;
      for (const field of [scope, mode, norm, check]) field.onchange = update;
      for (const field of [mid, lin]) field.oninput = update;
      body.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.target.tagName === 'INPUT' && !e.isComposing) {
          e.preventDefault();
          submit();
        }
      });
      choose();
    });
  } finally {
    clearTimeout(timeout);
    ++serial;
    cancelPreview();
    dialog.classList.remove('range-dialog', 'color-dialog', 'on-left');
  }
}
