# Figure typography and styles

**Style → Fonts & defaults** stores a personal starting style, palette, font, scale and optional line or marker cycles. Use **Save & apply** for the current figure. Turn on automatic application to apply the choices once on new plots. Edits remain adjustable in Properties. Reviewed saved projects keep their existing layout.

**Add fonts** accepts local TTF and OTF files up to 32 MiB. Use fonts you trust and have permission to use. PyFigEdit registers them in its Matplotlib processes. Files are kept under `~/.pyfigedit/fonts` and defaults under `~/.pyfigedit/defaults.json`. Set `PYFIGEDIT_HOME` before launching to choose another location. Install matching fonts when moving an editable renderer between systems.

## Starting points

Select **Keep size**, **Single** or **Double** in Quick styles, then click a journal.
Single and Double resize the figure at its existing aspect ratio. Nature Communications
uses 88 or 180 mm. The [PNAS template](https://www.overleaf.com/latex/templates/pnas-latex-template-for-preparing-invited-submissions-on-overleaf-2025/pdtvjfpyzjtp) gives 87 or 178 mm for one or two columns.
For its intermediate 114 mm option, enter that width in Page. PNAS uses 7–9 pt sans-serif
text and an Okabe–Ito palette as starting choices here. In Preflight, check the final size,
labels and caption. A previously selected proof layout takes precedence.

| Choice | Typeface and intended use |
|---|---|
| NCS | Liberation Sans is the free sans-serif shortcut. The [Nature artwork guide](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/) prefers Helvetica or Arial. [Nature Communications](https://www.nature.com/ncomms/submit/how-to-submit) also recommends a clear sans-serif. NCS is a convenient label for this family, not a common specification for Nature, Cell and Science. |
| PRL | Liberation Serif is the free Times-like shortcut. [PRL contributor information](https://journals.aps.org/prl/info/infoL.html) asks for consistent lettering and style. This shortcut is an editorial choice. |
| General | Liberation Mono, DejaVu and STIX families cover code, labels and equations. The family field supports a comma-separated list of fallback fonts. Each legend item can override the common font using one family per line. |

The menus prioritize common publication fonts and user-added families. Type an installed family name directly to use another font.

The bundled Liberation families include regular, italic, bold and bold italic faces. [Font attribution and license](../pyfigedit/fonts/LIBERATION-LICENSE.txt) accompany the unmodified files from [Debian's fonts-liberation2 distribution](https://deb.debian.org/debian/pool/main/f/fonts-liberation2/).

## Math

The ∑ button wraps a selection for [Matplotlib Mathtext](https://matplotlib.org/stable/users/explain/text/mathtext.html). A complete input line may use `$\alpha_i$`, `r"$\alpha_i$"`, `r$\alpha_i$` or `$$\alpha_i$$`. The editor removes the outer shorthand as text and never evaluates a Python expression in this field. Mathtext supports a TeX subset. It does not require an external LaTeX installation.

Journal presets change presentation settings. Check the journal's current artwork and accessibility guidance at submission. NPG and AAAS palettes use py-ggsci color data under the following license.

```text
Copyright (c) 2025, py-ggsci authors

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:
The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.```
