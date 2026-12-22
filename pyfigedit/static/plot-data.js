import { api, button, el, modal, $, checkbox, byteSize } from './ui.js';
import { icon } from './icons.js';

export const numericFile = (name) => /\.(csv|tsv|txt|dat|sqlite3?|db|npy|npz)$/i.test(name);
const gridKinds = ['map', 'surface', 'contour', 'contour3d'];
const chartNames = {
  line: 'Line',
  scatter: 'Scatter',
  bar: 'Bars',
  points3d: '3D scatter',
  map: 'Heatmap',
  surface: '3D surface',
  contour: 'Contours',
  contour3d: '3D contours',
};
const index = '_index';
function axisName(label) {
  const units = {
    s: 's',
    ms: 'ms',
    min: 'min',
    nm: 'nm',
    mm: 'mm',
    um: 'µm',
    m: 'm',
    Hz: 'Hz',
    V: 'V',
    mV: 'mV',
    uA: 'µA',
    mA: 'mA',
    N: 'N',
    Pa: 'Pa',
    kPa: 'kPa',
    pct: '%',
    K: 'K',
  };
  const pos = label.lastIndexOf('_');
  if (pos <= 0 || !Object.hasOwn(units, label.slice(pos + 1))) return label;
  const stem = label.slice(0, pos).replaceAll('_', ' ');
  const name = stem.length === 1 ? (stem === 't' ? 'Time' : stem) : stem[0].toUpperCase() + stem.slice(1);
  return name + ' (' + units[label.slice(pos + 1)] + ')';
}
function commonY(labels) {
  if (labels.length === 1) return axisName(labels[0]);
  const units = labels.map((word) => axisName(word).match(/\(([^)]+)\)$/)?.[1]);
  const names = {
    V: 'Voltage',
    mV: 'Voltage',
    mA: 'Current',
    µA: 'Current',
    N: 'Force',
    Pa: 'Pressure',
    kPa: 'Pressure',
  };
  return units[0] && names[units[0]] && units.every((v) => v === units[0])
    ? names[units[0]] + ' (' + units[0] + ')'
    : '';
}

function select(label, options, selected, change) {
  const input = el('select', 'plot-field');
  input.setAttribute('aria-label', label);
  for (const [value, text] of options) input.append(new Option(text, value));
  if (options.some(([k]) => k === selected)) input.value = selected;
  input.title = input.selectedOptions[0]?.text || label;
  input.onchange = () => {
    input.title = input.selectedOptions[0]?.text || label;
    change(input.value);
  };
  return input;
}
function field(name, input) {
  const box = el('label', 'plot-label');
  box.append(el('span', '', name), input);
  return box;
}
function textBox(label, value, placeholder, change) {
  const input = el('input', 'plot-field');
  input.type = 'text';
  input.maxLength = 240;
  input.value = value;
  input.placeholder = placeholder;
  input.setAttribute('aria-label', label);
  input.oninput = () => change(input.value);
  return field(label, input);
}

export function preferredColumns(info) {
  const cols = info.columns;
  const leaf = (c) => c.name.split(' / ').at(-1).toLowerCase().trim();
  const isX = (c) =>
    /^(time|date|seconds?|minutes?|hours?|days?|frequency|wavelength|distance|x|t)(?:$|[\s_([])/i.test(
      leaf(c)
    );
  const isId = (c) =>
    /^(?:run|cell|id|index|trial|group|sample|replicate|patient|series|specimen|batch|condition|device|panel)(?:$|[_\s])/i.test(
      leaf(c)
    );
  const isError = (c) => /(^|[_\s])(err(or)?|std|stderr|sem|sigma|uncertainty|sd)(?:$|[_\s])/i.test(leaf(c));
  const matrix = info.matrices.find((m) => Math.min(...m.shape) > 1);
  const x =
    cols.find((c) => c.role === 'x') ||
    cols.find(isX) ||
    cols.find((c) => !isId(c) && !isError(c)) ||
    cols[0];
  const same = cols.filter((c) => c !== x && c.shape[0] === x?.shape[0]);
  const mapped = same.filter((c) => c.role === 'y' && (!c.xid || c.xid === x.id));
  const ys = mapped.length
    ? mapped.slice(0, 24)
    : same
        .filter((c) => !isId(c) && !isError(c) && !isX(c) && !['x', 'error', 'z'].includes(c.role))
        .slice(0, 3);
  const primary = ys.length ? ys : same.filter((c) => c.role !== 'x').slice(0, 1);
  const narrow =
    matrix &&
    matrix.shape[1] <= 4 &&
    matrix.shape[0] >= 2 * matrix.shape[1] &&
    cols.every((c) => c.name.includes(' ['));
  const result = {
    kind: matrix && !narrow ? 'map' : 'line',
    matrix: matrix?.id || '',
    x: primary.length ? x.id : index,
    ys: primary.length ? primary.map((c) => c.id) : cols.length ? [x.id] : [],
    error: '',
    filter: '',
    value: '',
    cmap: 'viridis',
    title: '',
  };
  const group = info.groups?.find(
    (g) =>
      /^(?:specimen|sample|run|cell|device|batch|group|condition|trial|replicate|series|treatment|station|site|sensor|channel)(?:$|[_\s])/i.test(
        g.name
      ) &&
      g.values.length * result.ys.length <= 12 &&
      g.values.length < info.rows &&
      g.name !== x?.name
  );
  result.split = group?.id || '';
  if (mapped.length === 1)
    result.error = same.find((c) => c.role === 'error' && c.series === mapped[0].series)?.id || '';
  if (info.recipe?.kind) {
    const type = info.recipe.kind;
    if (
      (matrix && gridKinds.includes(type)) ||
      (!matrix && ['line', 'bar', 'scatter', 'points3d'].includes(type))
    )
      result.kind = type;
    if (!['line', 'scatter'].includes(result.kind)) result.split = '';
    result.z = cols.find((c) => c.role === 'z')?.id || '';
    for (const key of ['title', 'xlabel', 'ylabel', 'zlabel', 'cmap', 'width'])
      if (typeof info.recipe[key] === 'string') result[key] = info.recipe[key];
  } else if (!matrix && cols.length === 3) {
    // Three numeric columns can also mean X, Y and uncertainty. Infer XYZ
    // only when the coordinate labels identify all three unambiguously.
    const xyz = ['x', 'y', 'z'].map(dim => cols.find(c => leaf(c) === dim));
    if (xyz.every(c => c && c.shape[0] === xyz[0]?.shape[0])) {
      Object.assign(result, {kind: 'points3d', x: xyz[0].id, ys: [xyz[1].id], z: xyz[2].id, split: '', error: ''});
    }
  }
  return result;
}

export async function plotDialog({ file, name, tab, attach, place = false }) {
  const root = $('modal');
  const call = (path, body, extra = {}) => api('plot/' + path, body, { ...extra, tab });
  let token = '',
    cancelled = false,
    serial = 0,
    timer,
    busy = false;
  let info = null,
    spec = {},
    live = 0;
  root.classList.add('plot-dialog');
  try {
    return await modal(
      'Plot data',
      (body, actions, done) => {
        const fileBar = el('div', 'plot-file');
        const id = el('strong', '', name);
        id.title = name;
        const detail = el('span', 'plot-file-size', file ? byteSize(file.size) : 'Staged file');
        const sourceControls = el('div', 'plot-source-options');
        fileBar.append(icon('database', 17), id, detail, sourceControls);
        const split = el('div', 'plot-split');
        const right = el('section', 'plot-settings');
        const left = el('section', 'plot-inspect');
        const view = el('div', 'plot-view');
        const chart = el('img', 'plot-preview');
        chart.hidden = true;
        chart.alt = 'Preview of your selected measurements';
        const message = el('div', 'plot-placeholder', 'Reading file…');
        view.append(chart, message);
        const caption = el('div', 'plot-caption');
        const table = el('div', 'plot-table');
        const notes = el('div', 'plot-notes');
        left.append(view, caption, table, notes);
        split.append(right, left);
        const status = el('div', 'plot-notice');
        status.setAttribute('role', 'status');
        const create = button(
          place ? 'Create & place' : 'Create figure',
          'btn primary',
          submit,
          'chart-no-axes-combined'
        );
        create.disabled = true;
        const cancel = button('Cancel', 'btn secondary', () => done(null));
        cancel.autofocus = true;
        const other = button('Add to current tab', 'btn secondary', () => done({ attach: true }), 'plus');
        other.hidden = !attach;
        other.title = 'Attach this file to the current Python script without creating a plot.';
        const hint = el(
          'span',
          'plot-footer-note',
          'Only the plotted values and selection are saved in results.sqlite. Your original file stays unchanged.'
        );
        body.append(fileBar, split, status);
        actions.append(other, hint, cancel, create);
        function showError(err) {
          create.disabled = true;
          status.className = 'plot-notice error';
          status.textContent = err.message || String(err);
          chart.hidden = true;
          message.hidden = false;
          message.textContent = 'Check the selection';
          view.classList.remove('busy');
          if (!info) {
            right.replaceChildren(
              el('strong', '', 'Could not read this file'),
              el('p', 'note', 'Check its format. You can attach this file to Python instead.')
            );
            message.textContent = 'No preview';
          }
        }
        function resetView() {
          clearTimeout(timer);
          ++serial;
          live = 0;
          create.disabled = true;
          chart.hidden = true;
          message.hidden = false;
          message.textContent = 'Reading data…';
          status.textContent = '';
          caption.textContent = '';
          notes.textContent = '';
          table.replaceChildren();
          right.replaceChildren();
        }
        async function read(change) {
          resetView();
          const order = serial;
          try {
            const previous = info;
            const result = change
              ? await call('table', { token, table: previous?.table, header: previous?.header, ...change })
              : file
                ? await call('open?name=' + encodeURIComponent(name), file, { raw: true })
                : await call('staged', { name });
            if (result.token) token = result.token;
            if (cancelled || order !== serial) {
              if (cancelled && result.token) await call('close', { token }).catch(() => {});
              return;
            }
            info = result;
            spec = preferredColumns(info);
            spec.table = info.table;
            sourceControls.replaceChildren();
            if (info.tables.length) {
              const tables = select(
                'Table',
                info.tables.map((k) => [k, k]),
                info.table,
                (table) => read({ table })
              );
              sourceControls.append(field('Table', tables));
            }
            if (typeof info.header === 'boolean') {
              const check = checkbox('First row is a header', info.header);
              check.input.onchange = () => read({ header: check.input.checked });
              sourceControls.append(check.holder);
            }
            detail.textContent = [
              file ? byteSize(file.size) : 'Staged',
              info.encoding?.replace('utf-8-sig', 'utf-8').toUpperCase(),
            ]
              .filter(Boolean)
              .join(' · ');
            if (info.notes.length) notes.textContent = info.notes.join(' ');
            buildTable(info);
            mapGrid();
            drawFields();
          } catch (err) {
            if (!cancelled && order === serial) {
              info = null;
              showError(err);
            }
          }
        }
        function buildTable(data) {
          table.replaceChildren();
          if (!data.headers?.length) return;
          const head = el(
            'div',
            'plot-table-label',
            'Selected data · first ' + data.preview.length + ' rows'
          );
          const box = el('div', 'plot-scroll');
          box.tabIndex = 0;
          box.setAttribute('aria-label', 'Selected rows. Scroll for more columns.');
          const grid = el('table');
          for (const [i, row] of [data.headers, ...data.preview].entries()) {
            const tr = el('tr');
            for (const value of row) {
              const cell = el(i === 0 ? 'th' : 'td', '', value === '' ? '—' : value);
              cell.title = String(value);
              tr.append(cell);
            }
            grid.append(tr);
          }
          box.append(grid);
          table.append(head, box);
          requestAnimationFrame(() => {
            if (box.isConnected && box.scrollWidth > box.clientWidth + 1) {
              const step = el('button', 'plot-scroll-tip', 'Scroll →');
              step.type = 'button';
              const last = () => box.scrollLeft + box.clientWidth >= box.scrollWidth - 2;
              step.onclick = () =>
                box.scrollTo({
                  left: last() ? 0 : box.scrollLeft + box.clientWidth * 0.75,
                  behavior: 'smooth',
                });
              box.onscroll = () => (step.textContent = last() ? '← Back' : 'Scroll →');
              head.append(step);
            }
          });
        }
        function mapGrid() {
          if (!gridKinds.includes(spec.kind)) return;
          const matrix = info.matrices.find((m) => m.id === spec.matrix);
          if (!matrix) return;
          const found = (dim, n, avoid) => {
            const options = info.columns.filter((c) => c.shape[0] === n && c.id !== avoid);
            return (
              options.find((c) => c.role === dim)?.id ||
              options.find((c) => c.name.toLowerCase().split(' / ').at(-1).startsWith(dim))?.id ||
              options.find((c) => !c.name.includes(' ['))?.id ||
              index
            );
          };
          spec.x = found('x', matrix.shape[1]);
          spec.y = found('y', matrix.shape[0], spec.x);
        }
        function drawFields() {
          const labelsOpen = right.querySelector('.plot-labels')?.open;
          right.replaceChildren();
          const grid = gridKinds.includes(spec.kind);
          const cols = info.columns;
          const byId = (id) => [...info.columns, ...info.matrices].find((c) => c.id === id);
          const named = (id) => byId(id)?.name || 'Index';
          const opts = (items, annotate = false) =>
            items.map((c) => [c.id, c.name + (annotate ? ' · ' + c.shape.join(' × ') : '')]);
          const change = (k, v, redraw = false) => {
            spec[k] = v;
            if (redraw) drawFields();
            else propose();
          };
          const candidates = Object.entries(chartNames).filter(([k]) =>
            gridKinds.includes(k)
              ? info.matrices.some((m) => Math.min(...m.shape) > 1)
              : cols.length && (k !== 'points3d' || cols.length >= 2)
          );
          if (!candidates.length) {
            right.append(
              el('strong', '', 'No values to plot'),
              el('p', 'note', 'Select another table or use Python to load the file.')
            );
            notes.textContent = '';
            showError(Error(info.notes.join(' ') || 'No numeric data found.'));
            return;
          }
          const plotType = select('Plot type', candidates, spec.kind, (kind) => {
            const prev = spec.kind;
            if (gridKinds.includes(prev) !== gridKinds.includes(kind)) {
              const base = preferredColumns({
                ...info,
                matrices: gridKinds.includes(kind) ? info.matrices : [],
              });
              spec = { ...base, kind, table: info.table, title: spec.title, width: spec.width };
              mapGrid();
            }
            spec.kind = kind;
            if (kind === 'bar' || kind === 'points3d') {
              spec.ys = spec.ys.slice(0, 1);
              spec.error = '';
              spec.split = '';
            }
            drawFields();
          });
          const format = el('div', 'plot-pair');
          format.append(
            field('Plot type', plotType),
            field(
              'Figure width',
              select(
                'Figure width',
                [
                  ['auto', 'Standard'],
                  ['single', '1 column · 86 mm'],
                  ['double', '2 columns · 178 mm'],
                ],
                spec.width || 'auto',
                (v) => change('width', v)
              )
            )
          );
          right.append(format);
          const align = el('div', 'plot-pair');
          const arr = (n) => [[index, 'Index (0-based)'], ...opts(cols.filter((c) => c.shape[0] === n))];
          if (grid) {
            const matrix = byId(spec.matrix);
            right.append(
              field(
                'Values',
                select(
                  'Values',
                  opts(
                    info.matrices.filter((m) => Math.min(...m.shape) > 1),
                    true
                  ),
                  spec.matrix,
                  (v) => {
                    spec.matrix = v;
                    mapGrid();
                    drawFields();
                  }
                )
              )
            );
            align.append(
              field(
                'X coordinates',
                select('X coordinates', arr(matrix.shape[1]), spec.x, (v) => change('x', v, true))
              ),
              field(
                'Y coordinates',
                select('Y coordinates', arr(matrix.shape[0]), spec.y, (v) => change('y', v, true))
              )
            );
            right.append(align);
            right.append(
              field(
                'Colormap',
                select(
                  'Colormap',
                  ['viridis', 'plasma', 'inferno', 'magma', 'cividis', 'coolwarm', 'turbo'].map((k) => [
                    k,
                    k,
                  ]),
                  spec.cmap,
                  (v) => change('cmap', v)
                )
              )
            );
          } else {
            const x = select('X column', [[index, 'Index (0-based)'], ...opts(cols)], spec.x, (v) => {
              spec.x = v;
              spec.ys = spec.ys.filter(
                (k) => k !== v && (v === index || byId(k)?.shape[0] === byId(v)?.shape[0])
              );
              if (!spec.ys.length) {
                const match = cols.find(
                  (c) => c.id !== v && (v === index || c.shape[0] === byId(v)?.shape[0])
                );
                if (match) spec.ys = [match.id];
              }
              spec.error = '';
              drawFields();
            });
            right.append(field('X column', x));
            const n = byId(spec.x)?.shape[0] || byId(spec.ys[0])?.shape[0];
            const valid = cols.filter((c) => c.id !== spec.x && (spec.x === index || c.shape[0] === n));
            if (spec.kind === 'points3d' || spec.kind === 'bar') {
              if (spec.kind === 'points3d' && valid.length < 2 && cols.length === 2) {
                spec.x = index;
                spec.ys = [cols[0].id];
                drawFields();
                return;
              }
              const y = select('Y column', opts(valid), spec.ys[0], (v) => change('ys', [v], true));
              spec.ys = y.value ? [y.value] : [];
              align.append(field('Y column', y));
              if (spec.kind === 'points3d') {
                const z = select('Z column', opts(valid.filter((c) => c.id !== y.value)), spec.z, (v) =>
                  change('z', v, true)
                );
                spec.z = z.value;
                align.append(field('Z column', z));
              }
              right.append(align);
            } else {
              const group = el('fieldset', 'plot-series');
              group.append(el('legend', '', 'Y columns'));
              const checks = el('div', 'plot-checks');
              for (const col of valid) {
                const c = checkbox(col.name, spec.ys.includes(col.id));
                c.holder.title = col.name;
                c.input.onchange = () => {
                  spec.ys = c.input.checked ? [...spec.ys, col.id] : spec.ys.filter((id) => id !== col.id);
                  spec.error = '';
                  const top = checks.scrollTop;
                  drawFields();
                  const list = right.querySelector('.plot-checks');
                  list.scrollTop = top;
                  list.querySelectorAll('input')[valid.indexOf(col)]?.focus({ preventScroll: true });
                };
                checks.append(c.holder);
              }
              if (!valid.length) checks.append(el('span', 'note', 'Choose Index for X to plot this column.'));
              group.append(checks);
              right.append(group);
              if (spec.ys.length === 1 && valid.length > 1) {
                const err = select(
                  'Y error',
                  [['', 'None'], ...opts(valid.filter((c) => c.id !== spec.ys[0] && c.shape[0] === n))],
                  spec.error,
                  (v) => change('error', v)
                );
                spec.error = err.value;
                right.append(field('Y error', err));
              }
            }
            if (info.groups?.length) {
              const row = el('div', 'plot-pair');
              const filter = select(
                'Filter rows',
                [['', 'All rows'], ...info.groups.map((c) => [c.id, c.name])],
                spec.filter,
                (v) => {
                  spec.split = v
                    ? ''
                    : ['line', 'scatter'].includes(spec.kind)
                      ? preferredColumns(info).split
                      : '';
                  spec.value = info.groups.find((c) => c.id === v)?.values[0] || '';
                  change('filter', v, true);
                }
              );
              row.append(field('Filter rows', filter));
              if (spec.filter) {
                const values = info.groups.find((c) => c.id === spec.filter).values;
                row.append(
                  field(
                    'Equals',
                    select(
                      'Equals',
                      values.map((k) => [k, k]),
                      spec.value,
                      (v) => change('value', v)
                    )
                  )
                );
              } else if (['line', 'scatter'].includes(spec.kind)) {
                const split = select(
                  'Separate series',
                  [['', 'None'], ...info.groups.map((c) => [c.id, c.name])],
                  spec.split,
                  (v) => change('split', v)
                );
                row.append(field('Separate series', split));
              }
              right.append(row);
            }
          }
          const labels = el('details', 'plot-labels');
          labels.open = labelsOpen ?? true;
          labels.append(el('summary', '', 'Title and axis labels'));
          const labelGrid = el('div', 'plot-label-grid');
          labels.append(labelGrid);
          const defaultLabels = {
            title: '',
            xlabel: axisName(named(spec.x)),
            ylabel: grid ? axisName(named(spec.y)) : commonY(spec.ys.map(named)),
          };
          if (grid || spec.kind === 'points3d')
            defaultLabels.zlabel = axisName(named(grid ? spec.matrix : spec.z));
          spec.defaults = defaultLabels;
          const add = (label, key, placeholder) => {
            const value = spec[key] ?? defaultLabels[key] ?? '';
            labelGrid.append(
              textBox(label, value, placeholder, (v) => {
                spec[key] = v;
                propose();
              })
            );
          };
          add('Title', 'title', 'Optional');
          add('X label', 'xlabel', named(spec.x));
          add(
            'Y label',
            'ylabel',
            grid ? named(spec.y) : spec.ys.length === 1 ? named(spec.ys[0]) : 'Optional'
          );
          if (grid || spec.kind === 'points3d')
            add(grid ? 'Value label' : 'Z label', 'zlabel', named(grid ? spec.matrix : spec.z));
          right.append(labels);
          propose();
        }
        function propose() {
          clearTimeout(timer);
          create.disabled = true;
          live = 0;
          const order = ++serial;
          if (!gridKinds.includes(spec.kind) && !spec.ys.length)
            return showError(Error('Select at least one Y column.'));
          status.className = 'plot-notice';
          status.textContent = 'Preparing preview…';
          view.classList.add('busy');
          timer = setTimeout(async () => {
            try {
              const { defaults, ...chosen } = spec;
              const result = await call('preview', { token, spec: { ...defaults, ...chosen } });
              if (order !== serial || cancelled) return;
              live = result.preview;
              chart.src = result.image;
              chart.hidden = false;
              message.hidden = true;
              buildTable(result.table);
              caption.textContent = result.caption.includes('Sampled preview')
                ? result.caption
                : result.caption + ' · Preview';
              status.textContent = result.warnings?.find((t) => !t.includes('Glyph')) || '';
              view.classList.remove('busy');
              create.disabled = false;
            } catch (err) {
              if (!cancelled && order === serial) showError(err);
            }
          }, 140);
        }
        async function submit() {
          if (!live || create.disabled || busy) return;
          busy =
            split.inert =
            sourceControls.inert =
            create.disabled =
            cancel.disabled =
            other.disabled =
              true;
          root.querySelector('.dialog-head button').disabled = true;
          root.oncancel = (e) => e.preventDefault();
          root.onclick = null;
          status.textContent = 'Preparing the new figure…';
          try {
            const state = await call('create', { token, preview: live });
            token = '';
            done({ state });
          } catch (err) {
            busy =
              split.inert =
              sourceControls.inert =
              create.disabled =
              cancel.disabled =
              other.disabled =
                false;
            root.querySelector('.dialog-head button').disabled = false;
            root.oncancel = (e) => {
              e.preventDefault();
              done(null);
            };
            status.className = 'plot-notice error';
            status.textContent = err.message;
          }
        }
        read();
      },
      { wide: true }
    );
  } finally {
    cancelled = true;
    ++serial;
    clearTimeout(timer);
    root.classList.remove('plot-dialog');
    if (token) call('close', { token }).catch(() => {});
  }
}
