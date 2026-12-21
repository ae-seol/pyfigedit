"""Portable native Matplotlib zoom insets; helpers are embedded in exported code.

Insets copy plotted data independently of the parent Axes and its Figure.
The copies own their arrays, paths, norms
and transforms, so editing either view cannot modify its source data.
"""

from .range_math import _guard_tick_density


def _inset_sources(ax):
    import warnings

    from matplotlib.collections import (
        LineCollection,
        PathCollection,
        PolyCollection,
        QuadMesh,
    )
    from matplotlib.image import AxesImage
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    own = getattr(ax, "_pfe_overlay_owner", None)
    result = []
    for item in list(ax.lines) + list(ax.collections) + list(ax.images) + list(ax.patches):
        owner = getattr(item, "_pfe_overlay_owner", None)
        if owner is not None and not (owner == own and getattr(item, "_pfe_inset_data", False)):
            continue
        if not isinstance(
            item,
            (Line2D, LineCollection, PathCollection, PolyCollection, QuadMesh, AxesImage, Patch),
        ):
            raise ValueError(
                "Zoom inset does not support plotted artist "
                + type(item).__name__
                + ". Supported: lines, fills, scatter, images, meshes and patches."
            )
        result.append(item)
    omitted = [
        item
        for item in list(ax.artists) + list(ax.texts)
        if getattr(item, "_pfe_overlay_owner", None) is None
    ]
    if omitted:
        names = ", ".join(sorted({type(item).__name__ for item in omitted}))
        warnings.warn(
            "Zoom inset omits source annotations or auxiliary artists: " + names + ".",
            UserWarning,
            stacklevel=2,
        )
    return result


def _inset_copy_artist(item, ax, inset):
    import copy

    from matplotlib.collections import Collection
    from matplotlib.image import AxesImage
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    figure = ax.get_figure(root=False)
    memo = {
        id(ax): inset,
        id(figure): figure,
        id(ax.transData): inset.transData,
        id(ax.transAxes): inset.transAxes,
        id(ax.transLimits): inset.transLimits,
        id(ax.transScale): inset.transScale,
        id(ax.bbox): inset.bbox,
        id(ax.patch): inset.patch,
        id(ax.xaxis): inset.xaxis,
        id(ax.yaxis): inset.yaxis,
        id(ax.get_xaxis_transform()): inset.get_xaxis_transform(),
        id(ax.get_yaxis_transform()): inset.get_yaxis_transform(),
    }
    root = ax.get_figure(root=True)
    memo[id(root)] = root
    duplicate = copy.deepcopy(item, memo)
    duplicate._remove_method = None
    duplicate.set_gid(None)
    # A source picker belongs to the source editor, not to this copied view.
    duplicate._picker = None
    duplicate._pfe_inset_data = True
    duplicate._pfe_inset_copy = True
    if hasattr(duplicate, "_colorizer"):
        from matplotlib.cbook import CallbackRegistry

        # Deepcopy intentionally drops weak callback links. Reconnect this
        # mappable's own norm/colorizer, never a source colorbar or source data.
        duplicate._colorizer.callbacks = CallbackRegistry(signals=["changed"])
        duplicate.callbacks = CallbackRegistry(signals=["changed"])
        duplicate.set_norm(copy.deepcopy(item.norm))
        duplicate._id_colorizer = duplicate._colorizer.callbacks.connect(
            "changed", duplicate.changed
        )
        duplicate.colorbar = None
        duplicate.changed()
    if isinstance(duplicate, Line2D):
        # Rebuild cached transformed paths from independent original data.
        duplicate.set_data(
            copy.deepcopy(item.get_xdata(orig=True)), copy.deepcopy(item.get_ydata(orig=True))
        )
        inset.add_line(duplicate)
    elif isinstance(duplicate, Collection):
        inset.add_collection(duplicate, autolim=False)
    elif isinstance(duplicate, AxesImage):
        inset.add_image(duplicate)
    elif isinstance(duplicate, Patch):
        inset.add_patch(duplicate)
    else:
        raise ValueError("Unsupported zoom inset artist: " + type(item).__name__)
    return duplicate


def _tag_inset(inset, key):
    for item in inset.findobj():
        item._pfe_overlay_owner = key
    inset._pfe_overlay_owner = key


def _inset_axis_units(ax, inset):
    """Copy calibrated units and tick machinery without sharing an Axis."""
    import copy

    from matplotlib.category import UnitData

    figure = ax.get_figure(root=False)
    memo = {id(ax): inset, id(figure): figure, id(ax.xaxis): inset.xaxis, id(ax.yaxis): inset.yaxis}
    root = ax.get_figure(root=True)
    memo[id(root)] = root
    for source, target in ((ax.xaxis, inset.xaxis), (ax.yaxis, inset.yaxis)):
        converter = source.get_converter()
        if converter is not None:
            target.set_converter(copy.deepcopy(converter, memo))
        units = source.get_units()
        if type(units) is UnitData and id(units) not in memo:
            # Rebuild category bookkeeping. Keep the formatter/locator tied
            # to the *new* mapping, without deepcopy of itertools.count.
            categories = UnitData(list(units._mapping))
            memo[id(units)] = categories
            memo[id(units._mapping)] = categories._mapping
        target.set_units(copy.deepcopy(units, memo))
        for kind in ("major", "minor"):
            locator = copy.deepcopy(getattr(source, "get_" + kind + "_locator")(), memo)
            formatter = copy.deepcopy(getattr(source, "get_" + kind + "_formatter")(), memo)
            getattr(target, "set_" + kind + "_locator")(locator)
            getattr(target, "set_" + kind + "_formatter")(formatter)
        for name in (
            "isDefault_majloc",
            "isDefault_majfmt",
            "isDefault_minloc",
            "isDefault_minfmt",
        ):
            setattr(target, name, getattr(source, name))


def _remove_inset_group(inset):
    for item in getattr(inset, "_pfe_inset_auxiliaries", ()):
        parent = item.axes
        if parent is not None and item in parent._children:
            item._remove_method = parent._children.remove
            item.remove()
    parent = getattr(inset, "_pfe_inset_parent", None)
    if parent is not None and inset in parent.child_axes:
        inset._remove_method = parent.child_axes.remove
        inset.remove()


def _remove_inset(ax, key):
    """Remove a generated group, including auxiliaries left by primary removal."""
    for child in list(ax.child_axes):
        if getattr(child, "_pfe_overlay_owner", None) == key and child.get_gid() == key:
            _remove_inset_group(child)
    for item in list(ax.get_children()):
        if (
            getattr(item, "_pfe_overlay_owner", None) == key
            and getattr(item, "_pfe_inset_auxiliary", False)
            and item._remove_method is not None
        ):
            item.remove()


def _make_inset(ax, props, key=None):
    """Return a grouped, native 2D inset attached to ``ax.transAxes``.

    x/y/w/h are parent-panel fractions, with y measured from the top. ROI bounds
    inherit the parent's inversion and scale (including log base/symlog config).
    Reusing a key replaces its previous child Axes and zoom decorations. Visible
    source data is freshly copied on every call; unsupported plotted collections
    raise a diagnostic rather than silently producing an incomplete inset.
    """
    import copy
    import math

    import numpy as np
    from matplotlib.axes import Axes
    from matplotlib.colors import to_rgba
    from matplotlib.patches import ConnectionPatch, Rectangle
    from matplotlib.transforms import BboxTransformTo

    if getattr(ax, "name", None) != "rectilinear" or hasattr(ax, "zaxis"):
        raise ValueError("Zoom insets support native 2D rectilinear Matplotlib panels only.")
    key = key or props.get("id") or "new:inset"
    if getattr(ax, "_pfe_overlay_owner", None) == key:
        raise ValueError("An inset cannot use its own overlay key as its parent.")
    p = dict(props, kind="inset")
    x, y, width, height = (
        float(p.get(name, value))
        for name, value in (("x", 0.58), ("y", 0.08), ("w", 0.36), ("h", 0.36))
    )
    if not all(math.isfinite(value) for value in (x, y, width, height)) or min(width, height) <= 0:
        raise ValueError(
            "Inset x/y must be finite and width/height must be positive finite fractions."
        )
    ticksize = float(p.get("size", 7))
    linewidth = float(p.get("linewidth", 0.8))
    zorder = float(p.get("zorder", 5))
    if (
        not all(math.isfinite(value) for value in (ticksize, linewidth, zorder))
        or min(ticksize, linewidth) < 0
    ):
        raise ValueError(
            "Inset tick size, linewidth and zorder must be finite; sizes cannot be negative."
        )
    color = p.get("color", "#333333")
    facecolor = p.get("facecolor", ax.get_facecolor())
    to_rgba(color)
    to_rgba(facecolor)
    limits = []
    for axis_name in ("x", "y"):
        parent_limits = getattr(ax, "get_" + axis_name + "lim")()
        low = float(p.get(axis_name + "min", min(parent_limits)))
        high = float(p.get(axis_name + "max", max(parent_limits)))
        if not math.isfinite(low) or not math.isfinite(high) or low == high:
            raise ValueError("Inset ROI requires finite, distinct " + axis_name + " bounds.")
        low, high = sorted((low, high))
        scale = getattr(ax, "get_" + axis_name + "scale")()
        if scale == "log" and low <= 0:
            raise ValueError("Inset logarithmic " + axis_name + " bounds must be positive.")
        if scale == "logit" and not (0 < low < high < 1):
            raise ValueError("Inset logit " + axis_name + " bounds must lie between zero and one.")
        _guard_tick_density(getattr(ax, axis_name + "axis"), low, high)
        limits.append((low, high))
    sources = _inset_sources(ax)
    figure = ax.get_figure(root=True)
    previous = figure.findobj(lambda item: item.get_gid() == key)
    for item in previous:
        if (
            not isinstance(item, Axes)
            or getattr(item, "_pfe_overlay_owner", None) != key
            or getattr(item, "_pfe_new_props", {}).get("kind") != "inset"
        ):
            raise ValueError(
                "An authored artist or another overlay already uses inset key " + repr(key) + "."
            )
        if any(child is ax for child in item.findobj()):
            raise ValueError("An inset cannot be parented beneath its own generated group.")
    old_auxiliaries = [
        item
        for item in figure.findobj()
        if getattr(item, "_pfe_overlay_owner", None) == key
        and getattr(item, "_pfe_inset_auxiliary", False)
    ]
    inset = ax.inset_axes(
        [x, 1 - y - height, width, height],
        transform=ax.transAxes,
        zorder=zorder,
        facecolor=facecolor,
    )
    auxiliaries = []
    inset._pfe_inset_auxiliaries = auxiliaries
    inset._pfe_inset_parent = ax
    try:
        inset.set_in_layout(False)
        inset.set_xscale(copy.deepcopy(ax.xaxis._scale))
        inset.set_yscale(copy.deepcopy(ax.yaxis._scale))
        inset.set_aspect(ax.get_aspect(), adjustable="box", anchor=ax.get_anchor())
        _inset_axis_units(ax, inset)
        for item in sources:
            _inset_copy_artist(item, ax, inset)
        for axis_name, (low, high) in zip(("x", "y"), limits):
            if getattr(ax, axis_name + "axis").get_inverted() != bool(
                p.get(axis_name + "reverse", False)
            ):
                low, high = high, low
            getattr(inset, "set_" + axis_name + "lim")(low, high)
        inset.set_autoscale_on(False)
        ticks = bool(p.get("ticks", True))
        inset.tick_params(
            axis="both",
            which="both",
            labelsize=ticksize,
            colors=color,
            bottom=ticks,
            top=False,
            left=ticks,
            right=False,
            labelbottom=ticks,
            labelleft=ticks,
        )
        if not ticks:
            inset.xaxis.offsetText.set_visible(False)
            inset.yaxis.offsetText.set_visible(False)
        for spine in inset.spines.values():
            spine.set_color(color)
            spine.set_linewidth(linewidth)
        (xmin, xmax), (ymin, ymax) = limits
        # viewLim is a live Bbox, so native inset limit edits automatically move
        # the ROI box and all connector endpoints without callback state.
        roi_transform = BboxTransformTo(inset.viewLim) + ax.transData
        box = Rectangle(
            (0, 0),
            1,
            1,
            transform=roi_transform,
            fill=False,
            edgecolor=color,
            linewidth=linewidth,
            zorder=zorder - 0.1,
            clip_on=True,
        )
        box.set_visible(bool(p.get("visible", True)) and bool(p.get("showBox", True)))
        ax.add_artist(box)  # add_artist intentionally leaves source dataLim unchanged.
        auxiliaries.append(box)
        # Native ConnectionPatch artists use moving Axes transforms. Keeping
        # them separate from InsetIndicator permits connectors without a box.
        parent_box = ax.transData.transform([[xmin, ymin], [xmax, ymax]])
        parent_box = np.sort(parent_box, axis=0)
        inset_box = inset.get_window_extent()
        # Route labels away from diagonal connectors for the common case of
        # a magnified detail above or to the right of the original region.
        xside, yside = p.get("xside", "auto"), p.get("yside", "auto")
        if xside not in ("auto", "top", "bottom") or yside not in ("auto", "left", "right"):
            raise ValueError("Invalid inset tick position.")
        if ticks:
            linked = bool(p.get("connectors", True))
            xtop = xside == "top" or (
                xside == "auto" and linked and parent_box[1, 1] < inset_box.y0
            )
            yright = yside == "right" or (
                yside == "auto" and linked and parent_box[1, 0] < inset_box.x0
            )
            inset.tick_params(
                axis="x",
                which="both",
                bottom=not xtop,
                top=xtop,
                labelbottom=not xtop,
                labeltop=xtop,
            )
            inset.tick_params(
                axis="y",
                which="both",
                left=not yright,
                right=yright,
                labelleft=not yright,
                labelright=yright,
            )
            inset.tick_params(
                axis="both", which="major", length=2.7, pad=2, width=max(0.4, linewidth * 0.85)
            )
            if hasattr(inset.xaxis, "set_offset_position"):
                inset.xaxis.set_offset_position("top" if xtop else "bottom")
            inset.yaxis.set_offset_position("right" if yright else "left")
            inset.xaxis.offsetText.set_fontsize(ticksize)
            inset.yaxis.offsetText.set_fontsize(ticksize)
        left = parent_box[0, 0] < inset_box.x0
        right = parent_box[1, 0] < inset_box.x1
        bottom = parent_box[0, 1] < inset_box.y0
        top = parent_box[1, 1] < inset_box.y1
        active = (left ^ bottom, left == top, right == bottom, right ^ top)
        for corner, chosen in zip(((0, 0), (0, 1), (1, 0), (1, 1)), active):
            parent_corner = tuple(
                1 - c if p.get(d + "reverse", False) else c for c, d in zip(corner, "xy")
            )
            line = ConnectionPatch(
                xyA=corner,
                coordsA=inset.transAxes,
                xyB=parent_corner,
                coordsB=roi_transform,
                axesA=inset,
                axesB=ax,
                arrowstyle="-",
                shrinkA=0,
                shrinkB=0,
                clip_on=False,
                color=color,
                linewidth=linewidth,
                linestyle=p.get("linestyle", "-"),
                zorder=zorder - 0.2,
            )
            line.set_visible(
                bool(p.get("visible", True)) and bool(p.get("connectors", True)) and chosen
            )
            ax.add_artist(line)
            auxiliaries.append(line)
        visible = bool(p.get("visible", True))
        inset.set_visible(visible)
        inset.set_gid(key)
        inset._pfe_new_props = dict(p, x=x, y=y, w=width, h=height)
        inset._pfe_inset_parent = ax
        _tag_inset(inset, key)
        for item in auxiliaries:
            item._pfe_overlay_owner = key
            item._pfe_inset_auxiliary = True
            item.set_in_layout(False)
        # Commit replacement only after the full new group is valid.
        for child in previous:
            _remove_inset_group(child)
        for item in old_auxiliaries:
            parent = item.axes
            if parent is not None and item in parent._children:
                item._remove_method = parent._children.remove
                item.remove()
        return inset
    except Exception:
        _remove_inset_group(inset)
        raise
