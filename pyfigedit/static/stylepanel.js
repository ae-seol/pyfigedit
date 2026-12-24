import { icon } from './icons.js';

const SVG = 'http://www.w3.org/2000/svg';
const hexColor = (value) => typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value);
const finite = (value) => typeof value === 'number' && Number.isFinite(value) && value > 0;
const number = (value) => Number(value.toFixed(1)).toLocaleString('en-US');
const cleanText = (value) => (typeof value === 'string' ? value : '');

export function customPaletteColors(value) {
  return Array.isArray(value) && value.length >= 1 && value.length <= 24 && Array.from(value).every(hexColor)
    ? value.map((color) => color.toLowerCase())
    : null;
}

export function parseCustomPalette(text) {
  return typeof text === 'string' && text.trim() ? customPaletteColors(text.trim().split(/[\s,]+/)) : null;
}

export function safeSource(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}

export function typographyOptions(value, fonts = []) {
  if (
    !value ||
    typeof value !== 'object' ||
    Array.isArray(value) ||
    Object.keys(value).sort().join(',') !== 'family,scale'
  )
    return null;
  const { family, scale } = value;
  if (typeof family !== 'string' || !family || family.length > 128) return null;
  if (
    !['keep', 'sans', 'serif'].includes(family) &&
    !fonts.some((name) => typeof name === 'string' && name.toLowerCase() === family.toLowerCase())
  )
    return null;
  if (typeof scale !== 'number' || !Number.isFinite(scale) || scale < 0.25 || scale > 4) return null;
  return { family, scale };
}

export function styleRequest(
  state,
  {
    preset = null,
    palette = null,
    column = null,
    scope = 'all',
    line_cycle = null,
    marker_cycle = null,
    typography = null,
    keep_colors = false,
  } = {}
) {
  const presets = state.catalog?.presets || [];
  const palettes = state.catalog?.palettes || [];
  if (preset !== null && !presets.some((item) => item.id === preset)) return null;
  if (Array.isArray(palette)) {
    palette = customPaletteColors(palette);
    if (!palette) return null;
  } else if (palette !== null && !palettes.some((item) => item.id === palette)) return null;
  if (
    ![null, 'print'].includes(line_cycle) ||
    ![null, 'shapes'].includes(marker_cycle) ||
    typeof keep_colors !== 'boolean'
  )
    return null;
  if (typography !== null) {
    typography = typographyOptions(typography, state.fonts || []);
    if (!typography) return null;
  }
  if (!preset && !palette && !line_cycle && !marker_cycle && !typography) return null;
  if (![null, 'single', 'double'].includes(column)) return null;
  if (!preset) column = null;
  const targets = scope === 'selection' ? [...new Set(state.selection || [])] : null;
  if (targets && (state.noSelection || !targets.length)) return null;
  if (targets && !targets.includes('fig')) column = null;
  const request = { preset, palette, column, targets };
  if (line_cycle) request.line_cycle = line_cycle;
  if (marker_cycle) request.marker_cycle = marker_cycle;
  if (typography) request.typography = typography;
  if (preset && keep_colors) request.keep_colors = true;
  return request;
}

function element(tag, className = '', text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null) node.textContent = text;
  return node;
}

function svgElement(tag, attributes = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}

function previewChart(preset, palette) {
  const chart = svgElement('svg', { viewBox: '0 0 72 47', class: 'psp-chart', 'aria-hidden': 'true' });
  const colors = (palette?.colors || []).filter(hexColor);
  const stroke = (index) => colors[index % Math.max(colors.length, 1)] || '#4477aa';
  if (preset.grid) {
    for (const y of [14, 26])
      chart.append(
        svgElement('path', { d: `M9 ${y}H67`, stroke: '#e2e6ec', 'stroke-width': '.65', fill: 'none' })
      );
  }
  chart.append(
    svgElement('path', {
      d: preset.frame === 'box' ? 'M9 5H67V39H9Z' : 'M9 5V39H67',
      stroke: '#536176',
      'stroke-width': '.7',
      fill: 'none',
    })
  );
  for (const x of [23, 42, 61])
    chart.append(
      svgElement('path', {
        d: `M${x} 39v${preset.direction === 'in' ? '-2' : '2'}`,
        stroke: '#536176',
        'stroke-width': '.65',
      })
    );
  const paths = [
    'M12 33L22 31L32 25L42 18L52 14L64 11',
    'M12 35L22 30L32 29L42 27L52 21L64 19',
    'M12 19L22 22L32 19L42 21L52 17L64 16',
  ];
  paths.forEach((d, index) =>
    chart.append(
      svgElement('path', {
        d,
        stroke: stroke(index),
        'stroke-width': preset.id === 'presentation' ? '1.7' : '1.25',
        fill: 'none',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      })
    )
  );
  return chart;
}

function swatches(colors, className = 'psp-swatches') {
  const strip = element('span', className);
  strip.setAttribute('aria-hidden', 'true');
  for (const color of (colors || []).filter(hexColor)) {
    const swatch = element('span');
    swatch.style.backgroundColor = color;
    swatch.title = color.toUpperCase();
    strip.append(swatch);
  }
  return strip;
}

export function createStylePanel(host, callbacks = {}) {
  let state = {
    catalog: { presets: [], palettes: [] },
    preset: '',
    palette: '',
    customColors: [],
    scene: null,
    selection: [],
    noSelection: true,
    busy: false,
    fonts: [],
    keepColors: false,
  };
  let scope = 'all',
    column = null,
    destroyed = false,
    pending = false;
  let catalogKey = '',
    presetRecords = [],
    paletteRecords = [];
  let fontsKey = '';
  let draftColors = [],
    selectedColor = 0,
    draftValid = true,
    loadedCustomKey = '';
  let recentPalettes = [],
    nextPaletteName = 1;
  const cleanup = [];
  const root = element('div', 'psp-panel');
  const listen = (target, type, handler) => {
    target.addEventListener(type, handler);
    cleanup.push(() => target.removeEventListener(type, handler));
  };
  const onStatus = (text) => callbacks.onStatus?.(text);
  const busy = () => state.busy || pending;
  const hasFigure = () => Boolean(state.scene?.nodes?.length);
  const selected = () => !state.noSelection && Boolean(state.selection?.length);
  const canSize = () => scope === 'all' || state.selection?.includes('fig');

  const intro = element('div', 'psp-intro');
  const introIcon = element('span', 'psp-intro-icon');
  introIcon.append(icon('sparkles', 17));
  const introText = element('div', 'psp-intro-text');
  introText.append(
    element('div', 'psp-intro-title', 'Publication styles'),
    element('p', 'psp-intro-subtitle', 'Set type, colors and line styles.')
  );
  intro.append(introIcon, introText);
  root.append(intro);

  const setup = element('section', 'psp-setup');
  const scopeLabel = element('div', 'psp-control-label', 'Scope');
  const scopes = element('div', 'psp-segments');
  scopes.setAttribute('role', 'group');
  scopes.setAttribute('aria-label', 'Style scope');
  const allScope = element('button', 'psp-segment', 'Whole figure');
  allScope.type = 'button';
  allScope.dataset.scope = 'all';
  const selectionScope = element('button', 'psp-segment', 'Selection');
  selectionScope.type = 'button';
  selectionScope.dataset.scope = 'selection';
  scopes.append(allScope, selectionScope);
  listen(allScope, 'click', () => {
    scope = 'all';
    update();
  });
  listen(selectionScope, 'click', () => {
    if (selected()) {
      scope = 'selection';
      update();
    }
  });
  const widthLabel = element('div', 'psp-control-label psp-width-label');
  widthLabel.append(element('span', '', 'Page width'));
  const widthIcon = element('span', 'psp-control-icon');
  widthIcon.append(icon('ruler', 12));
  widthLabel.append(widthIcon);
  const sizes = element('div', 'psp-segments');
  sizes.setAttribute('role', 'group');
  sizes.setAttribute('aria-label', 'Preset page width');
  const sizeButtons = [
    { value: null, text: 'Keep size', title: 'Keep figure size' },
    { value: 'single', text: 'Single', title: 'Single column · keep ratio' },
    { value: 'double', text: 'Double', title: 'Double column · keep ratio' },
  ].map((option) => {
    const button = element('button', 'psp-segment', option.text);
    button.type = 'button';
    button.title = option.title;
    button.dataset.column = option.value || 'keep';
    listen(button, 'click', () => {
      column = option.value;
      update();
    });
    sizes.append(button);
    return { ...option, button };
  });
  const sizeHint = element('p', 'psp-size-hint');
  const pairing = element('label', 'psp-pair');
  const matchLabels = element('input');
  matchLabels.type = 'checkbox';
  pairing.title = 'Use the same color, line and marker across panels for matching legend labels.';
  pairing.append(matchLabels, element('span', '', 'Match series by legend label'));
  setup.append(scopeLabel, scopes, widthLabel, sizes, sizeHint, pairing);
  root.append(setup);

  const presetsSection = element('section', 'psp-section');
  const presetsHeading = element('div', 'psp-heading');
  presetsHeading.append(element('h3', '', 'Journal presets'), element('span', 'psp-heading-note', 'Click to apply'));
  const presetList = element('div', 'psp-preset-list');
  presetList.setAttribute('role', 'group');
  presetList.setAttribute('aria-label', 'Journal style');
  const loading = element('div', 'psp-catalog-empty', 'Loading styles…');
  const keepPaletteLabel = element('label', 'psp-pair psp-keep-palette');
  const keepPalette = element('input');
  keepPalette.type = 'checkbox';
  keepPalette.dataset.keepColors = 'true';
  keepPaletteLabel.title = 'Apply preset fonts, axes and strokes while preserving series colors.';
  keepPaletteLabel.append(keepPalette, element('span', '', 'Keep current colors'));
  listen(keepPalette, 'change', () => {
    state = { ...state, keepColors: keepPalette.checked };
  });
  presetsSection.append(presetsHeading, keepPaletteLabel, presetList, loading);
  root.append(presetsSection);

  const printSection = element('section', 'psp-section psp-print-section');
  const printHeading = element('div', 'psp-heading');
  printHeading.append(
    element('h3', '', 'Print patterns'),
    element('span', 'psp-heading-note', 'Keep color & width')
  );
  const dashApply = element('button', 'psp-print-button');
  dashApply.type = 'button';
  dashApply.dataset.lineCycle = 'print';
  const dashSamples = element('span', 'psp-dash-samples');
  dashSamples.setAttribute('aria-hidden', 'true');
  ['solid', 'dashed', 'dashdot', 'dotted'].forEach((style) => {
    const sample = element('span');
    sample.dataset.dash = style;
    dashSamples.append(sample);
  });
  dashApply.append(dashSamples, element('span', '', 'Cycle dashes'));
  dashApply.title = 'Solid → dashed → dash-dot → dotted. Keep colors, widths and markers.';
  const markerApply = element('button', 'psp-marker-button');
  markerApply.type = 'button';
  markerApply.dataset.markerCycle = 'shapes';
  const markerSamples = svgElement('svg', {
    viewBox: '0 0 68 18',
    class: 'psp-marker-samples',
    'aria-hidden': 'true',
  });
  markerSamples.append(
    svgElement('circle', { cx: 7, cy: 9, r: 3 }),
    svgElement('rect', { x: 22, y: 6, width: 6, height: 6 }),
    svgElement('path', { d: 'M43 5L47 12H39Z' }),
    svgElement('path', { d: 'M61 5L65 9L61 13L57 9Z' })
  );
  markerApply.append(markerSamples, element('span', '', 'Cycle markers'));
  markerApply.title = 'Circle → square → triangle → diamond. Keep dashes and size.';
  const printHint = element(
    'p',
    'psp-palette-hint',
    'Marker-only series, error bars and guides keep their patterns.'
  );
  printSection.append(printHeading, dashApply, markerApply, printHint);
  listen(dashApply, 'click', () => apply({ line_cycle: 'print' }, 'Print dashes', {}));
  listen(markerApply, 'click', () => apply({ marker_cycle: 'shapes' }, 'Cycle markers', {}));
  root.append(printSection);

  const typeSection = element('section', 'psp-section psp-type-section');
  const typeHeading = element('div', 'psp-heading');
  typeHeading.append(element('h3', '', 'Typography'), element('span', 'psp-heading-note', 'Text only'));
  const familyChoice = element('select', 'psp-font-choice');
  familyChoice.setAttribute('aria-label', 'Font family');
  const typeRow = element('div', 'psp-type-row');
  const scaleLabel = element('label', 'psp-type-scale');
  const scale = element('input');
  scale.type = 'number';
  scale.value = '100';
  scale.min = '25';
  scale.max = '400';
  scale.step = '5';
  scale.title = '25–400% of current size';
  scale.setAttribute('aria-label', 'Percentage of current size');
  scaleLabel.append(scale, element('span', '', '%'));
  const typeApply = element('button', 'psp-type-apply', 'Apply type');
  typeApply.type = 'button';
  typeApply.dataset.typographyApply = 'true';
  typeRow.append(element('span', 'psp-type-scale-label', 'Scale'), scaleLabel, typeApply);
  const typeHint = element('p', 'psp-palette-hint', 'Preserves size ratios, CJK fallback and colors.');
  typeSection.append(typeHeading, familyChoice, typeRow, typeHint);
  listen(scale, 'input', () => updateTypeControls());
  listen(scale, 'wheel', (event) => {
    if (document.activeElement === scale) event.preventDefault();
  });
  listen(familyChoice, 'change', () => updateTypeControls());
  listen(typeApply, 'click', () => {
    const typography = typographyOptions(
      { family: familyChoice.value, scale: Number(scale.value) / 100 },
      state.fonts || []
    );
    if (typography) apply({ typography }, 'Typography', {});
  });
  root.append(typeSection);

  const palettesSection = element('section', 'psp-section');
  const palettesHeading = element('div', 'psp-heading');
  const palettesTitle = element('h3');
  palettesTitle.append(icon('palette', 13), document.createTextNode('Palettes'));
  palettesHeading.append(palettesTitle, element('span', 'psp-heading-note', 'Colors only'));
  const paletteList = element('div', 'psp-palette-list');
  paletteList.setAttribute('role', 'group');
  paletteList.setAttribute('aria-label', 'Categorical palettes');
  const paletteHint = element('p', 'psp-palette-hint', 'Keeps numeric colormaps, markers and dashes.');
  palettesSection.append(palettesHeading, paletteList, paletteHint);
  root.append(palettesSection);

  const customEditor = element('details', 'psp-custom');
  const customSummary = element('summary');
  const customSummaryTitle = element('span', 'psp-custom-summary-title');
  customSummaryTitle.append(icon('plus', 12), document.createTextNode('Create'));
  const customBadge = element('span', 'psp-custom-badge');
  customSummary.append(customSummaryTitle, customBadge, icon('chevron-down', 12));
  const customBody = element('div', 'psp-custom-body');
  const startingSelect = element('select', 'psp-custom-select');
  startingSelect.setAttribute('aria-label', 'Load base palette');
  const customName = element('input', 'psp-custom-name');
  customName.type = 'text';
  customName.maxLength = 40;
  customName.placeholder = 'Palette name (optional)';
  customName.setAttribute('aria-label', 'Custom palette name');
  const colorList = element('div', 'psp-custom-colors');
  colorList.setAttribute('aria-label', 'Custom colors');
  const tools = element('div', 'psp-custom-tools');
  const selectedLabel = element('span', 'psp-custom-selected');
  const toolButton = (name, title, action) => {
    const button = element('button', 'psp-custom-tool');
    button.type = 'button';
    button.title = title;
    button.setAttribute('aria-label', title);
    button.dataset.customAction = name;
    button.append(icon(name, 12));
    listen(button, 'click', action);
    tools.append(button);
    return button;
  };
  tools.append(selectedLabel);
  const moveLeft = toolButton('chevron-left', 'Move color earlier', () => moveColor(-1));
  const moveRight = toolButton('chevron-right', 'Move color later', () => moveColor(1));
  const removeColor = toolButton('minus', 'Delete color', () => {
    if (draftValid && draftColors.length > 1)
      setDraft(draftColors.filter((_, index) => index !== selectedColor));
  });
  const addColor = toolButton('plus', 'Add color', () => {
    if (draftValid && draftColors.length < 24) {
      selectedColor = draftColors.length;
      setDraft([...draftColors, '#667788']);
    }
  });
  const pasteLabel = element('label', 'psp-custom-paste-label', 'Paste HEX');
  const paste = element('textarea', 'psp-custom-paste');
  paste.rows = 2;
  paste.maxLength = 1024;
  paste.placeholder = '#0072b2, #d55e00, #009e73';
  paste.setAttribute('aria-label', 'HEX list separated by spaces or commas');
  paste.spellcheck = false;
  pasteLabel.append(paste);
  const customError = element('p', 'psp-custom-error');
  customError.setAttribute('role', 'status');
  customError.hidden = true;
  const customActions = element('div', 'psp-custom-actions');
  const remember = element('button', 'psp-custom-remember', 'Store');
  remember.type = 'button';
  remember.title = 'Keep up to six in this tab';
  const customApply = element('button', 'psp-custom-apply', 'Apply palette');
  customApply.type = 'button';
  customApply.dataset.customAction = 'apply';
  customActions.append(remember, customApply);
  const customHint = element('p', 'psp-custom-hint');
  customBody.append(
    startingSelect,
    customName,
    colorList,
    tools,
    pasteLabel,
    customError,
    customActions,
    customHint
  );
  customEditor.append(customSummary, customBody);
  palettesSection.append(customEditor);
  listen(startingSelect, 'change', () => {
    const [kind, index] = startingSelect.value.split(':');
    const entry =
      kind === 'builtin' ? state.catalog?.palettes?.[Number(index)] : recentPalettes[Number(index)];
    const colors = customPaletteColors(entry?.colors);
    if (colors) {
      customName.value = kind === 'builtin' ? `Edit ${entry.name}` : entry.name;
      setDraft(colors);
    }
  });
  listen(paste, 'input', () => {
    const colors = parseCustomPalette(paste.value);
    draftValid = Boolean(colors);
    if (colors) setDraft(colors, false);
    updateCustomControls();
  });
  listen(colorList, 'focusin', (event) => {
    const input = event.target.closest('input[data-custom-index]');
    if (input) {
      selectedColor = Number(input.dataset.customIndex);
      updateCustomControls();
    }
  });
  listen(colorList, 'input', (event) => {
    const input = event.target.closest('input[data-custom-index]');
    if (!input || !hexColor(input.value)) return;
    selectedColor = Number(input.dataset.customIndex);
    draftColors = draftColors.map((color, index) =>
      index === selectedColor ? input.value.toLowerCase() : color
    );
    draftValid = true;
    input.parentElement.style.backgroundColor = input.value;
    input.setAttribute('aria-label', `Edit color ${selectedColor + 1} ${input.value.toUpperCase()}`);
    paste.value = draftColors.join(', ');
    updateCustomControls();
  });
  listen(remember, 'click', () => {
    if (rememberDraft()) onStatus('Palette saved in this tab.');
  });
  listen(customApply, 'click', () => {
    if (!draftValid || busy() || !hasFigure()) return;
    rememberDraft();
    apply({ palette: [...draftColors] }, 'Custom palette', {
      palette: 'custom',
      customColors: [...draftColors],
    });
  });

  const footer = element('div', 'psp-footer');
  const note = element('p', 'psp-footnote');
  note.append(
    icon('info', 12),
    element('span', '', 'Starting points based on journal guidance. Check readability at final size.')
  );
  const attribution = element('details', 'psp-attribution');
  const summary = element('summary');
  summary.append(element('span', '', 'Sources'), icon('chevron-down', 12));
  const sourceList = element('div', 'psp-sources');
  attribution.append(summary, sourceList);
  footer.append(note, attribution);
  root.append(footer);
  host.append(root);

  // Root shortcuts must not turn a focused preset's Enter/Space into canvas
  // actions. Native button/select keyboard and Tab behavior remain intact.
  listen(root, 'keydown', (event) => {
    if (event.target.closest('button, summary, a, input, select, textarea')) event.stopPropagation();
  });
  listen(root, 'wheel', (event) => event.stopPropagation());

  function sourceLink(title, url, className = 'psp-source-link') {
    const safe = safeSource(url);
    if (!safe) return null;
    const link = element('a', className);
    link.href = safe;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.title = title;
    link.setAttribute('aria-label', title);
    if (className === 'psp-source-link') link.append(icon('external-link', 11));
    else link.append(element('span', '', title), icon('external-link', 10));
    return link;
  }

  function apply(options, label, optimistic) {
    if (destroyed || busy() || !hasFigure()) return;
    const request = styleRequest(state, {
      ...options,
      scope,
      keep_colors: Boolean(options.preset && keepPalette.checked),
    });
    if (!request) return;
    if (matchLabels.checked) request.by_label = true;
    const previous = { preset: state.preset, palette: state.palette, customColors: state.customColors };
    const rollback = (error) => {
      if (destroyed) return;
      state = { ...state, ...previous };
      const colors = customPaletteColors(previous.customColors);
      loadedCustomKey = colors ? JSON.stringify(colors) : '';
      onStatus(error?.message || 'Could not apply style.');
    };
    state = { ...state, ...optimistic };
    try {
      const result = callbacks.onApply?.(request, label);
      if (result && typeof result.then === 'function') {
        pending = true;
        Promise.resolve(result)
          .catch(rollback)
          .finally(() => {
            pending = false;
            if (!destroyed) update();
          });
      }
    } catch (error) {
      rollback(error);
    }
    update();
  }

  function rebuildStartingOptions() {
    const value = startingSelect.value;
    startingSelect.replaceChildren();
    const placeholder = element('option', '', 'Load base palette');
    placeholder.value = '';
    startingSelect.append(placeholder);
    const addGroup = (label, kind, entries) => {
      if (!entries.length) return;
      const group = element('optgroup');
      group.label = label;
      entries.forEach((entry, index) => {
        const option = element('option', '', `${entry.name} · ${entry.colors.length} colors`);
        option.value = `${kind}:${index}`;
        group.append(option);
      });
      startingSelect.append(group);
    };
    addGroup('Built-in palettes', 'builtin', state.catalog?.palettes || []);
    addGroup('Saved in this tab', 'recent', recentPalettes);
    if ([...startingSelect.options].some((option) => option.value === value)) startingSelect.value = value;
  }

  function updateTypeControls() {
    const fonts = (state.fonts || []).filter(
      (name) => typeof name === 'string' && name && name.length <= 128
    );
    const key = JSON.stringify(fonts);
    if (key !== fontsKey || !familyChoice.options.length) {
      fontsKey = key;
      const current = familyChoice.value || 'sans';
      familyChoice.replaceChildren();
      [
        ['sans', 'Sans · Arial family'],
        ['serif', 'Serif · Times family'],
        ['keep', 'Keep font'],
      ].forEach(([value, text]) => {
        const option = element('option', '', text);
        option.value = value;
        familyChoice.append(option);
      });
      if (fonts.length) {
        const group = element('optgroup');
        group.label = 'Available fonts';
        [...new Set(fonts)].forEach((name) => {
          const option = element('option', '', name);
          option.value = name;
          group.append(option);
        });
        familyChoice.append(group);
      }
      familyChoice.value = [...familyChoice.options].some((option) => option.value === current)
        ? current
        : 'sans';
    }
    const options = typographyOptions(
      { family: familyChoice.value, scale: Number(scale.value) / 100 },
      fonts
    );
    familyChoice.disabled = busy();
    scale.disabled = busy();
    typeApply.disabled = busy() || !hasFigure() || !options;
    scale.setAttribute('aria-invalid', String(!options));
  }

  function setDraft(colors, writeText = true) {
    draftColors = [...colors];
    draftValid = true;
    selectedColor = Math.max(0, Math.min(selectedColor, draftColors.length - 1));
    colorList.replaceChildren();
    draftColors.forEach((color, index) => {
      const swatch = element('label', 'psp-custom-swatch');
      swatch.style.backgroundColor = color;
      const input = element('input');
      input.type = 'color';
      input.value = color;
      input.dataset.customIndex = String(index);
      input.setAttribute('aria-label', `Edit color ${index + 1} ${color.toUpperCase()}`);
      swatch.append(input, element('span', 'psp-custom-swatch-index', String(index + 1)));
      colorList.append(swatch);
    });
    if (writeText) paste.value = draftColors.join(', ');
    updateCustomControls();
  }

  function moveColor(direction) {
    const destination = selectedColor + direction;
    if (!draftValid || destination < 0 || destination >= draftColors.length) return;
    const colors = [...draftColors];
    [colors[selectedColor], colors[destination]] = [colors[destination], colors[selectedColor]];
    selectedColor = destination;
    setDraft(colors);
  }

  function rememberDraft() {
    if (!draftValid || !customPaletteColors(draftColors)) return false;
    const name = customName.value.trim() || `Custom ${nextPaletteName++}`;
    customName.value = name;
    const key = JSON.stringify(draftColors);
    recentPalettes = [
      { name, colors: [...draftColors] },
      ...recentPalettes.filter((entry) => entry.name !== name && JSON.stringify(entry.colors) !== key),
    ].slice(0, 6);
    rebuildStartingOptions();
    updateCustomControls();
    return true;
  }

  function updateCustomControls() {
    const unavailable = busy() || !draftValid;
    startingSelect.disabled = busy();
    customName.disabled = busy();
    paste.disabled = busy();
    customApply.disabled = unavailable || !hasFigure();
    remember.disabled = unavailable;
    addColor.disabled = unavailable || draftColors.length >= 24;
    removeColor.disabled = unavailable || draftColors.length <= 1;
    moveLeft.disabled = unavailable || selectedColor === 0;
    moveRight.disabled = unavailable || selectedColor >= draftColors.length - 1;
    selectedLabel.textContent = `${selectedColor + 1} / ${draftColors.length || 0} colors`;
    for (const input of colorList.querySelectorAll('input')) {
      input.disabled = busy();
      input.parentElement.classList.toggle(
        'is-selected',
        Number(input.dataset.customIndex) === selectedColor
      );
    }
    customError.hidden = draftValid;
    customError.textContent = draftValid ? '' : 'Enter 1–24 #rrggbb colors.';
    paste.setAttribute('aria-invalid', String(!draftValid));
    customBadge.textContent = state.palette === 'custom' ? 'In use' : `${draftColors.length} colors`;
    customEditor.classList.toggle('is-active', state.palette === 'custom');
    const appliedTo = scope === 'selection' ? `${state.selection.length} selected` : 'Whole figure';
    customHint.textContent = `Apply to ${appliedTo} · Stored in this tab${recentPalettes.length ? ` (${recentPalettes.length}/6)` : ''}`;
  }

  function rebuildCatalog() {
    const presets = state.catalog?.presets || [],
      palettes = state.catalog?.palettes || [];
    const paletteMap = new Map(palettes.map((item) => [item.id, item]));
    presetList.replaceChildren();
    paletteList.replaceChildren();
    sourceList.replaceChildren();
    presetRecords = presets.map((preset) => {
      const button = element('button', 'psp-preset');
      button.type = 'button';
      button.dataset.preset = preset.id;
      button.title = `${cleanText(preset.description)}\n${finite(preset.single) ? number(preset.single) : '—'} / ${finite(preset.double) ? number(preset.double) : '—'} mm`;
      button.setAttribute('aria-label', `Apply ${cleanText(preset.name)} style`);
      const preview = element('span', 'psp-preset-preview');
      preview.append(previewChart(preset, paletteMap.get(preset.palette)));
      const content = element('span', 'psp-preset-content');
      const title = element('span', 'psp-preset-name', cleanText(preset.name));
      const sample = element('span', 'psp-font-sample', preset.family === 'serif' ? 'Aa' : 'Ag');
      sample.dataset.family = preset.family === 'serif' ? 'serif' : 'sans';
      const meta = element(
        'span',
        'psp-preset-meta',
        `${finite(preset.label) ? number(preset.label) : '—'} pt · ${preset.family === 'serif' ? 'Serif' : 'Sans'}`
      );
      const widths = element(
        'span',
        'psp-preset-widths',
        `${finite(preset.single) ? number(preset.single) : '—'} / ${finite(preset.double) ? number(preset.double) : '—'} mm`
      );
      const details = element('span', 'psp-preset-details');
      details.append(sample, meta);
      const paletteStrip = swatches(paletteMap.get(preset.palette)?.colors, 'psp-mini-swatches');
      content.append(title, details, widths);
      const check = element('span', 'psp-preset-check');
      check.append(icon('check', 12));
      button.append(preview, content, check, paletteStrip);
      listen(button, 'click', () =>
        apply({ preset: preset.id, column }, `${preset.name} style`, {
          preset: preset.id,
          palette: keepPalette.checked ? state.palette : preset.palette || '',
        })
      );
      presetList.append(button);
      return { button, preset };
    });
    paletteRecords = palettes.map((palette) => {
      const row = element('div', 'psp-palette-row');
      const button = element('button', 'psp-palette');
      button.type = 'button';
      button.dataset.palette = palette.id;
      button.title = cleanText(palette.description);
      button.setAttribute(
        'aria-label',
        `Apply ${cleanText(palette.name)} · ${(palette.colors || []).length} colors`
      );
      const head = element('span', 'psp-palette-head');
      head.append(element('span', 'psp-palette-name', cleanText(palette.name)));
      if (cleanText(palette.accessibility).startsWith('color-vision')) {
        const badge = element('span', 'psp-accessible', 'CVD');
        badge.title = 'Designed for color vision diversity. Check contrast at final size.';
        head.append(badge);
      }
      head.append(element('span', 'psp-color-count', `${(palette.colors || []).length} colors`));
      const check = element('span', 'psp-palette-check');
      check.append(icon('check', 11));
      head.append(check);
      button.append(head, swatches(palette.colors));
      listen(button, 'click', () =>
        apply({ palette: palette.id }, `${palette.name} palette`, { palette: palette.id })
      );
      row.append(button);
      const link = sourceLink(`View ${palette.name} source`, palette.source);
      if (link) row.append(link);
      paletteList.append(row);
      return { button, palette };
    });
    const sources = [
      ['Nature Communications', 'https://www.nature.com/ncomms/submit/how-to-submit'],
      ['Nature', 'https://www.nature.com/nature/for-authors/final-submission'],
      ['PRL / APS', 'https://journals.aps.org/prl/authors'],
      ['PNAS · Digital Figures', 'https://www.overleaf.com/latex/templates/pnas-latex-template-for-preparing-invited-submissions-on-overleaf-2025/pdtvjfpyzjtp'],
      [
        'IEEE Author Center',
        'https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/',
      ],
      ['SciencePlots · MIT', 'https://github.com/garrettj403/SciencePlots'],
      ['py-ggsci · MIT', 'https://github.com/nanxstats/py-ggsci'],
      ['Okabe–Ito · CUD', 'https://jfly.uni-koeln.de/color/'],
      ['Paul Tol · colour schemes', 'https://sronpersonalpages.nl/~pault/'],
    ];
    for (const [title, url] of sources) sourceList.append(sourceLink(title, url, 'psp-source-text'));
    sourceList.append(
      element(
        'p',
        'psp-source-disclaimer',
        'These presets are starting points. NPG and AAAS palettes are derived from ggsci.'
      )
    );
    loading.hidden = presets.length > 0;
    palettesSection.hidden = false; // Custom palettes also work without a built-in catalogue.
    rebuildStartingOptions();
  }

  function update() {
    const key = JSON.stringify(state.catalog || {});
    if (key !== catalogKey) {
      catalogKey = key;
      rebuildCatalog();
    }
    if (!selected()) scope = 'all';
    if (!canSize()) column = null;
    root.setAttribute('aria-busy', String(Boolean(busy())));
    root.classList.toggle('psp-is-busy', Boolean(busy()));
    allScope.disabled = busy();
    selectionScope.disabled = busy() || !selected();
    allScope.setAttribute('aria-pressed', String(scope === 'all'));
    matchLabels.disabled = busy();
    keepPalette.checked = Boolean(state.keepColors);
    keepPalette.disabled = busy();
    dashApply.disabled = busy() || !hasFigure();
    markerApply.disabled = busy() || !hasFigure();
    selectionScope.setAttribute('aria-pressed', String(scope === 'selection'));
    selectionScope.textContent = selected() ? `${state.selection.length} selected` : 'Selection';
    selectionScope.title = selected()
      ? 'Includes children of selected axes'
      : 'Select objects on the canvas';
    for (const item of sizeButtons) {
      item.button.disabled = busy() || (!canSize() && item.value !== null);
      item.button.setAttribute('aria-pressed', String(column === item.value));
    }
    const figure = state.scene?.nodes?.find((node) => node.kind === 'figure');
    const width = figure?.props?.width,
      height = figure?.props?.height;
    if (!canSize()) sizeHint.textContent = 'Apply to selection · keep page size';
    else if (column === null && finite(width) && finite(height))
      sizeHint.textContent = `${number(width)} × ${number(height)} mm · Keep size`;
    else if (column) sizeHint.textContent = `${column === 'single' ? '1 column' : '2 columns'} · Keep ratio`;
    else sizeHint.textContent = 'Keep size · click a preset';
    for (const { button, preset } of presetRecords) {
      button.disabled = busy() || !hasFigure();
      button.setAttribute('aria-pressed', String(state.preset === preset.id));
    }
    for (const { button, palette } of paletteRecords) {
      button.disabled = busy() || !hasFigure();
      button.setAttribute('aria-pressed', String(state.palette === palette.id));
    }
    if (!hasFigure() && presetRecords.length)
      sizeHint.textContent = 'Open a figure to apply styles.';
    const projectColors = customPaletteColors(state.customColors);
    const projectKey = projectColors ? JSON.stringify(projectColors) : '';
    if (projectColors && projectKey !== loadedCustomKey) {
      loadedCustomKey = projectKey;
      setDraft(projectColors);
      if (state.palette === 'custom') customEditor.open = true;
    } else if (!draftColors.length) {
      setDraft(
        customPaletteColors(state.catalog?.palettes?.[0]?.colors) || ['#0072b2', '#d55e00', '#009e73']
      );
    }
    updateCustomControls();
    updateTypeControls();
  }

  update();
  return {
    setState(patch) {
      if (!destroyed) {
        state = { ...state, ...patch };
        update();
      }
    },
    destroy() {
      if (destroyed) return;
      destroyed = true;
      cleanup.splice(0).forEach((remove) => remove());
      root.remove();
    },
  };
}
