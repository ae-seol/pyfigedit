/** Offline research walkthroughs. Only the Run actions create a figure worker. */
import { createEditor } from './vendor/editor.js';
import { api, $, el, button, copyText, download, downloadText, setPressed } from './ui.js';
import { icon } from './icons.js';

const stages = ['Original code', 'Original figure', 'Edited figure', 'Generated code', 'Try it yourself'];
const picture = (id, stage) => '/static/sample-author-' + id + '-' + stage + '.png';
const doi = (id) => 'https://doi.org/' + id;
const guide = 'https://creativecommons.org/licenses/by/4.0/';
const detailsCache = new Map();

function link(text, url) {
  const anchor = el('a', '', text);
  anchor.target = '_blank';
  anchor.rel = 'noopener noreferrer';
  anchor.href = url;
  anchor.append(icon('external-link', 11));
  return anchor;
}

function image(src, alt) {
  const img = el('img');
  img.src = src;
  img.alt = alt;
  return img;
}

function codes(id) {
  if (!detailsCache.has(id)) {
    const promise = api('papers/code?id=' + encodeURIComponent(id)).catch((error) => {
      detailsCache.delete(id);
      throw error;
    });
    detailsCache.set(id, promise);
  }
  return detailsCache.get(id);
}

function comparison(row) {
  const table = el('table', 'tc-diff');
  const head = el('tr');
  for (const name of ['Property', 'Original', 'Edited']) head.append(el('th', '', name));
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const [key, a, b] of row.changes) {
    const line = body.insertRow();
    const label = el('th', '', key);
    label.scope = 'row';
    line.append(label, el('td', '', a), el('td', '', b));
  }
  return table;
}

function group(label) {
  const node = el('section', 'tc-group');
  node.append(el('h3', '', label));
  return node;
}

function tutorial(host, done) {
  const headers = el('div', 'tc-intro');
  headers.append(
    el('small', 'tc-eyebrow', 'PyFigEdit tutorial · Published data'),
    el('h3', '', 'A two-line field sweep'),
    el(
      'p',
      '',
      'This introductory example uses PyFigEdit’s own Python code and 43 published measurements from Koichiro Miyanishi. Select Magnetic resonance for the author’s original script.'
    )
  );
  const choices = el('div', 'transfer-pair');
  for (const [id, stage, hint] of [
    ['scriptlab', 'Before · Basic Python', 'Open the two-line drawing'],
    ['scriptlab-edited', 'After · Edited figure', 'Use Undo and Redo to compare'],
  ]) {
    const b = el('button', 'transfer-choice');
    b.append(image('/static/sample-' + id + '.png', ''), el('strong', '', stage), el('span', '', hint));
    b.onclick = () => done(id);
    choices.append(b);
  }
  const source = el('div', 'tc-references');
  source.append(
    link('Paper', doi('10.1103/df6v-ml76')),
    link('Data', doi('10.5281/zenodo.17945785')),
    link('CC BY 4.0', guide)
  );
  host.replaceChildren(
    headers,
    choices,
    el(
      'p',
      'tc-note',
      'Open After, change a line under Properties, then inspect Edited function. Save keeps your edit history. Export → Function + DB creates a reusable plotting function and SQLite data.'
    ),
    source
  );
}

export function transferGallery(gallery, done, compareFirst = false) {
  const box = el('section', 'transfer-gallery');
  const side = el('nav', 'tc-rail');
  side.setAttribute('aria-label', 'Paper examples');
  const main = el('div', 'tc-main');
  const body = gallery.parentElement;
  let current = null,
    step = compareFirst ? 2 : 0,
    version = 0,
    editor = null,
    alive = true;
  const navs = new Map();
  const modal = $('modal');
  box.append(side, main);
  gallery.replaceChildren(box);
  modal.classList.add('tc-open');
  function disposeEditor() {
    editor?.destroy();
    editor = null;
    version++;
  }
  function select(row) {
    disposeEditor();
    current = row;
    for (const [key, n] of navs) setPressed(n, key === (row?.id || 'tutorial'));
    body.scrollTop = 0;
    if (row) render();
    else tutorial(main, done);
  }
  function setStep(i, focus = false) {
    step = i;
    render();
    if (focus) main.querySelector('.tc-steps [aria-pressed=true]')?.focus({ preventScroll: true });
  }
  function action(label, fn, options = 'secondary', symbol) {
    return button(label, 'btn ' + options, fn, symbol, 14);
  }
  function addFeedback(container, message, error = false) {
    const n = el('p', 'tc-feedback', message);
    n.setAttribute('role', error ? 'alert' : 'status');
    n.classList.toggle('problem', error);
    container.querySelector('.tc-feedback')?.remove();
    container.append(n);
  }
  function run(row, stage) {
    done('paper:' + row.id + ':' + stage);
  }
  function fileButton(row, kind, host) {
    const original = kind === 'original';
    const b = action(
      original ? 'Original + data' : 'Function + DB',
      async () => {
        b.disabled = true;
        try {
          const blob = await api(
            'papers/download?id=' + encodeURIComponent(row.id) + '&kind=' + kind,
            undefined,
            { blob: true }
          );
          download(blob, row.id + (original ? '-original.zip' : '_results.zip'));
          addFeedback(
            host,
            original
              ? 'Downloaded the original source, inputs and credits.'
              : 'Downloaded figure.py and results.sqlite in one ZIP.'
          );
        } catch (e) {
          addFeedback(host, e.message, true);
        } finally {
          b.disabled = false;
        }
      },
      'secondary',
      'download'
    );
    b.title = original
      ? 'Download the unchanged author script with its inputs and notices'
      : 'Download the edited Python function and its SQLite database';
    return b;
  }
  function zoom(row, stage) {
    const overlay = el('dialog', 'tc-zoom');
    overlay.setAttribute('aria-label', 'Inspect figures');
    const head = el('div', 'tc-zoomhead');
    const controls = el('div', 'tc-zoomtools');
    const canvas = el('div', 'tc-zoomarea');
    const img = el('img');
    const original = action('Original figure', () => show('original'));
    const edited = action('Edited figure', () => show('edited'));
    const both = action('Side by side', () => show('both'), 'secondary', 'panels-top-left');
    const size = action(
      'Actual pixels',
      () => {
        const full = canvas.classList.toggle('actual');
        size.lastChild.textContent = full ? 'Fit to view' : 'Actual pixels';
        size.setAttribute('aria-label', size.lastChild.textContent);
        setPressed(size, full);
      },
      'quiet',
      'maximize-2'
    );
    function show(which) {
      setPressed(original, which === 'original');
      setPressed(edited, which === 'edited');
      setPressed(both, which === 'both');
      canvas.classList.toggle('two', which === 'both');
      size.hidden = which === 'both';
      if (which === 'both') {
        if (canvas.classList.contains('actual')) size.click();
        const pair = ['original', 'edited'].map((stage) => {
          const panel = el('figure');
          const label = stage === 'original' ? 'Original figure' : 'Edited figure';
          panel.append(el('figcaption', '', label), image(picture(row.id, stage), row.title + ' · ' + label));
          return panel;
        });
        canvas.replaceChildren(...pair);
        return;
      }
      canvas.replaceChildren(img);
      img.src = picture(row.id, which);
      img.alt = row.title + ' · ' + which;
    }
    controls.append(
      original,
      edited,
      both,
      size,
      button('Close viewer', 'icon-btn', () => overlay.close(), 'x', 18)
    );
    head.append(el('strong', '', row.title), controls);
    overlay.append(head, canvas);
    box.append(overlay);
    show(stage);
    overlay.addEventListener('close', () => overlay.remove(), { once: true });
    overlay.addEventListener('keydown', (event) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
      if (canvas.classList.contains('actual')) return;
      event.preventDefault();
      show(event.key === 'ArrowLeft' ? 'original' : 'edited');
    });
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) overlay.close();
    });
    overlay.showModal();
  }
  function openImage(row, stage) {
    const figure = el('figure', 'tc-figure');
    const cap = el('figcaption');
    const original = stage === 'original';
    const caption = original ? 'Original figure' : 'Edited figure';
    cap.append(el('strong', '', caption), el('span', '', original ? 'Author script' : 'PyFigEdit'));
    const b = el('button', 'tc-image');
    b.title = 'Enlarge ' + caption;
    b.setAttribute('aria-label', b.title);
    b.append(image(picture(row.id, stage), row.title + ' · ' + caption), icon('maximize-2', 14));
    b.onclick = () => zoom(row, stage);
    figure.append(cap, b);
    return figure;
  }
  function proof(row) {
    const v = row.verification;
    const note = el('div', 'tc-proof');
    note.append(
      icon('check', 14),
      el(
        'span',
        '',
        'Data unchanged for ' +
          v.components +
          ' components · Generated code matches the edited figure at ' +
          v.dpi +
          ' dpi'
      )
    );
    note.title =
      'The edited figure and the figure generated from the included Python + DB were rendered in the same environment with Crop to content enabled.';
    return note;
  }
  function codeView(row, generated, host, stamp) {
    const file = generated ? 'figure.py' : row.script;
    const head = el('div', 'tc-code-head');
    const wrap = el('div', 'tc-code');
    const code = el('div', 'code-surface');
    const count = el('span', 'tc-lines');
    const feedback = el('div', 'tc-copy-status');
    host.classList.add('tc-reader');
    let wrapped = true;
    const lineWrap = action(
      'Wrap lines',
      () => {
        wrapped = !wrapped;
        editor?.wrap(wrapped);
        setPressed(lineWrap, wrapped);
      },
      'quiet'
    );
    setPressed(lineWrap, wrapped);
    const expand = action(
      'Expand code',
      () => {
        const reader = wrap.closest('dialog.tc-code-reader');
        if (reader) return reader.close();
        const overlay = el('dialog', 'tc-code-reader');
        overlay.setAttribute('aria-label', file);
        const toggle = (full) => {
          const label = full ? 'Close reader' : 'Expand code';
          expand.title = label;
          expand.setAttribute('aria-label', label);
          expand.replaceChildren(icon(full ? 'minimize-2' : 'maximize-2', 14), el('span', '', label));
        };
        const resize = () =>
          requestAnimationFrame(() => {
            if (version === stamp) editor?.measure();
          });
        overlay.addEventListener(
          'close',
          () => {
            overlay.remove();
            if (version !== stamp) return;
            host.prepend(wrap);
            toggle(false);
            resize();
            expand.focus({ preventScroll: true });
          },
          { once: true }
        );
        overlay.addEventListener('click', (event) => {
          if (event.target === overlay) overlay.close();
        });
        overlay.addEventListener('cancel', (event) => event.stopPropagation());
        box.append(overlay);
        overlay.append(wrap);
        toggle(true);
        overlay.showModal();
        expand.focus({ preventScroll: true });
        resize();
      },
      'quiet',
      'maximize-2'
    );
    const copy = action(
      'Copy code',
      async () => {
        try {
          const value = await codes(row.id);
          if (await copyText(generated ? value.generated : value.original))
            addFeedback(feedback, 'Copied. Keep the source credits when sharing.');
          else addFeedback(feedback, 'Select the text or download the ZIP instead.', true);
        } catch (e) {
          addFeedback(feedback, e.message, true);
        }
      },
      'quiet',
      'copy'
    );
    const near = action('Jump to edits', () => {}, 'quiet', 'corner-up-left');
    near.disabled = true;
    head.append(el('strong', '', file), count);
    if (generated) head.append(near);
    head.append(lineWrap, copy, expand);
    wrap.append(head, code, feedback);
    host.append(wrap);
    codes(row.id)
      .then((payload) => {
        if (!alive || version !== stamp) return;
        const content = generated ? payload.generated : payload.original;
        editor = createEditor(code, {
          value: content,
          readonly: true,
          wrap: wrapped,
          label: generated ? 'Generated Python' : 'Original Python',
        });
        const lines = content.split('\n');
        count.textContent = lines.length - (lines.at(-1) === '' ? 1 : 0) + ' lines';
        const target = lines.findIndex((line) => /^\s+_edit_\w+\(fig, (artist|fig)[,)]/.test(line));
        near.disabled = target === -1;
        near.onclick = () => editor.line(target + 1);
        requestAnimationFrame(() => {
          if (version === stamp) editor?.measure();
        });
      })
      .catch((e) => {
        if (version === stamp) addFeedback(host, e.message, true);
      });
    if (generated) {
      const groupNode = el('section', 'tc-portable');
      const command =
        'from figure import make_figure\nfig = make_figure("results.sqlite")\nfig.savefig("edited.pdf", bbox_inches="tight")';
      const hint = group('Run after unzipping');
      hint.append(
        el(
          'p',
          '',
          'Keep figure.py and results.sqlite together. Run this snippet in their folder with NumPy and Matplotlib.'
        )
      );
      const links = el('div', 'tc-actions');
      links.append(
        action('Compare changes', () => setStep(2), 'quiet', 'panels-top-left'),
        action(
          'Copy snippet',
          async () => {
            const ok = await copyText(command);
            addFeedback(feedback, ok ? 'Run snippet copied.' : 'Select the snippet to copy.', !ok);
          },
          'quiet',
          'copy'
        )
      );
      hint.append(links);
      groupNode.append(hint, el('pre', 'tc-command', command));
      host.append(groupNode);
    } else {
      const inputs = group('Inputs from the authors');
      const list = el('div', 'tc-files');
      for (const f of row.inputs) list.append(el('code', '', f));
      inputs.append(list, el('p', '', row.compatibility));
      host.append(inputs);
    }
  }
  function rights(row, host, stamp) {
    const article = group('Published paper');
    article.append(
      el('strong', '', row.paperTitle),
      el('p', '', row.paperAuthors),
      link(
        row.journal + ' ' + row.volume + ' · ' + row.article + ' (' + row.year + ') · ' + row.paperDOI,
        doi(row.paperDOI)
      )
    );
    const parts = el('div', 'tc-license-grid');
    for (const code of [true, false]) {
      const prefix = code ? 'code' : 'data',
        id = row[prefix + 'DOI'];
      const section = group(code ? 'Original code' : 'Source data');
      const refs = el('div', 'tc-references');
      refs.append(link(id, doi(id)), link(row[prefix + 'License'], row[prefix + 'Terms']));
      if (code && row.repository) refs.append(link('Repository', row.repository));
      section.append(
        el('strong', '', row[prefix + 'Title']),
        el('p', '', 'Deposited by ' + row[prefix + 'Authors']),
        refs,
        el(
          'p',
          '',
          code
            ? row.copyright
            : 'No separate copyright notice in the selected data. Retain the creator credit.'
        ),
        el(
          'code',
          'tc-path',
          code ? row.archive + ' / ' + row.sourcePath : Object.values(row.inputPaths).join('\n')
        )
      );
      parts.append(section);
    }
    const scope = group('Use and attribution');
    scope.append(
      el('p', '', row.scope),
      el(
        'p',
        '',
        'Retain the author names, source and license links, notices and your changes when sharing. The original script and input bytes are unchanged. The edited drawing and generated renderer use PyFigEdit.'
      ),
      el('p', '', row.compatibility),
      el('code', 'tc-path', 'Original SHA-256 · ' + row.sha256)
    );
    const full = el('details', 'tc-license-full');
    full.append(el('summary', '', 'Read full credits and license notices'));
    codes(row.id)
      .then((data) => {
        if (stamp === version) full.append(el('pre', '', data.notice));
      })
      .catch((e) => {
        if (stamp === version) addFeedback(host, e.message, true);
      });
    host.append(article, parts, scope, comparison(row), full);
  }
  function tryView(row, host) {
    const steps = el('ol', 'tc-try');
    for (const [title, desc] of [
      [
        'Start with the authors’ files',
        'Run original opens the author’s script and inputs. Run edited adds a style you can undo in one step. Both keep the original code.',
      ],
      [
        'Make a change',
        row.id === 'resonance'
          ? 'Select DNP to change its line. The original dots are a separate scatter layer. Select both to style them together.'
          : row.id === 'seaice'
            ? 'Select Basal growth in Axes 1. Keep Match fill across 7 panels on to recolor the whole series and its legend.'
            : row.task,
      ],
      [
        'Replay or bring your own files',
        'Run generated uses figure.py and results.sqlite. To try your own plot, use Open to select a Python script or notebook with its data.',
      ],
      [
        'Take your work with you',
        'Save keeps the source, inputs and history. Export → Figure saves artwork. Export → Function + DB saves the current drawing as Python with its data.',
      ],
    ]) {
      const li = el('li');
      li.append(el('strong', '', title), el('p', '', desc));
      steps.append(li);
    }
    const grid = el('div', 'tc-hands');
    grid.append(steps, openImage(row, 'edited'));
    host.append(grid, el('p', 'tc-note', row.compatibility));
  }
  function render(legal = false) {
    disposeEditor();
    const row = current;
    const stamp = version;
    const heading = el('div', 'tc-title');
    const words = el('div');
    words.append(
      el('small', 'tc-eyebrow', 'Author script · ' + row.field),
      el('h3', '', row.title),
      el('div', 'tc-byline', row.journal + ' · ' + row.year + ' · ' + row.panel)
    );
    heading.append(words);
    if (!legal) heading.append(action('Sources & licenses', () => render(true), 'quiet', 'info'));
    else heading.append(el('strong', 'tc-legal-heading', 'Sources & licenses'));
    const tabs = el('div', 'tc-steps');
    tabs.setAttribute('role', 'group');
    tabs.setAttribute('aria-label', 'Walkthrough');
    stages.forEach((name, i) => {
      const tab = button(name, '', () => setStep(i, true));
      tab.prepend(el('b', '', String(i + 1)));
      setPressed(tab, step === i);
      tab.onkeydown = (e) => {
        if (['ArrowRight', 'ArrowLeft'].includes(e.key)) {
          e.preventDefault();
          setStep((step + (e.key === 'ArrowRight' ? 1 : 4)) % 5, true);
        }
      };
      tabs.append(tab);
    });
    const stage = el('section', 'tc-stage');
    stage.dataset.mode = legal ? 'credits' : String(step);
    stage.tabIndex = 0;
    stage.setAttribute('aria-label', legal ? 'Source and license details' : stages[step]);
    const actions = el('div', 'tc-actions');
    const status = el('div', 'tc-notify');
    const start = action(
      'Run original',
      () => run(row, 'original'),
      step < 2 ? 'primary' : 'secondary',
      'play'
    );
    const styled = action('Run edited', () => run(row, 'edited'), 'primary', 'play');
    if (legal) {
      rights(row, stage, stamp);
      actions.append(
        action(
          'Download credits',
          async () => {
            try {
              downloadText((await codes(row.id)).notice, row.id + '-CREDIT.txt');
            } catch (e) {
              addFeedback(status, e.message, true);
            }
          },
          'secondary',
          'download'
        ),
        action('Back to example', () => render(), 'primary')
      );
    } else if (step === 0) {
      codeView(row, false, stage, stamp);
      actions.append(
        fileButton(row, 'original', status),
        action('View original figure', () => setStep(1), 'secondary', 'image'),
        start
      );
    } else if (step === 1) {
      stage.append(
        openImage(row, 'original'),
        el(
          'p',
          'tc-note',
          'Rendered from ' +
            row.script +
            ' with ' +
            row.inputs.length +
            (row.inputs.length === 1 ? ' input file. ' : ' input files. ') +
            row.compatibility
        )
      );
      actions.append(
        action('Compare figures', () => setStep(2), 'secondary', 'panels-top-left'),
        start
      );
    } else if (step === 2) {
      const pair = el('div', 'tc-compare');
      pair.append(openImage(row, 'original'), openImage(row, 'edited'));
      stage.append(pair);
      stage.append(proof(row), comparison(row));
      actions.append(action('Expand comparison', () => zoom(row, 'both'), 'quiet', 'maximize-2'));
      actions.append(action('View generated code', () => setStep(3), 'secondary', 'code-xml'));
      actions.append(styled);
    } else if (step === 3) {
      codeView(row, true, stage, stamp);
      actions.append(
        fileButton(row, 'generated', status),
        action('Run generated', () => run(row, 'generated'), 'primary', 'play')
      );
    } else {
      tryView(row, stage);
      actions.append(
        start,
        styled,
        action('Run generated', () => run(row, 'generated'), 'secondary', 'code-xml')
      );
    }
    const footer = el('div', 'tc-footer');
    status.append(
      el(
        'span',
        '',
        legal ? 'Reviewed ' + row.reviewed : 'Code · ' + row.codeLicense + '    Data · ' + row.dataLicense
      )
    );
    footer.append(status, actions);
    main.replaceChildren(heading, ...(legal ? [] : [tabs]), stage, footer);
    body.scrollTop = 0;
    stage.scrollTop = 0;
  }
  function start() {
    main.replaceChildren(el('p', 'tc-note', 'Opening paper examples…'));
    api('papers')
      .then((rows) => {
        if (!alive) return;
        side.replaceChildren(el('div', 'tc-label', 'Research papers'));
        for (const row of rows) {
          const choice = el('button', 'transfer-case');
          choice.dataset.paper = row.id;
          const words = el('span');
          words.append(el('strong', '', row.label), el('small', '', row.field));
          choice.append(image(picture(row.id, 'edited'), ''), words);
          choice.onclick = () => select(row);
          side.append(choice);
          navs.set(row.id, choice);
        }
        const own = button('Two-line tutorial', 'tc-tutorial', () => select(null), 'chart-no-axes-combined');
        navs.set('tutorial', own);
        side.append(
          el('div', 'tc-label tc-own', 'PyFigEdit code'),
          own,
          action(
            'Choose my files…',
            () => {
              done(null);
              $('open-input').click();
            },
            'quiet tc-user',
            'folder-open'
          )
        );
        select(rows[0]);
      })
      .catch((e) => {
        if (!alive) return;
        main.replaceChildren(
          el('p', '', 'Cannot load the paper examples. ' + e.message),
          action('Retry', start)
        );
      });
  }
  start();
  return () => {
    alive = false;
    disposeEditor();
    modal.classList.remove('tc-open');
  };
}
