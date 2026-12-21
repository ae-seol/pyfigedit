import { transferGallery } from './transfer-cases.js';
import { icon } from './icons.js';
import { $, el, button, modal, checkbox, field, setPressed, stem } from './ui.js';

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
  pair = false,
  hasPoints = false,
  plotKind = '',
  clippedLabels = false
) {
  return modal('Export', (body, actions, done) => {
    let code = pair,
      dataOnly = false,
      fmt = last.format,
      bounds = null,
      error = '',
      pending = false;
    const toggle = el('div', 'output-switch');
    const draw = button(
      'Figure',
      '',
      () => {
        code = false;
        dataOnly = false;
        update();
      },
      'image'
    );
    const python = button(
      'Function + DB',
      '',
      () => {
        code = true;
        dataOnly = false;
        update();
      },
      'code-xml'
    );
    toggle.append(draw, python);
    const database = button(
      'SQLite data',
      '',
      () => {
        dataOnly = true;
        code = false;
        update();
      },
      'database'
    );
    if ((plotKind || hasPoints) && !doc.sheet) {
      toggle.classList.add('with-data');
      toggle.append(database);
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
    for (const [file, label, glyph] of [
      ['figure.py', 'One plotting function', 'file-code'],
      ['results.sqlite', 'Plotted values by panel', 'database'],
    ]) {
      const row = el('div', 'export-type-icon');
      row.append(icon(glyph), el('span', '', file), el('small', '', label));
      codeOptions.append(row);
    }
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
        if (dataOnly) return done({ name: outputName(), code: true, options: { database: true } });
        if (code)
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
      const base = stem(name.input.value.trim().replace(/\.(?:sqlite|png|pdf|tiff|svg|eps|zip)$/i, ''));
      if (dataOnly) return base + '.sqlite';
      if (code) return base + (/_results$/i.test(base) ? '.zip' : '_results.zip');
      return base + '.' + fmt;
    };
    const update = () => {
      downloadName.textContent = outputName();
      setPressed(draw, !code && !dataOnly);
      setPressed(database, dataOnly);
      setPressed(python, code);
      codeOptions.hidden = !code;
      dataOptions.hidden = !dataOnly;
      panel.hidden = code || dataOnly;
      if (code || dataOnly) {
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
      submit.disabled = !code && tight.input.checked && (pending || !!error);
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
      if (!code && tight.input.checked && !bounds) {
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
    body.append(toggle, name.holder, downloadName, panel, codeOptions, dataOptions);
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
      body.append(
        el(
          'p',
          'note',
          'PyFigEdit ' + config.version + ' · Python ' + config.python + ' · Matplotlib ' + config.matplotlib
        )
      );
      const topic = (label, description, example) => {
        const panel = el('details');
        panel.append(el('summary', '', label), el('p', '', description));
        if (example) panel.append(el('pre', '', example));
        body.append(panel);
        return panel;
      };
      const old = topic(
        'Open an existing figure',
        'Choose a Python script (.py) or notebook (.ipynb) together with its data, or reopen a project (.pyfig.zip). Open keeps your work in its own tab. Only the untouched starter is replaced. Review the source before clicking Run.'
      );
      old.open = true;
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
        'Save includes history, inputs and code. With a Code transfer example beside your own work, Ctrl+S saves the active tab and its linked sources. Otherwise it saves all tabs. Use Save options to choose either scope. History keeps up to eight previews per tab. Export writes artwork or a function with data.'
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
        'Select a 3D panel and drag the camera sphere. Use the outside ring to roll, arrow keys to nudge and Esc to cancel. Clear Drag on plot to rotate to use only the camera controls. While dragging, the browser draws a reduced preview. Release to draw the full Matplotlib figure. For an image, surface height represents brightness.'
      );
      const shortcuts = topic('Shortcuts', '');
      const table = el('div', 'shortcut-list');
      for (const [text, key] of [
        ['Open · Save · Export', 'Ctrl O / S / E'],
        ['Source · Run', 'Ctrl K / Enter'],
        ['Select · Pan · Text', 'V · H · T'],
        ['Group · Ungroup', 'Ctrl G / Ctrl Shift G'],
        ['Align', 'Ctrl Shift A'],
        ['Undo · Redo', 'Ctrl Z / Ctrl Shift Z'],
        ['X · Y · Box zoom · Pan', 'X · Y · Z · P'],
        ['Limits · Fit data · Color scale', 'D · F · C'],
        ['Inset · Grayscale', 'I · B'],
        ['Snap · Fit view', 'S · 0'],
        ['Pan · Zoom', 'Space-drag · Wheel'],
      ])
        table.append(el('span', '', text), el('kbd', '', key));
      shortcuts.append(table);
      const licenses = el('a', 'note', 'Notices');
      licenses.href = '/static/vendor/NOTICE.txt';
      licenses.target = '_blank';
      licenses.rel = 'noopener noreferrer';
      body.append(...(config.build ? [el('p', 'note', 'Build ' + config.build)] : []), licenses);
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
