// The preview and the generated Matplotlib script use the same sample definitions.
export const colors = ['#315CE2', '#EF7047', '#11977D', '#8657D4', '#DB4675', '#202635'];
export const styles = [
  ['Solid', '-', 'none'],
  ['Dashed', '--', '11 6'],
  ['Dotted', ':', '2 5'],
  ['Dash-dot', '-.', '11 5 2 5'],
];
const examples = {
  spectra: {
    title: 'Absorption spectra',
    xlabel: 'Wavelength (nm)',
    ylabel: 'Absorbance (a.u.)',
    x0: 400,
    x1: 800,
    min: 0,
    max: 1,
    names: ['Sample A', 'Sample B'],
    formulas: [
      '0.048 + 0.212 * peak(452, 16) + 0.823 * peak(535, 26) + 0.268 * peak(617, 42) + 0.038 * peak(730, 26)',
      '0.024 + 0.093 * peak(454, 23) + 0.301 * peak(511, 29) + 0.721 * peak(606, 32) + 0.135 * peak(682, 24)',
    ],
  },
  wave: {
    title: 'Damped oscillation',
    xlabel: 'Time (s)',
    ylabel: 'Displacement (mm)',
    x0: 0,
    x1: 10,
    min: -1,
    max: 1,
    names: ['Oscillator A', 'Oscillator B'],
    formulas: ['0.95 * exp(-0.16 * x) * cos(3.45 * x)', '0.78 * exp(-0.23 * x) * cos(4.15 * x + 1)'],
  },
  decay: {
    title: 'Fluorescence decay',
    xlabel: 'Time (ns)',
    ylabel: 'Relative intensity',
    x0: 0,
    x1: 20,
    min: 0,
    max: 1,
    names: ['Control', 'Treated'],
    formulas: ['0.93 * exp(-x / 6.9) + 0.05', '0.64 * exp(-x / 1.5) + 0.31 * exp(-x / 5.7) + 0.03'],
  },
};

export function defaults(sample) {
  const { names, formulas, ...axes } = examples[sample];
  return {
    sample,
    axes: { ...axes, grid: true },
    lines: names.map((label, i) => ({
      label,
      color: colors[i],
      width: 2.2,
      style: 0,
      shade: sample === 'spectra',
    })),
    legend: { x: 0.97, y: 0.06, align: 1, valign: 0, show: true, frame: false, font: 11 },
  };
}

export function data(sample) {
  const { x0, x1 } = examples[sample];
  const { exp, cos } = Math;
  return Array.from({ length: 501 }, (_, i) => {
    const x = x0 + ((x1 - x0) * i) / 500;
    const peak = (mu, sigma) => exp(-0.5 * ((x - mu) / sigma) ** 2);
    if (sample === 'wave')
      return [x, 0.95 * exp(-0.16 * x) * cos(3.45 * x), 0.78 * exp(-0.23 * x) * cos(4.15 * x + 1)];
    if (sample === 'decay')
      return [x, 0.93 * exp(-x / 6.9) + 0.05, 0.64 * exp(-x / 1.5) + 0.31 * exp(-x / 5.7) + 0.03];
    return [
      x,
      0.048 + 0.212 * peak(452, 16) + 0.823 * peak(535, 26) + 0.268 * peak(617, 42) + 0.038 * peak(730, 26),
      0.024 + 0.093 * peak(454, 23) + 0.301 * peak(511, 29) + 0.721 * peak(606, 32) + 0.135 * peak(682, 24),
    ];
  });
}

export function python(state) {
  const { axes: a, lines, legend: l, sample } = state;
  const string = (s) => JSON.stringify(s).replace(/[\u2028\u2029]/g, ' ');
  const loc = [
    'upper left',
    'upper center',
    'upper right',
    'center left',
    'center',
    'center right',
    'lower left',
    'lower center',
    'lower right',
  ][l.valign * 6 + l.align * 2];
  const out = [
    'import numpy as np',
    'import matplotlib.pyplot as plt',
    '',
    '# Simulated data for the PyFigEdit playground',
    `x = np.linspace(${a.x0}, ${a.x1}, 501)`,
  ];
  if (sample === 'spectra')
    out.push('', 'def peak(mu, sigma):', '    return np.exp(-0.5 * ((x - mu) / sigma) ** 2)', '');
  examples[sample].formulas.forEach((formula, i) =>
    out.push(`y${i + 1} = ${formula.replace(/\b(exp|cos)\(/g, 'np.$1(')}`),
  );
  out.push(
    '',
    'fig, ax = plt.subplots(figsize=(7.5, 4.35), dpi=100)',
    'fig.subplots_adjust(left=0.12, bottom=0.154, right=0.95, top=0.845)',
    'ax.spines[["right", "top"]].set_visible(False)',
    'ax.set_axisbelow(True)',
  );
  if (a.grid) out.push('ax.grid(axis="y", color="#DEE3EB", linewidth=0.7, linestyle="--")');
  out.push('');
  lines.forEach(({ label, color, width, style, shade }, i) => {
    out.push(
      `line${i + 1}, = ax.plot(x, y${i + 1}, gid="trace${i + 1}", label=${string(label)}, color="${color}", linewidth=${width}, linestyle="${styles[style][1]}")`,
    );
    if (shade)
      out.push(
        `ax.fill_between(x, y${i + 1}, 0, gid="fill${i + 1}", color="${color}", alpha=0.105, linewidth=0)`,
      );
  });
  out.push(
    '',
    `ax.set(xlim=(${a.x0}, ${a.x1}), ylim=(${a.min}, ${a.max}))`,
    `ax.set_title(${string(a.title)}, loc="left", fontsize=15, pad=15, weight="bold", parse_math=False)`,
    `ax.set_xlabel(${string(a.xlabel)}, fontsize=11, labelpad=8, parse_math=False)`,
    `ax.set_ylabel(${string(a.ylabel)}, fontsize=11, labelpad=8, parse_math=False)`,
  );
  if (l.show)
    out.push(
      'legend = ax.legend(',
      `    [line1, line2], [${lines.map((s) => string(s.label)).join(', ')}],`,
      `    loc="${loc}", borderaxespad=1.18,`,
      `    fontsize=${l.font}, frameon=${l.frame ? 'True' : 'False'},`,
      ')',
      'for label in legend.get_texts():',
      '    label.set_parse_math(False)',
    );
  out.push('', 'plt.show()', '');
  return out.join('\n');
}
