"""Restore native lines. This function is also embedded in standalone renderers."""


def _line_copier():
    """Make independent, short numeric Line2Ds from one native line's state."""
    import matplotlib as mpl
    import numpy as np
    from matplotlib.cbook import CallbackRegistry
    from matplotlib.lines import Line2D
    from matplotlib.path import Path

    # In Matplotlib 3.11 a default Line2D path directly references _xy.
    # 3.10, steps and masks keep their version-specific native recache().
    shared_xy = mpl.__version_info__[:2] == (3, 11)

    def clone(state, x, y, gid, label):
        line = Line2D.__new__(Line2D)
        line.__dict__ = state.copy()
        line._callbacks = CallbackRegistry(signals=["pchanged"])
        if line._sticky_edges is not None:
            line._sticky_edges = type(line._sticky_edges)([], [])
        line._gid = gid
        line._label = str(label)
        if (shared_xy and line._drawstyle == "default"
                and type(x) is np.ndarray and type(y) is np.ndarray):
            # Inputs are equally sized one-dimensional numeric vectors below
            # the native subslicing threshold. Keep original dtype AND the
            # separate floating display coordinates, including NaNs and inf.
            line._xorig, line._yorig = x.copy(), y.copy()
            xy = np.empty((len(x), 2), dtype=float)
            xy[:, 0], xy[:, 1] = x, y
            line._xy = xy
            line._x, line._y = xy[:, 0], xy[:, 1]
            path = state["_path"]
            # Below 128 vertices native Path simplification is always off.
            # Reuse its flags only when the current rc threshold still matches.
            if (len(x) < 128 and not path.should_simplify and path._interpolation_steps == 1
                    and path.simplify_threshold == mpl.rcParams._get("path.simplify_threshold")):
                line._path = Path._fast_from_codes_and_verts(xy, None, path)
            else:
                line._path = Path(xy)
            line._transformed_path = None
            line._invalidx = line._invalidy = False
        else:
            line.stale_callback = None
            line.set_data(x, y)
            line.get_path()
            line.stale_callback = state["stale_callback"]
        return line

    return clone


def draw_lines(ax, data, pairs, *, plot=False, labels=None, styles=None, order=None, **style):
    """Share the work of applying a style while retaining one Line2D per series."""
    from copy import deepcopy

    import matplotlib as mpl
    import numpy as np
    from matplotlib.axes import Axes
    from matplotlib.lines import Line2D

    def short_vectors(series):
        x, y = series["x"], series["y"]
        return (
            x.ndim == 1 and x.shape == y.shape and len(x) <= 1000
            and x.dtype.kind in "biuf" and y.dtype.kind in "biuf"
        )

    def fixed_cycle():
        # The property cycle moved to a separate object in Matplotlib 3.11.
        lines = getattr(ax, "_get_lines", None)
        cycle = getattr(getattr(lines, "_prop_cycle", lines), "_cycler_items", None)
        return bool(cycle) and all(style.get(k) is not None for k in cycle[0])

    if labels is None:
        labels = [style.pop("label", None)] * len(pairs)
    if styles is None:
        styles, order = [style], [0] * len(pairs)
    # Use the usual constructors for units, blended transforms, long paths
    # with subslicing, mutable style arguments and custom color cycles.
    batch = (
        len(pairs) >= 8
        and mpl.__version_info__[:2] in ((3, 10), (3, 11))
        and type(ax) is Axes
        and not ax.xaxis.have_units() and not ax.yaxis.have_units()
        and (not plot or fixed_cycle())
        and all(short_vectors(data[key]) for key, _ in pairs)
    )
    clone = _line_copier()
    templates = [None] * len(styles)
    vertices = []
    mutable = (list, dict, np.ndarray)
    for (key, gid), label, index in zip(pairs, labels, order, strict=True):
        series = data[key]
        x, y = series["x"], series["y"]
        template = templates[index]
        if template is None:
            opts = styles[index]
            reusable = batch and "transform" not in opts
            if any(isinstance(v, mutable) for v in opts.values()):
                reusable = False
                opts = {k: deepcopy(v) if isinstance(v, mutable) else v for k, v in opts.items()}
            if plot:
                lines = ax.plot(x, y, gid=gid, label=label, **opts)
                if reusable:
                    templates[index] = vars(lines[0]).copy()
            else:
                line = ax.add_line(Line2D(x, y, gid=gid, label=label, **opts))
                if reusable:
                    templates[index] = vars(line).copy()
            continue

        line = clone(template, x, y, gid, label or f"_child{len(ax._children)}")
        vertices.append(line.get_path().vertices)
        ax._children.append(line)
        # Let Matplotlib handle masked points, log minima and step paths.
        # Bound the temporary vertex array even for a large ensemble.
        if len(vertices) == 512:
            ax.update_datalim(np.concatenate(vertices))
            vertices.clear()
    if vertices:
        ax.update_datalim(np.concatenate(vertices))
