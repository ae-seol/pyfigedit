import { $, button, el, modal } from './ui.js';
import {
  axisInfo,
  dimensions,
  supportsFits,
  hasLimits,
  fitRule,
  limitPatch,
  sharedIds,
  showEndpoint,
} from './range-model.js';

export function optionSelect(name, options, value) {
  const select = el('select');
  select.setAttribute('aria-label', name);
  for (const [key, label] of options) {
    const option = el('option', '', label);
    option.value = key;
    select.append(option);
  }
  select.value = value;
  return select;
}

export async function rangeDialog({ nodes, doc, ids, locked, preview, cancelPreview, initial }) {
  const dialog = $('modal');
  function displayValue(value, axis) {
    if (!Number.isFinite(value)) return '';
    const full = showEndpoint(value, axis);
    if (axis.unit === 'date' || !Number.isFinite(value)) return full;
    if (value && (Math.abs(value) < 1e-4 || Math.abs(value) >= 1e7))
      return value.toExponential(4).replace(/\.?0+e/,'e');
    return String(Number(value.toFixed(4)));
  }
  let timeout,
    serial = 0;
  const valid = [...nodes.values()].filter(
    (n) => (n.kind === 'axes' || n.kind === 'inset') && n.props.visible !== false
  );
  const selected = ids.filter((id) => valid.some((n) => n.id === id));
  const reference = selected[0] || valid[0]?.id;
  if (!reference) throw new Error('No visible panels.');
  dialog.classList.add('range-dialog');
  try {
    return await modal('Axis limits', (body, actions, done) => {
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
      const chooser = el('div', 'range-chooser');
      const first = el('label', '', 'Reference panel');
      const source = optionSelect(
        'Reference panel',
        valid.map((node) => {
          const name = doc.names[node.id] || (node.kind === 'inset' ? 'Inset' : node.name);
          const dims = dimensions(node);
          const labels = dims.map((d) => axisInfo(node, d).label || d.toUpperCase()).join(' / ');
          return [node.id, name + ' · ' + dims.length + 'D' + (labels ? ' · ' + labels : '')];
        }),
        reference
      );
      const second = el('label', '', 'Apply to');
      const scope = optionSelect('Apply limits to', [], '');
      let compatible = [],
        group = [];
      function scopes() {
        const count = dimensions(nodes.get(source.value)).length;
        compatible = valid
          .filter((n) => n.kind === 'axes' && dimensions(n).length === count)
          .map((n) => n.id);
        group = selected.filter((id) => dimensions(nodes.get(id)).length === count);
        const choices = [['one', 'This panel']];
        if (group.length > 1) choices.push(['selected', 'Selected (' + group.length + ')']);
        if (compatible.length > 1) choices.push(['all', 'All ' + count + 'D (' + compatible.length + ')']);
        const next =
          scope.value || (group.length > 1 ? 'selected' : initial?.x?.mode === 'match' ? 'all' : 'one');
        scope.replaceChildren(...choices.map(([id, label]) => new Option(label, id)));
        scope.value = choices.some(([id]) => id === next) ? next : 'one';
        second.hidden = choices.length === 1;
        chooser.classList.toggle('single', second.hidden);
        source.title = source.selectedOptions[0]?.text || '';
        dialog.classList.toggle('spatial', count === 3);
      }
      first.append(source);
      second.append(scope);
      chooser.append(first, second);
      const blocks = el('div', 'range-blocks');
      const help = el('div', 'range-help');
      const status = el('div', 'range-status');
      status.setAttribute('role', 'status');
      const ok = button('Apply', 'btn primary', submit);
      const cancel = button('Cancel', 'btn secondary', () => done(null));
      const tools = el('div', 'range-batch');
      body.append(chooser, tools, blocks, help, status);
      actions.append(cancel, ok);
      let rules = {},
        showAxes = null,
        current = null,
        fields = {};
      const targets = () =>
        scope.value === 'one' ? [source.value] : scope.value === 'selected' ? group : compatible;

      function reset() {
        scopes();
        showAxes = null;
        rules = {};
        fields = {};
        const panel = nodes.get(source.value);
        for (const d of dimensions(panel)) {
          const axis = axisInfo(panel, d);
          const active = fitRule(panel, d, doc.edits);
          rules[d] = {
            mode: 'keep',
            margin: Number(((active?.margin ?? 0.05) * 100).toPrecision(10)),
            min: showEndpoint(axis.min, axis),
            max: showEndpoint(axis.max, axis),
            ...initial?.[d],
          };
        }
        initial = null;
        rebuild();
      }

      function rebuild() {
        blocks.replaceChildren();
        const panel = nodes.get(source.value);
        const ids = targets();
        const manualOnly = ids.some((id) => !supportsFits(nodes.get(id))) || !supportsFits(panel);
        const dims = dimensions(panel);
        const spatial = dims.length === 3;
        const incomplete = spatial && !hasLimits(panel);
        function setAll(mode) {
          for (const d of dims) rules[d].mode = mode;
          rebuild();
        }
        tools.replaceChildren();
        tools.hidden = manualOnly;
        if (!manualOnly) {
          tools.append(
            button('Fit all ' + dims.join('').toUpperCase(), 'btn quiet', () => setAll('data'), 'scan', 14),
            button('Restore source', 'btn quiet', () => setAll('reset'), 'rotate-ccw', 14)
          );
          if (spatial && ids.every((id) => typeof nodes.get(id).props.box3D === 'boolean')) {
            const label = el('label', 'range-axis-box');
            const check = el('input');
            check.type = 'checkbox';
            const shown = ids.map((id) => nodes.get(id).props.box3D);
            check.indeterminate = showAxes === null && shown.some(Boolean) && !shown.every(Boolean);
            check.checked = showAxes ?? shown.every(Boolean);
            check.onchange = () => {
              showAxes = check.checked;
              propose();
            };
            label.append(check, el('span', '', 'Show XYZ axes'));
            tools.insertBefore(label, tools.lastChild);
          }
        }
        const shared = new Set();
        const messages = [];
        for (const d of dimensions(panel)) {
          const dim = d.toUpperCase(),
            other = dims
              .filter((x) => x !== d)
              .map((x) => x.toUpperCase())
              .join(' / ');
          const axis = axisInfo(panel, d);
          const active = fitRule(panel, d, doc.edits);
          for (const id of ids)
            for (const peer of sharedIds(nodes.get(id), d)) if (!ids.includes(peer)) shared.add(peer);
          const rule = rules[d];
          const box = el('section', 'range-block');
          box.dataset.axis = d;
          const line = el('div', 'range-heading');
          const desc =
            { linear: 'Linear', log: 'Log', symlog: 'Symmetric log', logit: 'Logit' }[axis.scale] ||
            axis.scale;
          const unit = axis.unit === 'date' ? 'Date · UTC' : axis.unit === 'category' ? 'Category' : desc;
          const badge = el('strong', '', dim);
          const name = el(
            'span',
            'axis-scale',
            axis.label && axis.label.toLowerCase() !== d ? axis.label : unit
          );
          name.title = (axis.label || dim) + ' · ' + unit;
          const modes = [
            ['keep', active ? 'Keep automatic fit' : 'Current limits'],
            ['manual', 'Manual'],
          ];
          if (ids.some((id) => id !== source.value)) modes.push(['match', 'Match reference panel']);
          if (!manualOnly) modes.push(['data', 'Fit all data'], ['window', 'Fit visible ' + other]);
          modes.push(['flip', 'Reverse axis']);
          if (!axis.unit && ['symlog', 'linear'].includes(axis.scale))
            modes.push(['symmetric', 'Symmetric about zero']);
          if (!manualOnly) modes.push(['reset', 'Restore source limits']);
          if (!modes.some(([m]) => m === rule.mode)) rule.mode = 'keep';
          const method = optionSelect(dim + ' limit mode', modes, rule.mode);
          const pad = el('label', 'range-pad', 'Both margins');
          const padInput = el('input');
          padInput.setAttribute('aria-label', dim + ' margins (%)');
          padInput.inputMode = 'decimal';
          padInput.value = String(rule.margin);
          pad.append(padInput, el('span', '', '%'));
          const auto = () => ['data', 'window'].includes(method.value);
          function updateFields() {
            box.classList.toggle('changed', rule.mode !== 'keep');
            pad.hidden = !auto();
            const info = box.querySelector('.range-current');
            if (info) info.hidden = rule.mode !== 'keep';
          }
          method.onchange = () => {
            rule.mode = method.value;
            if (rule.mode === 'window') {
              for (const other of dims)
                if (
                  other !== d &&
                  (rules[other].mode === 'window' ||
                    (rules[other].mode === 'keep' && fitRule(panel, other, doc.edits)?.mode === 'window'))
                ) {
                  rules[other].mode = 'manual';
                  rebuild();
                  return;
                }
            }
            updateFields();
            propose();
          };
          padInput.oninput = () => {
            rule.margin = padInput.value;
            propose();
          };
          const editable = !axis.unit && ids.every(id => {
            const n = nodes.get(id);
            return n.kind === 'axes' && n.props[d+'scale'] && !axisInfo(n,d).unit;
          });
          const scales = [['linear','Linear'], ['log','Log'], ['symlog','SymLog']];
          if (!spatial) scales.push(['logit','Logit'], ['asinh','Asinh']);
          const scale = optionSelect(dim + ' axis scale', scales, rule.scale || axis.scale);
          scale.className = 'range-axis-scale';
          scale.title = name.title;
          scale.onchange = () => {
            rule.scale = scale.value;
            delete rule.threshold;
            rebuild();
          };
          line.append(badge, editable ? scale : name, method);
          const numbers = el('div', 'range-values');
          const entries = [];
          fields[d] = entries;
          for (const suffix of ['min', 'max']) {
            const label = d + suffix;
            const side = spatial
              ? suffix === 'min'
                ? 'Start'
                : 'End'
              : d === 'x'
                ? suffix === 'min'
                  ? 'Left'
                  : 'Right'
                : suffix === 'min'
                  ? 'Bottom'
                  : 'Top';
            const wrap = el('label');
            const row = el('span', 'range-end');
            row.append(el('code', '', label), el('span', '', side));
            row.classList.add('range-scrub');
            row.title = 'Drag left or right to adjust. Hold Shift for fine steps.';
            row.append(el('span','range-grip','↔'));
            const input = el('input');
            input.setAttribute('aria-label', label);
            input.value = rule.mode === 'manual' ? String(rule[suffix]) : displayValue(axis[suffix], axis);
            input.title = incomplete ? '' : String(rule[suffix]);
            input.autocomplete = 'off';
            input.spellcheck = false;
            if (axis.unit !== 'date') input.inputMode = 'text';
            if (d === 'x' && suffix === 'min') input.autofocus = true;
            input.addEventListener('focus', () => {
              const v = Number(rule[suffix]);
              input.value =
                Number.isFinite(v) &&
                axis.unit !== 'date' &&
                Math.abs(Number(v.toPrecision(14)) - v) <= Math.abs(v) * 2 * Number.EPSILON
                  ? String(Number(v.toPrecision(14)))
                  : String(rule[suffix]);
              input.select();
            });
            input.addEventListener('blur', () => {
              if (rule.mode !== 'manual' && axis.unit !== 'date')
                input.value = displayValue(Number(rule[suffix]), axis);
            });
            input.oninput = () => {
              rule[suffix] = input.value;
              method.value = rule.mode = 'manual';
              updateFields();
              propose();
            };
            input.onpaste = (e) => {
              const text = e.clipboardData?.getData('text')?.trim();
              if (!text) return;
              const pair = text.replace(/^[[(]|[\])]$/g, '').split(/\s*[,;\t]\s*|\s+/);
              if (pair.length !== 2 || pair.some((p) => !p)) return;
              if (axis.unit === 'date' && !pair.every((p) => p.includes('-'))) return;
              e.preventDefault();
              [entries[0].value, entries[1].value] = pair;
              [rule.min, rule.max] = pair;
              method.value = rule.mode = 'manual';
              updateFields();
              propose();
            };
            let scrub = null;
            row.onpointerdown = event => {
              if (input.disabled || event.button !== 0 || axis.unit === 'category') return;
              const value = Number(rule[suffix]);
              if (!Number.isFinite(value)) return;
              event.preventDefault();
              row.setPointerCapture(event.pointerId);
              scrub = {x:event.clientX, value, span:Math.abs(Number(rule.max)-Number(rule.min)) ||
                Math.abs(axis.max-axis.min), initial:{...rule}, id:event.pointerId};
            };
            row.onpointermove = event => {
              if(!scrub || scrub.id!==event.pointerId) return;
              const amount = (event.clientX-scrub.x) / (event.shiftKey ? 2500 : 250);
              const scale = rule.scale || axis.scale;
              const v = scale === 'log' ? scrub.value * Math.exp(amount * 2) :
                scale === 'logit' ? 1/(1+(1/scrub.value-1)*Math.exp(-2*amount)) :
                scrub.value + amount*scrub.span;
              if (!Number.isFinite(v)) return;
              rule[suffix]=String(Number(v.toPrecision(14)));
              method.value=rule.mode='manual';
              input.value=displayValue(v,axis);
              input.title=rule[suffix];
              updateFields();
              propose();
            };
            row.onpointerup = () => {scrub=null;};
            row.onpointercancel = () => {
              if (scrub) { rules[d]=scrub.initial; scrub=null; rebuild(); }
            };
            wrap.append(row, input);
            entries.push(input);
            numbers.append(wrap);
          }
          const swap = button(
            dim + ' swap endpoints',
            'icon-btn',
            () => {
              [rule.min, rule.max] = [rule.max, rule.min];
              entries[0].value = rule.min;
              entries[1].value = rule.max;
              method.value = rule.mode = 'manual';
              updateFields();
              propose();
            },
            'arrow-left-right',
            15
          );
          numbers.insertBefore(swap, numbers.lastChild);
          box.append(line, numbers, pad);
          if (editable && (rule.scale || axis.scale) === 'symlog') {
            const threshold = el('label', 'range-pad', 'Linear threshold ±');
            const input = el('input');
            input.setAttribute('aria-label', dim + ' SymLog threshold');
            input.value = String(rule.threshold ?? axis.linthresh ?? 2);
            input.oninput = () => { rule.threshold = input.value; propose(); };
            threshold.append(input);
            box.append(threshold);
          }
          if (active)
            box.append(
              el(
                'div',
                'range-current',
                'Applying · ' +
                  (active.mode === 'data' ? 'All data' : 'Fit to visible ' + other + ' interval') +
                  ' · both sides ' +
                  Number((active.margin * 100).toPrecision(6)) +
                  '%'
              )
            );
          if (incomplete)
            for (const control of box.querySelectorAll('input,button,select')) control.disabled = true;
          updateFields();
          blocks.append(box);
        }
        if (Object.values(rules).some(rule => rule.scale || rule.threshold != null))
          messages.push('Changing scales redraws the axes and can take longer on large figures. Log shows positive values only.');
        if (shared.size) messages.push('Linked panels update together.');
        if (ids.length > 1 || !ids.includes(source.value))
          messages.push('Check compatible units. Matching the reference preserves each axis direction.');
        if (panel.kind === 'inset') messages.push('Enter inset limits in source coordinates.');
        if (spatial)
          messages.push(
            'Fit visible uses the other two axis ranges. Reversing the endpoints flips that axis.'
          );
        if (selected.length > group.length && scope.value === 'selected')
          messages.push('Only matching dimensions are selected.');
        if (dims.some((d) => axisInfo(panel, d).unit === 'date'))
          messages.push('Use YYYY-MM-DD or ISO time in UTC.');
        help.textContent =
          messages.join(' ') || 'Paste a pair such as 0, 10. Automatic fits update with data.';
        propose();
      }

      function propose() {
        clearTimeout(timeout);
        const token = ++serial;
        ok.disabled = true;
        current = null;
        status.className = 'range-status';
        try {
          const patch = limitPatch(nodes, targets(), source.value, rules, locked);
          if (showAxes !== null) {
            for (const id of targets()) {
              if (nodes.get(id).props.box3D === showAxes) continue;
              if (locked.includes(id)) throw new Error('A panel is locked.');
              (patch[id] ||= {}).box3D = showAxes;
            }
          }
          if (!Object.keys(patch).length) {
            for (const dim of Object.keys(rules)) {
              const axis = axisInfo(nodes.get(source.value), dim);
              for (const [i, name] of ['min', 'max'].entries()) {
                const value = showEndpoint(axis[name], axis);
                fields[dim][i].value = displayValue(axis[name], axis);
                fields[dim][i].title = value;
                rules[dim][name] = value;
              }
            }
            status.textContent = 'Typing a limit switches that axis to Manual.';
            cancelPreview();
            return;
          }
          current = patch;
          // A valid manual interval can be committed while a costly preview
          // is outstanding. The final render validates the patch again.
          ok.disabled = false;
          status.textContent = 'Preparing preview…';
          timeout = setTimeout(() => {
            if (serial !== token) return;
            preview(patch, (err, ranges) => {
              if (serial !== token) return;
              if (err) {
                current = null;
                status.className = 'range-status error';
                status.textContent = err.message;
                ok.disabled = true;
                cancelPreview();
              } else {
                const next = ranges?.[source.value];
                for (const dim of Object.keys(rules)) {
                  if (!next?.[dim] || rules[dim].mode === 'manual') continue;
                  for (const [i, name] of ['min', 'max'].entries()) {
                    const field = fields[dim][i];
                    if (document.activeElement === field) continue;
                    const value = showEndpoint(next[dim][name], next[dim]);
                    field.value = displayValue(next[dim][name], next[dim]);
                    field.title = value;
                    rules[dim][name] = value;
                  }
                }
                status.className = 'range-status ready';
                status.textContent = 'Preview active';
                ok.disabled = false;
              }
            });
          }, 160);
        } catch (err) {
          status.className = 'range-status error';
          status.textContent = err.message;
          cancelPreview();
        }
      }

      function submit() {
        if (!ok.disabled && current) done({ patch: current, ids: targets() });
      }
      source.onchange = reset;
      scope.onchange = () => {
        showAxes = null;
        rebuild();
      };
      body.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.target.tagName === 'INPUT' && !e.isComposing) {
          e.preventDefault();
          submit();
        }
      });
      reset();
    });
  } finally {
    clearTimeout(timeout);
    ++serial;
    cancelPreview();
    dialog.classList.remove('range-dialog', 'on-left', 'spatial');
  }
}
