import { createEditor } from './vendor/editor.js';
import { icon } from './icons.js';
import { $, el, button, api, download, copyText, setIcon, setPressed, ask, toast, byteSize } from './ui.js';

const modes = {
  auto: 'Auto',
  path: 'File path',
  table: 'Table · DataFrame',
  array: 'Numeric array',
  archive: 'NPZ',
  json: 'JSON',
  image: 'Image array',
};
const fileImage = /\.(png|jpg|jpeg|tiff?|webp)$/i;
function fileIcon(name) {
  return fileImage.test(name)
    ? 'image'
    : /\.(csv|tsv|txt)$/i.test(name)
      ? 'file-spreadsheet'
      : /\.json$/i.test(name)
        ? 'braces'
        : 'database';
}

export function createDock(actions) {
  const dock = $('dock'),
    content = $('dock-content');
  let tab = '',
    lastTab = 'source',
    full = false,
    files = [],
    base = {},
    fileRevision = 0,
    savedDraft = [],
    filename = 'figure.py';
  let references = [],
    runtimeMissing = '',
    outputScroll = null;
  let preferredCode = 'full',
    output = null,
    requestId = 0,
    parseTask = null,
    parseId = 0,
    outputsSeen = 0,
    ignoreDirty = false;
  const invoke = async (fn) => {
    try {
      return await fn();
    } catch (err) {
      actions.error(err);
    }
  };
  const source = createEditor($('source-editor'), {
    label: 'Python source',
    onRun: actions.run,
    onSave: actions.save,
    onChange: () => {
      changed();
      parse();
    },
  });
  const generated = createEditor($('output-editor'), {
    label: 'Edited Python function',
    readonly: true,
    onSave: actions.save,
  });

  // A draft can already be saved while the canvas still represents the
  // previous run. Compare each status against its own checkpoint.
  // CodeMirror shows LF. Preserve an untouched script's original CRLF bytes.
  function sourceText() {
    const text = source.value();
    return base.source?.includes('\r\n') && base.source.replaceAll('\r\n', '\n') === text
      ? base.source
      : text;
  }
  const draftFields = () => [
    fileRevision,
    sourceText(),
    filename,
    $('entry').value.trim(),
    $('cwd').value.trim(),
    $('arguments').value.trim(),
    $('keep-edits').checked,
  ];
  const isDirty = () =>
    fileRevision !== 0 ||
    sourceText() !== (base.source || '') ||
    filename !== base.filename ||
    $('entry').value.trim() !== (base.entry || '') ||
    $('cwd').value.trim() !== (base.cwd || '') ||
    $('arguments').value.trim() !== JSON.stringify(base.arguments || {}, null, 2);
  function changed() {
    if (ignoreDirty) return;
    const flag = isDirty();
    $('code-dirty').hidden = !flag;
    $('need-run').hidden = !flag;
    $('need-run').textContent = 'Run needed';
    actions.changed(
      flag,
      draftFields().some((value, i) => value !== savedDraft[i])
    );
    if (output) showResult();
  }

  function show(next = lastTab) {
    if (actions.isPage?.() && ['source', 'data'].includes(next)) next = 'code';
    if (next) lastTab = next;
    tab = next;
    if (!next) full = false;
    dock.classList.toggle('open', !!tab);
    dock.classList.toggle('expanded', full);
    content.hidden = !tab;
    for (const node of document.querySelectorAll('[data-pane]')) node.hidden = node.dataset.pane !== tab;
    for (const node of document.querySelectorAll('[data-dock]')) setPressed(node, node.dataset.dock === tab);
    setIcon($('dock-toggle'), tab ? 'chevron-down' : 'chevron-up');
    setIcon($('dock-full'), full ? 'minimize-2' : 'maximize-2', 15);
    $('dock-full').hidden = !tab;
    $('dock-full').title = full ? 'Restore panel size' : 'Expand panel';
    if (tab === 'code') invoke(ensureCode);
    if (tab === 'log') {
      $('log-count').hidden = true;
      outputsSeen = 0;
    }
    requestAnimationFrame(() => {
      source.measure();
      generated.measure();
    });
  }
  function height(value) {
    full = false;
    const size = Math.max(135, Math.min(value, innerHeight - 120));
    dock.style.setProperty('--height', size + 'px');
    dock.classList.remove('expanded');
    if (value < 78 && tab) show('');
    else if (!tab && value >= 78) show(lastTab);
    $('dock-handle').setAttribute('aria-valuenow', String(Math.round(size)));
  }
  for (const node of document.querySelectorAll('[data-dock]'))
    node.addEventListener('click', () => show(tab === node.dataset.dock ? '' : node.dataset.dock));
  $('dock-toggle').onclick = () => show(tab ? '' : lastTab);
  $('dock-full').onclick = () => {
    full = !full;
    show(tab || lastTab);
  };
  $('dock-handle').addEventListener('dblclick', () => {
    full = !full;
    show(tab || lastTab);
  });
  $('dock-handle').addEventListener('keydown', (e) => {
    if (!['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    height(dock.offsetHeight + (e.key === 'ArrowUp' ? 50 : -50));
  });
  $('dock-handle').addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    const handle = event.currentTarget;
    handle.setPointerCapture(event.pointerId);
    const start = event.clientY,
      initial = dock.offsetHeight;
    const move = (e) => height(initial + start - e.clientY);
    handle.addEventListener('pointermove', move);
    handle.addEventListener('lostpointercapture', () => handle.removeEventListener('pointermove', move), {
      once: true,
    });
    event.preventDefault();
  });

  function showMapping() {
    const present = new Set(files.map((f) => f.name));
    const rows = [...references];
    if (runtimeMissing && !rows.some((r) => r.name === runtimeMissing)) rows.push({ name: runtimeMissing });
    const absent = rows.filter((r) => r.ambiguous || !present.has(r.name));
    for (const area of [$('source-references'), $('data-references')]) {
      area.replaceChildren();
      area.hidden = rows.length === 0;
      area.classList.toggle('unlinked', absent.length > 0);
      if (!rows.length) continue;
      area.append(el('strong', '', absent.length ? 'Check input files' : 'In this tab'));
      for (const r of rows) {
        const staged = present.has(r.name) && !r.ambiguous;
        const line = el('div', 'input-match-row');
        let detail = ' · not staged';
        if (r.ambiguous) detail = ' · check paths in Working directory';
        else if (r.relative && $('cwd').value.trim()) detail = ' · using Working directory';
        else if (r.relative && staged) detail = ' ← ' + r.name;
        else if (staged) detail = r.parameter ? ' → ' + r.parameter + ' (file name)' : ' · file name';
        line.append(
          icon(staged ? 'check' : 'file-plus-2', 13),
          el('span', '', (r.relative || r.name) + detail)
        );
        area.append(line);
      }
      if (absent.length) {
        area.append(
          el('p', '', 'Select files beside your script, or set a working directory.'),
          button('Add missing files', 'btn secondary', () => $('data-input').click(), 'plus')
        );
      }
    }
    $('data-hint').textContent = rows.length
      ? 'A script can open a staged file by its name. Variable names are used for automatic inputs.'
      : 'To plot a data file directly, choose Plot. Running Python uses only the inputs referenced in its source.';
  }
  function missing(name) {
    runtimeMissing = name;
    showMapping();
    show('data');
    $('data-references').scrollIntoView({ block: 'nearest' });
  }
  function parse() {
    clearTimeout(parseTask);
    const revision = ++parseId;
    parseTask = setTimeout(async () => {
      try {
        const obj = await api('entries', { source: source.value() });
        if (revision === parseId) {
          references = obj.references || [];
          showMapping();
          $('entries').replaceChildren(
            ...obj.entries.map((name) => {
              const opt = el('option');
              opt.value = name;
              return opt;
            })
          );
        }
      } catch {
        if (revision === parseId) {
          references = [];
          showMapping();
          $('entries').replaceChildren();
        }
      }
    }, 220);
  }
  for (const id of ['arguments', 'entry', 'cwd']) $(id).addEventListener('input', changed);
  $('keep-edits').addEventListener('change', changed);
  function getDraft() {
    let args;
    try {
      args = JSON.parse($('arguments').value.trim() || '{}');
    } catch (err) {
      show('source');
      $('arguments').focus();
      throw Error('Enter a JSON object for arguments. ' + err.message);
    }
    if (!args || typeof args !== 'object' || Array.isArray(args)) {
      show('source');
      $('arguments').focus();
      throw Error('Example arguments {"scale": 2}.');
    }
    return {
      filename,
      source: sourceText(),
      entry: $('entry').value.trim(),
      arguments: args,
      cwd: $('cwd').value.trim(),
    };
  }
  function populate(doc, checkpoint = false) {
    ignoreDirty = true;
    references = [];
    runtimeMissing = '';
    outputScroll = null;
    filename = doc.filename || 'figure.py';
    $('source-name').textContent = filename;
    $('entry').value = doc.entry || '';
    $('arguments').value = JSON.stringify(doc.arguments || {}, null, 2);
    $('cwd').value = doc.cwd || '';
    source.setValue(doc.source || '');
    ignoreDirty = false;
    if (checkpoint) savedDraft = draftFields();
    parse();
    changed();
  }
  function load(doc, uploaded, inputs = {}, ambient = false, bindings = []) {
    base = doc;
    fileRevision = 0;
    $('keep-edits').checked = true;
    populate(doc, true);
    setFiles(uploaded || []);
    const recipe = $('data-recipe');
    recipe.replaceChildren();
    recipe.hidden = true;
    if (filename === 'panels.py' && files.some((f) => ['panels.sqlite', 'results.sqlite'].includes(f.name))) {
      recipe.hidden = false;
      recipe.append(el('strong', '', 'SQLite → make_figure(database, run)'), el('p', '', 'Select a run.'));
      for (const run of ['baseline', 'treated']) {
        const b = button('Load ' + run, 'btn secondary', () => {
          const next = getDraft();
          $('arguments').value = JSON.stringify({ ...next.arguments, run }, null, 2);
          changed();
          actions.run();
        });
        b.disabled = base.arguments?.run === run;
        recipe.append(b);
      }
    }
    if (bindings.length) {
      recipe.hidden = false;
      recipe.append(el('h3', '', 'Panel and series IDs'));
      for (const item of bindings) {
        const group = item.panel.replace(/^gid:/, '');
        const key = item.id.replace(/^gid:/, '');
        const units = item.units.map((v) => v || '–').join(' / ');
        const row = el('div', 'binding-row');
        row.append(
          el('span', '', group + ' · ' + item.kind + ' · ' + units),
          el('code', '', key + (item.explicit ? '' : ' (positional)'))
        );
        recipe.append(row);
      }
    }
    if (files.some((f) => f.name === 'results.sqlite')) {
      recipe.hidden = false;
      if (filename !== 'panels.py' && doc.entry === 'make_figure')
        recipe.prepend(el('strong', '', 'results.sqlite → make_figure(database)'));
      const replace = el('input');
      replace.type = 'file';
      replace.accept = '.sqlite,.sqlite3,.db';
      replace.hidden = true;
      replace.onchange = () =>
        invoke(async () => {
          const db = replace.files[0];
          if (!db) return;
          const staged = new File([db], 'results.sqlite', { type: db.type });
          const previous = fileRevision;
          await upload([staged]);
          if (previous !== fileRevision) await actions.run();
        });
      recipe.prepend(
        button('Replace results database…', 'btn secondary', () => replace.click()),
        replace
      );
    }
    $('input-vars').replaceChildren(
      ...Object.entries(inputs).map(([k, v]) => {
        const row = el('div', 'input-var');
        row.append(el('code', '', k), el('span', '', v));
        return row;
      })
    );
    invalidate();
  }
  function openText(text, name = 'figure.py') {
    $('keep-edits').checked = true;
    populate({ source: text, filename: name });
    show('source');
    source.focus();
  }
  $('reset-code').onclick = async () => {
    if (
      !isDirty() ||
      (await ask(
        'Restore source',
        'Restore code and arguments from the last run and keep staged files?',
        'Restore'
      ))
    ) {
      actions.resetSource();
      $('keep-edits').checked = true;
      populate(base);
    }
  };
  $('paste-code').onclick = async () => {
    let text;
    try {
      text = await navigator.clipboard.readText();
    } catch {
      source.focus();
      toast('Select all and paste in the code area.');
      return;
    }
    if (!text) return;
    if (
      isDirty() &&
      !(await ask('Replace code', 'Replace the current draft with clipboard text?', 'Replace'))
    )
      return;
    source.setValue(text);
    $('entry').value = '';
    parse();
    changed();
    source.focus();
  };
  $('run-dock').onclick = actions.run;
  function setFiles(next) {
    files = next;
    const badge = $('review-files');
    if (badge) {
      badge.hidden = !$('saved-view').hidden || !files.length;
      badge.textContent = files.length + ' data ' + (files.length === 1 ? 'file' : 'files') + ' attached';
      badge.title = files.map((f) => f.name).join('\n');
    }
    if (runtimeMissing && files.some((f) => f.name === runtimeMissing)) {
      runtimeMissing = '';
      $('notices').querySelectorAll('[data-scope="missing"]').forEach(n => n.remove());
    }
    showMapping();
    const notices = files.filter((f) => ['CREDIT.txt', 'LICENSE-MIT.txt'].includes(f.name)).length;
    $('data-count').textContent = String(files.length - notices);
    $('data-count').title = notices
      ? files.length -
        notices +
        ' inputs and ' +
        notices +
        ' attribution ' +
        (notices === 1 ? 'file' : 'files')
      : '';
    $('file-summary').textContent =
      files.length +
      (files.length === 1 ? ' file · ' : ' files · ') +
      byteSize(files.reduce((a, f) => a + f.size, 0));
    const list = $('file-list');
    list.replaceChildren();
    if (!files.length) {
      const empty = el('div', 'files-empty');
      empty.append(
        icon('database', 27),
        el('strong', '', 'Drop data here or add files'),
        el('span', '', 'CSV · TSV · SQLite · NPY · NPZ · JSON · images · other file paths')
      );
      list.append(empty);
      return;
    }
    const head = el('div', 'file-row header');
    ['File', 'Variable', 'Load as', ''].forEach((k) => head.append(el('span', '', k)));
    list.append(head);
    for (const f of files) {
      const row = el('div', 'file-row'),
        info = el('div', 'file-heading'),
        name = el('div');
      name.append(el('strong', '', f.name), el('small', '', byteSize(f.size)));
      info.append(icon(fileIcon(f.name), 19), name);
      info.title = f.name;
      const input = el('input', 'file-control');
      input.value = f.variable;
      input.spellcheck = false;
      input.setAttribute('aria-label', f.name + ' Variable');
      const select = el('select', 'file-control');
      select.setAttribute('aria-label', f.name + ' Load');
      for (const [key, label] of Object.entries(modes)) {
        const option = el('option', '', label);
        option.value = key;
        select.append(option);
      }
      select.value = f.mode;
      select.title = select.selectedOptions[0]?.textContent || 'Load mode';
      const controls = el('div', 'file-actions');
      if (actions.canPlot(f.name)) {
        const plot = button('Plot', 'btn secondary plot-input-row', () => actions.plotFile(f.name));
        plot.title = 'Preview ' + f.name + ' and plot it in a new tab';
        plot.setAttribute('aria-label', 'Plot ' + f.name);
        controls.append(plot);
      }
      const configure = () =>
        invoke(async () => {
          try {
            const config = { name: f.name, variable: input.value.trim(), mode: select.value };
            if (!config.variable) throw Error('Enter a variable name.');
            const response = await api('file/configure', config);
            fileRevision++;
            setFiles(response.files);
            changed();
          } catch (e) {
            input.value = f.variable;
            select.value = f.mode;
            throw e;
          }
        });
      input.addEventListener('change', configure);
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') input.blur();
      });
      select.addEventListener('change', configure);
      controls.append(
        button(
          'Download file',
          'icon-btn',
          () =>
            invoke(async () => {
              download(
                await api('file?name=' + encodeURIComponent(f.name), undefined, { blob: true }),
                f.name
              );
            }),
          'download'
        ),
        button(
          'Remove staged file',
          'icon-btn',
          () =>
            invoke(async () => {
              if (
                !(await ask(
                  'Remove data',
                  f.name + ' · Remove the temporary copy? The original stays intact.',
                  'Remove',
                  true
                ))
              )
                return;
              const result = await api('file/remove', { name: f.name });
              fileRevision++;
              setFiles(result.files);
              changed();
            }),
          'trash-2'
        )
      );
      row.append(info, input, select, controls);
      list.append(row);
    }
  }
  async function upload(additions, { withSource = false } = {}) {
    if (!additions.length) return;
    if (!withSource) show('data');
    const added = [];
    for (const f of additions) {
      if (
        files.some((it) => it.name === f.name) &&
        !(await ask('Replace staged file', f.name + ' · Replace the temporary copy?', 'Replace'))
      )
        continue;
      const existing = files.find((it) => it.name === f.name);
      const q = new URLSearchParams({ name: f.name });
      if (existing) {
        q.set('mode', existing.mode);
        q.set('variable', existing.variable);
      }
      const response = await api('file/upload?' + q, f, { raw: true });
      fileRevision++;
      setFiles(response.files);
      added.push(f);
      changed();
    }
    if (!added.length || withSource) return;
    const one = added.length === 1 && actions.canPlot(added[0].name);
    if (one) {
      toast(
        source.value().trim()
          ? 'File added. Run uses the current script.'
          : 'File added. Choose Plot to make a figure.',
        'ok',
        { label: 'Plot file', action: () => actions.plotFile(added[0].name) }
      );
    } else toast('Inputs added. Review the script, then Run.', 'ok');
  }
  $('add-data').onclick = () => $('data-input').click();
  $('data-input').onchange = (e) => {
    const selected = [...e.target.files];
    e.target.value = '';
    invoke(() => upload(selected));
  };

  function log(title, detail = '', kind = '', lineNumber = 0) {
    const row = el('article', 'log-entry ' + kind),
      head = el('h4');
    head.append(
      el('time', '', new Date().toLocaleTimeString('en-GB', { hour12: false })),
      el('span', '', title)
    );
    row.append(head);
    if (detail) row.append(el('pre', '', detail));
    if (lineNumber > 0)
      row.append(
        button(
          'Source · line ' + lineNumber,
          'btn secondary',
          () => {
            show('source');
            source.line(lineNumber);
          },
          'file-code'
        )
      );
    const host = $('log-list');
    host.prepend(row);
    while (host.childElementCount > 80) host.lastChild.remove();
    if (kind && tab !== 'log') {
      const count = $('log-count');
      count.hidden = false;
      count.textContent = String(++outputsSeen);
      count.className = 'counter ' + kind;
    }
  }
  function clearLog() {
    $('log-list').replaceChildren();
    $('notices').querySelectorAll('[data-scope="log"]').forEach(n => n.remove());
    $('log-count').hidden = true;
    outputsSeen = 0;
  }
  $('clear-log').onclick = clearLog;

  function chosenCode() {
    return (
      ($('code-version').value === 'full' && output?.function) || output?.paste || output?.function || ''
    );
  }
  function showResult() {
    if (!output) return;
    const available = Boolean(output.function) && !/(?:from|import)\s+pyfigedit\b/.test(output.function);
    $('code-version').hidden = !!output.usesResults;
    $('code-version').options[1].disabled = !available;
    $('code-version').value = available ? preferredCode : 'short';
    const code = chosenCode();
    $('function-label').textContent = output.entry + '(…)';
    $('code-hint').classList.toggle('warn', isDirty() || !code);
    const status = [];
    if (isDirty()) status.push('Showing the last successful run.');
    if (!code) status.push('This script needs a plotting adapter.');
    else {
      status.push(
        /(?:from|import)\s+pyfigedit\b/.test(code)
          ? available
            ? 'Requires PyFigEdit. Choose Portable to include the edit code.'
            : 'Requires PyFigEdit.'
          : output.usesResults
            ? 'Run with results.sqlite from Function + DB.'
            : 'Uses the original inputs and Python dependencies.'
      );
      const extra = $('code-version').value === 'full' ? output.extra : output.compact_extra;
      if (extra?.length) status.push('Pass ' + extra.join(', ') + ' by name.');
    }
    $('code-hint').textContent = status.join(' ');
    const scroller = $('output-editor').querySelector('.cm-scroller');
    const pos = outputScroll || { top: scroller?.scrollTop || 0, left: scroller?.scrollLeft || 0 };
    outputScroll = null;
    generated.setValue(code);
    const jump = $('code-jump');
    const target =
      /^[ \t]+(?:_edit_\w+\(fig, (?:artist|fig)[,)]|_set_color_scales\(fig, |apply_layout\(|_add_\w+\(fig, )/m.exec(
        code
      );
    jump.hidden = !target;
    if (target) {
      const line = code.slice(0, target.index).split('\n').length;
      jump.title = 'Show edits at line ' + line;
      jump.onclick = () => generated.line(line);
    }
    if (pos.top || pos.left)
      requestAnimationFrame(() => {
        const node = $('output-editor').querySelector('.cm-scroller');
        if (node && tab === 'code') node.scrollTo(pos);
      });
  }
  $('code-version').onchange = () => {
    preferredCode = $('code-version').value;
    showResult();
  };
  $('code-export').onclick = () => invoke(() => actions.exportPair());
  async function ensureCode() {
    if (output) {
      showResult();
      return output;
    }
    if (!actions.hasScene()) {
      generated.setValue('');
      $('function-label').textContent = '';
      $('code-hint').textContent = 'Run the source first.';
      return null;
    }
    const rev = ++requestId;
    $('code-hint').textContent = 'Preparing edited function…';
    const result = await actions.getCode();
    if (rev !== requestId) return output;
    output = result;
    showResult();
    return output;
  }
  function invalidate() {
    output = null;
    $('code-jump').hidden = true;
    requestId++;
    if (tab === 'code') {
      const scroller = $('output-editor').querySelector('.cm-scroller');
      if (scroller) outputScroll = { top: scroller.scrollTop, left: scroller.scrollLeft };
      invoke(ensureCode);
    }
  }
  async function copy() {
    if (!actions.hasScene()) {
      show('source');
      toast('Run the code first.');
      return;
    }
    if (
      isDirty() &&
      !(await ask(
        'Copy last result',
        'The copy excludes changes made since the last run.',
        'Copy last result'
      ))
    )
      return;
    const result = await ensureCode();
    if (!result) return;
    const value = chosenCode();
    if (!value) return show('code');
    if (await copyText(value)) toast('Function copied.', 'ok');
    else {
      show('code');
      generated.focus();
      toast('Select all and copy in the code area.');
    }
  }
  $('copy-output').onclick = () => invoke(copy);
  function take() {
    return {
      base,
      files,
      tab,
      lastTab,
      full,
      savedDraft,
      draft: draftFields(),
      logs: [...$('log-list').children],
      outputsSeen,
      logClass: $('log-count').className,
      height: dock.style.getPropertyValue('--height'),
    };
  }
  function restore(state, inputs, ambient, bindings) {
    show('');
    load(state.base, state.files, inputs, ambient, bindings);
    const [index, text, name, entry, cwd, args, keep] = state.draft;
    ignoreDirty = true;
    filename = name;
    $('source-name').textContent = filename;
    source.setValue(text);
    $('entry').value = entry;
    $('cwd').value = cwd;
    $('arguments').value = args;
    $('keep-edits').checked = keep;
    fileRevision = index;
    savedDraft = state.savedDraft;
    $('log-list').replaceChildren(...state.logs);
    outputsSeen = state.outputsSeen;
    $('log-count').className = state.logClass || 'counter';
    $('log-count').textContent = String(outputsSeen);
    $('log-count').hidden = !outputsSeen;
    ignoreDirty = false;
    lastTab = state.lastTab;
    full = state.full;
    dock.style.setProperty('--height', state.height);
    changed();
    parse();
    show(state.tab);
  }
  show('');
  return {
    show,
    missing,
    expectsFile: (name) =>
      !files.some((f) => f.name === name) &&
      (runtimeMissing === name || references.some((r) => r.name === name)),
    load,
    log,
    clearLog,
    upload,
    getDraft,
    draftFields,
    markSaved: (checkpoint) => {
      savedDraft = checkpoint;
      changed();
    },
    isDirty,
    openText,
    invalidate,
    take,
    restore,
    copy,
    active: () => tab,
    hasFiles: () => files.length > 0,
    files: () => files,
    focus: () => source.focus(),
    keep: () => $('keep-edits').checked,
    setBusy: (b) => {
      $('run-dock').disabled = b;
      $('add-data').disabled = b;
      $('source-editor').inert = b;
      $('dock-content').classList.toggle('is-busy', b);
    },
    sourceName: () => filename,
  };
}
