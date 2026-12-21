import { api, button, checkbox, el, field, modal } from './ui.js';

export function preferences(config, onFonts, active) {
  return modal(
    'Fonts & defaults',
    (body, actions, done) => {
      const { style = {}, auto = false } = config.defaults || {};
      const grid = el('div', 'dialog-grid defaults-grid');
      const select = (label, entries, value) => {
        const holder = el('label', 'field', label),
          input = el('select');
        for (const [id, name] of entries) input.add(new Option(name, id));
        input.value = value || '';
        holder.append(input);
        grid.append(holder);
        return input;
      };
      const preset = select(
        'Starting style',
        [['', 'Keep source style'], ...config.catalog.presets.map((p) => [p.id, p.name])],
        style.preset
      );
      const palette = select(
        'Series colors',
        [
          ['', 'Keep original colors'],
          ['preset', 'Use preset colors'],
          ...config.catalog.palettes.map((p) => [p.id, p.name]),
        ],
        style.palette || (style.preset && !style.keep_colors ? 'preset' : '')
      );
      const family = select('Text family', [], '');
      const populate = (choice) => {
        family.replaceChildren(new Option('Keep source or preset', 'keep'));
        const favorites = [
          'Liberation Sans',
          'Liberation Serif',
          'Liberation Mono',
          'DejaVu Sans',
          'DejaVu Serif',
          'STIXGeneral',
        ];
        for (const [label, names] of [
          ['Included families', favorites],
          ['Journal and added fonts', config.fonts],
        ]) {
          const group = el('optgroup');
          group.label = label;
          for (const name of names)
            if (config.fonts.includes(name) && (names === favorites || !favorites.includes(name)))
              group.append(new Option(name, name));
          family.append(group);
        }
        family.value = choice || 'keep';
      };
      populate(style.typography?.family);
      const scale = field('Text size (%)', Math.round(100 * (style.typography?.scale ?? 1)), 'number');
      Object.assign(scale.input, { min: 25, max: 400, step: 'any', required: true });
      grid.append(scale.holder);
      const lines = checkbox('Cycle line patterns', !!style.line_cycle);
      const markers = checkbox('Cycle markers', !!style.marker_cycle);
      const automatic = checkbox('Apply once to new figures and examples', auto);
      grid.append(lines.holder, markers.holder);
      const status = el('p', 'note');
      status.setAttribute('role', 'status');
      const upload = el('input');
      upload.type = 'file';
      upload.multiple = true;
      upload.accept = '.ttf,.otf';
      upload.hidden = true;
      const add = button('Add fonts…', 'btn secondary', () => upload.click(), 'plus');
      upload.onchange = async () => {
        const added = new Set();
        add.disabled = true;
        try {
          for (const file of upload.files) {
            const res = await api('fonts?name=' + encodeURIComponent(file.name), file, { raw: true });
            onFonts(res.fonts);
            added.add(res.family);
            populate(res.family);
          }
          status.textContent = 'Available in PyFigEdit · ' + [...added].join(', ');
        } catch (err) {
          status.textContent = err.message;
        } finally {
          upload.value = '';
          add.disabled = false;
        }
      };
      const library = el('div', 'font-library');
      const choose = (title, name) => {
        const b = button(title, 'btn secondary', () => {
          family.value = name;
        });
        b.title = 'Use ' + name;
        return b;
      };
      library.append(
        choose('NCS · Liberation Sans', 'Liberation Sans'),
        choose('PRL · Liberation Serif', 'Liberation Serif'),
        add,
        upload
      );
      body.append(
        grid,
        automatic.holder,
        el('p', 'note', 'Saved projects keep their edits.'),
        el('h3', '', 'Font library'),
        library,
        el('p', 'note', 'Add trusted TTF or OTF files for this computer.'),
        status
      );
      const save = async (apply) => {
        if (!scale.input.reportValidity()) return;
        const style = {};
        if (preset.value) {
          style.preset = preset.value;
          style.keep_colors = !palette.value;
        }
        if (palette.value && palette.value !== 'preset') style.palette = palette.value;
        if (family.value !== 'keep' || +scale.input.value !== 100)
          style.typography = { family: family.value, scale: Number(scale.input.value) / 100 };
        if (lines.input.checked) style.line_cycle = 'print';
        if (markers.input.checked) style.marker_cycle = 'shapes';
        try {
          config.defaults = await api('defaults', { auto: automatic.input.checked, style });
          done({ apply });
        } catch (err) {
          status.textContent = err.message;
        }
      };
      actions.append(
        button('Reset', 'btn quiet', () => {
          preset.value = palette.value = '';
          family.value = 'keep';
          scale.input.value = 100;
          automatic.input.checked = markers.input.checked = lines.input.checked = false;
        }),
        el('div', 'grow'),
        button('Save defaults', 'btn secondary', () => save(false))
      );
      if (active) actions.append(button('Save & apply', 'btn primary', () => save(true)));
    },
    { wide: true }
  );
}
