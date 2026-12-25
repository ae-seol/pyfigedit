import { icon } from './icons.js';

const MIXED = Symbol('mixed');
const AUTOMATIC = Symbol('automatic');
const own = (object, key) => Object.prototype.hasOwnProperty.call(object || {}, key);
const finite = (value) => typeof value === 'number' && Number.isFinite(value);
const textKinds = new Set([
  'title',
  'xlabel',
  'ylabel',
  'zlabel',
  'text',
  'annotation',
  'note',
  'pointlabel',
]);
const dataKinds = new Set(['line', 'scatter', 'image', 'bar', 'patch']);
const normalizedGeometryKeys = new Set(['x', 'y', 'w', 'h', 'dx', 'dy']);
const horizontalGeometryKeys = new Set(['x', 'w', 'dx']);
const resizableKinds = new Set(['axes', 'panel', 'inset', 'colorbar', 'rect', 'ellipse']);
export const isNodeGeometry = (node, key) =>
  normalizedGeometryKeys.has(key) ||
  (node.kind === 'figure' && ['width', 'height'].includes(key)) ||
  (['vline', 'hline'].includes(node.kind) && key === 'value') ||
  (['vspan', 'hspan'].includes(node.kind) && ['start', 'end'].includes(key)) ||
  (node.kind === 'pointlabel' && ['dataX', 'dataY'].includes(key)) ||
  (node.kind === 'scalebar' && key === 'length');
const colorKeys = new Set([
  'meshColor',
  'color',
  'facecolor',
  'edgecolor',
  'markerfacecolor',
  'markeredgecolor',
  'gridcolor',
  'spinecolor',
  'tickcolor',
]);
const alphaKeys = new Set(['alpha', 'gridalpha', 'framealpha']);
const labels = {
  figure: 'Figure',
  axes: 'Axes',
  ticks: 'Ticks',
  title: 'Title',
  xlabel: 'X label',
  ylabel: 'Y label',
  zlabel: 'Z label',
  text: 'Text',
  annotation: 'Annotation',
  note: 'Text',
  line: 'Line',
  scatter: 'Scatter',
  image: 'Image',
  bar: 'Bar',
  patch: 'Shape',
  legend: 'Legend',
  colorbar: 'Colorbar',
  arrow: 'Arrow',
  segment: 'Segment',
  rect: 'Rectangle',
  ellipse: 'Ellipse',
  vline: 'Vertical guide',
  hline: 'Horizontal guide',
  vspan: 'Vertical band',
  hspan: 'Horizontal band',
  pointlabel: 'Point label',
  scalebar: 'Scale bar',
  inset: 'Inset',
  panel: 'Placed figure',
};
const fontFallback = ['sans-serif', 'serif', 'monospace'];
const paletteFallback = {
  viridis: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#fde725'],
  plasma: ['#0d0887', '#6a00a8', '#b12a90', '#e16462', '#fca636', '#f0f921'],
  inferno: ['#000004', '#420a68', '#932667', '#dd513a', '#fca50a', '#fcffa4'],
  magma: ['#000004', '#3b0f70', '#8c2981', '#de4968', '#fe9f6d', '#fcfdbf'],
  cividis: ['#00224e', '#3b496c', '#707173', '#a59c74', '#daca65', '#fee838'],
  turbo: ['#30123b', '#4662d7', '#35abf8', '#1ae4b6', '#a4fc3c', '#f9ba38', '#e4460a', '#7a0403'],
  coolwarm: ['#3b4cc0', '#8db0fe', '#dddcdc', '#f4987a', '#b40426'],
  RdBu: ['#67001f', '#d6604d', '#f7f7f7', '#4393c3', '#053061'],
  RdYlBu: ['#a50026', '#f46d43', '#ffffbf', '#74add1', '#313695'],
  RdYlGn: ['#a50026', '#f46d43', '#ffffbf', '#66bd63', '#006837'],
  Spectral: ['#9e0142', '#f46d43', '#ffffbf', '#66c2a5', '#5e4fa2'],
  BrBG: ['#543005', '#bf812d', '#f5f5f5', '#5ab4ac', '#003c30'],
  PuOr: ['#7f3b08', '#e08214', '#f7f7f7', '#998ec3', '#2d004b'],
  PRGn: ['#40004b', '#af8dc3', '#f7f7f7', '#7fbf7b', '#00441b'],
  PiYG: ['#8e0152', '#de77ae', '#f7f7f7', '#7fbc41', '#276419'],
  seismic: ['#00004c', '#0000ff', '#ffffff', '#ff0000', '#800000'],
  bwr: ['#0000ff', '#ffffff', '#ff0000'],
  twilight: ['#e2d9e2', '#6276ba', '#301137', '#b66057', '#e2d9e2'],
  twilight_shifted: ['#301137', '#6276ba', '#e2d9e2', '#b66057', '#301137'],
  hsv: ['#ff0000', '#ffff00', '#00ff00', '#00ffff', '#0000ff', '#ff00ff', '#ff0000'],
  rainbow: ['#8000ff', '#00b5eb', '#80ffb5', '#ffb360', '#ff0000'],
  jet: ['#000080', '#0000ff', '#00ffff', '#ffff00', '#ff0000', '#800000'],
  cubehelix: ['#000000', '#163d4e', '#54792f', '#d07e93', '#c7e5f5', '#ffffff'],
  gray: ['#000000', '#ffffff'],
  Greys: ['#ffffff', '#000000'],
  binary: ['#ffffff', '#000000'],
  bone: ['#000000', '#525471', '#79acac', '#ffffff'],
  pink: ['#1e0000', '#c88f6b', '#e3dfb3', '#ffffff'],
  hot: ['#0b0000', '#ff0000', '#ffff00', '#ffffff'],
  afmhot: ['#000000', '#ff0000', '#ffff00', '#ffffff'],
  gist_heat: ['#000000', '#a60000', '#ff8000', '#ffffff'],
  copper: ['#000000', '#9e6340', '#ffc77f'],
  spring: ['#ff00ff', '#ffff00'],
  summer: ['#008066', '#ffff66'],
  autumn: ['#ff0000', '#ffff00'],
  winter: ['#0000ff', '#00ff80'],
  cool: ['#00ffff', '#ff00ff'],
  ocean: ['#008000', '#004080', '#00aacc', '#ffffff'],
  terrain: ['#333399', '#00a6b3', '#80e666', '#ffff99', '#805c54', '#ffffff'],
  gist_earth: ['#000000', '#206e96', '#57a358', '#c7b77d', '#ffffff'],
  YlOrRd: ['#ffffcc', '#fed976', '#fd8d3c', '#e31a1c', '#800026'],
  YlGnBu: ['#ffffd9', '#c7e9b4', '#41b6c4', '#225ea8', '#081d58'],
  Blues: ['#f7fbff', '#9ecae1', '#3182bd', '#08306b'],
  Greens: ['#f7fcf5', '#a1d99b', '#31a354', '#00441b'],
  Oranges: ['#fff5eb', '#fdae6b', '#f16913', '#7f2704'],
  Purples: ['#fcfbfd', '#bcbddc', '#756bb1', '#3f007d'],
  Reds: ['#fff5f0', '#fc9272', '#de2d26', '#67000d'],
  tab10: [
    '#1f77b4',
    '#ff7f0e',
    '#2ca02c',
    '#d62728',
    '#9467bd',
    '#8c564b',
    '#e377c2',
    '#7f7f7f',
    '#bcbd22',
    '#17becf',
  ],
  tab20: [
    '#1f77b4',
    '#aec7e8',
    '#ff7f0e',
    '#ffbb78',
    '#2ca02c',
    '#98df8a',
    '#d62728',
    '#ff9896',
    '#9467bd',
    '#c5b0d5',
  ],
  Set1: ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#ffff33'],
  Set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f'],
  Dark2: ['#1b9e77', '#d95f02', '#7570b3', '#e7298a', '#66a61e', '#e6ab02'],
  Paired: ['#a6cee3', '#1f78b4', '#b2df8a', '#33a02c', '#fb9a99', '#e31a1c'],
  Pastel1: ['#fbb4ae', '#b3cde3', '#ccebc5', '#decbe4', '#fed9a6', '#ffffcc'],
};
const dashOptions = [
  ['-', 'Solid'],
  ['--', 'Dashed'],
  ['-.', 'Dash-dot'],
  [':', 'Dotted'],
  ['none', 'None'],
];
const markerOptions = [
  ['none', 'None'],
  ['o', 'Circle'],
  ['s', 'Rectangle'],
  ['^', 'Triangle ↑'],
  ['v', 'Triangle ↓'],
  ['<', 'Triangle ←'],
  ['>', 'Triangle →'],
  ['D', 'Diamond'],
  ['d', 'Thin diamond'],
  ['+', 'Plus'],
  ['x', 'Cross'],
  ['*', 'Star'],
  ['.', 'Point'],
  ['p', 'Pentagon'],
  ['h', 'Hexagon'],
  ['|', 'Vertical line'],
  ['_', 'Horizontal line'],
];
const errorTypes = {
  key:'errorStyle', label:'Error type', type:'select', preview:'error', options:[
    ['source','Original'], ['caps','Capped'], ['bars','Bars only'], ['dots','Dot ends'],
    ['triangles','Arrow ends'], ['band','Shaded band'], ['hidden','Hidden'],
  ]
};
const hatchOptions = [
  ['', 'None'], ['/', 'Rising'], ['//','Dense rising'], ['\\','Falling'], ['x','Crosshatch'],
  ['|','Vertical'], ['-','Horizontal'], ['+','Grid'], ['.', 'Dots'], ['..','Dense dots'],
  ['o','Circles'], ['O','Rings'], ['*','Stars'],
];
const tickFormats = [
  ['', 'Auto'],
  ['{x:g}', 'General · 1234'],
  ['{x:.0f}', 'Integer · 1234'],
  ['{x:.2f}', 'Decimal · 12.34'],
  ['{x:.2e}', 'Scientific · 1.23e+04'],
  ['{x:.1e}', 'Scientific · 1.2e+04'],
  ['{x:.3g}', '3 significant digits'],
];

const field = (key, label, type = 'number', extra = {}) => ({
  key,
  label,
  type,
  ...extra,
});
const num = (key, label, unit = '', step = 1, extra = {}) =>
  field(key, label, 'number', { unit, step, ...extra });
const dataNum = (key, label, extra = {}) => num(key, label, '', 0.1, { scientific: true, ...extra });
const color = (key, label) => field(key, label, 'color');
const choice = (key, label, options, extra = {}) => field(key, label, 'select', { options, ...extra });
const bool = (key, label, options) => field(key, label, 'boolean', options);
const text = (key, label, extra = {}) => field(key, label, 'text', extra);
const section = (key, title, fields) => ({ key, title, fields });
const geometry = [
  num('x', 'X', '%', 0.1, { factor: 100 }),
  num('y', 'Y', '%', 0.1, { factor: 100 }),
  num('w', 'Width', '%', 0.1, { factor: 100, min: 1e-8 }),
  num('h', 'Height', '%', 0.1, { factor: 100, min: 1e-8 }),
];
const offsets = [num('dx', 'Δ X', '%', 0.1, { factor: 100 }), num('dy', 'Δ Y', '%', 0.1, { factor: 100 })];
const alphaHelp = 'Inherit color opacity. Enter a number to override embedded alpha.';
const opacity = num('alpha', 'Opacity', '%', 1, {
  factor: 100,
  min: 0,
  max: 1,
  help: alphaHelp,
});
const visibility = [bool('visible', 'Show'), num('zorder', 'Z-order', '', 1)];
const arrowHeads = section('arrow-heads', 'Arrow', [
  choice('arrowStyle', 'Arrowheads', [
    ['->', 'End  →'], ['<-', 'Start  ←'], ['<->', 'Both  ↔'],
    ['-|>', 'Filled end'], ['<|-', 'Filled start'], ['<|-|>', 'Filled both'], ['-', 'None'],
  ]),
  num('headSize', 'Head size', 'pt', 1, { min: 0.1 }),
  num('curvature', 'Curve', '', 0.05, { min: -2, max: 2 }),
]);
const vectorOutput = section('vectorOutput', 'PDF · SVG · EPS', [
  bool('rasterized', 'Rasterize', {
    help: 'Rasterize this series at export dpi. Individual samples remain editable in PyFigEdit.',
  }),
]);
const mathFont = choice('mathfamily', 'Math font', [
  ['dejavusans', 'DejaVu Sans'],
  ['dejavuserif', 'DejaVu Serif'],
  ['stix', 'STIX'],
  ['stixsans', 'STIX Sans'],
  ['cm', 'Computer Modern'],
  ['custom', 'Custom rcParams'],
]);
const font = [
  num('size', 'Size', 'pt', 0.5, { min: 0.1 }),
  field('family', 'Font', 'font'),
  mathFont,
  choice('weight', 'Weight', [
    ['normal', 'Normal'],
    ['bold', 'Bold'],
    ['light', 'Light'],
    ['medium', 'Medium'],
    ['semibold', 'Semibold'],
    ['heavy', 'Heavy'],
  ]),
  choice('style', 'Style', [
    ['normal', 'Normal'],
    ['italic', 'Italic'],
    ['oblique', 'Oblique'],
  ]),
  color('color', 'Color'),
];
const cmapFields = [
  field('cmap', 'Colormap', 'colormap'),
  dataNum('vmin', 'Minimum'),
  dataNum('vmax', 'Maximum'),
];

function definitions(node) {
  const kind = node.kind;
  if (node.errorSeries && node.typeName === 'Error bars')
    return [
      section('stroke', 'Error bars', [
        errorTypes,
        color('edgecolor', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
        opacity,
      ]),
      section('appearance', 'Show', visibility),
      vectorOutput,
    ];
  if (node.errorSeries && node.typeName === 'Error cap')
    return [
      section('marker', 'Error cap', [
        choice('marker', 'Cap shape', markerOptions, { preview:'marker' }),
        color('markeredgecolor', 'Color'),
        num('markersize', 'Size', 'pt', 0.5, { min: 0 }),
        opacity,
      ]),
      section('appearance', 'Show', visibility),
      vectorOutput,
    ];
  if (['vline', 'hline'].includes(kind))
    return [
      section('guide-position', 'Anchor', [
        dataNum('value', kind === 'vline' ? 'X value' : 'Y value', {
          help: 'Panel coordinates. Source data stays intact.',
        }),
      ]),
      section('guide-style', 'Guide style', [
        color('color', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('appearance', 'Show', [opacity, ...visibility]),
    ];
  if (['vspan', 'hspan'].includes(kind))
    return [
      section('span-range', 'Band limits', [
        dataNum('start', kind === 'vspan' ? 'X start' : 'Y start'),
        dataNum('end', kind === 'vspan' ? 'X end' : 'Y end'),
      ]),
      section('fill', 'Fill', [color('facecolor', 'Color'), opacity]),
      section('stroke', 'Border', [
        color('edgecolor', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('appearance', 'Show', visibility),
    ];
  if (kind === 'pointlabel') {
    const base = definitions({ ...node, kind: 'text' });
    return [
      base[0],
      section('data-anchor', 'Linked point', [
        bool('followSample', 'Follow Y', {
          help:
            'Looks for one matching X in this series on rerun. Enter Y to unlink.\n' +
            (node.props.sampleSource || ''),
        }),
        bool('autoText', 'Auto label', {
          help: 'Use numeric coordinates. Enter text to override.',
        }),
        dataNum('dataX', 'X value'),
        dataNum('dataY', 'Y value'),
        bool('arrow', 'Arrow'),
      ]),
      arrowHeads,
      ...base.slice(1),
    ];
  }
  if (kind === 'scalebar')
    return [
      section('scale-length', 'Scale bar', [
        dataNum('length', 'Length', {
          min: Number.MIN_VALUE,
          help: 'Data units along a linear axis.',
        }),
        choice(
          'orientation',
          'Direction',
          [
            ['x', 'X axis'],
            ['y', 'Y axis'],
          ],
          { help: 'Requires a linear axis.' }
        ),
        bool('showLabel', 'Show value'),
        text('text', 'Label', {
          placeholder: '{length} µm',
          help: 'Leave blank for a number or include {length} and the correct units.',
        }),
      ]),
      section(
        'scale-anchor',
        'Panel anchor',
        geometry.slice(0, 2).map((f) => ({ ...f, space: 'panel' }))
      ),
      section('scale-offset', 'Fine position', offsets),
      section('scale-style', 'Scale bar', [
        color('color', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        ...font.filter((f) => ['size', 'family', 'weight', 'mathfamily'].includes(f.key)),
        opacity,
      ]),
      section('appearance', 'Show', visibility),
    ];
  if (kind === 'inset')
    return [
      section(
        'position',
        'Inset position & size',
        geometry.map((f) => ({
          ...f,
          space: 'panel',
          help: 'Relative to the source panel.',
        }))
      ),
      section('limits', 'Zoom region', [
        dataNum('xmin', 'X min'),
        dataNum('xmax', 'X max'),
        dataNum('ymin', 'Y min'),
        dataNum('ymax', 'Y max'),
        field('xscale', 'X scale', 'readonly'),
        field('yscale', 'Y scale', 'readonly'),
      ]),
      section('inset-link', 'Link to source', [
        bool('showBox', 'Show region'),
        bool('connectors', 'Connectors'),
        choice('linestyle', 'Connector style', dashOptions, { preview: 'line' }),
        color('color', 'Highlight'),
        num('linewidth', 'Line width', 'pt', 0.1, { min: 0 }),
      ]),
      section('inset-style', 'Panel style', [
        bool('ticks', 'Show ticks'),
        choice('xside', 'X ticks', [
          ['auto', 'Auto'],
          ['bottom', 'Bottom'],
          ['top', 'Top'],
        ]),
        choice('yside', 'Y ticks', [
          ['auto', 'Auto'],
          ['left', 'Left'],
          ['right', 'Right'],
        ]),
        num('size', 'Tick labels', 'pt', 0.5, { min: 0.1 }),
        color('facecolor', 'Background'),
      ]),
      section('appearance', 'Show', visibility),
    ];
  if (kind === 'panel')
    return [section('position', 'Position & size', geometry), section('appearance', 'Layer', visibility)];
  if (kind === 'figure')
    return [
      section('page', 'Page', [
        num('width', 'Width', 'mm', 0.5, { min: 1 }),
        num('height', 'Height', 'mm', 0.5, { min: 1 }),
        color('facecolor', 'Background'),
        field('dpi', 'Source DPI', 'readonly', { unit: 'dpi', help: 'Set the output resolution in Export.' }),
      ]),
    ];
  if (kind === 'axes')
    return [
      section('limits', 'Axis limits', [
        dataNum('xmin', 'X min'),
        dataNum('xmax', 'X max'),
        dataNum('ymin', 'Y min'),
        dataNum('ymax', 'Y max'),
        dataNum('zmin', 'Z min'),
        dataNum('zmax', 'Z max'),
        choice('xscale', 'X scale', [
          ['linear', 'Linear'],
          ['log', 'Log'],
          ['symlog', 'SymLog'],
          ...(!node.props.native3D ? [['logit', 'Logit'], ['asinh', 'Asinh']] : []),
        ]),
        choice('yscale', 'Y scale', [
          ['linear', 'Linear'],
          ['log', 'Log'],
          ['symlog', 'SymLog'],
          ...(!node.props.native3D ? [['logit', 'Logit'], ['asinh', 'Asinh']] : []),
        ]),
        choice('zscale', 'Z scale', [
          ['linear', 'Linear'],
          ['log', 'Log'],
          ['symlog', 'SymLog'],
        ]),
        field('aspect', 'Aspect', 'aspect'),
      ]),
      section('position', 'Position & size', geometry),
      section('axes-style', 'Axes', [
        bool('box3D', 'Show XYZ axes'),
        bool('grid3D', '3D grid'),
        color('facecolor', 'Background'),
        field('spines', 'Border', 'spines'),
        color('spinecolor', 'Spine color'),
        num('spinewidth', 'Spine width', 'pt', 0.1, { min: 0 }),
      ]),
      section('grid', 'Grid', [
        bool('gridX', 'X grid'),
        bool('gridY', 'Y grid'),
        color('gridcolor', 'Color'),
        num('gridalpha', 'Opacity', '%', 1, { factor: 100, min: 0, max: 1 }),
        num('gridwidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('gridstyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('appearance', 'Show', visibility),
    ];
  if (kind === 'ticks') {
    const axis = node.props?.axis || 'x';
    return [
      section('ticks-font', `${axis.toUpperCase()} tick font`, [
        num('size', 'Size', 'pt', 0.5, { min: 0.1 }),
        field('family', 'Font', 'font'),
        mathFont,
        color('color', 'Color'),
        font.find((f) => f.key === 'weight'),
        num('rotation', 'Rotation', '°', 1),
      ]),
      section('ticks-values', 'Tick values', [
        dataNum('step', 'Step', { min: 0, help: '0 for automatic spacing' }),
        text('values', 'Positions', {
          placeholder: '0, 0.5, 1',
          help: 'Comma-separated. Leave blank for automatic ticks.',
        }),
        text('labels', 'Tick labels', {
          multiline: true,
          placeholder: 'One per line',
        }),
        field('format', 'Number format', 'tickformat', {
          placeholder: '{x:.2f}',
          help: 'Changes only the format. Values and tick positions stay the same.',
        }),
        bool('minor', 'Minor ticks'),
      ]),
      section('ticks-style', 'Tick marks', [
        num('length', 'Length', 'pt', 0.5, { min: 0 }),
        num('width', 'Width', 'pt', 0.1, { min: 0 }),
        num('pad', 'Label pad', 'pt', 0.5),
        choice('direction', 'Direction', [
          ['out', 'Out'],
          ['in', 'In'],
          ['inout', 'Both'],
        ]),
        choice(
          'side',
          'Side',
          axis === 'x'
            ? [
                ['bottom', 'Bottom'],
                ['top', 'Top'],
                ['both', 'Both'],
                ['none', 'None'],
              ]
            : [
                ['left', 'Left'],
                ['right', 'Right'],
                ['both', 'Both'],
                ['none', 'None'],
              ]
        ),
      ]),
      section('ticks-offset', 'Tick label offset', [axis === 'x' ? offsets[1] : offsets[0]]),
    ];
  }
  if (textKinds.has(kind))
    return [
      section('content', 'Content', [text('text', 'Text', { multiline: true, placeholder: 'Enter text' })]),
      section('font', 'Font', font),
      section('text-position', 'Alignment & position', [
        choice('ha', 'Horizontal', [
          ['left', 'Left'],
          ['center', 'Center'],
          ['right', 'Right'],
        ]),
        choice('va', 'Vertical', [
          ['top', 'Top'],
          ['center', 'Center'],
          ['baseline', 'Baseline'],
          ['bottom', 'Bottom'],
          ['center_baseline', 'Center baseline'],
        ]),
        num('rotation', 'Rotation', '°', 1),
        ...(kind === 'note' && !node.props?.panel ? geometry.slice(0, 2) : offsets),
      ]),
      section('appearance', 'Show', [opacity, ...visibility]),
    ];
  if (kind === 'line')
    return [
      ...(node.move === 'offset' ? [section('position', 'Position', offsets)] : []),
      ...(node.typeName === 'Measurements' ? [section('errors','Uncertainty',[errorTypes])] : []),
      section('line', 'Line', [
        color('color', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('marker', 'Marker', [
        choice('marker', 'Shape', markerOptions, { preview: 'marker' }),
        num('markersize', 'Size', 'pt', 0.5, { min: 0 }),
        num('markevery', 'Every', 'points', 1, {
          min: 1,
          integer: true,
          help: 'Draw a marker every N samples. The curve and all data are retained.',
        }),
        color('markerfacecolor', 'Fill'),
        color('markeredgecolor', 'Border'),
        num('markeredgewidth', 'Border width', 'pt', 0.05, { min: 0 }),
      ]),
      section('appearance', 'Show', [text('label', 'Legend label'), opacity, ...visibility]),
      vectorOutput,
    ];
  if (kind === 'scatter')
    return [
      section('scatter', 'Points', [
        choice('marker', 'Shape', markerOptions.slice(1), {preview:'marker'}),
        color('color', 'Fill'),
        color('edgecolor', 'Border'),
        num('linewidth', 'Border width', 'pt', 0.1, {min:0}),
        num('size', 'Area', 'pt²', 1, { min: 0 }),
        opacity,
      ]),
      section('mapping', 'Color range', cmapFields),
      section('appearance', 'Show', [text('label', 'Legend label'), ...visibility]),
      vectorOutput,
    ];
  if (kind === 'image')
    return [
      section('mapping', 'Color range', cmapFields),
      section('appearance', 'Show', [
        choice('interpolation', 'Interpolation', [
          ['none', 'None'],
          ['nearest', 'Nearest'],
          ['bilinear', 'Bilinear'],
          ['bicubic', 'Bicubic'],
          ['antialiased', 'Antialiased'],
          ['lanczos', 'Lanczos'],
        ]),
        opacity,
        ...visibility,
      ]),
      vectorOutput,
    ];
  if (kind === 'patch' && own(node.props, 'surfaceMode'))
    return [
      section('surface-display','3D surface',[
        choice('surfaceMode','Display',[
          ['source','Original'],['solid','Surface'],['both','Surface + mesh'],['mesh','Mesh only'],
        ],{preview:'surface'}),
        color('facecolor','Fill'),
        ...cmapFields,
        opacity,
        choice('depthSort','Depth sort',[['average','Average'],['min','Minimum'],['max','Maximum']]),
      ]),
      section('mesh','Mesh grid',[
        color('meshColor','Grid color'),
        num('meshWidth','Grid width','pt',0.1,{min:0,max:200}),
        choice('meshStyle','Grid style',dashOptions.slice(0,4),{preview:'line'}),
      ]),
      section('appearance','Show',visibility),
      vectorOutput,
    ];
  if (kind === 'patch' && own(node.props,'levelDensity'))
    return [
      section('contour','Contours',[
        choice('levelDensity','Spacing',[['1','Original'],['2','Half spacing'],['4','Quarter spacing']],{
          preview:'contours',help:'Compute intermediate lines from the original XYZ field. Denser levels can take longer to render.',
        }),
        num('linewidth','Width','pt',0.1,{min:0}),
        opacity, ...cmapFields,
      ]),
      section('appearance','Show',visibility),
      vectorOutput,
    ];
  if (kind === 'patch' && own(node.props, 'vectorLength'))
    return [
      section('vector-shape', '3D arrows', [
        num('vectorLength', 'Length', '×', 0.05, { min: 0.000001 }),
        num('headRatio', 'Head length', '%', 1, { min: 0, max: 1, factor: 100 }),
        choice('pivot', 'Anchor', [['tail','Tail'], ['middle','Middle'], ['tip','Tip']]),
        bool('normalize', 'Equal lengths', { help: 'Normalize the displayed arrows. Source magnitudes stay intact.' }),
      ]),
      section('stroke', 'Stroke', [
        color('edgecolor', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
        opacity,
      ]),
      section('appearance', 'Show', [text('label', 'Legend label'), ...visibility]),
      vectorOutput,
    ];
  if (kind === 'bar' || kind === 'patch')
    return [
      section('mapping', 'Color range', cmapFields),
      section('fill', 'Fill', [
        color('facecolor', 'Color'),
        choice('hatch', 'Hatch', hatchOptions, {preview:'hatch'}),
        opacity,
      ]),
      section('stroke', 'Border', [
        color('edgecolor', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('appearance', 'Show', [text('label', 'Legend label'), ...visibility]),
      vectorOutput,
    ];
  if (kind === 'legend')
    return [
      section('legend', 'Legend', [
        text('labels', 'Entries', {
          multiline: true,
          placeholder: 'One per line',
        }),
        num('ncols', 'Columns', '', 1, { min: 1, integer: true }),
        choice('loc', 'Anchor', [
          ['best', 'Auto'],
          ['upper right', 'Upper right'],
          ['upper left', 'Upper left'],
          ['lower left', 'Lower left'],
          ['lower right', 'Lower right'],
          ['right', 'Right'],
          ['center left', 'Center left'],
          ['center right', 'Center right'],
          ['lower center', 'Lower center'],
          ['upper center', 'Upper center'],
          ['center', 'Center'],
        ]),
        ...offsets,
      ]),
      section('font', 'Entry font', [
        ...font,
        text('entryfamilies', 'Per entry', {
          multiline: true,
          placeholder: 'One font per label, in order. Blank lines use Entry font.',
        }),
      ]),
      section('legend-title', 'Title', [
        text('title', 'Title'),
        field('titlefamily', 'Font', 'font'),
        num('titlesize', 'Size', 'pt', 0.5, { min: 0.1 }),
      ]),
      section('legend-frame', 'Legend frame', [
        bool('frame', 'Show frame'),
        color('facecolor', 'Background'),
        color('edgecolor', 'Border'),
        num('framealpha', 'Opacity', '%', 1, { factor: 100, min: 0, max: 1 }),
      ]),
      section('appearance', 'Show', visibility),
    ];
  if (kind === 'colorbar')
    return [
      section('mapping', 'Color range', cmapFields),
      section('colorbar-label', 'Label', [
        text('label', 'Text'),
        field('family', 'Font', 'font'),
        mathFont,
        num('labelsize', 'Size', 'pt', 0.5, { min: 0.1 }),
      ]),
      section('colorbar-ticks', 'Ticks', [
        field('tickfamily', 'Font', 'font'),
        num('ticksize', 'Size', 'pt', 0.5, { min: 0.1 }),
        color('tickcolor', 'Color'),
        num('tickpad', 'Step', 'pt', 0.5),
        num('step', 'Tick spacing', '', 0.1, { min: 0, help: '0 for automatic spacing' }),
      ]),
      section('position', 'Position & size', [...geometry, field('orientation', 'Direction', 'readonly')]),
      section('appearance', 'Show', visibility),
    ];
  if (['arrow', 'segment', 'rect', 'ellipse'].includes(kind))
    return [
      ...(kind === 'arrow' ? [arrowHeads] : []),
      section(
        'position',
        'Position & size',
        geometry.map((f) =>
          ['arrow', 'segment'].includes(kind) && ['w', 'h'].includes(f.key)
            ? { ...f, min: undefined, label: f.key === 'w' ? 'Δ X' : 'Δ Y' }
            : f
        )
      ),
      section('stroke', 'Line', [
        color('color', 'Color'),
        num('linewidth', 'Width', 'pt', 0.1, { min: 0 }),
        choice('linestyle', 'Line style', dashOptions, { preview: 'line' }),
      ]),
      section('fill', 'Fill', [color('facecolor', 'Color'), opacity]),
      section('appearance', 'Show', visibility),
    ];
  return [section('appearance', 'Show', visibility)];
}

/** Intersection preserves only properties with the same meaning and units. */
export function commonSections(nodes) {
  if (!nodes.length) return [];
  const catalogs = nodes.map(
    (node) =>
      new Map(
        definitions(node)
          .flatMap((s) => s.fields)
          .map((f) => [f.key, f])
      )
  );
  return definitions(nodes[0])
    .map((s) => ({
      ...s,
      fields: s.fields
        .filter((f) =>
          nodes.every((node, index) => {
            const other = catalogs[index].get(f.key);
            return (
              own(node.props, f.key) &&
              !(f.key === 'zorder' && node.autoDepthOrder) &&
              other?.type === f.type &&
              other?.unit === f.unit &&
              other?.factor === f.factor &&
              other?.space === f.space
            );
          })
        )
        .map((f) =>
          f.type === 'select'
            ? {
                ...f,
                options: f.options.filter((option) =>
                  catalogs.every((catalog) =>
                    catalog
                      .get(f.key)
                      .options.some(
                        (other) =>
                          (Array.isArray(other) ? other[0] : other) ===
                          (Array.isArray(option) ? option[0] : option)
                      )
                  )
                ),
              }
            : f
        ),
    }))
    .filter((s) => s.fields.length);
}

export function parseNumber(value, definition) {
  if (String(value).trim() === '') return { valid: false };
  const number = Number(value) / (definition.factor || 1);
  if (!Number.isFinite(number)) return { valid: false };
  if (definition.min !== undefined && number < definition.min) return { valid: false };
  if (definition.max !== undefined && number > definition.max) return { valid: false };
  if (definition.integer && !Number.isInteger(number)) return { valid: false };
  // Round typed layout values in the visible unit, before converting mm or
  // percent to a figure fraction. Never apply this to data coordinates.
  if (normalizedGeometryKeys.has(definition.key) && !definition.scientific) {
    const displayed = Number(Number(value).toFixed(4));
    const normalized = displayed / (definition.factor || 1);
    if (displayed && !(normalized < definition.min || normalized > definition.max))
      return { valid: true, value: normalized };
  }
  return { valid: true, value: number };
}

export function relatedAxes(selectedNodes, allNodes, nodeIndex) {
  const lookup = nodeIndex ?? new Map(allNodes.map((node) => [node.id, node])),
    result = [];
  for (const selected of selectedNodes) {
    const queue = [selected],
      seen = new Set();
    while (queue.length) {
      const node = queue.shift();
      if (!node || seen.has(node.id)) continue;
      seen.add(node.id);
      if (['axes', 'inset'].includes(node.kind)) {
        if (!result.includes(node.id)) result.push(node.id);
        break;
      }
      for (const id of [node.props?.panel, node.parent, node.linkedId])
        if (id && !seen.has(id)) queue.push(lookup.get(id));
    }
  }
  return result;
}

export function normalizeColor(value) {
  const trimmed = String(value).trim();
  if (trimmed.toLowerCase() === 'none') return 'none';
  if (/^#[\da-f]{6}([\da-f]{2})?$/i.test(trimmed)) return trimmed.toLowerCase();
  if (/^#[\da-f]{3,4}$/i.test(trimmed))
    return (
      '#' +
      [...trimmed.slice(1)]
        .map((c) => c + c)
        .join('')
        .toLowerCase()
    );
  return null;
}

/** RGB-only edits retain authored alpha in Python; mirror it without quantizing edits. */
export function colorPresentation(value, source) {
  const color = normalizeColor(value),
    original = normalizeColor(source);
  // A stored Matplotlib color name (e.g. 'white') is already resolved by
  // the renderer. Keep a genuine mixed or missing value distinct.
  if (color === null && typeof value === 'string') return original;
  return color?.length === 7 && original?.length === 9 ? color + original.slice(7) : color;
}

/** Find the other marks of one series without inferring links by name alone. */
export function seriesColorGroup(node, all) {
  if (!node) return null;
  const rgb = (value) => normalizeColor(value)?.slice(0, 7);
  if (node.errorSeries && node.typeName === 'Measurements') {
    const parts = all.filter(
      (n) => n !== node && n.errorSeries === node.errorSeries && n.parent === node.parent
    );
    if (!parts.length) return null;
    const targets = parts.map((n) => ({
      id: n.id,
      fields: n.kind === 'line' ? ['color', 'markeredgecolor'] : ['edgecolor'],
    }));
    return {
      key: 'color',
      caption: parts.some((n) => n.kind === 'line')
        ? 'Match error bar and cap colors'
        : 'Match error bar colors',
      targets,
      checked: parts.every(
        (n) => rgb(n.props[n.kind === 'line' ? 'markeredgecolor' : 'edgecolor']) === rgb(node.props.color)
      ),
    };
  }
  if (node.kind !== 'bar' || !node.seriesKey) return null;
  const panels = new Map();
  for (const n of all) {
    if (n.kind !== 'bar') continue;
    if (!panels.has(n.parent)) panels.set(n.parent, []);
    panels.get(n.parent).push(n);
  }
  const local = panels.get(node.parent);
  if (!local || local.length < 2 || local.filter((n) => n.seriesKey === node.seriesKey).length !== 1)
    return null;
  const index = local.indexOf(node);
  const matching = [...panels.values()].filter(
    (rows) => rows.length === local.length && rows.every((n, i) => n.seriesKey === local[i].seriesKey)
  );
  if (index === -1 || matching.length < 2) return null;
  const peers = matching.map((rows) => rows[index]);
  const labels = new Set(peers.map((n) => n.props.label).filter(Boolean));
  if (labels.size !== 1) return null;
  const legends = all.filter((n) => n.kind === 'legend' && peers.some((p) => p.parent === n.parent));
  const shared = legends.length === 1 && peers.some((p) => p.parent === legends[0].parent && p.props.label);
  return {
    key: 'facecolor',
    caption: 'Match fill across ' + peers.length + ' panels',
    targets: peers.filter((n) => n !== node).map((n) => ({ id: n.id, fields: ['facecolor'] })),
    checked: shared && peers.every((n) => rgb(n.props.facecolor) === rgb(node.props.facecolor)),
  };
}

export function withSeriesColor(patches, id, group) {
  if (!group || !own(patches[id], group.key)) return patches;
  const result = { ...patches };
  for (const target of group.targets) {
    const change = {};
    for (const key of target.fields) change[key] = patches[id][group.key];
    result[target.id] = { ...change, ...patches[target.id] };
  }
  return result;
}

export function measurementPeers(node, all) {
  if (!node?.errorSeries || node.typeName !== 'Measurements' || !node.props.label) return [];
  const peers = all.filter(
    (n) => n.errorSeries && n.typeName === 'Measurements' && n.props.label === node.props.label
  );
  if (new Set(peers.map((n) => n.parent)).size !== peers.length) return [];
  return peers.filter((n) => n.id !== node.id);
}

function make(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== undefined) element.textContent = value;
  return element;
}
function button(className, title, iconName, value) {
  const element = make('button', className, value);
  element.type = 'button';
  if (title) {
    element.title = title;
    element.setAttribute('aria-label', title);
  }
  if (iconName) element.append(icon(iconName, 14));
  return element;
}
function same(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}
function pretty(number) {
  if (!finite(number)) return String(number ?? '');
  if (number === 0) return '0';
  if (Math.abs(number) >= 1e7 || Math.abs(number) < 1e-4)
    return number.toExponential(4).replace(/\.?0+e/, 'e');
  return String(Number(number.toFixed(4)));
}
export function formatGeometry(number) {
  if (!finite(number)) return '';
  const rounded = Number(number.toFixed(4));
  return rounded === 0 && number !== 0 ? number.toExponential(2).replace(/\.?0+e/, 'e') : String(rounded);
}
function safeColors(colors) {
  return Array.isArray(colors) ? colors.filter((c) => /^#[\da-f]{6}$/i.test(c)) : [];
}

function mapStops(value) {
  const colors = value
    .trim()
    .split(/[\s,]+/)
    .map((c) => normalizeColor(c));
  return colors.length >= 2 && colors.length <= 24 && safeColors(colors).length === colors.length
    ? colors
    : null;
}

function customMap(value) {
  if (typeof value !== 'string') return null;
  const match = /^(gradient|steps):(.+)$/.exec(value.replace(/_r$/, ''));
  const colors = match && mapStops(match[2]);
  return colors ? { kind: match[1], colors } : null;
}

function mapStrip(colors, steps = false) {
  const safe = safeColors(colors);
  if (!safe.length) return 'linear-gradient(90deg,#e8edf2,#b8c3d1)';
  const stops = steps
    ? safe.map((c, i) => c + ' ' + (100 * i) / safe.length + '% ' + (100 * (i + 1)) / safe.length + '%')
    : safe;
  return 'linear-gradient(90deg,' + stops.join(',') + ')';
}

export function createInspector(host, callbacks = {}) {
  const document = host.ownerDocument || globalThis.document;
  host.classList.add('pi-inspector');
  let state = {
    scene: null,
    selection: [],
    edits: {},
    fonts: [],
    colormaps: [],
    locked: [],
  };
  let nodes = [],
    signature = '',
    destroyed = false,
    gesture = null,
    popup = null,
    scrubCleanup = null;
  let controls = [],
    sections = [],
    objectReset,
    selectionTitle,
    selectionSubtitle,
    selectionTag,
    dirtyLabel;
  let paletteSource = null,
    paletteCache = null;
  let limitsButton, colorLimitsButton, colorGroup, matchColor, matchPanels;
  let updatePosition, positionOpen=false, positionUnit='mm';
  function related(patches) {
    const id = nodes[0]?.id;
    let result = matchColor?.checked ? withSeriesColor(patches, id, colorGroup) : patches;
    if (!matchPanels?.checked || !patches[id]) return result;
    const props = Object.fromEntries(
      Object.entries(patches[id]).filter(([k]) => ['color', 'linewidth'].includes(k))
    );
    if (!Object.keys(props).length) return result;
    result = { ...result };
    for (const peer of measurementPeers(nodes[0], state.scene.nodes)) {
      result[peer.id] = { ...props, ...result[peer.id] };
      if (matchColor?.checked && own(props, 'color')) {
        const group = seriesColorGroup(peer, state.scene.nodes);
        if (group?.checked) result = withSeriesColor(result, peer.id, group);
      }
    }
    return result;
  }
  const customFormats = new Map();
  let geometryUnit = '%';
  const linkedRatios = new Set(),
    knownPanels = new Set();
  const collapsed = new Set();
  const abort = new AbortController();
  let renderAbort = new AbortController();
  const listen = (target, event, fn, options = {}) =>
    target.addEventListener(event, fn, {
      ...options,
      signal: renderAbort.signal,
    });
  const current = (node, key) =>
    own(state.edits?.[node.id], key) ? state.edits[node.id][key] : node.props?.[key];
  const dimensionPair = (node) =>
    node.kind === 'figure' ? ['width', 'height'] : resizableKinds.has(node.kind) ? ['w', 'h'] : null;
  const pageSize = () => {
    const figure = (state.scene?.nodes || []).find((node) => node.kind === 'figure');
    if (!figure) return null;
    const width = current(figure, 'width'),
      height = current(figure, 'height');
    return finite(width) && width > 0 && finite(height) && height > 0 ? { width, height } : null;
  };
  const referenceSize = (node, definition) => {
    const page = pageSize();
    if (!page) return null;
    if (definition.space !== 'panel') return page;
    const parent = (state.scene?.nodes || []).find(
      (candidate) => candidate.id === (node.props?.panel || node.parent)
    );
    const box = parent?.box;
    return box && finite(box[2]) && box[2] > 0 && finite(box[3]) && box[3] > 0
      ? { width: page.width * box[2], height: page.height * box[3] }
      : null;
  };
  const canShowMm = (definition) =>
    !!pageSize() && nodes.every((node) => !!referenceSize(node, definition || {}));
  const displayUnit = (definition) => (geometryUnit === 'mm' && canShowMm(definition) ? 'mm' : '%');
  const fieldFactor = (node, definition) => {
    if (!normalizedGeometryKeys.has(definition.key)) return definition.factor || 1;
    if (definition.unit !== 'mm') return 100;
    const reference = referenceSize(node, definition);
    return reference
      ? horizontalGeometryKeys.has(definition.key)
        ? reference.width
        : reference.height
      : 100;
  };
  const displayValue = (node, key, value, definition) =>
    finite(value) && normalizedGeometryKeys.has(key) && definition?.unit === 'mm'
      ? (value * fieldFactor(node, definition)) / definition.factor
      : value;
  const commonDisplayValue = (key, patches) => {
    const definition = controls.find((control) => control.definition.key === key)?.definition;
    const values = nodes.map((node) =>
      displayValue(
        node,
        key,
        own(patches?.[node.id], key) ? patches[node.id][key] : presented(node, key),
        definition
      )
    );
    return values.every((value) => same(value, values[0])) ? values[0] : MIXED;
  };
  const displayDefinition = (definition) => {
    const result = { ...definition };
    if (normalizedGeometryKeys.has(definition.key)) {
      const unit = displayUnit(definition);
      Object.assign(result, {
        unit,
        factor: fieldFactor(nodes[0], { ...definition, unit }),
        step: 0.1,
        scrubScale: unit === 'mm' ? 1 : 0.2,
      });
    }
    for (const node of nodes) {
      const pair = dimensionPair(node);
      if (!pair?.includes(definition.key) || !linkedRatios.has(node.id)) continue;
      const other = pair.find((key) => key !== definition.key);
      const initial =
        gesture?.dimensions[node.id] || Object.fromEntries(pair.map((key) => [key, current(node, key)]));
      const ratio = initial[other] / initial[definition.key];
      if (!finite(ratio) || ratio <= 0) continue;
      const partner = definitions(node)
        .flatMap((section) => section.fields)
        .find((field) => field.key === other);
      if (partner?.min !== undefined) result.min = Math.max(result.min ?? -Infinity, partner.min / ratio);
      if (partner?.max !== undefined) result.max = Math.min(result.max ?? Infinity, partner.max / ratio);
    }
    return result;
  };
  const numberDisplay = (value, definition) =>
    normalizedGeometryKeys.has(definition.key) ||
    (['width', 'height'].includes(definition.key) && definition.unit === 'mm')
      ? formatGeometry(value * (definition.factor || 1))
      : pretty(value * (definition.factor || 1));
  const presented = (node, key) =>
    colorKeys.has(key) ? colorPresentation(current(node, key), node.props?.[key]) : current(node, key);
  const numericBaseline = (node, key) => {
    const value = current(node, key);
    if (value == null && alphaKeys.has(key)) {
      const source = presented(
        node,
        key === 'gridalpha'
          ? 'gridcolor'
          : key === 'framealpha'
            ? 'facecolor'
            : own(node.props, 'color')
              ? 'color'
              : 'facecolor'
      );
      return typeof source === 'string' && source.length === 9 ? parseInt(source.slice(7), 16) / 255 : 1;
    }
    return value;
  };
  const equalProperty = (node, key, a, b) =>
    colorKeys.has(key)
      ? same(colorPresentation(a, node.props?.[key]), colorPresentation(b, node.props?.[key]))
      : same(a, b);
  const valueFor = (key) => {
    if (!nodes.length) return undefined;
    const first = presented(nodes[0], key);
    if (first == null && alphaKeys.has(key) && nodes.every((node) => current(node, key) == null))
      return AUTOMATIC;
    if (first === null || first === undefined) return MIXED;
    return normalizedGeometryKeys.has(key)
      ? commonDisplayValue(key)
      : nodes.every((node) => same(first, presented(node, key)))
        ? first
        : MIXED;
  };
  const changed = (key) => nodes.some((node) => own(state.edits?.[node.id], key));
  const geometryLocked = (key) =>
    nodes.some((node) => isNodeGeometry(node, key) && (state.locked || []).includes(node.id));
  const status = (message) => callbacks.onStatus?.(message);
  function closePopup() {
    if (!popup) return;
    const { element, trigger, dispose } = popup;
    popup = null;
    dispose?.();
    if (typeof element.hidePopover === 'function' && element.matches(':popover-open')) element.hidePopover();
    element.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
    trigger.removeAttribute('aria-activedescendant');
  }

  function openPopup(element, trigger, minWidth) {
    closePopup();
    const win = document.defaultView;
    const resources = new AbortController();
    const signal = resources.signal;
    let frame = 0;
    let viewportSize = '';
    const place = () => {
      frame = 0;
      if (popup?.element !== element) return;
      const edge = 8,
        gap = 5;
      const vw = win.visualViewport?.width || win.innerWidth;
      const vh = win.visualViewport?.height || win.innerHeight;
      const size = vw + 'x' + vh;
      if (
        viewportSize &&
        size !== viewportSize &&
        trigger.isConnected &&
        !trigger.closest('[hidden],[inert]')
      ) {
        // After a resize, keep the anchor in the scrollable inspector before
        // measuring the new popover. A deliberate scroll can still dismiss it.
        trigger.scrollIntoView?.({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
      }
      viewportSize = size;
      const rect = trigger.getBoundingClientRect();
      const ox = win.visualViewport?.offsetLeft || 0,
        oy = win.visualViewport?.offsetTop || 0;
      // A panel can scroll behind the toolbar even when its anchor is inside
      // the window. Do not leave a floating list over another control.
      let clipTop = oy,
        clipBottom = oy + vh;
      for (let p = trigger.parentElement; p && p !== document.body; p = p.parentElement) {
        if (!['auto', 'scroll', 'hidden', 'clip'].includes(win.getComputedStyle(p).overflowY)) continue;
        const parent = p.getBoundingClientRect();
        if (parent.height) {
          clipTop = Math.max(clipTop, parent.top);
          clipBottom = Math.min(clipBottom, parent.bottom);
        }
      }
      if (
        !trigger.isConnected ||
        (rect.height && (rect.bottom <= clipTop || rect.top >= clipBottom)) ||
        trigger.closest('[hidden],[inert]')
      ) {
        closePopup();
        return;
      }
      const panel = host.getBoundingClientRect();
      // Match short lists to the field. Wide pickers use the sidebar as a
      // whole so they never leave a partially covered column of labels.
      const wide = minWidth > rect.width && panel.width > 0;
      const width = Math.min(vw - edge * 2, wide ? panel.width - 2 * edge : Math.max(minWidth, rect.width));
      const x = wide ? panel.left + edge : rect.left;
      const bottom = vh + oy - rect.bottom - gap - edge;
      const top = rect.top - oy - gap - edge;
      element.style.width = width + 'px';
      const full = Math.min(element.scrollHeight + 2, 360);
      const up = bottom < full && top > bottom;
      const height = Math.min(360, vh - edge * 2, Math.max(90, up ? top : bottom));
      element.style.maxHeight = height + 'px';
      const y = up ? rect.top - gap - element.offsetHeight : rect.bottom + gap;
      element.style.top = Math.max(oy + edge, Math.min(y, vh + oy - edge - element.offsetHeight)) + 'px';
      element.style.left = Math.max(ox + edge, Math.min(x, ox + vw - edge - width)) + 'px';
      element.dataset.side = up ? 'top' : 'bottom';
    };
    const refresh = (event) => {
      if (event?.target && event.target.nodeType && element.contains(event.target)) return;
      if (!frame && win.requestAnimationFrame) frame = win.requestAnimationFrame(place);
    };
    element.classList.add('pi-flyout');
    element.hidden = false;
    if (typeof element.showPopover === 'function') {
      element.setAttribute('popover', 'manual');
      element.showPopover();
    }
    trigger.setAttribute('aria-expanded', 'true');
    const observer = win.ResizeObserver ? new win.ResizeObserver(refresh) : null;
    observer?.observe(trigger);
    observer?.observe(element);
    popup = {
      element,
      trigger,
      place,
      dispose() {
        resources.abort();
        observer?.disconnect();
        if (frame) win.cancelAnimationFrame(frame);
      },
    };
    place();
    win.addEventListener('resize', refresh, { signal });
    win.visualViewport?.addEventListener('resize', refresh, { signal });
    document.addEventListener('scroll', refresh, { capture: true, passive: true, signal });
    document.addEventListener(
      'focusin',
      (event) => {
        if (event.target !== trigger && !element.contains(event.target)) closePopup();
      },
      { signal }
    );
  }

  function sample(kind, value) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const wide = kind === 'line';
    svg.setAttribute('viewBox', wide ? '0 0 54 20' : '0 0 24 20');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'pi-sample pi-sample-' + kind);
    const draw = (name, attrs) => {
      const shape = document.createElementNS(svg.namespaceURI, name);
      for (const [key, v] of Object.entries(attrs)) shape.setAttribute(key, String(v));
      svg.append(shape);
    };
    if (value === 'none' || value === 'None' || value === '__mixed') {
      const x = wide ? 27 : 12;
      if (value === '__mixed') draw('path', { d: 'M' + (x - 5) + ' 10h10' });
      else {
        draw('circle', { cx: x, cy: 10, r: 6.5 });
        draw('path', { d: 'M' + (x - 4.5) + ' 14.5l9 -9' });
      }
    } else if (kind === 'surface') {
      if (value !== 'mesh') draw('path',{d:'M1 8L12 2L23 8L12 18Z',fill:'#6b99df',stroke:'#3c6092','stroke-width':1});
      if (value==='both'||value==='mesh')
        draw('path',{d:'M1 8L12 2L23 8L12 18Z M4.7 6L15.7 14.7M8.3 4L19.3 11.3M15.7 4L4.7 11.3M19.3 6L8.3 14.7','stroke-width':1});
      if(value==='source') draw('path',{d:'M1 8L12 11L23 8M12 2V18','stroke-width':1});
    } else if (kind==='contours') {
      for(let i=0;i<Number(value)+1;i++) draw('ellipse',{cx:12,cy:10,rx:10-i*2,ry:8-i*1.6,'stroke-width':1});
    } else if (kind === 'hatch') {
      draw('rect',{x:1,y:2,width:22,height:16,rx:1,'stroke-width':0.8});
      for (let i = -16; i <= 22; i += value.length > 1 ? 4 : 7) {
        const x = Math.max(0,i), y = Math.min(i+16,22);
        if (value.includes('/') || value === 'x') draw('path',{d:`M${x+1} ${18-x+i}L${y+1} ${18-y+i}`, 'stroke-width':1});
        if (value.includes('\\') || value === 'x') draw('path',{d:`M${x+1} ${2+x-i}L${y+1} ${2+y-i}`, 'stroke-width':1});
      }
      for (let x=5;x<23;x+=6) if (['|','+'].includes(value)) draw('path',{d:`M${x} 2v16`,'stroke-width':1});
      for (let y=5;y<18;y+=5) if (['-','+'].includes(value)) draw('path',{d:`M1 ${y}h22`,'stroke-width':1});
      if (['.','..','o','O','*'].includes(value))
        for(let x=5;x<22;x+=value==='..'?4:7) for(let y=6;y<18;y+=value==='..'?4:8) {
          if (value==='*') draw('path',{d:`M${x-2} ${y}h4m-2 -2v4m-2 -4l4 4m0 -4l-4 4`, 'stroke-width':0.85});
          else draw('circle',{cx:x,cy:y,r:value==='O'?2.6:value==='o'?1.7:0.8,fill:value.includes('.')?'currentColor':'none','stroke-width':0.8});
        }
    } else if (kind === 'error') {
      if (value === 'band') {
        draw('path',{d:'M1 8L12 3L23 5V13L12 11L1 17Z',fill:'currentColor',opacity:0.24});
        draw('path',{d:'M1 13L12 7L23 9'});
      } else if(value === 'hidden') draw('path',{d:'M4 16L20 4'});
      else {
        draw('path',{d:'M12 3V17'});
        if (['source','caps'].includes(value)) draw('path',{d:'M6 3H18M6 17H18'});
        if (value==='dots') for (const cy of [3,17]) draw('circle',{cx:12,cy,r:2,fill:'currentColor'});
        if (value==='triangles') draw('path',{d:'M9 6L12 2L15 6ZM9 14L12 18L15 14Z',fill:'currentColor'});
      }
    } else if (wide) {
      const dash = { '--': '8 5', '-.': '9 4 2 4', ':': '1 5' }[value];
      draw('line', {
        x1: 2,
        y1: 10,
        x2: 52,
        y2: 10,
        'stroke-width': 2.1,
        'stroke-linecap': value === ':' ? 'round' : 'butt',
        ...(dash ? { 'stroke-dasharray': dash } : {}),
      });
    } else if (value === 'o' || value === '.') {
      draw('circle', {
        cx: 12,
        cy: 10,
        r: value === '.' ? 2.2 : 6,
        fill: value === '.' ? 'currentColor' : 'none',
      });
    } else {
      const paths = {
        s: 'M6 4H18V16H6Z',
        '^': 'M12 3L19 16H5Z',
        v: 'M5 4H19L12 17Z',
        '<': 'M5 10L18 3V17Z',
        '>': 'M19 10L6 3V17Z',
        D: 'M12 2L20 10L12 18L4 10Z',
        d: 'M12 2L17 10L12 18L7 10Z',
        '+': 'M5 10H19M12 3V17',
        x: 'M6 4L18 16M18 4L6 16',
        '*': 'M12 2L14.4 7.4L20 8L15.8 12L17 18L12 15L7 18L8.2 12L4 8L9.6 7.4Z',
        p: 'M12 3L19 8L16.5 16H7.5L5 8Z',
        h: 'M8 4H16L20 10L16 16H8L4 10Z',
        '|': 'M12 2V18',
        _: 'M4 10H20',
      };
      if (paths[value]) draw('path', { d: paths[value] });
    }
    return svg;
  }

  function attachChooser(wrapper, select, kind) {
    const label = select.getAttribute('aria-label');
    const fonts = kind === 'font';
    const trigger = button('pi-choice' + (fonts ? ' pi-font-trigger' : ''), label);
    const list = make(
      'div',
      'pi-choice-list' + (kind === 'marker' ? ' pi-marker-list' : kind === 'line' ? ' pi-stroke-list' : '')
    );
    const caption = make('span', 'pi-choice-caption');
    list.hidden = true;
    list.id = 'pi-options-' + Math.random().toString(36).slice(2);
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', label);
    trigger.setAttribute('role', 'combobox');
    trigger.setAttribute('aria-controls', list.id);
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-autocomplete', 'none');
    select.hidden = true;
    select.setAttribute('aria-hidden', 'true');
    select.removeAttribute('aria-label');
    wrapper.append(trigger, list);
    let items = [],
      active = -1,
      typed = '',
      last = 0;
    function sync() {
      const option = select.selectedOptions[0];
      const text = option?.textContent || '';
      trigger.title = fonts ? 'Browse all fonts' : label + ' · ' + text;
      trigger.replaceChildren();
      if (!fonts) {
        if (kind) trigger.append(sample(kind, select.value));
        caption.textContent = text;
        trigger.append(caption);
      }
      trigger.append(icon('chevron-down', 13));
    }
    function highlight(n) {
      if (!items.length) return;
      items[active]?.classList.remove('is-highlighted');
      active = (n + items.length) % items.length;
      const item = items[active];
      item.classList.add('is-highlighted');
      trigger.setAttribute('aria-activedescendant', item.id);
      const top = item.offsetTop,
        bottom = top + item.offsetHeight;
      if (top < list.scrollTop) list.scrollTop = top;
      else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
    }
    function choose(index) {
      const item = items[index];
      if (!item) return;
      closePopup();
      trigger.focus({ preventScroll: true });
      select.value = item.dataset.value;
      select.dispatchEvent(new win.Event('change', { bubbles: true }));
      sync();
    }
    const win = document.defaultView;
    function open() {
      finish();
      list.replaceChildren();
      active = -1;
      typed = '';
      const current = fonts ? wrapper.querySelector('input')?.value : select.value;
      items = Array.from(select.options)
        .filter((o) => !o.disabled && (!fonts || o.value))
        .map((o, i) => {
          const item = make('div', 'pi-choice-item');
          item.id = list.id + '-' + i;
          item.dataset.value = o.value;
          item.setAttribute('role', 'option');
          item.setAttribute('aria-selected', String(current === o.value));
          if (kind && !fonts) item.append(sample(kind, o.value));
          const name = make('span', '', o.textContent);
          if (fonts) name.style.fontFamily = JSON.stringify(o.value) + ',sans-serif';
          item.append(name);
          if (current === o.value) item.append(icon('check', 14));
          list.append(item);
          return item;
        });
      const longNames = items.some((item) => item.textContent.length > 18);
      openPopup(list, trigger, fonts || kind === 'marker' || longNames ? 254 : 0);
      highlight(
        Math.max(
          0,
          items.findIndex((item) => item.dataset.value === current)
        )
      );
    }
    listen(trigger, 'click', () => (popup?.element === list ? closePopup() : open()));
    listen(list, 'mousedown', (event) => {
      if (event.target.closest('.pi-choice-item')) event.preventDefault();
    });
    listen(list, 'click', (event) => choose(items.indexOf(event.target.closest('.pi-choice-item'))));
    listen(trigger, 'keydown', (event) => {
      const key = event.key;
      const shown = popup?.element === list;
      if (key === 'Tab') {
        if (shown) closePopup();
        return;
      }
      if (key === 'Escape' && !shown) return;
      event.stopPropagation();
      if (key === 'Escape') {
        event.preventDefault();
        closePopup();
        return;
      }
      if (key === 'Enter' || key === ' ') {
        event.preventDefault();
        if (shown) choose(active);
        else open();
        return;
      }
      const cols = kind === 'marker' && items.length > 1 && items[1].offsetTop === items[0].offsetTop ? 2 : 1;
      const next = { ArrowDown: active + cols, ArrowUp: active - cols, Home: 0, End: items.length - 1 };
      if (cols === 2) {
        next.ArrowRight = active + 1;
        next.ArrowLeft = active - 1;
      }
      if (own(next, key)) {
        event.preventDefault();
        if (!shown) open();
        if (shown) highlight(next[key]);
        else if (key === 'Home' || key === 'End') highlight(key === 'Home' ? 0 : items.length - 1);
      } else if (key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        if (!shown) open();
        typed = (Date.now() - last > 700 ? '' : typed) + key.toLowerCase();
        last = Date.now();
        const index = items.findIndex((item) => item.textContent.toLowerCase().startsWith(typed));
        if (index >= 0) highlight(index);
      }
    });
    sync();
    return { trigger, sync };
  }
  function begin(key, input, kind = 'input') {
    if (gesture && (gesture.key !== key || gesture.input !== input)) finish();
    if (!gesture)
      gesture = {
        key,
        input,
        kind,
        initial: Object.fromEntries(nodes.map((node) => [node.id, current(node, key)])),
        dimensions: Object.fromEntries(
          nodes.map((node) => [
            node.id,
            Object.fromEntries((dimensionPair(node) || []).map((key) => [key, current(node, key)])),
          ])
        ),
        explicitColors: Object.fromEntries(nodes.map((node) => [node.id, state.edits?.[node.id]?.[key]])),
        patches: null,
        changed: false,
      };
    return gesture;
  }
  function gestureInitial(active, node, key) {
    return key === active.key ? active.initial[node.id] : active.dimensions[node.id]?.[key];
  }
  function gesturePatches(active, patches) {
    for (const node of nodes) {
      const pair = dimensionPair(node),
        attrs = patches[node.id];
      if (!attrs || !pair || !linkedRatios.has(node.id) || !pair.includes(active.key)) continue;
      const [width, height] = pair,
        initial = active.dimensions[node.id];
      if (!finite(initial[width]) || !finite(initial[height]) || initial[width] <= 0 || initial[height] <= 0)
        continue;
      const other = active.key === width ? height : width;
      const next = attrs[active.key];
      attrs[other] =
        next === initial[active.key] ? initial[other] : (next * initial[other]) / initial[active.key];
    }
    active.patches = patches;
    active.changed = nodes.some((node) =>
      Object.entries(patches[node.id] || {}).some(
        ([key, value]) => !equalProperty(node, key, gestureInitial(active, node, key), value)
      )
    );
    // Keep the paired dimension current while the backend previews the figure.
    for (const control of controls) {
      const key = control.definition.key;
      if (key === active.key || !nodes.some((node) => own(patches[node.id], key))) continue;
      control.update(commonDisplayValue(key, patches));
    }
    callbacks.onPreview?.(related(patches));
  }
  function preview(key, value, input) {
    if (geometryLocked(key)) return;
    const active = begin(key, input);
    const definition = controls.find((control) => control.definition.key === key)?.definition;
    const patches = Object.fromEntries(
      nodes.map((node) => {
        const previous = normalizeColor(active.explicitColors[node.id]);
        // Preserve an alpha explicitly entered in this session. Source RGBA stays
        // RGB-only on the wire so Python retains the full original float alpha.
        const next =
          colorKeys.has(key) && value?.length === 7 && previous?.length === 9
            ? value + previous.slice(7)
            : normalizedGeometryKeys.has(key) && definition?.unit === 'mm'
              ? (value * definition.factor) / fieldFactor(node, definition)
              : value;
        return [node.id, { [key]: next }];
      })
    );
    gesturePatches(active, patches);
  }
  function finish() {
    if (!gesture) return;
    const active = gesture;
    gesture = null;
    active.input?.classList.remove('pi-invalid');
    const final = {};
    for (const [id, attrs] of Object.entries(active.patches || {})) {
      const node = nodes.find((node) => node.id === id);
      if (!node) continue;
      const delta = Object.fromEntries(
        Object.entries(attrs).filter(
          ([key, value]) => !equalProperty(node, key, gestureInitial(active, node, key), value)
        )
      );
      if (Object.keys(delta).length) final[id] = delta;
    }
    if (active.changed && Object.keys(final).length)
      callbacks.onCommit?.(
        related(final),
        `${active.label || controls.find((c) => c.definition.key === active.key)?.definition.label || 'Properties'} changed`
      );
    else callbacks.onCancel?.();
    sync();
  }
  function cancel() {
    if (!gesture) return;
    const cleanup = scrubCleanup;
    scrubCleanup = null;
    cleanup?.();
    gesture.input?.classList.remove('pi-invalid');
    gesture = null;
    callbacks.onCancel?.();
    sync(true);
  }
  function immediate(definition, value) {
    finish();
    const key = definition.key;
    if (['meshColor','meshWidth','meshStyle'].includes(key) && nodes.some(n => current(n,'surfaceMode') === 'solid')) {
      callbacks.onCommit?.(Object.fromEntries(nodes.map(n => [n.id,{
        [key]:value, ...(current(n,'surfaceMode') === 'solid' ? {surfaceMode:'both'} : {}),
      }])), 'Change mesh');
      return;
    }
    if (key === 'surfaceMode' && value==='source') {
      callbacks.onCommit?.(Object.fromEntries(nodes.map(n=>[n.id,{
        surfaceMode:null,meshColor:null,meshWidth:null,meshStyle:null,depthSort:null,
      }])), 'Restore surface');
      return;
    }
    if (key === 'errorStyle') {
      const patches = {};
      for (const n of nodes) {
        const bars = n.typeName === 'Measurements' ? state.scene.nodes.filter(
          other => other.parent === n.parent && other.errorSeries === n.errorSeries && other.typeName === 'Error bars'
        ) : [n];
        for (const bar of bars) patches[bar.id] = {errorStyle:value === 'source' ? null : value};
      }
      callbacks.onCommit?.(patches, 'Change error type');
      return;
    }
    if (nodes.every((node) => same(current(node, key), value))) return;
    const patches = Object.fromEntries(
      nodes.filter((node) => !same(current(node, key), value)).map((node) => [node.id, { [key]: value }])
    );
    // The inspector has one grid style. Carry it over when the second
    // direction is enabled, even if Matplotlib initialized it differently.
    if (value === true && (key === 'gridX' || key === 'gridY')) {
      const other = key === 'gridX' ? 'gridY' : 'gridX';
      for (const node of nodes) {
        if (!patches[node.id] || !current(node, other)) continue;
        for (const prop of ['gridcolor', 'gridwidth', 'gridstyle', 'gridalpha']) {
          const style = current(node, prop);
          if (style != null) patches[node.id][prop] = style;
        }
      }
    }
    callbacks.onCommit?.(related(patches), `Change ${definition.label}`);
  }
  function resetFields(fields) {
    cancel();
    const patches = {};
    for (const node of nodes) {
      const attrs = {};
      for (const f of fields)
        if (f.type !== 'readonly' && !geometryLocked(f.key) && own(state.edits?.[node.id], f.key))
          attrs[f.key] = null;
      if (Object.keys(attrs).length) patches[node.id] = attrs;
    }
    if (Object.keys(patches).length) callbacks.onCommit?.(related(patches), 'Reset section');
  }
  function resetObjects() {
    cancel();
    const existing = nodes.filter((node) => !node.id.startsWith('new:') || node.authored);
    if (!existing.length) return;
    if (
      matchColor?.checked ||
      matchPanels?.checked ||
      existing.some((node) => (state.locked || []).includes(node.id))
    ) {
      const patches = {};
      for (const node of existing) {
        const locked = (state.locked || []).includes(node.id);
        const attrs = Object.fromEntries(
          Object.keys(state.edits?.[node.id] || {})
            .filter((key) => key !== 'kind' && !(locked && isNodeGeometry(node, key)))
            .map((key) => [key, null])
        );
        if (Object.keys(attrs).length) patches[node.id] = attrs;
      }
      if (Object.keys(patches).length) callbacks.onCommit?.(related(patches), 'Reset style');
    } else callbacks.onReset?.(existing.map((node) => node.id));
  }
  function validValue(input, definition) {
    if (definition.type === 'number') return parseNumber(input.value, definition);
    if (definition.type === 'color') {
      const value = normalizeColor(input.value);
      return { valid: value !== null, value };
    }
    if (definition.type === 'aspect') {
      const value = input.value.trim();
      if (['auto', 'equal'].includes(value)) return { valid: true, value };
      const number = Number(value);
      return {
        valid: value !== '' && Number.isFinite(number) && number > 0,
        value: number,
      };
    }
    if (definition.key === 'values') {
      const value = input.value.trim();
      if (value && !value.split(',').every((v) => v.trim() !== '' && Number.isFinite(Number(v))))
        return { valid: false };
      return { valid: true, value };
    }
    return { valid: true, value: input.value };
  }
  function bindField(input, definition) {
    if (definition.scientific)
      listen(input, 'focus', () => {
        if (
          input.dataset.exact &&
          !gesture &&
          input.value === input.dataset.rounded &&
          input.value !== input.dataset.exact
        ) {
          // Replacing the rounded value collapses an existing selection in Chromium.
          // Keep replacement typing (including paste and negative values) atomic.
          input.value = input.dataset.exact;
          input.select();
        }
      });
    listen(input, 'input', () => {
      const parsed = validValue(input, definition);
      input.classList.toggle('pi-invalid', !parsed.valid);
      input.setAttribute('aria-invalid', String(!parsed.valid));
      if (parsed.valid) {
        input.closest('.pi-value-field')?.classList.remove('pi-automatic');
        preview(definition.key, parsed.value, input);
      }
    });
    listen(input, 'change', () => {
      const parsed = validValue(input, definition);
      if (!parsed.valid) {
        cancel();
        status('Enter a value within the allowed range.');
        return;
      }
      if (gesture?.input === input) finish();
    });
    listen(input, 'blur', () => {
      if (definition.scientific && input.dataset.exact === input.value && !gesture) {
        input.value = input.dataset.rounded;
        return;
      }
      const parsed = validValue(input, definition);
      if (!parsed.valid) {
        cancel();
        sync(true);
        return;
      }
      if (gesture?.input === input) finish();
    });
    listen(input, 'keydown', (event) => {
      event.stopPropagation();
      if (
        definition.type === 'number' &&
        nodes.some((node) => isNodeGeometry(node, definition.key)) &&
        ['ArrowUp', 'ArrowDown'].includes(event.key) &&
        !geometryLocked(definition.key)
      ) {
        event.preventDefault();
        const active = begin(definition.key, input),
          direction = event.key === 'ArrowUp' ? 1 : -1;
        const step =
          ((definition.step || 1) / (definition.factor || 1)) *
          (event.shiftKey ? 10 : event.altKey ? 0.1 : 1);
        const patches = Object.fromEntries(
          nodes.map((node) => {
            let value =
              (active.patches?.[node.id]?.[definition.key] ?? numericBaseline(node, definition.key)) +
              direction *
                step *
                (normalizedGeometryKeys.has(definition.key)
                  ? definition.factor / fieldFactor(node, definition)
                  : 1);
            if (definition.min !== undefined) value = Math.max(definition.min, value);
            if (definition.max !== undefined) value = Math.min(definition.max, value);
            return [node.id, { [definition.key]: value }];
          })
        );
        gesturePatches(active, patches);
        const common = commonDisplayValue(definition.key, patches);
        input.value = common === MIXED ? '' : numberDisplay(common, definition);
        input.placeholder = input.value === '' ? 'Mixed' : '';
      }
      if (
        definition.type === 'number' &&
        alphaKeys.has(definition.key) &&
        input.value === '' &&
        ['ArrowUp', 'ArrowDown'].includes(event.key)
      ) {
        event.preventDefault();
        const direction = event.key === 'ArrowUp' ? 1 : -1;
        const value = Math.min(
          1,
          Math.max(
            0,
            numericBaseline(nodes[0], definition.key) +
              (direction * (definition.step || 1)) / (definition.factor || 1)
          )
        );
        input.value = pretty(value * (definition.factor || 1));
        input.closest('.pi-value-field')?.classList.remove('pi-automatic');
        preview(definition.key, value, input);
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        cancel();
        input.blur();
      }
      if (event.key === 'Enter' && (input.tagName !== 'TEXTAREA' || event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        if (validValue(input, definition).valid) {
          finish();
          input.blur();
        } else status('Check the value.');
      }
    });
    // A focused numeric field must never change as the inspector is scrolled.
    listen(
      input,
      'wheel',
      (event) => {
        if (input.type === 'number' && document.activeElement === input) event.preventDefault();
      },
      { passive: false }
    );
  }
  function attachScrubber(label, input, definition) {
    label.classList.add('pi-scrubbable');
    // Native <label> activation focuses the linked input after pointerup.
    // A finished scrub is a canvas undo step, so suppress that extra click.
    listen(label, 'click', (event) => event.preventDefault());
    label.title = `${definition.help || (alphaKeys.has(definition.key) ? alphaHelp : '')}${definition.help || alphaKeys.has(definition.key) ? '\n' : ''}${definition.label} · Drag to adjust · Shift coarse · Alt fine`;
    let drag = null;
    const cleanup = () => {
      const previous = drag;
      drag = null;
      host.classList.remove('pi-scrubbing');
      document.body.classList.remove('pi-scrubbing-cursor');
      if (previous && label.hasPointerCapture(previous.pointerId))
        label.releasePointerCapture(previous.pointerId);
    };
    listen(label, 'pointerdown', (event) => {
      if (event.button !== 0 || event.target.closest('button')) return;
      if (geometryLocked(definition.key)) return;
      event.preventDefault();
      finish();
      const initial = Object.fromEntries(
        nodes.map((node) => [node.id, numericBaseline(node, definition.key)])
      );
      if (!nodes.every((node) => finite(initial[node.id]))) return;
      drag = {
        startX: event.clientX,
        lastX: event.clientX,
        initial,
        started: false,
        pointerId: event.pointerId,
      };
      scrubCleanup = cleanup;
      label.setPointerCapture(event.pointerId);
    });
    listen(label, 'pointermove', (event) => {
      if (!drag) return;
      const distance = event.clientX - drag.startX;
      if (!drag.started && Math.abs(distance) < 3) return;
      if (!drag.started) {
        drag.started = true;
        begin(definition.key, input, 'scrub');
        host.classList.add('pi-scrubbing');
        document.body.classList.add('pi-scrubbing-cursor');
      }
      const multiplier = event.shiftKey ? 10 : event.altKey ? 0.1 : 1;
      const step = (definition.step || 1) / (definition.factor || 1);
      const delta = distance * step * (definition.scrubScale ?? 0.2) * multiplier;
      const patches = {};
      for (const node of nodes) {
        let next =
          drag.initial[node.id] +
          delta *
            (normalizedGeometryKeys.has(definition.key)
              ? definition.factor / fieldFactor(node, definition)
              : 1);
        if (definition.integer) next = Math.round(next);
        if (definition.min !== undefined) next = Math.max(definition.min, next);
        if (definition.max !== undefined) next = Math.min(definition.max, next);
        if (!definition.scientific && !nodes.some((node) => isNodeGeometry(node, definition.key)))
          next = Number(next.toPrecision(12));
        patches[node.id] = { [definition.key]: next };
      }
      gesturePatches(gesture, patches);
      const common = commonDisplayValue(definition.key, patches);
      input.value = common === MIXED ? '' : numberDisplay(common, definition);
      input.placeholder = common === MIXED ? 'Mixed' : '';
    });
    const end = (event) => {
      if (!drag) return;
      const wasStarted = drag.started;
      scrubCleanup = null;
      cleanup();
      if (event.type === 'pointercancel') cancel();
      else if (wasStarted) {
        finish();
        input.blur();
      } else {
        input.focus();
        input.select();
      }
    };
    listen(label, 'pointerup', end);
    listen(label, 'pointercancel', end);
  }
  function configureNumber(input, definition) {
    input.inputMode = 'decimal';
    input.step = definition.step || 'any';
    if (definition.min !== undefined) input.min = definition.min * (definition.factor || 1);
    else input.removeAttribute('min');
    if (definition.max !== undefined) input.max = definition.max * (definition.factor || 1);
    else input.removeAttribute('max');
    input.setAttribute('aria-label', definition.label + (definition.unit ? ` (${definition.unit})` : ''));
  }
  function makeInput(definition) {
    const input = make(definition.multiline ? 'textarea' : 'input', 'pi-input');
    if (!definition.multiline) input.type = definition.type === 'number' ? 'number' : 'text';
    if (definition.type === 'number') {
      configureNumber(input, definition);
    }
    if (definition.multiline) {
      input.rows = 3;
      input.spellcheck = false;
    }
    if (definition.placeholder) input.placeholder = definition.placeholder;
    input.autocomplete = 'off';
    input.setAttribute('aria-label', definition.label + (definition.unit ? ` (${definition.unit})` : ''));
    bindField(input, definition);
    return input;
  }
  function updateInput(input, definition, value, force = false) {
    if (!force && (document.activeElement === input || gesture?.input === input)) return;
    input.classList.remove('pi-invalid');
    input.removeAttribute('aria-invalid');
    input.classList.toggle('pi-mixed', value === MIXED);
    input.placeholder =
      value === AUTOMATIC ? 'Inherit' : value === MIXED ? 'Mixed' : definition.placeholder || '';
    if (alphaKeys.has(definition.key)) input.title = alphaHelp;
    const display =
      value === MIXED || value === AUTOMATIC
        ? ''
        : definition.type === 'number'
          ? numberDisplay(value, definition)
          : String(value ?? '');
    if (definition.scientific) {
      input.dataset.exact = finite(value) ? String(value) : '';
      input.dataset.rounded = display;
      input.title = input.dataset.exact === display ? '' : input.dataset.exact;
    }
    if (input.value !== display) input.value = display;
  }
  function palette() {
    if (paletteCache && paletteSource === state.colormaps) return paletteCache;
    const result = new Map(Object.entries(paletteFallback));
    for (const entry of state.colormaps || []) {
      if (typeof entry === 'string') {
        if (!entry.endsWith('_r') && !result.has(entry)) result.set(entry, []);
      } else if (entry && typeof entry.name === 'string') result.set(entry.name, safeColors(entry.colors));
    }
    paletteSource = state.colormaps;
    paletteCache = result;
    return result;
  }
  function gradient(name) {
    if (typeof name !== 'string') return 'linear-gradient(90deg,#e8edf2,#b8c3d1)';
    const maps = palette(),
      reversed = name.endsWith('_r'),
      base = reversed ? name.slice(0, -2) : name;
    const custom = customMap(name);
    let colors = custom?.colors || maps.get(name) || maps.get(base) || [];
    if (!custom && !colors.length) {
      const owner = nodes.find((node) => node.props.cmap?.replace(/_r$/, '') === base && node.mapSample);
      if (owner) {
        colors = safeColors(owner.mapSample);
        if (owner.props.cmap.endsWith('_r')) colors.reverse();
      }
    }
    if (reversed && !maps.has(name)) colors = [...colors].reverse();
    return mapStrip(colors, custom?.kind === 'steps');
  }
  function makeColormap(definition, row) {
    const wrapper = make('div', 'pi-colormap');
    const trigger = button('pi-cmap-trigger', 'Choose colormap');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-haspopup', 'dialog');
    const strip = make('span', 'pi-gradient'),
      name = make('span', 'pi-cmap-name');
    trigger.append(strip, name, icon('chevron-down', 12));
    const popover = make('div', 'pi-cmap-popover');
    popover.hidden = true;
    popover.setAttribute('role', 'dialog');
    popover.setAttribute('aria-label', 'Colormap settings');
    const search = make('input', 'pi-input pi-cmap-search');
    search.type = 'search';
    search.placeholder = 'Find colormap';
    search.setAttribute('aria-label', 'Find colormap');
    const list = make('div', 'pi-cmap-list');
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Colormap');
    const tabs = make('div', 'pi-map-tabs');
    const builtIn = button('', 'Built-in maps', undefined, 'Matplotlib');
    const editMap = button('', 'Custom colormap', undefined, 'Create');
    tabs.append(builtIn, editMap);
    const custom = make('div', 'pi-map-editor');
    const sample = make('div', 'pi-map-preview');
    const swatches = make('div', 'pi-map-swatches');
    const stops = make('textarea', 'pi-input pi-map-stops');
    stops.setAttribute('aria-label', 'Colormap colors');
    stops.placeholder = '#2255aa, #ffffff, #bb4422';
    stops.rows = 2;
    stops.spellcheck = false;
    const hint = make('div', 'pi-map-hint');
    const actions = make('div', 'pi-map-actions');
    const kind = make('select', 'pi-input');
    kind.setAttribute('aria-label', 'Map type');
    for (const [id, text] of [
      ['gradient', 'Continuous'],
      ['steps', 'Discrete'],
    ]) {
      const item = make('option', '', text);
      item.value = id;
      kind.append(item);
    }
    const apply = button('btn primary', 'Apply custom map', undefined, 'Apply');
    actions.append(kind, apply);
    custom.append(sample, swatches, stops, hint, actions);
    popover.append(tabs, search, list, custom);
    const reverseLabel = make('label', 'pi-reverse'),
      reverse = make('input');
    reverse.type = 'checkbox';
    reverseLabel.append(reverse, make('span', '', 'Reverse'));
    const refreshStops = (recreate = true) => {
      const colors = mapStops(stops.value);
      const discrete = kind.value === 'steps';
      const bins = nodes.find((n) => n.mapBins && n.mapBins !== colors?.length)?.mapBins;
      apply.disabled = !colors || Boolean(discrete && bins);
      hint.textContent = !colors
        ? 'Enter 2–24 HEX colors.'
        : discrete && bins
          ? 'This range needs ' + bins + 'colors.'
          : 'Click colors or edit the HEX list.';
      hint.classList.toggle('invalid', apply.disabled);
      sample.style.background = mapStrip(
        colors && reverse.checked ? [...colors].reverse() : colors,
        discrete
      );
      if (!recreate) return;
      swatches.replaceChildren();
      for (const [i, c] of (colors || []).entries()) {
        const picker = make('input');
        picker.type = 'color';
        picker.value = c;
        picker.dataset.index = i;
        picker.title = c;
        picker.setAttribute('aria-label', 'Map color ' + (i + 1));
        swatches.append(picker);
      }
    };
    listen(stops, 'input', () => refreshStops());
    listen(kind, 'change', () => refreshStops(false));
    listen(swatches, 'input', (event) => {
      const colors = mapStops(stops.value);
      if (!colors || !event.target.matches('input[type=color]')) return;
      colors[Number(event.target.dataset.index)] = event.target.value;
      event.target.title = event.target.value;
      stops.value = colors.join(', ');
      refreshStops(false);
    });
    listen(apply, 'click', () => {
      const colors = mapStops(stops.value);
      if (!colors || apply.disabled) return;
      immediate(definition, kind.value + ':' + colors.join(',') + (reverse.checked ? '_r' : ''));
      closePopup();
      trigger.focus();
    });
    const showTab = (editing) => {
      search.hidden = list.hidden = editing;
      custom.hidden = !editing;
      builtIn.setAttribute('aria-pressed', String(!editing));
      editMap.setAttribute('aria-pressed', String(editing));
      if (editing) refreshStops();
      else search.focus({ preventScroll: true });
      if (popup?.element === popover) popup.place();
    };
    listen(editMap, 'click', () => showTab(true));
    listen(builtIn, 'click', () => showTab(false));
    const build = () => {
      list.replaceChildren();
      const query = search.value.toLowerCase().trim(),
        selected = valueFor('cmap');
      const currentBase = typeof selected === 'string' ? selected.replace(/_r$/, '') : '';
      const entries = [...palette().keys()].filter(
        (n) => !n.endsWith('_r') && n.toLowerCase().includes(query)
      );
      if (
        currentBase &&
        !customMap(currentBase) &&
        !palette().has(currentBase) &&
        currentBase.toLowerCase().includes(query)
      )
        entries.unshift(currentBase);
      if (!entries.length) {
        list.append(make('div', 'pi-cmap-empty', 'No matching colormap.'));
        return;
      }
      for (const entry of entries) {
        const item = button('pi-cmap-option', entry);
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', String(entry === currentBase));
        item.dataset.cmap = entry;
        const sample = make('span', 'pi-gradient');
        sample.style.background = gradient(entry + (reverse.checked ? '_r' : ''));
        item.append(sample, make('span', '', entry));
        if (entry === currentBase) item.append(icon('check', 12));
        list.append(item);
      }
    };
    listen(trigger, 'click', () => {
      if (popup?.element === popover) {
        closePopup();
        return;
      }
      finish();
      closePopup();
      openPopup(popover, trigger, 274);
      search.value = '';
      const selected = customMap(valueFor('cmap'));
      kind.value = selected?.kind || 'gradient';
      stops.value = (selected?.colors || ['#244c99', '#f7f7f4', '#c63e38']).join(', ');
      build();
      showTab(Boolean(selected));
    });
    listen(search, 'input', build);
    listen(list, 'click', (event) => {
      const item = event.target.closest('button[data-cmap]');
      if (!item || !list.contains(item)) return;
      immediate(definition, item.dataset.cmap + (reverse.checked ? '_r' : ''));
      closePopup();
      trigger.focus();
    });
    listen(popover, 'keydown', (event) => {
      event.stopPropagation();
      if (event.key === 'Escape') {
        event.preventDefault();
        closePopup();
        trigger.focus();
      }
      if (!list.hidden && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
        event.preventDefault();
        const items = [...list.querySelectorAll('button')];
        const at = items.indexOf(document.activeElement);
        const next = event.key === 'ArrowDown' ? at + 1 : at <= 0 ? items.length - 1 : at - 1;
        items[next % items.length]?.focus();
      }
    });
    listen(reverse, 'change', () => {
      const selected = valueFor('cmap');
      if (typeof selected === 'string')
        immediate(definition, selected.replace(/_r$/, '') + (reverse.checked ? '_r' : ''));
      if (!popover.hidden) build();
    });
    wrapper.append(trigger, reverseLabel, popover);
    row.append(wrapper);
    return {
      update(value) {
        const own = customMap(value);
        name.textContent = own
          ? (own.kind === 'steps' ? 'Discrete' : 'Continuous') + ' · ' + own.colors.length + 'colors'
          : value === MIXED
            ? 'Mixed maps'
            : String(value || 'viridis');
        strip.style.background = gradient(value);
        reverse.checked = typeof value === 'string' && value.endsWith('_r');
        reverse.indeterminate = value === MIXED;
      },
    };
  }
  function makeControl(baseDefinition, body) {
    const definition = displayDefinition(baseDefinition);
    const row = make(
      'div',
      `pi-row${definition.multiline ? ' pi-row-stack' : ''}${definition.type === 'colormap' ? ' pi-row-cmap' : ''}`
    );
    row.dataset.property = definition.key;
    const label = make('label', 'pi-label', definition.label);
    if (definition.help) label.title = definition.help;
    row.append(label);
    let input, update;
    const type = definition.type;
    if (type === 'readonly') {
      const output = make('span', 'pi-readonly');
      row.append(output);
      update = (value) => {
        output.textContent =
          (value === MIXED ? 'Mixed' : pretty(value)) + (definition.unit ? ` ${definition.unit}` : '');
      };
    } else if (type === 'boolean') {
      input = make('input', 'pi-switch');
      input.type = 'checkbox';
      input.setAttribute('role', 'switch');
      input.setAttribute('aria-label', definition.label);
      row.append(input);
      listen(input, 'change', () => immediate(definition, input.checked));
      update = (value) => {
        input.checked = value === true;
        input.indeterminate = value === MIXED;
        input.setAttribute('aria-checked', value === MIXED ? 'mixed' : String(!!value));
      };
    } else if (type === 'spines') {
      const segment = make('div', 'pi-segments');
      const buttons = [];
      for (const [key, title] of [
        ['l', 'Left'],
        ['r', 'Right'],
        ['t', 'Top'],
        ['b', 'Bottom'],
      ]) {
        const item = button('pi-segment', title, undefined, { l: 'L', r: 'R', t: 'T', b: 'B' }[key]);
        item.setAttribute('aria-pressed', 'false');
        listen(item, 'click', () => {
          const patches = {};
          for (const node of nodes) {
            const value = String(current(node, 'spines') || '');
            patches[node.id] = {
              spines: 'lrtb'
                .split('')
                .filter((c) => (c === key ? !value.includes(key) : value.includes(c)))
                .join(''),
            };
          }
          callbacks.onCommit?.(patches, 'Change spines');
        });
        segment.append(item);
        buttons.push([key, item]);
      }
      row.append(segment);
      update = (value) =>
        buttons.forEach(([key, item]) => {
          item.classList.toggle('is-active', typeof value === 'string' && value.includes(key));
          item.setAttribute(
            'aria-pressed',
            value === MIXED ? 'mixed' : String(typeof value === 'string' && value.includes(key))
          );
        });
    } else if (type === 'colormap') {
      const control = makeColormap(definition, row);
      update = control.update;
    } else if (type === 'select') {
      const wrapper = make('div', `pi-select-wrap${definition.preview ? ' pi-with-preview' : ''}`);
      input = make('select', 'pi-select');
      input.setAttribute('aria-label', definition.label);
      for (const option of definition.options) {
        const element = make('option', '', Array.isArray(option) ? option[1] : option);
        element.value = Array.isArray(option) ? option[0] : option;
        input.append(element);
      }
      listen(input, 'change', () => immediate(definition, input.value));
      listen(input, 'keydown', (event) => event.stopPropagation());
      listen(
        input,
        'wheel',
        (event) => {
          if (document.activeElement === input) event.preventDefault();
        },
        { passive: false }
      );
      wrapper.append(input);
      const chooser = attachChooser(wrapper, input, definition.preview);
      let pattern;
      if (definition.key === 'hatch') {
        pattern = make('input','pi-input');
        pattern.setAttribute('aria-label', 'Custom hatch');
        pattern.placeholder = 'Custom';
        pattern.maxLength = 40;
        pattern.title = 'Combine hatch symbols or repeat them for a denser pattern.';
        listen(pattern,'keydown',event => {
          event.stopPropagation();
          if (event.key === 'Enter') pattern.blur();
        });
        listen(pattern,'change',()=>immediate(definition,pattern.value));
        const both = make('div','pi-hatch-field');
        both.append(wrapper,pattern);
        row.append(both);
      } else row.append(wrapper);
      update = (value) => {
        if (pattern && document.activeElement !== pattern) pattern.value = value === MIXED ? '' : value || '';
        let missing = input.querySelector('option[data-extra]');
        if (missing) missing.remove();
        if (value === MIXED || ![...input.options].some((o) => o.value === String(value))) {
          missing = make('option', '', value === MIXED ? 'Mixed' : String(value));
          missing.value = value === MIXED ? '__mixed' : String(value);
          missing.dataset.extra = 'true';
          missing.disabled = value === MIXED || value === 'Custom';
          input.prepend(missing);
        }
        input.value = value === MIXED ? '__mixed' : String(value);
        chooser.sync();
      };
    } else if (type === 'tickformat') {
      row.classList.add('pi-row-format');
      const wrapper = make('div', 'pi-format-field'),
        presets = make('select', 'pi-select');
      presets.setAttribute('aria-label', 'Quick tick format');
      presets.title = 'Changes only the tick format. Positions and data are preserved.';
      const custom = make('option', '', 'Custom');
      custom.value = '__custom';
      presets.append(custom);
      for (const [value, label] of tickFormats) {
        const option = make('option', '', label);
        option.value = value;
        presets.append(option);
      }
      input = makeInput(definition);
      input.spellcheck = false;
      input.classList.add('pi-format-input');
      listen(presets, 'change', () => {
        if (presets.value !== '__custom') {
          immediate(definition, presets.value);
          return;
        }
        finish();
        const patches = Object.fromEntries(
          nodes
            .filter(
              (node) => customFormats.has(node.id) && current(node, 'format') !== customFormats.get(node.id)
            )
            .map((node) => [node.id, { format: customFormats.get(node.id) }])
        );
        if (Object.keys(patches).length) callbacks.onCommit?.(patches, 'Restore custom tick format');
        input.focus();
        input.select();
      });
      listen(presets, 'keydown', (event) => event.stopPropagation());
      listen(
        presets,
        'wheel',
        (event) => {
          if (document.activeElement === presets) event.preventDefault();
        },
        { passive: false }
      );
      wrapper.append(presets);
      const chooseFormat = attachChooser(wrapper, presets);
      wrapper.append(input);
      row.append(wrapper);
      update = (value, force) => {
        for (const node of nodes) {
          const actual = current(node, 'format');
          if (typeof actual === 'string' && !tickFormats.some(([format]) => format === actual))
            customFormats.set(node.id, actual);
        }
        custom.textContent = value === MIXED ? 'Mixed formats' : 'Custom';
        presets.value =
          value !== MIXED && tickFormats.some(([format]) => format === value) ? value : '__custom';
        chooseFormat.sync();
        updateInput(input, definition, value, force);
      };
    } else if (type === 'color') {
      const wrapper = make('div', 'pi-color-field'),
        swatch = make('label', 'pi-color-swatch');
      const picker = make('input', 'pi-color-picker');
      picker.type = 'color';
      picker.setAttribute('aria-label', `Choose ${definition.label}`);
      swatch.append(picker);
      input = makeInput(definition);
      input.classList.add('pi-color-hex');
      input.maxLength = 9;
      input.spellcheck = false;
      input.title = '#RRGGBB · #RRGGBBAA · none. RGB changes preserve embedded opacity.';
      const gestureColor = () => {
        const values = nodes.map((node) =>
          colorPresentation(
            gesture?.patches?.[node.id]?.[definition.key] || current(node, definition.key),
            node.props?.[definition.key]
          )
        );
        return values.every((color) => color === values[0]) ? values[0] : MIXED;
      };
      const paint = (value) => {
        const normalized = normalizeColor(value === MIXED ? '' : value);
        if (normalized && normalized !== 'none' && gesture?.input !== picker)
          picker.value = normalized.slice(0, 7);
        swatch.classList.toggle('is-none', normalized === 'none');
        swatch.classList.toggle('is-mixed', value === MIXED);
        swatch.style.setProperty('--pi-color', normalized && normalized !== 'none' ? normalized : '#ffffff');
        const embedded = normalized?.length === 9 ? parseInt(normalized.slice(7), 16) / 255 : 1;
        swatch.title =
          normalized === 'none'
            ? 'No fill'
            : value === MIXED
              ? 'Mixed colors'
              : embedded < 1
                ? `Embedded opacity ${Math.round(embedded * 1000) / 10}% · Object opacity overrides this.`
                : 'Choose color';
      };
      listen(picker, 'input', () => {
        preview(definition.key, picker.value, picker);
        const value = gestureColor();
        updateInput(input, definition, value, true);
        paint(value);
      });
      listen(input, 'input', () => {
        if (normalizeColor(input.value)) paint(gestureColor());
      });
      listen(picker, 'change', finish);
      listen(picker, 'blur', () => {
        if (gesture?.input === picker) finish();
      });
      wrapper.append(swatch, input);
      row.append(wrapper);
      update = (value, force) => {
        updateInput(input, definition, value, force);
        paint(value);
      };
    } else if (type === 'font') {
      const wrapper = make('div', 'pi-font-field');
      input = makeInput(definition);
      const list = make('datalist');
      list.id = `pi-fonts-${Math.random().toString(36).slice(2)}`;
      input.setAttribute('list', list.id);
      for (const family of [...new Set([...(state.fonts || []), ...fontFallback])].sort((a, b) =>
        a.localeCompare(b)
      )) {
        const option = make('option');
        option.value = family;
        list.append(option);
      }
      input.title = 'Choose a family or enter a comma-separated fallback list.';
      const browse = make('select', 'pi-font-list');
      browse.setAttribute('aria-label', 'Choose ' + definition.label);
      browse.title = 'Browse all fonts';
      for (const name of ['', ...(state.fonts || [])]) {
        const option = make('option', '', name || '▾');
        option.value = name;
        browse.append(option);
      }
      listen(browse, 'change', () => {
        if (browse.value) immediate(definition, browse.value);
        browse.selectedIndex = 0;
      });
      wrapper.append(input, list, browse);
      attachChooser(wrapper, browse, 'font');
      row.append(wrapper);
      update = (value, force) => updateInput(input, definition, value, force);
    } else {
      const wrapper = make('div', 'pi-value-field');
      input = makeInput(definition);
      if (type === 'number') attachScrubber(label, input, definition);
      wrapper.append(input);
      if (['text', 'label', 'labels', 'title'].includes(definition.key)) {
        const math = make('button', 'pi-math', '∑');
        math.type = 'button';
        math.title = String.raw`Select text to enclose it in $…$, or paste r"$\alpha_1$". One legend entry per line.`;
        math.setAttribute('aria-label', 'Insert math in ' + definition.label);
        listen(math, 'pointerdown', (e) => e.preventDefault());
        listen(math, 'click', () => {
          const a = input.selectionStart,
            b = input.selectionEnd;
          const part = input.value.slice(a, b) || '\\alpha_1';
          const value = part
            .split('\n')
            .map((s) => (s ? '$' + s + '$' : ''))
            .join('\n');
          input.focus();
          input.setRangeText(value, a, b, 'end');
          input.setSelectionRange(a + 1, a + value.length - 1);
          input.dispatchEvent(new Event('input', { bubbles: true }));
        });
        input.title = math.title;
        wrapper.append(math);
      }
      if (definition.unit) wrapper.append(make('span', 'pi-unit', definition.unit));
      if (type === 'number' && definition.unit === 'pt' &&
          ['size', 'titlesize', 'ticksize', 'labelsize'].includes(definition.key)) {
        wrapper.classList.add('pi-font-size');
        for (const direction of [-1, 1]) {
          const step = make('button', 'pi-font-step', direction > 0 ? '+' : '−');
          step.type = 'button';
          const change = direction > 0 ? 'Increase' : 'Decrease';
          step.setAttribute('aria-label', change + ' font size · ' + definition.label);
          step.title = change + ' by 1 pt · Shift for 0.5 pt';
          listen(step, 'click', (event) => {
            finish();
            const key = definition.key, patches = {};
            for (const node of nodes) {
              const initial = numericBaseline(node, key);
              const value = Math.max(definition.min || 0.1, initial + direction * (event.shiftKey ? 0.5 : 1));
              if (Number.isFinite(value) && value !== initial) patches[node.id] = { [key]: value };
            }
            if (Object.keys(patches).length) callbacks.onCommit?.(patches, change + ' font size');
          });
          wrapper.append(step);
        }
      }
      if (type === 'aspect') {
        input.placeholder = 'auto · equal · number';
        input.title = 'auto, equal or a positive number';
      }
      row.append(wrapper);
      update = (value, force) => {
        wrapper.classList.toggle('pi-automatic', value === AUTOMATIC);
        updateInput(input, definition, value, force);
      };
    }
    if (input) {
      const target = type === 'select' ? row.querySelector('.pi-choice') : input;
      target.id = `pi-${definition.key}-${Math.random().toString(36).slice(2)}`;
      label.htmlFor = target.id;
    }
    const reset = button('pi-property-reset', 'Reset property', 'rotate-ccw');
    if (type !== 'readonly') {
      row.append(reset);
      listen(reset, 'click', () => resetFields([definition]));
    }
    body.append(row);
    controls.push({ baseDefinition, definition, row, update, reset });
  }
  function sectionDimensions(definition) {
    const pair = dimensionPair(nodes[0]);
    return pair &&
      pair.every((key) => definition.fields.some((field) => field.key === key)) &&
      nodes.every((node) => same(dimensionPair(node), pair))
      ? pair
      : null;
  }
  function precisionPanel() {
    const section=make('details','pi-precision');
    section.open=positionOpen;
    section.append(make('summary','','Precise position'));
    const body=make('div','precision-body');
    section.append(body);
    const row=(caption,field) => {
      const label=make('label','',caption);
      label.append(field);
      body.append(label);
      return field;
    };
    const select=(caption,choices) => {
      const field=make('select','pi-select');
      field.setAttribute('aria-label',caption);
      for (const [key,label] of choices) field.add(new Option(label,key));
      return row(caption,field);
    };
    const unit=select('Units',[['mm','mm'],['pt','pt'],['%','% of figure']]);
    unit.value=positionUnit;
    const anchors=[['00','Top left'],['10','Top center'],['20','Top right'],
      ['01','Middle left'],['11','Center'],['21','Middle right'],
      ['02','Bottom left'],['12','Bottom center'],['22','Bottom right']];
    const anchor=select('Object point',anchors);
    const reference=select('Relative to',[['fig','Figure · absolute']]);
    const origin=select('Reference point',anchors);
    const fields=['X','Y'].map(key=>{
      const input=make('input','pi-input');
      input.type='number'; input.step='any';
      input.setAttribute('aria-label','Precise '+key);
      return row(key,input);
    });
    const note=make('p','pi-scale-cost','Positive X moves right and positive Y moves down. Offsets are applied once.');
    const apply=make('button','btn secondary','Set position');
    apply.type='button';
    body.append(note,apply);
    const at=(box,code,i) => box[i]+box[i+2]*Number(code[i])/2;
    let base=[0,0], scales=[1,1], signature='';
    function refresh() {
      const info=callbacks.positionInfo();
      section.hidden=!info;
      if (!info || !section.open) return;
      const next=JSON.stringify(info.refs.map(r=>[r.id,r.name]));
      if (next!==signature) {
        signature=next;
        const prior=reference.value;
        reference.length=1;
        for (const [i,r] of info.refs.entries())
          reference.add(new Option((i+1)+' · '+r.name,r.id));
        reference.value=info.refs.some(r=>r.id===prior)?prior:'fig';
      }
      const ref=info.refs.find(r=>r.id===reference.value);
      origin.parentElement.hidden=!ref;
      reference.title=ref?.name || 'Figure origin is the top-left corner';
      scales=[info.figure.width,info.figure.height].map(size=>unit.value==='%'?100:
        unit.value==='pt'?size*72/25.4:size);
      base=fields.map((input,i)=>{
        const value=(at(info.box,anchor.value,i)-(ref?at(ref.box,origin.value,i):0))*scales[i];
        input.disabled=!(i?info.y:info.x);
        input.value=pretty(value);
        input.dataset.shown=input.value;
        input.title=String(value);
        return value;
      });
    }
    const commit=()=>{
      const delta=fields.map((input,i)=>input.disabled || input.dataset.shown===input.value ?
        0 : (input.valueAsNumber-base[i])/scales[i]);
      if (!delta.every(Number.isFinite)) return callbacks.onStatus?.('Enter a finite position.');
      callbacks.positionBy(...delta);
    };
    for (const field of [anchor,reference,origin,unit]) listen(field,'change',()=>{
      positionUnit=unit.value;
      refresh();
    });
    listen(section.querySelector('summary'),'click',event=>{
      // Populate the fields in the same turn. A delayed details toggle could
      // overwrite a coordinate that was entered immediately after opening.
      event.preventDefault();
      section.open=!section.open;
      positionOpen=section.open;
      refresh();
    });
    listen(body,'keydown',event=>{
      event.stopPropagation();
      if(event.key==='Enter' && fields.includes(event.target)) { event.preventDefault();commit(); }
      if(event.key==='Escape') refresh();
    });
    listen(apply,'click',commit);
    let lastScene;
    updatePosition=()=>{
      if(lastScene!==state.scene || section.hidden) refresh();
      lastScene=state.scene;
    };
    return section;
  }
  function render() {
    scrubCleanup?.();
    scrubCleanup = null;
    renderAbort.abort();
    renderAbort = new AbortController();
    closePopup();
    controls = [];
    sections = [];
    updatePosition=null;
    const fragment = document.createDocumentFragment();
    if (!nodes.length) {
      const empty = make('div', 'pi-empty');
      empty.append(
        icon('palette', 24),
        make('p', '', 'Open a figure'),
        make('span', '', 'Select an object to edit its properties.')
      );
      fragment.append(empty);
      host.replaceChildren(fragment);
      return;
    }
    const info = make('div', 'pi-object-info');
    const mark = make('span', 'pi-object-icon');
    mark.append(
      icon(
        nodes.length > 1
          ? 'square'
          : textKinds.has(nodes[0].kind)
            ? 'type'
            : nodes[0].kind === 'figure'
              ? 'ruler'
              : dataKinds.has(nodes[0].kind)
                ? 'chart-no-axes-combined'
                : 'square',
        17
      )
    );
    const titleGroup = make('div', 'pi-object-titles');
    selectionTitle = make('div', 'pi-object-title');
    selectionSubtitle = make('div', 'pi-object-subtitle');
    titleGroup.append(selectionTitle, selectionSubtitle);
    objectReset = button('pi-object-reset', 'Reset all changes to selected objects', 'rotate-ccw');
    listen(objectReset, 'click', resetObjects);
    info.append(mark, titleGroup, objectReset);
    fragment.append(info);
    const metadata = make('div', 'pi-object-meta');
    selectionTag = make('span', 'pi-lock-note');
    selectionTag.append(icon('lock-keyhole', 11), make('span', '', 'Data locked'));
    selectionTag.title = 'Edit the style while keeping data positions fixed.';
    dirtyLabel = make('span', 'pi-dirty-count');
    metadata.append(selectionTag, dirtyLabel);
    fragment.append(metadata);
    if (callbacks.positionInfo && callbacks.positionBy) fragment.append(precisionPanel());
    if (nodes.some((n) => n.autoDepthOrder))
      fragment.append(make('p', 'pi-scale-cost', 'Matplotlib sets the drawing order of these 3D objects from camera depth.'));
    if (nodes.some(n => n.kind === 'scatter' && (!own(n.props,'marker') || !own(n.props,'linewidth'))))
      fragment.append(make('p', 'pi-scale-cost', 'This tab has older point controls. Review the source and click Run to refresh Shape and Border width.'));
    if (nodes.length === 1 && nodes[0].legendParts?.length && callbacks.onSplitLegend) {
      const split = button('btn secondary', 'Ungroup legend entries', 'ungroup', 'Ungroup legend entries');
      split.title = 'Make each symbol and label a movable legend (Ctrl+Shift+G)';
      listen(split, 'click', () => callbacks.onSplitLegend());
      fragment.append(split);
    }
    colorGroup = nodes.length === 1 ? seriesColorGroup(nodes[0], state.scene.nodes) : null;
    matchColor = null;
    if (colorGroup) {
      const row = make('label', 'pi-linked-color');
      matchColor = make('input');
      matchColor.type = 'checkbox';
      matchColor.checked = colorGroup.checked;
      row.append(matchColor, make('span', '', colorGroup.caption));
      row.title = nodes[0].errorSeries
        ? 'Only colors are linked. Expand the measurement in Layers to change error stroke width or cap size.'
        : 'Apply the next fill color to matching bars. Uncheck to color this layer alone.';
      fragment.append(row);
    }
    matchPanels = null;
    const peers = nodes.length === 1 ? measurementPeers(nodes[0], state.scene.nodes) : [];
    if (peers.length) {
      const row = make('label', 'pi-linked-color');
      matchPanels = make('input');
      matchPanels.type = 'checkbox';
      row.append(
        matchPanels,
        make('span', '', 'Match line color and width across ' + (peers.length + 1) + ' panels')
      );
      row.title =
        'Apply subsequent changes to measurements with this same unique series label. Error widths remain independent.';
      fragment.append(row);
    }
    const panelIds = relatedAxes(nodes, state.scene?.nodes || [], state.nodeIndex);
    const is3D = (state.scene?.nodes || []).some(
      (n) => panelIds.includes(n.id) && (n.props?.native3D || n.props?.surface)
    );
    const limitsLabel = is3D ? 'X, Y and Z limits' : 'X and Y limits';
    limitsButton = button('pi-limits-action', 'Adjust the selected axes together.', undefined, limitsLabel);
    limitsButton.setAttribute('aria-label', limitsLabel);
    listen(limitsButton, 'click', () => {
      finish();
      callbacks.onLimits?.(relatedAxes(nodes, state.scene?.nodes || [], state.nodeIndex));
    });
    fragment.append(limitsButton);
    colorLimitsButton = button(
      'pi-limits-action',
      'Adjust scales or match color limits across panels.',
      undefined,
      'Match color ranges…'
    );
    colorLimitsButton.setAttribute('aria-label', 'Match color ranges');
    listen(colorLimitsButton, 'click', () => {
      finish();
      callbacks.onColorLimits?.(nodes.map((n) => n.id));
    });
    fragment.append(colorLimitsButton);
    for (const definition of commonSections(nodes)) {
      const panel = make('section', 'pi-section');
      panel.dataset.section = definition.key;
      const heading = make('div', 'pi-section-heading');
      const toggle = button('pi-section-toggle', undefined);
      toggle.append(icon('chevron-down', 12), make('span', '', definition.title));
      toggle.setAttribute('aria-expanded', String(!collapsed.has(definition.key)));
      const reset = button('pi-section-reset', 'Reset this section', 'rotate-ccw');
      const body = make('div', 'pi-section-body');
      body.hidden = collapsed.has(definition.key);
      const unitButtons = [];
      if (definition.fields.some((field) => normalizedGeometryKeys.has(field.key))) {
        const units = make('div', 'pi-position-units');
        units.setAttribute('role', 'group');
        units.setAttribute('aria-label', 'Position and size units');
        for (const unit of ['%', 'mm']) {
          const item = button(
            'pi-position-unit',
            unit === '%' ? 'Percent of figure (%)' : 'Physical size (mm)',
            undefined,
            unit
          );
          item.dataset.unit = unit;
          item.setAttribute('aria-pressed', 'false');
          listen(item, 'click', () => {
            finish();
            closePopup();
            geometryUnit = unit;
            sync(true);
          });
          units.append(item);
          unitButtons.push([unit, item]);
        }
        listen(units, 'keydown', (event) => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
          event.preventDefault();
          event.stopPropagation();
          const available = unitButtons.map(([, item]) => item).filter((item) => !item.disabled);
          const at = available.indexOf(document.activeElement);
          const index =
            event.key === 'Home'
              ? 0
              : event.key === 'End'
                ? available.length - 1
                : (at + (event.key === 'ArrowRight' ? 1 : -1) + available.length) % available.length;
          available[index]?.click();
          available[index]?.focus();
        });
        heading.append(toggle, units, reset);
      } else heading.append(toggle, reset);
      const pair = sectionDimensions(definition);
      for (const node of nodes)
        if (node.kind === 'panel' && !knownPanels.has(node.id)) {
          linkedRatios.add(node.id);
          knownPanels.add(node.id);
        }
      let ratioInput;
      if (pair) {
        const ratio = make('label', 'pi-ratio-control');
        ratio.title = 'Keep each selected object at its current aspect ratio.';
        ratioInput = make('input');
        ratioInput.type = 'checkbox';
        ratioInput.setAttribute('aria-label', 'Lock ratio');
        ratio.append(ratioInput, make('span', '', 'Lock ratio'));
        body.append(ratio);
        listen(ratioInput, 'change', () => {
          const linked = ratioInput.checked;
          finish();
          for (const node of nodes)
            if (linked) linkedRatios.add(node.id);
            else linkedRatios.delete(node.id);
          sync();
        });
      }
      listen(toggle, 'click', () => {
        const collapse = !body.hidden;
        body.hidden = collapse;
        toggle.setAttribute('aria-expanded', String(!collapse));
        if (collapse) collapsed.add(definition.key);
        else collapsed.delete(definition.key);
      });
      listen(reset, 'click', () => resetFields(definition.fields));
      panel.append(heading, body);
      for (const f of definition.fields) makeControl(f, body);
      if (definition.key === 'limits' && definition.fields.some(f => f.key.endsWith('scale')))
        body.append(make('p','pi-scale-cost','Scale changes redraw the axes. Large plots may take longer. Use SymLog for values across zero.'));
      fragment.append(panel);
      sections.push({ definition, reset, unitButtons, ratioInput, pair });
    }
    if (!controls.length) fragment.append(make('div', 'pi-empty-common', 'No common properties to edit.'));
    const hint = make('div', 'pi-footer-hint');
    hint.append(make('span', 'pi-hint-drag', '↔'), make('span', '', 'Drag a field name to fine-tune'));
    fragment.append(hint);
    host.replaceChildren(fragment);
  }
  function sync(force = false) {
    if (!nodes.length || !selectionTitle) return;
    updatePosition?.();
    selectionTitle.textContent =
      nodes.length > 1
        ? `${nodes.length} objects selected`
        : String(nodes[0].displayName || nodes[0].name || labels[nodes[0].kind] || nodes[0].kind);
    selectionTitle.title = nodes.length === 1 && nodes[0].name ? nodes[0].name : selectionTitle.textContent;
    selectionSubtitle.textContent =
      nodes.length > 1
        ? 'Edit common properties'
        : nodes[0].typeName || labels[nodes[0].kind] || nodes[0].kind;
    const isData = nodes.some((node) => dataKinds.has(node.kind) && !node.move),
      isLocked = nodes.some((node) => (state.locked || []).includes(node.id));
    selectionTag.hidden = !isData && !isLocked;
    selectionTag.lastElementChild.textContent = isLocked ? 'Position locked' : 'Data locked';
    selectionTag.title = isLocked
      ? 'Position and size are locked. You can edit text and style.'
      : 'Edit the style while keeping data positions fixed.';
    const count = nodes.reduce(
      (sum, node) => sum + Object.keys(state.edits?.[node.id] || {}).filter((k) => k !== 'kind').length,
      0
    );
    dirtyLabel.textContent =
      count && !nodes.every((node) => node.id.startsWith('new:') && !node.authored)
        ? count + (count === 1 ? ' change' : ' changes')
        : '';
    objectReset.disabled = !nodes.some(
      (node) =>
        (!node.id.startsWith('new:') || node.authored) &&
        Object.keys(state.edits?.[node.id] || {}).some(
          (key) => key !== 'kind' && !((state.locked || []).includes(node.id) && isNodeGeometry(node, key))
        )
    );
    objectReset.title = isLocked
      ? 'Reset style and keep locked positions'
      : 'Reset all changes to selected objects';
    objectReset.setAttribute('aria-label', objectReset.title);
    objectReset.hidden = nodes.every((n) => n.id.startsWith('new:') && !n.authored);
    const axisIds = relatedAxes(nodes, state.scene?.nodes || [], state.nodeIndex);
    limitsButton.hidden =
      !axisIds.length || nodes.every((n) => n.kind === 'colorbar' || n.typeName?.startsWith('Colorbar '));
    limitsButton.disabled = !callbacks.onLimits;
    colorLimitsButton.hidden = !callbacks.onColorLimits || !nodes.some((n) => n.colorInfo?.eligible);
    for (const control of controls) {
      Object.assign(control.definition, displayDefinition(control.baseDefinition));
      if (control.definition.type === 'number') {
        const input = control.row.querySelector('input');
        configureNumber(input, control.definition);
        const unit = control.row.querySelector('.pi-unit');
        if (unit) unit.textContent = control.definition.unit || '';
      }
      control.update(valueFor(control.definition.key), force);
      const dirty = changed(control.definition.key);
      const locked = geometryLocked(control.definition.key);
      control.row.classList.toggle('is-edited', dirty);
      control.row.classList.toggle('is-locked', locked);
      control.row.title = locked ? 'Unlock position to edit.' : '';
      for (const input of control.row.querySelectorAll('input,select,textarea,.pi-choice'))
        input.disabled = locked;
      control.reset.disabled = !dirty || locked;
      control.reset.tabIndex = dirty && !locked ? 0 : -1;
    }
    for (const s of sections) {
      s.reset.disabled = !s.definition.fields.some((f) => changed(f.key) && !geometryLocked(f.key));
      for (const [unit, item] of s.unitButtons) {
        const reference = s.definition.fields.find((field) => normalizedGeometryKeys.has(field.key));
        const referenceName = reference?.space === 'panel' ? 'Source panel' : 'Figure';
        item.setAttribute('aria-pressed', String(unit === displayUnit(reference)));
        item.disabled = unit === 'mm' && !canShowMm(reference);
        item.title = item.disabled
          ? 'Physical figure and panel sizes are required for mm.'
          : unit === '%'
            ? `Percent of ${referenceName} (%)`
            : `${referenceName} size (mm)`;
      }
      if (s.ratioInput) {
        s.ratioInput.checked = nodes.every((node) => linkedRatios.has(node.id));
        s.ratioInput.indeterminate = !s.ratioInput.checked && nodes.some((node) => linkedRatios.has(node.id));
        s.ratioInput.disabled =
          s.pair.some((key) => geometryLocked(key)) ||
          nodes.some((node) => s.pair.some((key) => !finite(current(node, key)) || current(node, key) <= 0));
      }
    }
  }
  function setState(patch) {
    if (destroyed) return;
    state = { ...state, ...patch };
    const lookup = patch.nodeIndex ?? new Map((state.scene?.nodes || []).map((n) => [n.id, n]));
    state.nodeIndex = lookup;
    const ids = [...new Set(state.selection?.length ? state.selection : ['fig'])];
    const nextNodes = ids.map((id) => lookup.get(id)).filter(Boolean);
    const nextSignature = JSON.stringify([
      state.documentId,
      nextNodes.map((n) => [
        n.id,
        n.kind,
        n.errorSeries,
        n.typeName,
        n.autoDepthOrder,
        Object.keys(n.props || {}).sort(),
        n.props?.axis,
      ]),
      state.scene?.nodes
        ?.filter((n) => n.kind === 'axes')
        .map((n) => [n.id, !!n.props?.native3D, !!n.props?.surface]),
      state.fonts,
      state.colormaps,
    ]);
    if (nextSignature !== signature) {
      if (gesture) cancel();
      nodes = nextNodes;
      signature = nextSignature;
      render();
    } else nodes = nextNodes;
    if (gesture && geometryLocked(gesture.key)) cancel();
    sync();
  }
  document.addEventListener(
    'pointerdown',
    (event) => {
      if (popup && !popup.element.contains(event.target) && !popup.trigger.contains(event.target))
        closePopup();
    },
    { signal: abort.signal }
  );
  host.addEventListener(
    'keydown',
    (event) => {
      if (event.key === 'Escape' && gesture) {
        event.preventDefault();
        event.stopPropagation();
        cancel();
      }
      if (event.key === 'Escape' && popup) {
        event.preventDefault();
        event.stopPropagation();
        const trigger = popup.trigger;
        closePopup();
        trigger.focus();
      }
      if (event.target.closest('input,select,textarea')) event.stopPropagation();
    },
    { signal: abort.signal }
  );
  document.addEventListener(
    'keydown',
    (event) => {
      if (event.key === 'Escape' && gesture?.kind === 'scrub') {
        event.preventDefault();
        event.stopPropagation();
        cancel();
      }
    },
    { capture: true, signal: abort.signal }
  );
  setState({});
  return {
    setState,
    destroy() {
      cancel();
      scrubCleanup?.();
      closePopup();
      abort.abort();
      renderAbort.abort();
      destroyed = true;
      document.body.classList.remove('pi-scrubbing-cursor');
      host.replaceChildren();
      host.classList.remove('pi-inspector');
    },
  };
}
