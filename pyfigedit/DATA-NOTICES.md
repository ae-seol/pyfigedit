# PyFigEdit example data and third-party notices

The 24 numbered examples and Two-line tutorial use PyFigEdit plotting code. Research papers under File → Examples → Code transfer include five original author scripts and selected data, listed below. Software purchase terms must leave rights in separately licensed materials intact. No endorsement is implied. Keep the relevant credits, links, notices and history of changes when sharing figures, code or data. These licenses do not cover journal pages, trademarks or unrelated software.

Data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) may be adapted and shared with attribution. See the [license terms and disclaimer of warranties](https://creativecommons.org/licenses/by/4.0/legalcode.en#s5). Sample numbers refer to File → Examples. The Code transfer tutorial is listed separately. Each external dataset includes a sources table in the example database. The drawing function also carries the relevant credit.

| No. | Source | Use in this example | Data terms |
|---|---|---|---|
| 11 | K. Gorman and Palmer Station LTER. [Gorman, Williams and Fraser (2014)](https://doi.org/10.1371/journal.pone.0090081). [Palmer penguins](https://allisonhorst.github.io/palmerpenguins/) packaged by A. M. Horst, A. P. Hill and K. B. Gorman (2020), [package DOI](https://doi.org/10.5281/zenodo.3960218). Thanks to Palmer Station LTER and the US LTER Network. See [publication guidance](https://allisonhorst.github.io/palmerpenguins/#additional-data-use-information). | Selected 342 complete bill and flipper measurements and grouped by species. | [CC0 1.0](https://allisonhorst.github.io/palmerpenguins/LICENSE.html) |
| 12 | T. Brooks, D. Pope and M. Marcolini. [Airfoil Self-Noise, UCI Machine Learning Repository](https://doi.org/10.24432/C5VW2C). [NASA RP-1218](https://ntrs.nasa.gov/citations/19890016302). | Selected 66 wind-tunnel observations at zero incidence and a 0.3048 m chord, sorted by speed and frequency. | [CC BY 4.0](https://archive.ics.uci.edu/dataset/291/airfoil+self+noise) |
| 13 | P. Cortez, A. Cerdeira, F. Almeida, T. Matos and J. Reis (2009). [Wine Quality, UCI Machine Learning Repository](https://doi.org/10.24432/C56S3T). [Paper](https://doi.org/10.1016/j.dss.2009.05.016). | Computed Pearson correlations for seven fields in 1,599 red wines. | [CC BY 4.0](https://archive.ics.uci.edu/dataset/186/wine+quality) |
| 16, 17 | S. Konidena, F. Tapia, A. Khodabakhshi, É. Guazzelli, P. Aussillous and B. Vowinckel (2026). [Tangential Forces Govern the Viscous-Inertial Transition in Dense Frictional Suspensions](https://doi.org/10.1103/66pp-4rdj). [Zenodo data](https://doi.org/10.5281/zenodo.19976611). | Grouped 51 simulations by friction, computed dimensionless coordinates and normalized pressure and packing time series. | [CC BY 4.0](https://api.datacite.org/dois/10.5281/zenodo.19976611) |
| 18 | LIGO Scientific Collaboration and Virgo Collaboration. [GW150914, GWTC-1 v3](https://gwosc.org/eventapi/html/GWTC-1-confident/GW150914/v3/). [Data DOI](https://doi.org/10.7935/82H3-HH23). [R. Abbott et al., SoftwareX 13 (2021) 100658](https://doi.org/10.1016/j.softx.2021.100658). | Estimated one-sided amplitude spectral densities of 32 s of H1 and L1 strain using a Hann window and 50% overlap. | [CC BY 4.0](https://gwosc.org/acknowledgement/) |
| 19 | U.S. Geological Survey, Earthquake Hazards Program (2017), [catalogue DOI](https://doi.org/10.5066/F7MS3QZH). [ANSS Comprehensive Earthquake Catalog](https://earthquake.usgs.gov/data/comcat/). | Used 518 events in 2023 with USGS network, magnitude and location sources. Only numerical event data were used. | [U.S. public domain for USGS-produced data](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits) |
| 20 | United Nations, DESA, Population Division, [World Urbanization Prospects](https://population.un.org/wup/), via the World Bank, World Development Indicators. [Urban population as a percentage of total population, SP.URB.TOTL.IN.ZS](https://data.worldbank.org/indicator/SP.URB.TOTL.IN.ZS). | Selected Brazil, India, Japan and Korea for 1960–2024. WDI snapshot updated 2026-12-16. Urban definitions vary by country. | [CC BY 4.0 and World Bank terms](https://datacatalog.worldbank.org/public-licenses) |
| Code transfer | Koichiro Miyanishi, [Zenodo dataset](https://doi.org/10.5281/zenodo.17945785) for [Overtone Rabi oscillation of optically polarized triplet electron spins and nuclear hyperpolarization in powder](https://doi.org/10.1103/df6v-ml76). | Read only PHPT_mag_ISE.txt and PHPT_mag_EPR.txt in data/figure_6. All 14 DNP and 29 EPR pairs preserved. Two new line drawings use different labels, markers, colors and widths. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

The gravitational-wave example uses GWOSC, operated by LIGO, Virgo and KAGRA. We acknowledge the NSF and the other international institutions and funding partners supporting LIGO, Virgo, GEO600 and KAGRA. See the [full GWOSC acknowledgment and requested publication citations](https://gwosc.org/acknowledgement/).

For sample 20, the [indicator page](https://data.worldbank.org/indicator/SP.URB.TOTL.IN.ZS) specifies CC BY 4.0. The [World Bank terms](https://datacatalog.worldbank.org/public-licenses) include dispute-resolution provisions. The original UN source has separate [WUP guidance, question 43](https://population.un.org/wup/assets/Publications/undesa_pd_2025_faq_wup25.pdf) and [CC BY 3.0 IGO terms](https://creativecommons.org/licenses/by/3.0/igo/). Use the numerical series with both source credits. No emblems are included.

## Independent calculations

Examples 01–10, 14–15 and 21–24 contain original computations or generated test data. Sources of equations and methods include [Lorenz (1963)](https://doi.org/10.1175/1520-0469%281963%29020%3C0130%3ADNF%3E2.0.CO%3B2), [Onsager (1944)](https://doi.org/10.1103/PhysRev.65.117), [Yang (1952)](https://doi.org/10.1103/PhysRev.85.808), [trefoil parametrization](https://mathworld.wolfram.com/TrefoilKnot.html) and [isosurface extraction](https://scikit-image.org/docs/stable/auto_examples/edges/plot_marching_cubes.html).

| Nos. | Source of values |
|---|---|
| 01, 02, 03 | PyFigEdit generated spectra, analytical peaks, two maps and illustrative calibration settings |
| 04, 05, 06 | PyFigEdit generated two runs, a two-sensor response and a kinetic time series |
| 07, 08 | Seeded scatter samples, response curves and grouped values generated by PyFigEdit |
| 09, 10 | Numerical integration of the Lorenz equations and a calculated wave field |
| 14, 15 | PyFigEdit Metropolis simulations of a square lattice and the analytical spontaneous magnetization of Yang |
| 21, 22, 23 | Computed level sets, parametric trefoil tube and a hydrogen orbital isosurface |
| 24 | PyFigEdit sampled the cubic moment curve (t, t², t³) at 61 points and constructed 118 triangular faces and three slices. [Kovtoniuk, Bohmann and Semenov](https://doi.org/10.1103/pknl-24xd) provide optical model context. All geometry, styling and camera settings were independently computed or chosen. |

The Python examples under examples/ and the calibration, inset, two-map and assembled-page outputs use PyFigEdit synthetic inputs. They are separate from the experimental datasets listed above.

## Research papers in Code transfer

The author Python files and selected inputs are included byte for byte. Original figure shows a fresh Matplotlib rendering of the selected script. The comparison and generated function reflect changes made in PyFigEdit. The original script is kept separate from the edit history. See each original.zip for CREDIT.txt, retained headers, code and data. A standalone generated.zip contains figure.py and results.sqlite. The function docstring and database sources table carry attribution. When sharing artwork, include the notice in a caption or companion file with any further edits.

The four single-license Zenodo deposits explicitly describe Python scripts and data together. Each archive is covered by CC BY 4.0, with no separate or conflicting code terms found in the selected files. The OSeaIce code uses the repository MIT LICENSE. Its data deposit has separate CC BY terms. License review date 2026-12-20.

- [Zenodo record permissions](https://support.zenodo.org/help/en-gb/2-content/21-can-i-get-permission-to-use-a-specific-record)
- [CC BY 4.0 rights, conditions and limitations](https://creativecommons.org/licenses/by/4.0/legalcode.en)
- [MIT license](https://opensource.org/license/mit)

### Pentacene field sweep · Figure 6 · ISE and EPR

[Overtone Rabi oscillation of optically polarized triplet electron spins and nuclear hyperpolarization in powder](https://doi.org/10.1103/df6v-ml76) · Physical Review B 113, 024311 (2026). Koichiro Miyanishi · Takuya F. Segawa · Makoto Negoro · Akinori Kagawa · Kazuyuki Takeda.

- [Code deposit](https://doi.org/10.5281/zenodo.17945785) · MIYANISHI, KOICHIRO · data.zip / data/figure_6/DatPlot_pentacene_ISE.py · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- [Data deposit](https://doi.org/10.5281/zenodo.17945785) · MIYANISHI, KOICHIRO · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · PHPT_mag_ISE.txt, PHPT_mag_EPR.txt
- No separate copyright line supplied in the deposit or selected files. Attribution to the listed creators is retained. No separate data copyright notice supplied.
- Run the script beside both tables. Its change of directory stays in the isolated plotting process. PyFigEdit captures the call to show().
- Display changes include Black and red → Blue circles and rust squares, 2.1 pt, Magnetic Field (T) → Magnetic field (T), 12 pt, Boxed, automatic → Upper right, no frame, Full box → Left and bottom spines, light Y grid.
- SHA-256 of the original Python file `d4a24d47877a4f07ea83461224a839d8ab22313f16322dfc59060a08c1630eb4`

### Monitored lattice dynamics · Figure 1 · time evolution

[Symmetry-protection Zeno phase transition in monitored lattice gauge theories](https://doi.org/10.1103/physrevb.111.094315) · Physical Review B 111, 094315 (2025). Matteo M. Wauters · Edoardo Ballini · Alberto Biella · Philipp Hauke.

- [Code deposit](https://doi.org/10.5281/zenodo.13970175) · Wauters, Matteo Michele · FiguresData.tar / figure1/plot_fig1.py · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- [Data deposit](https://doi.org/10.5281/zenodo.13970175) · Wauters, Matteo Michele · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · time.txt, t_evo_correct_lam0.2.txt, t_evo_correct_lam1.0.txt, t_evo_error.txt, t_evo_exact.txt
- No separate copyright line supplied in the deposit or selected files. Attribution to the listed creators is retained. No separate data copyright notice supplied.
- Run plot_fig1.py with the five text files beside it. PyFigEdit captures the figure before the original PDF write.
- Display changes include Viridis → Magma, original color limits, qubit number, left only → Qubit index on both lower panels, 127 × 152.4 mm → 145 × 139 mm, Default weight → Bold, 10.5 pt.
- SHA-256 of the original Python file `c5962ecdf8cdf3419dfdd19bbfe3f5938ff2c58ed33ee3762d3f10611bdc8c9b`

### Arctic sea-ice budget · Figure 11 · growth and melt

[Impact of ocean heat transport on the Arctic sea-ice decline: a model study with EC-Earth3](https://doi.org/10.1007/s00382-020-05540-8) · Climate Dynamics 56, 1407-1432 (2021). David Docquier · Torben Koenigk · Ramon Fuentes-Franco · Mehdi Pasha Karami · Yohan Ruprich-Robert.

- [Code deposit](https://doi.org/10.5281/zenodo.4291971) · Docquier David · ddocquier/OSeaIce-v4.2.zip / ddocquier-OSeaIce-e60c203/fig11.py · [MIT](https://opensource.org/license/mit)
- [Data deposit](https://doi.org/10.5281/zenodo.4292003) · Docquier David · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · vfxice_siconc0.npy, vfxbog_siconc0.npy, vfxopw_siconc0.npy, vfxdyn_siconc0.npy, vfxsni_siconc0.npy, vfxbom_siconc0.npy, vfxsum_siconc0.npy
- Copyright (c) 2020 David Docquier No separate data copyright notice supplied.
- Seven absolute NumPy paths are mapped to local copies. The two tick-selection parameters siconc_threshold = 0 and lat_threshold = 40 come from the authors’ fig12-13.py in v4.2. Original save calls are intercepted. Use python run_figure.py in the source ZIP.
- Display changes include Primary colors → Cool growth, warm melt, navy net, Touching edges → White borders, 1.2 pt, Single column → Two columns, 21 pt, Boxed panels → Light horizontal grid and zero lines.
- SHA-256 of the original Python file `574647c65de4426c46236f9948c3fe24955efb6302239125d121bcabfec1d80c`

[OSeaIce code repository v4.2](https://github.com/ddocquier/OSeaIce/tree/v4.2). The binding in run_figure.py is provided separately by PyFigEdit. The MIT notice follows in full.

MIT License

Copyright (c) 2020 David Docquier

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

### Neutron-star merger · Figure 3 · reaction times

[r-Process Nucleosynthesis with Ab Initio Nuclear Masses around the N = 82 Shell Closure](https://doi.org/10.1103/k4lv-436c) · Physical Review Letters 137, 052701 (2026). J. Kuske · T. Miyagi · A. Arcones · A. Schwenk.

- [Code deposit](https://doi.org/10.5281/zenodo.20328988) · Kuske, Jan · Miyagi, Takayuki · Arcones, Almudena · Schwenk, Achim · dataUpload.zip / dataUpload/fig3.py · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- [Data deposit](https://doi.org/10.5281/zenodo.20328988) · Kuske, Jan · Miyagi, Takayuki · Arcones, Almudena · Schwenk, Achim · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · timescales_NSM.txt
- No separate copyright line supplied in the deposit or selected files. Attribution to the listed creators is retained. No separate data copyright notice supplied.
- A private dataUpload/data folder restores the original relative path. Run fig3.py from dataUpload in the source ZIP. The editor intercepts the PDF save call.
- Display changes include 82.55 × 41.28 mm → 132 × 77 mm, Overlapping tick labels → Six labeled positions, same limits, 1 pt throughout → 1.65 pt centers, 0.86 pt bounds, Boxed symbols → No frame, original symbol mapping.
- SHA-256 of the original Python file `43bcfb63bcfa7270d0ab4dc54dd92bbe1717249834d5dd35ee03c4aedd4862d6`

### Erbium resonances · Fig. S2 folder · detuning scan

[Optical Tweezer Arrays of Erbium Atoms](https://doi.org/10.1103/physrevlett.133.223402) · Physical Review Letters 133, 223402 (2024). D. S. Grün · S. J. M. White · A. Ortu · A. Di Carli · H. Edri · M. Lepers · M. J. Mark · F. Ferlaino.

- [Code deposit](https://doi.org/10.5281/zenodo.13465445) · Schneider Grün, Daniel · White, Samuel James Murray · Ortu, Antonio · Di Carli, Andrea · Edri, Hagai · Lepers, Maxence · Mark, Manfred · Ferlaino, Francesca · Zenodo data.zip / Fig S2/Data_supp_resonances.py · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- [Data deposit](https://doi.org/10.5281/zenodo.13465445) · Schneider Grün, Daniel · White, Samuel James Murray · Ortu, Antonio · Di Carli, Andrea · Edri, Hagai · Lepers, Maxence · Mark, Manfred · Ferlaino, Francesca · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · Data_supp_resonance_exp.txt, Data_supp_resonance_fit.txt
- No separate copyright line supplied in the deposit or selected files. Attribution to the listed creators is retained. Original script header retained, including @author: x2241143. No separate data copyright notice supplied.
- Run the script in the directory containing both tables. pandas is required. It creates a Matplotlib figure without calling show().
- Display changes include Same dot marker → Five distinct markers and matching fits, 1.5 pt → 2 pt, detuning (Gamma) → Detuning (Γ), 12 pt, Original palette → Matched to each series, 1.1 pt.
- SHA-256 of the original Python file `f82fea15cb712e4c025cddd7fb4475372588515892720be30f533c99bf61981b`

## Software and fonts

Bundled interface libraries, icons, palettes and the Pretendard typeface retain their [respective notices](static/vendor/NOTICE.txt). The bundled Liberation typefaces retain their [license and copyright notices](fonts/LIBERATION-LICENSE.txt). Python dependencies are installed separately under their own terms.
