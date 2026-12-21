/** Read a plotting excerpt in the browser. Notebook outputs and rich text never enter the editor. */
import { el, button, modal, checkbox } from './ui.js';

export function notebookCells(doc) {
  if (doc?.nbformat !== 4 || !Array.isArray(doc.cells))
    throw Error('Choose a Jupyter notebook saved in notebook format 4.');
  const lang = doc.metadata?.language_info?.name || doc.metadata?.kernelspec?.language || 'python';
  if (!/^python(?:\d+(?:\.\d+)*)?$/i.test(lang)) throw Error('Only Python notebooks can be opened.');
  const cells = [];
  doc.cells.forEach((cell, index) => {
    if (cell?.cell_type !== 'code') return;
    const source = cell.source;
    if (typeof source !== 'string' && !(Array.isArray(source) && source.every((s) => typeof s === 'string')))
      throw Error('Invalid Python source in notebook cell ' + (index + 1) + '.');
    const raw = (Array.isArray(source) ? source.join('') : source).replace(/\r\n?/g, '\n');
    if (!raw.trim()) return;
    let skipped = 0;
    const text = raw.replace(
      /^%(?:matplotlib(?:[ \t]+[^\n]*)?|config[ \t]+InlineBackend\.[^\n]+)$/gm,
      (line) => {
        skipped++;
        return '# ' + line;
      }
    );
    const blocked = /^[ \t]*[%!?]|\bget_ipython\s*\(/m.test(text);
    cells.push({ index: index + 1, text, skipped, blocked });
  });
  if (!cells.length) throw Error('This notebook contains no Python cells.');
  if (cells.length > 2000)
    throw Error('Choose a notebook with at most 2,000 code cells or open a Python excerpt.');
  return cells;
}

export function notebookScript(cells) {
  if (!cells.length || cells.some((cell) => cell.blocked))
    throw Error('Select the Python cells needed for this figure.');
  return cells.map((cell) => '# %% Cell ' + cell.index + '\n' + cell.text).join('\n\n') + '\n';
}

export async function notebookDialog(file, data, replaceStarter = false) {
  if (file.size > 64 * 1024 ** 2)
    throw Error('For notebooks over 64 MiB, clear saved outputs or open a Python excerpt.');
  let doc;
  try {
    doc = JSON.parse(await file.text());
  } catch {
    throw Error('Could not read the notebook. Choose an .ipynb file saved as JSON.');
  }
  const cells = notebookCells(doc);
  doc = null;
  const filename = file.name.replace(/\.ipynb$/i, '.py');
  return modal(
    'Open Python cells',
    (body, actions, done) => {
      body.classList.add('nb-picker');
      const intro = el(
        'p',
        'note',
        'Select the imports, data loading and plotting cells you need. Review the Python copy before running it. ' +
          (replaceStarter ? 'The untouched starter will be replaced.' : 'Your current tab stays open.') +
          ' Outputs and Markdown are omitted.'
      );
      const name = el('strong', 'nb-name', file.name);
      const controls = el('div', 'nb-toolbar');
      const count = el('span', 'nb-count');
      count.setAttribute('aria-live', 'polite');
      const panes = el('div', 'nb-panes');
      const list = el('div', 'nb-list');
      list.setAttribute('role', 'group');
      list.setAttribute('aria-label', 'Notebook cells');
      const view = el('section', 'nb-preview');
      const heading = el('strong');
      const code = el('pre');
      code.tabIndex = 0;
      view.append(heading, code);
      panes.append(list, view);
      const note = el('p', 'note nb-help');
      const inputs = data.length
        ? el('p', 'note nb-data', 'Files to attach · ' + data.map((f) => f.name).join(', '))
        : null;
      const rows = [];
      const selected = () => rows.filter((r) => r.input.checked && !r.cell.blocked).map((r) => r.cell);
      const next = button(
        'Review Python',
        'btn primary',
        () => {
          const text = notebookScript(selected());
          if (new Blob([text]).size > 12 * 1024 ** 2) {
            note.textContent = 'Select fewer cells. Python source must fit within 12 MiB.';
            return;
          }
          done({ text, filename });
        },
        'file-code'
      );
      const update = () => {
        const items = selected();
        count.textContent = items.length + ' of ' + cells.length + ' selected';
        next.disabled = !items.length;
        const hints = [];
        if (items.some((c) => c.skipped)) hints.push('IPython display settings are commented in the copy.');
        if (cells.some((c) => c.blocked))
          hints.push(
            'Cells with shell or other IPython commands are unavailable. Open a plain Python version to include those cells.'
          );
        if (items.some((c) => c.text.includes('text.usetex')))
          hints.push('Check the external LaTeX setting in your source.');
        note.textContent =
          hints.join(' ') || 'Imports follow notebook order. Your original file stays unchanged.';
      };
      const selectAll = (on) => {
        for (const row of rows) row.input.checked = on && !row.cell.blocked;
        update();
      };
      controls.append(
        name,
        count,
        button('Select all Python', 'btn secondary', () => selectAll(true)),
        button('Clear', 'btn quiet', () => selectAll(false))
      );
      let active;
      function preview(cell, row) {
        if (active === row) return;
        active?.classList.remove('current');
        active = row;
        row.classList.add('current');
        heading.textContent = 'Cell ' + cell.index + (cell.blocked ? ' · IPython commands' : ' · Python');
        code.textContent = cell.text;
        code.scrollTop = code.scrollLeft = 0;
      }
      for (const cell of cells) {
        const row = el('div', 'nb-row');
        const label = 'Cell ' + cell.index;
        const choice = checkbox(label);
        choice.input.disabled = cell.blocked;
        choice.input.checked = cells.length === 1 && !cell.blocked;
        const caption = cell.text.trimStart().split('\n', 1)[0].slice(0, 150);
        const open = button('Preview ' + label, 'nb-cell', () => preview(cell, row));
        open.firstChild.textContent = (cell.blocked ? 'Skipped · ' : '') + caption;
        open.title = caption;
        choice.input.onchange = () => {
          preview(cell, row);
          update();
        };
        choice.input.onfocus = () => preview(cell, row);
        row.append(choice.holder, open);
        list.append(row);
        rows.push({ cell, input: choice.input });
        if (!active) preview(cell, row);
      }
      body.append(intro, controls, panes);
      if (inputs) body.append(inputs);
      body.append(note);
      actions.append(
        button('Cancel', 'btn secondary', () => done(null)),
        next
      );
      update();
    },
    { wide: true }
  );
}
