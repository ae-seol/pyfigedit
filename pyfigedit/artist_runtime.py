"""Portable Matplotlib setters shared by the editor and exported style functions.

Keep this module free of editor imports.  ``artists.generate_code`` copies only
the helpers needed for the requested changes into a standalone function.
"""

from __future__ import annotations

from functools import partial
from urllib.parse import unquote

import numpy as np
from matplotlib.axes import Axes
from matplotlib.axis import Axis
from matplotlib.collections import Collection, PathCollection, QuadMesh
from matplotlib.colorbar import Colorbar
from matplotlib.colors import to_rgba, to_rgba_array
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.figure import Figure
from matplotlib.image import AxesImage
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.offsetbox import DrawingArea, VPacker
from matplotlib.patches import Ellipse, FancyArrowPatch, Patch, Rectangle
from matplotlib.text import Annotation, Text
from matplotlib.ticker import (
    AutoLocator,
    AutoMinorLocator,
    FixedLocator,
    LogLocator,
    MultipleLocator,
    NullLocator,
    StrMethodFormatter,
    SymmetricalLogLocator,
)
from matplotlib.transforms import ScaledTranslation

from .color_scale import _set_color_scales
from .insets import _make_inset, _remove_inset
from .spatial_clip import _clip_artist_to_box
from .range_math import _fit_spatial, _fit_view, _format_value, _guard_tick_density, _sample_at_x


def _units(ax):
    import re

    found = getattr(ax, "_pyfigedit_units", None)
    if found is not None:
        return tuple(found)

    def suffix(label):
        match = re.search(r"(?:\(([^()]{1,72})\)|\[([^\[\]]{1,72})\])\s*$", label)
        return (match.group(1) or match.group(2)).strip() if match else ""

    return suffix(ax.get_xlabel()), suffix(ax.get_ylabel())


def _line_identity(line, peers=None):
    """Ambiguous, unnamed traces cannot safely inherit edits after a reorder."""
    import hashlib

    label = str(line.get_label())
    if peers is None:
        # Standalone exports can check a single line without building an index.
        if line.axes is None:
            lines = _figure_lines(line.figure) if line.figure is not None else [line]
        else:
            lines = [other for other in line.axes.lines if _native(other)]
        count = len(lines)
        matches = sum(str(other.get_label()) == label for other in lines)
    else:
        count, matches = peers
    if count < 2 or (label and not label.startswith("_") and matches == 1):
        return ""
    values = line.get_data_3d() if hasattr(line, "get_data_3d") else line.get_xydata()
    return hashlib.sha256(np.ascontiguousarray(values).tobytes()).hexdigest()


def _axes(fig):
    axes = [ax for ax in fig.axes if not hasattr(ax, "_colorbar") and _native(ax)]
    for ax in axes:
        # SecondaryAxis is a calibrated ruler, not an independent plot.
        axes.extend(
            child
            for child in ax.child_axes
            if isinstance(child, Axes) and _native(child) and child not in axes
        )
    return axes


def _native(obj):
    return not hasattr(obj, "_pfe_new_props") and not hasattr(obj, "_pfe_overlay_owner")


def _figure_lines(fig):
    """Match both add_artist(Line2D) and fig.lines in a stable, shared order."""
    seen = set()
    lines = []
    for obj in (*fig.lines, *fig.artists):
        if (isinstance(obj, Line2D) and obj.axes is None and not hasattr(obj, "get_data_3d")
                and _native(obj) and id(obj) not in seen):
            lines.append(obj)
            seen.add(id(obj))
    return lines


def _by_gid(fig, gid):
    matches = fig.findobj(
        lambda item: item.get_gid() == gid and (_native(item) or hasattr(item, "_pfe_new_props"))
    )
    matches.extend(
        c for ax in fig.axes for c in ax.containers if getattr(c, "_pyfigedit_gid", None) == gid
    )
    if len(matches) != 1:
        raise KeyError(f"Artist gid {gid!r} is missing or is not unique")
    return getattr(matches[0], "_colorbar", matches[0])


def _colorbar_axis(bar):
    return bar.ax.yaxis if bar.orientation == "vertical" else bar.ax.xaxis


def _resolve(fig, key):
    """Resolve semantic gids or structural IDs without retaining original data."""
    if key == "fig":
        return fig
    if key.startswith(("gid:", "new:")):
        if key.startswith("new:"):
            return _by_gid(fig, key)
        gid, separator, child = key[4:].partition("/")
        owner = _by_gid(fig, unquote(gid))
        return _child(owner, child) if separator else owner
    parts = key.split(":")
    root = parts[0]
    if root.startswith("cb") and root[2:].isdigit():
        bar = [ax._colorbar for ax in fig.axes if hasattr(ax, "_colorbar")][int(root[2:])]
        return bar if len(parts) == 1 else _child(bar, parts[-1])
    owner = fig if root == "fig" else _axes(fig)[int(root[2:])]
    if len(parts) == 1:
        return owner
    return _child(owner, parts[-1])


def _legends(owner):
    """Keep the primary legend at index zero for existing project IDs."""
    if isinstance(owner, Figure):
        return [lg for lg in owner.legends if _native(lg)]
    main = owner.get_legend()
    return ([main] if main is not None and _native(main) else []) + [
        child for child in owner.artists
        if isinstance(child, Legend) and child is not main and _native(child)
    ]


def _child(owner, child):
    if child in ("barlabel", "barticks"):
        axis = _colorbar_axis(owner)
        return axis.label if child == "barlabel" else axis
    fixed = {
        "title": "title",
        "xlabel": "xaxis",
        "ylabel": "yaxis",
        "zlabel": "zaxis",
        "xticks": "xaxis",
        "yticks": "yaxis",
        "zticks": "zaxis",
    }
    if child in fixed:
        obj = getattr(owner, fixed[child])
        return obj.label if child in ("xlabel", "ylabel", "zlabel") else obj
    if child == "lefttitle":
        return owner._left_title
    if child == "righttitle":
        return owner._right_title
    groups = {
        "line": lambda: _figure_lines(owner) if isinstance(owner, Figure)
        else [x for x in owner.lines if _native(x)],
        "scatter": lambda: [
            x for x in owner.collections if isinstance(x, PathCollection) and _native(x)
        ],
        "image": lambda: [x for x in owner.images if _native(x)],
        "mesh": lambda: [x for x in owner.collections if isinstance(x, QuadMesh) and _native(x)],
        "bar": lambda: [x for x in owner.containers if isinstance(x, BarContainer) and _native(x)],
        "patch": lambda: [
            x
            for x in owner.patches
            if not any(x in b.patches for b in owner.containers if isinstance(b, BarContainer))
            and _native(x)
        ],
        "collection": lambda: [
            x
            for x in owner.collections
            if not isinstance(x, (PathCollection, QuadMesh)) and _native(x)
        ],
        "text": lambda: [x for x in owner.texts if _native(x)],
        "legend": lambda: _legends(owner),
    }
    for prefix, get_items in groups.items():
        if child.startswith(prefix) and child[len(prefix) :].isdigit():
            return get_items()[int(child[len(prefix) :])]
    raise KeyError(f"Unrecognized child artist {child!r}")


def _kind(obj):
    if isinstance(obj, Figure):
        return "figure"
    if isinstance(obj, Colorbar):
        return "colorbar"
    if isinstance(obj, Axes):
        return "axes"
    if isinstance(obj, Axis):
        return "ticks"
    if isinstance(obj, Legend):
        return "legend"
    if isinstance(obj, Text):
        return "text"
    if isinstance(obj, Line2D):
        return "line"
    if isinstance(obj, PathCollection):
        return "scatter"
    if isinstance(obj, (AxesImage, QuadMesh)):
        return "image"
    if isinstance(obj, BarContainer):
        return "bar"
    if isinstance(obj, (Patch, Collection)):
        return "patch"
    raise TypeError(f"Unsupported artist type: {type(obj).__name__}")


def _common(obj, props, names):
    for name in names:
        if name in props and props[name] is not None:
            value = props[name]
            if name in ("color", "facecolor", "edgecolor", "markerfacecolor", "markeredgecolor"):
                value = _retain_color_alpha(obj, name, value)
            getattr(obj, "set_" + name)(value)


def _retain_color_alpha(obj, prop, value):
    """An RGB edit changes hue while preserving an authored embedded alpha."""
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return value
    try:
        old = to_rgba_array(getattr(obj, "get_" + prop)())
        if len(old) and np.any((old[:, 3] > 0) & (old[:, 3] < 1)):
            new = np.tile(to_rgba(value), (len(old), 1))
            new[:, 3] = old[:, 3]
            return tuple(new[0]) if len(new) == 1 else new
    except (ValueError, TypeError, AttributeError):
        pass
    return value


def _edit_figure(fig, obj, p):
    if "width" in p or "height" in p:
        size = fig.get_size_inches() * 25.4
        fig.set_size_inches(
            float(p.get("width", size[0])) / 25.4,
            float(p.get("height", size[1])) / 25.4,
            forward=False,
        )
    _common(obj, p, ("facecolor",))


def _position(fig, ax, p):
    if any(k in p for k in ("x", "y", "w", "h")):
        box = ax.get_position()
        x, y, w, h = box.x0, 1 - box.y1, box.width, box.height
        x, y, w, h = (float(p.get(k, old)) for k, old in zip(("x", "y", "w", "h"), (x, y, w, h)))
        if w <= 0 or h <= 0:
            raise ValueError("Axes width and height must be positive")
        ax.set_axes_locator(None)
        ax.set_position([x, 1 - y - h, w, h])
        ax.set_in_layout(False)


def _freeze_layout(fig):
    """Finish automatic layout before honoring explicit manual placement."""
    if fig.get_layout_engine() is not None and not getattr(fig, "_pfe_layout_frozen", False):
        renderer = fig._get_renderer()
        fig.draw(renderer)
        fig.set_layout_engine("none")
        fig._pfe_layout_frozen = True


def _height_source(ax):
    if ax.name != "rectilinear":
        return None
    for data in [*ax.images, *ax.collections]:
        if isinstance(data, (AxesImage, QuadMesh)) and data.get_visible():
            a = data.get_array()
            if a is not None and a.ndim in (2, 3) and min(a.shape[:2]) > 1:
                return data
    return None


def _style_spatial_grid(view, p):
    """Axes3D generates its grid from each axis' 3D grid specification."""
    for axis in (view.xaxis, view.yaxis, view.zaxis):
        grid = axis._axinfo["grid"]
        if "gridcolor" in p or "gridalpha" in p:
            alpha = p.get("gridalpha", to_rgba(grid["color"])[3])
            grid["color"] = to_rgba(p.get("gridcolor", grid["color"]), alpha)
        if "gridstyle" in p:
            # Matplotlib 3.10 collections only accept the capitalized spelling.
            # A dash-free collection can still draw a solid stroke.
            hidden = str(p["gridstyle"]).lower() == "none"
            grid["linestyle"] = "None" if hidden else p["gridstyle"]
            axis.gridlines.set_visible(not hidden)
        if "gridwidth" in p:
            grid["linewidth"] = p["gridwidth"]


def _set_camera(fig, ax, p):
    """Render a derived surface without replacing the source measurement array."""
    native = ax.name == "3d"
    old = getattr(ax, "_pfe_surface_axes", None)
    view = old if old is not None else ax
    azimuth = float(p.get("azimuth", getattr(view, "azim", -55)))
    elevation = float(p.get("elevation", getattr(view, "elev", 30)))
    roll = float(p.get("roll", getattr(view, "roll", 0)))
    camera = p.get(
        "projection", "ortho" if np.isinf(getattr(view, "_focal_length", 1)) else "persp"
    )
    if old is not None:
        old.remove()
        ax.set_visible(getattr(ax, "_pfe_source_visible", True))
        del ax._pfe_surface_axes
    if not native:
        if not p.get("surface", old is not None):
            return
        src = _height_source(ax)
        if src is None:
            raise ValueError("Choose a visible two-dimensional map.")
        if ax.get_xscale() != "linear" or ax.get_yscale() != "linear":
            raise ValueError("A surface needs linear X and Y scales.")
        data = np.ma.asarray(src.get_array())
        rows, cols = data.shape[:2]
        count = int(p.get("meshSize", 64))
        ii = np.linspace(0, rows - 1, min(count, rows), dtype=int)
        jj = np.linspace(0, cols - 1, min(count, cols), dtype=int)
        z = data[np.ix_(ii, jj)].astype(float)
        if isinstance(src, AxesImage):
            x0, x1, y0, y1 = src.get_extent()
            if src.origin == "upper":
                y0, y1 = y1, y0
            x, y = np.meshgrid(
                x0 + (jj + 0.5) * (x1 - x0) / cols, y0 + (ii + 0.5) * (y1 - y0) / rows
            )
        else:
            coords = src.get_coordinates()
            if coords.shape[:2] == (rows + 1, cols + 1):
                centers = sum(coords[np.ix_(ii + i, jj + j)] for i in (0, 1) for j in (0, 1)) / 4
            elif coords.shape[:2] == (rows, cols):
                centers = coords[np.ix_(ii, jj)]
            else:
                raise ValueError("This mesh cannot be mapped to XY centers.")
            x, y = centers[..., 0], centers[..., 1]
        rgb = z.ndim == 3
        if rgb:
            if z.shape[-1] not in (3, 4):
                raise ValueError("Use a scalar map or an RGB image.")
            pixels = z[..., :3]
            if np.issubdtype(data.dtype, np.integer):
                pixels = pixels / np.iinfo(data.dtype).max
            z = np.ma.sum(pixels * np.asarray([0.2126, 0.7152, 0.0722]), axis=-1)
            if data.shape[-1] == 4:
                z = np.ma.masked_where(data[np.ix_(ii, jj)][..., 3] == 0, z)
        z = np.ma.masked_invalid(z)
        if not z.count():
            raise ValueError("No finite heights to display.")
        _freeze_layout(fig)
        ax._pfe_source_visible = ax.get_visible()
        left, bottom, w, h = ax.get_position().bounds
        has_bar = getattr(src, "colorbar", None) is not None
        loc = (left + (0.045 if has_bar else 0.10) * w, bottom + 0.10 * h, 0.80 * w, 0.81 * h)
        ax.set_visible(False)
        view = fig.add_axes(
            loc, projection="3d", facecolor=ax.get_facecolor(), visible=ax._pfe_source_visible
        )
        view._pfe_overlay_owner = "surface"
        ax._pfe_surface_axes = view
        options = (
            {"facecolors": np.clip(pixels, 0, 1), "shade": False}
            if rgb
            else {"cmap": src.get_cmap(), "norm": src.norm}
        )
        view.plot_surface(
            x, y, z, rcount=len(ii), ccount=len(jj), linewidth=0, antialiased=False, **options
        )
        view.set_xlim(ax.get_xlim(), view_margin=0)
        view.set_ylim(ax.get_ylim(), view_margin=0)
        view.set_box_aspect((1, 1, float(p.get("zAspect", 0.7))))
        for source, label in [
            (ax.xaxis.label, view.xaxis.label),
            (ax.yaxis.label, view.yaxis.label),
            (ax.title, view.title),
            (ax._left_title, view._left_title),
            (ax._right_title, view._right_title),
        ]:
            label.set_text(source.get_text())
            label.set_fontproperties(source.get_fontproperties())
            label.set_color(source.get_color())
        size = min(9, max(5, ax.xaxis.label.get_fontsize() * 0.82))
        from matplotlib.ticker import MaxNLocator

        for dimension in (view.xaxis, view.yaxis, view.zaxis):
            dimension.set_major_locator(MaxNLocator(nbins=4))
        view.tick_params(axis="both", labelsize=size, pad=1)
        view.xaxis.labelpad = view.yaxis.labelpad = 1.5
        view.zaxis.labelpad = 1
        bar = getattr(src, "colorbar", None)
        zlabel = "Brightness" if rgb else ""
        if not rgb and bar is not None:
            zlabel = bar.ax.get_ylabel() if bar.orientation == "vertical" else bar.ax.get_xlabel()
        if not zlabel and not rgb:
            name = src.get_label()
            if isinstance(name, str) and not name.startswith("_"):
                zlabel = name
        view.set_zlabel(p.get("zLabel", zlabel), fontsize=size)
        for axis in (view.xaxis, view.yaxis, view.zaxis):
            axis.label.set_clip_on(False)
        for text in ax.texts:
            if text.get_visible() and (
                getattr(text, "_pfe_new_props", {}).get("kind") == "note"
                or text.get_transform() == ax.transAxes
            ):
                copied = view.text2D(
                    *text.get_position(),
                    text.get_text(),
                    transform=text.get_transform(),
                    color=text.get_color(),
                    fontproperties=text.get_fontproperties(),
                    rotation=text.get_rotation(),
                    ha=text.get_ha(),
                    va=text.get_va(),
                    clip_on=False,
                )
                copied._pfe_overlay_owner = "surface"
    elif "zLabel" in p:
        view.set_zlabel(p["zLabel"])
    if not native:
        _style_spatial_grid(view, p)
    if "grid3D" in p:
        view.grid(p["grid3D"])
    reveal_box = native and p.get("box3D") and not view._axis3don
    if "box3D" in p:
        view.set_axis_on() if p["box3D"] else view.set_axis_off()
    vertical = "xyz"[getattr(view, "_vertical_axis", 2)]
    view.view_init(elev=elevation, azim=azimuth, roll=roll, vertical_axis=vertical)
    if "projection" in p or not native:
        view.set_proj_type(camera)
    if native and "zAspect" in p:
        # Matplotlib stores the aspect in camera order. Its setter expects XYZ.
        b = view._roll_to_vertical(view.get_box_aspect())
        view.set_box_aspect((b[0], b[1], b[0] * float(p["zAspect"])))
    if reveal_box:
        # Models authored without axes can use the full canvas. Leave room
        # for tick labels when the user asks to display the XYZ box.
        b = view.get_box_aspect().copy()
        view.set_box_aspect(view._roll_to_vertical(b), zoom=0.84)
        if np.linalg.norm(view.get_box_aspect()) > np.linalg.norm(b):
            view._box_aspect = b
    ax._pfe_camera_settings = {k: v for k, v in p.items() if k in ("meshSize", "zAspect", "zLabel")}


def _axis_scale(obj, dim, p):
    name = dim + "scale"
    threshold = dim + "linthresh"
    if name not in p and threshold not in p:
        return
    axis = getattr(obj, dim + "axis", None)
    spatial = obj.name == "3d"
    if axis is None or (spatial and not hasattr(obj, "_get_scaled_limits")):
        raise ValueError("This Matplotlib version does not support 3D scale changes.")
    scale = p.get(name, axis.get_scale())
    if scale == axis.get_scale() and (scale != "symlog" or threshold not in p):
        return
    params = {}
    if scale == "symlog" and threshold in p:
        params["linthresh"] = p[threshold]
        if axis.get_scale() == "symlog":
            transform = axis.get_transform()
            params.update(base=transform.base, linscale=transform.linscale)
    getattr(obj, "set_" + name)(scale, **params)
    if scale not in ("log", "logit"):
        return
    lo, hi = getattr(obj, "get_" + dim + "lim")()
    if min(lo, hi) > 0 and (scale == "log" or max(lo, hi) < 1):
        return
    # A fixed linear view can keep invalid endpoints after set_*scale.
    # Fit only where an endpoint was not supplied by the user.
    if not all(dim + side in p for side in ("min", "max")):
        fit = _fit_spatial if spatial else _fit_view
        try:
            lo, hi = fit(obj, dim, "data", 0.05)
        except ValueError as exc:
            raise ValueError(f"Cannot fit {dim.upper()} to {scale}. Check the data or try SymLog.") from exc
    lo, hi = p.get(dim + "min", lo), p.get(dim + "max", hi)
    if min(lo, hi) <= 0 or (scale == "logit" and max(lo, hi) >= 1):
        raise ValueError(f"Check the {dim.upper()} limits for {scale} or try SymLog.")
    getattr(obj, "set_" + dim + "lim")(lo, hi, **({"view_margin": 0} if spatial else {}))


def _edit_axes(fig, obj, p):
    _position(fig, obj, p)
    _common(obj, p, ("visible", "zorder"))
    _preserve_explicit_limits(obj, p)
    _axis_scale(obj, "z", p)
    for axis in ("x", "y"):
        _axis_scale(obj, axis, p)
        lo, hi = axis + "min", axis + "max"
        if lo in p or hi in p:
            limits = getattr(obj, "get_" + axis + "lim")()
            low, high = p.get(lo, limits[0]), p.get(hi, limits[1])
            if low == high:
                raise ValueError(f"{axis.upper()} limits must be different")
            scale = getattr(obj, "get_" + axis + "scale")()
            if scale == "log" and min(low, high) <= 0:
                raise ValueError(f"Logarithmic {axis.upper()} limits must be positive")
            if scale == "logit" and not (0 < min(low, high) < max(low, high) < 1):
                raise ValueError(f"Logit {axis.upper()} limits must lie between zero and one")
            _guard_tick_density(getattr(obj, axis + "axis"), low, high)
            extra = {"view_margin": 0} if obj.name == "3d" else {}
            getattr(obj, "set_" + axis + "lim")(low, high, **extra)
    if "aspect" in p:
        value = p["aspect"]
        obj.set_aspect(value if value in ("auto", "equal") else float(value))
    _common(obj, p, ("facecolor",))
    if obj.name == "3d":
        _style_spatial_grid(obj, p)
        return
    grid_style = {
        out: p[key]
        for key, out in (
            ("gridalpha", "grid_alpha"),
            ("gridwidth", "grid_linewidth"),
            ("gridstyle", "grid_linestyle"),
        )
        if key in p
    }
    if grid_style:
        # grid(False, **style) would turn the grid back on. Tick parameters
        # update hidden strokes and newly created ticks without toggling them.
        obj.tick_params(axis="both", which="major", **grid_style)
    for axis, name in (("x", "gridX"), ("y", "gridY")):
        if name in p:
            obj.grid(bool(p[name]), axis=axis, which="major")
        if "gridcolor" in p:
            for line in getattr(obj, "get_" + axis + "gridlines")():
                line.set_color(_retain_color_alpha(line, "color", p["gridcolor"]))
    for name, spine in obj.spines.items():
        if "spines" in p:
            spine.set_visible(
                {"left": "l", "right": "r", "top": "t", "bottom": "b"}.get(name, "") in p["spines"]
            )
        if "spinecolor" in p:
            spine.set_edgecolor(_retain_color_alpha(spine, "edgecolor", p["spinecolor"]))
        if "spinewidth" in p:
            spine.set_linewidth(p["spinewidth"])


def _preserve_explicit_limits(obj, p):
    peers = {obj}
    for axis in ("x", "y"):
        if any(axis + endpoint in p for endpoint in ("min", "max")):
            peers.update(getattr(obj, "get_shared_" + axis + "_axes")().get_siblings(obj))
    changes = []
    for peer in peers:
        aspect = p.get("aspect", peer.get_aspect()) if peer is obj else peer.get_aspect()
        if (
            aspect != "auto"
            and peer.get_adjustable() == "datalim"
            and any(k in p for k in ("xmin", "xmax", "ymin", "ymax"))
        ):
            if len(peer._twinned_axes.get_siblings(peer)) > 1:
                raise ValueError(
                    "Explicit limits with fixed aspect and twinned axes cannot be preserved; use aspect='auto'"
                )
            changes.append(peer)
    for peer in changes:
        peer.set_adjustable("box")


def _figure_translation(fig, dx, dy):
    """A displacement scales with the paper but never includes a crop origin."""
    from matplotlib.transforms import AffineDeltaTransform

    return ScaledTranslation(dx, -dy, AffineDeltaTransform(fig.transFigure))


def _annotation_transform(obj, original_coords, dx, dy, renderer):
    return obj._get_xy_transform(renderer, original_coords) + _figure_translation(
        obj.get_figure(), dx, dy
    )


def _offset_text(fig, obj, p):
    if "dx" not in p and "dy" not in p:
        return
    dx, dy = float(p.get("dx", 0)), float(p.get("dy", 0))
    if isinstance(obj, Annotation):
        if not hasattr(obj, "_pfe_anncoords"):
            obj._pfe_anncoords = obj.anncoords
        obj.anncoords = partial(_annotation_transform, obj, obj._pfe_anncoords, dx, dy)
    else:
        if not hasattr(obj, "_pfe_transform"):
            obj._pfe_transform = obj.get_transform()
        obj.set_transform(obj._pfe_transform + _figure_translation(fig, dx, dy))
    obj._pfe_offset = (dx, dy)


def _families(value):
    return [name.strip() for name in value.split(",") if name.strip()]


def _edit_text(fig, obj, p):
    _common(
        obj, p, ("text", "color", "weight", "style", "rotation", "ha", "va", "alpha", "visible")
    )
    if "size" in p:
        obj.set_fontsize(p["size"])
    if "family" in p:
        obj.set_fontfamily(_families(p["family"]))
    if "mathfamily" in p:
        obj.set_math_fontfamily(p["mathfamily"])
    if "text" in p and "$" in p["text"]:
        obj.set_parse_math(True)
    _offset_text(fig, obj, p)


def _edit_line(fig, obj, p):
    if "dx" in p or "dy" in p:
        if obj.axes is not None:
            raise ValueError("Data coordinates are locked. Move the axes instead.")
        _offset_text(fig, obj, p)
    if "label" in p and obj.axes is not None:
        for group in obj.axes.containers:
            if isinstance(group, ErrorbarContainer) and group.lines[0] is obj:
                # Matplotlib puts the label on the container. Also assigning
                # the data line a label creates a second key on legend rebuild.
                group.set_label(p["label"])
                p = {k: v for k, v in p.items() if k != "label"}
                break
    _common(
        obj,
        p,
        (
            "label",
            "color",
            "linewidth",
            "linestyle",
            "marker",
            "markersize",
            "markevery",
            "markerfacecolor",
            "markeredgecolor",
            "markeredgewidth",
            "alpha",
            "visible",
            "zorder",
            "rasterized",
        ),
    )


def _prepare_colorbars(fig):
    """Repair Matplotlib callbacks and remove hooks after a Figure deepcopy."""
    bars = [ax._colorbar for ax in fig.axes if hasattr(ax, "_colorbar")]
    for cb in bars:
        for child in cb.ax._children:
            child._remove_method = cb.ax._children.remove
        registry = cb.mappable.callbacks
        attached = False
        for cid, ref in list(registry.callbacks.get("changed", {}).items()):
            callback = ref()
            owner = getattr(callback, "__self__", None)
            if isinstance(owner, Colorbar):
                if owner not in bars:
                    registry.disconnect(cid)
                elif owner is cb:
                    attached = True
        if not attached:
            cb.mappable.colorbar_cid = registry.connect("changed", cb.update_normal)
        if getattr(cb.mappable, "colorbar", None) not in bars:
            cb.mappable.colorbar = cb


def _color_map(obj, name):
    """Rebuild a palette on a fresh mappable, retaining the data normalization."""
    import re

    from matplotlib import colormaps
    from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap

    original = obj.get_cmap()
    base = name.removesuffix("_r")
    bins = int(obj.norm.Ncmap) if isinstance(obj.norm, BoundaryNorm) else None
    if bins is not None and not 1 <= bins <= 65536:
        raise ValueError("Unsupported BoundaryNorm color count.")
    if base.startswith(("gradient:", "steps:")):
        kind, stops = base.split(":", 1)
        colors = stops.split(",")
        if not 2 <= len(colors) <= 24 or not all(
            re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors
        ):
            raise ValueError("Provide 2–24 #RRGGBB colors.")
        if name.endswith("_r"):
            colors.reverse()
        if kind == "steps":
            if bins is not None and bins != len(colors):
                raise ValueError(f"This BoundaryNorm needs {bins} colors or a continuous map.")
            mapped = ListedColormap(colors, name=name)
        else:
            mapped = LinearSegmentedColormap.from_list(name, colors, N=bins or 256)
    elif original.name == name:
        return original
    elif original.name.removesuffix("_r") == base:
        # Locally defined maps do not necessarily belong to the global registry.
        mapped = original.reversed(name=name)
    else:
        mapped = colormaps[name]
    if bins is not None and mapped.N != bins:
        # BoundaryNorm yields integer color indices. A 256-step palette applied
        # verbatim to three indices would sample only its first three shades.
        mapped = mapped.resampled(bins)
    # Preserve authors' missing-data and out-of-range sentinel colors. Implicit
    # endpoints still follow the new palette.
    special = {"bad": original.get_bad()}
    for side in ("under", "over"):
        color = getattr(original, "_rgba_" + side, None)
        if color is not None:
            special[side] = color
    return mapped.with_extremes(**special)


def _mapped(obj, p):
    if "cmap" in p:
        obj.set_cmap(_color_map(obj, p["cmap"]))


def _edit_color_scales(fig, specs):
    entries = []
    for key, p in sorted(specs.items()):
        target = _resolve(fig, key)
        entries.append((getattr(target, "mappable", target), p))
    return _set_color_scales(fig, entries)


def _edit_scatter(fig, obj, p):
    _common(obj, p, ("label", "alpha", "visible", "zorder", "rasterized"))
    if "marker" in p:
        from matplotlib.markers import MarkerStyle

        marker = MarkerStyle(p["marker"])
        obj.set_paths([marker.get_path().transformed(marker.get_transform())])
        if not marker.is_filled():
            if not len(obj.get_edgecolors()) and "edgecolor" not in p:
                obj.set_edgecolor("face")
            if not np.any(obj.get_linewidths()) and "linewidth" not in p:
                obj.set_linewidth(0.8)
    if "linewidth" in p:
        obj.set_linewidth(p["linewidth"])
    if "color" in p:
        if obj.get_array() is not None:
            raise ValueError(
                "Scalar-mapped scatter uses cmap and vmin/vmax; its data colors cannot be replaced"
            )
        obj.set_facecolor(_retain_color_alpha(obj, "facecolor", p["color"]))
    if "edgecolor" in p:
        obj.set_edgecolor(_retain_color_alpha(obj, "edgecolor", p["edgecolor"]))
    if "size" in p:
        obj.set_sizes([float(p["size"])])
    _mapped(obj, p)


def _edit_image(fig, obj, p):
    _common(obj, p, ("alpha", "visible", "zorder", "interpolation", "rasterized"))
    _mapped(obj, p)


def _error_style(stem, style):
    """Restyle uncertainty glyphs while keeping every measured endpoint."""
    from matplotlib.collections import PolyCollection

    ax = stem.axes
    for group in ax.containers:
        if not isinstance(group, ErrorbarContainer) or stem not in group.lines[2]:
            continue
        line, caps, bars = group.lines
        index = bars.index(stem)
        horizontal = group.has_xerr and index == 0
        if len(caps) not in (0, 2 * len(bars)):
            raise ValueError("Edit one-sided limit caps individually.")
        parts = caps[index * 2 : index * 2 + 2]
        for child in getattr(stem, "_pfe_error_artists", []):
            child.remove()
        stem._pfe_error_artists = []
        stem._pfe_error_style = style
        if line is not None:
            line._pfe_error_style = style
        stem.set_visible(style not in ("band", "hidden"))
        for cap in parts:
            cap.set_visible(False)
        if style in ("bars", "hidden"):
            return
        segments = stem.get_segments()
        pair = np.asarray(
            [s if np.shape(s) == (2, 2) else np.full((2, 2), np.nan) for s in segments]
        )
        if not len(pair):
            return
        colors = stem.get_edgecolors()
        ink = colors[0] if len(colors) else "#333333"
        if style == "band":
            # Adjacent endpoint pairs form patches. A missing error value
            # breaks the band instead of bridging the gap.
            keep = np.isfinite(pair).all(axis=(1, 2))
            runs = np.split(pair, np.flatnonzero(~keep) + 1)
            faces = []
            for run in runs:
                run = run[np.isfinite(run).all(axis=(1, 2))]
                if len(run) > 1:
                    faces.append(np.concatenate((run[:, 0], run[::-1, 1])))
            if not faces:
                raise ValueError("An error band needs at least two consecutive intervals.")
            band = PolyCollection(
                faces,
                facecolors=[ink],
                alpha=float(to_rgba(ink)[3]) * 0.22,
                edgecolors="none",
                zorder=stem.get_zorder() - 0.1,
            )
            band._pfe_overlay_owner = "error-band"
            ax.add_collection(band, autolim=False)
            stem._pfe_error_artists.append(band)
            return
        markers = {
            "caps": ("|", "|") if horizontal else ("_", "_"),
            "dots": ("o", "o"),
            "triangles": ("<", ">") if horizontal else ("v", "^"),
        }
        for i, marker in enumerate(markers[style]):
            if parts:
                parts[i].set_marker(marker)
                parts[i].set_visible(True)
            else:
                cap = Line2D(
                    *pair[:, i].T,
                    marker=marker,
                    markersize=6,
                    linestyle="none",
                    color=ink,
                    zorder=stem.get_zorder(),
                )
                cap._pfe_overlay_owner = "error-cap"
                ax.add_artist(cap)
                stem._pfe_error_artists.append(cap)
        return
    raise ValueError("Select an error-bar series.")


def _surface_options(obj, p):
    if type(obj).__name__ != "Poly3DCollection":
        raise ValueError("Select a native 3D surface.")
    style = {
        k: p[k]
        for k in ("surfaceMode", "meshColor", "meshWidth", "meshStyle", "depthSort")
        if k in p
    }
    mode = style.get("surfaceMode", "source")
    if mode == "mesh":
        obj.set_facecolor("none")
        if hasattr(obj, "_segslices") and not len(obj._facecolor3d):
            # Matplotlib 3.10 zips faces with their colors before sorting.
            # Keep one transparent entry for that sort, even for wireframes.
            obj._facecolor3d = np.zeros((1, 4))
    if mode == "solid":
        obj.set_edgecolor("none")
        obj.set_linewidth(0)
    elif mode in ("mesh", "both") or style.keys() & {"meshColor", "meshWidth", "meshStyle"}:
        edge = obj._edgecolor3d
        color = edge[0] if not isinstance(edge, str) and len(edge) else "#354d65"
        width = obj.get_linewidths()
        obj.set_edgecolor(style.get("meshColor", color))
        obj.set_linewidth(
            style.get("meshWidth", float(width[0]) if len(width) and width[0] > 0 else 0.5)
        )
        if "meshStyle" in style:
            obj.set_linestyle(style["meshStyle"])
        if mode == "source":
            style["surfaceMode"] = "both"
    if "depthSort" in style:
        obj.set_zsort(style["depthSort"])
    obj._pfe_surface_style = style


def _subdivide_contours(obj, count):
    if not hasattr(obj, "_pfe_level_grid"):
        raise ValueError("Finer contours require the original field on a grid.")
    old = getattr(obj, "_pfe_extra_contours", None)
    if old is not None:
        old.remove()
        del obj._pfe_extra_contours
    obj._pfe_level_density = count
    if count == "1" or not obj.get_visible():
        return
    levels = np.array(obj.levels, float)
    if len(levels) * int(count) > 2048:
        raise ValueError("Choose fewer contour intervals.")
    steps = np.arange(1, int(count)) / int(count)
    mid = (levels[:-1, None] + np.diff(levels)[:, None] * steps).ravel()
    ax = obj.axes
    dims = "xyz" if ax.name == "3d" else "xy"
    limits = {d: getattr(ax, "get_" + d + "lim")() for d in dims}
    extra = ax.contour(
        *obj._pfe_level_grid,
        levels=mid,
        cmap=obj.get_cmap(),
        norm=obj.norm,
        linewidths=obj.get_linewidths(),
        alpha=obj.get_alpha(),
        zorder=obj.get_zorder(),
    )
    extra._pfe_overlay_owner = "contour-density"
    obj._pfe_extra_contours = extra
    for d, span in limits.items():
        if getattr(ax, "get_" + d + "lim")() != span:
            getattr(ax, "set_" + d + "lim")(
                *span, auto=None, **({"view_margin": 0} if ax.name == "3d" else {})
            )


def _edit_patch(fig, obj, p):
    if p.keys() & {"vectorLength", "headRatio", "pivot", "normalize"}:
        if not hasattr(obj, "_pfe_vectors"):
            raise ValueError("Arrow controls require the original XYZ and UVW vectors.")
        origins, vectors, previous = obj._pfe_vectors
        spec = {
            "length": p.get("vectorLength", previous["length"]),
            "arrow_length_ratio": p.get("headRatio", previous["arrow_length_ratio"]),
            "pivot": p.get("pivot", previous["pivot"]),
            "normalize": p.get("normalize", previous["normalize"]),
        }
        # Build display segments on a private axes so source limits, ordering,
        # colors, the legend and the original XYZ/UVW arrays stay untouched.
        scratch = Figure(layout="none").add_subplot(projection="3d")
        glyphs = scratch.quiver(*origins.T, *vectors.T, **spec)
        obj.set_segments(glyphs._segments3d)
        obj._pfe_vectors = (origins, vectors, spec)
    _mapped(obj, p)
    if isinstance(obj, Collection) and str(p.get("linestyle", "")).lower() == "none":
        # Matplotlib collections normalize "none" to a solid dash pattern.
        # Suppress the border while keeping the filled area and samples.
        p = {**p, "linestyle": "None", "linewidth": 0}
        obj._pfe_no_stroke = True
    if (
        isinstance(obj, Collection)
        and obj.get_array() is not None
        and any(key in p for key in ("facecolor", "edgecolor"))
    ):
        raise ValueError("Scalar-mapped collections use their linked colorbar's cmap and vmin/vmax")
    _common(
        obj,
        p,
        (
            "label",
            "facecolor",
            "edgecolor",
            "linewidth",
            "linestyle",
            "alpha",
            "hatch",
            "visible",
            "zorder",
            "rasterized",
        ),
    )
    if "errorStyle" in p:
        _error_style(obj, p["errorStyle"])
    if p.keys() & {"surfaceMode","meshColor","meshWidth","meshStyle","depthSort"}:
        _surface_options(obj,p)
    if "levelDensity" in p:
        _subdivide_contours(obj,p["levelDensity"])


def _edit_bar(fig, obj, p):
    if "label" in p:
        obj.set_label(p["label"])
    for patch in obj.patches:
        _edit_patch(fig, patch, {k: v for k, v in p.items() if k != "label"})


def _auto_locator(axis):
    scale = axis.get_scale()
    if scale == "log":
        return LogLocator(base=getattr(axis._scale, "base", 10))
    if scale == "symlog":
        transform = axis.get_transform()
        return SymmetricalLogLocator(transform=transform)
    return AutoLocator()


def _shift_tick_labels(fig, obj, p):
    """Keep the labels registered with data positions along the measured axis."""
    if obj.axis_name == "x":
        dx, dy = 0.0, float(p.get("dy", 0))
    else:
        dx, dy = float(p.get("dx", 0)), 0.0
    # Preserve the independent axis title's physical anchor. Otherwise
    # Matplotlib moves it along with a tick label's bounding box and a grouped
    # tick+label gesture moves it twice.
    if obj._autolabelpos and obj.label.get_text():
        renderer = fig._get_renderer()
        obj._update_ticks()
        obj._update_label_position(renderer)
        display = obj.label.get_transform().transform(obj.label.get_position())
        obj.set_label_coords(*obj.axes.transAxes.inverted().transform(display))
    for tick in obj.get_major_ticks():
        for text in (tick.label1, tick.label2):
            _offset_text(fig, text, {"dx": dx, "dy": dy})
    obj._pfe_offset = (dx, dy)


def _reserve_ticks(obj):
    """Defer an authored fixed step when this same edit replaces the locator.

    Range setters run first. Before the new positions are applied, a grid or
    axis style edit can ask the old locator for all ticks in the new view.
    """
    if isinstance(obj.get_major_locator(), MultipleLocator):
        if not hasattr(obj, "_pfe_tick_defaults"):
            obj._pfe_tick_defaults = (obj.get_major_locator(), obj.get_major_formatter())
        obj.set_major_locator(NullLocator())
        bar = getattr(obj.axes, "_colorbar", None)
        if bar is not None:
            bar.locator = obj.get_major_locator()


def _edit_ticks(fig, obj, p):
    if any(key in p for key in ("step", "values", "labels", "format")) and not hasattr(
        obj, "_pfe_tick_defaults"
    ):
        obj._pfe_tick_defaults = (obj.get_major_locator(), obj.get_major_formatter())
    kwargs = {
        out: p[key]
        for key, out in (
            ("size", "labelsize"),
            ("rotation", "labelrotation"),
            ("pad", "pad"),
            ("length", "length"),
            ("width", "width"),
            ("direction", "direction"),
        )
        if key in p
    }
    if "color" in p:
        ticks = obj.get_major_ticks()
        sample = ticks[0] if ticks else obj._get_tick(major=True)
        kwargs["color"] = _retain_color_alpha(sample.tick1line, "color", p["color"])
        kwargs["labelcolor"] = _retain_color_alpha(sample.label1, "color", p["color"])
    if "side" in p:
        axis = obj.axis_name
        low, high = ("bottom", "top") if axis == "x" else ("left", "right")
        side = p["side"]
        kwargs.update(
            {
                low: side in (low, "both"),
                high: side in (high, "both"),
                "label" + low: side in (low, "both"),
                "label" + high: side in (high, "both"),
            }
        )
    obj.set_tick_params(which="major", **kwargs)
    if "values" in p and str(p["values"]).strip():
        parts = [x.strip() for x in str(p["values"]).replace("\n", ",").split(",") if x.strip()]
        if len(parts) > 1000:
            raise ValueError("Use at most 1000 fixed tick positions")
        values = [float(x) for x in parts]
        if not np.all(np.isfinite(values)):
            raise ValueError("Tick positions must be finite")
        obj.set_major_locator(FixedLocator(values))
        obj._pfe_values = str(p["values"])
    elif "step" in p or "values" in p:
        step = float(p.get("step", 0))
        if step < 0:
            raise ValueError("Tick step must be nonnegative")
        lo, hi = obj.get_view_interval()
        if step and abs(hi - lo) / step > 998:
            raise ValueError("Tick step would create more than 1000 ticks; increase the step")
        obj.set_major_locator(MultipleLocator(step) if step else obj._pfe_tick_defaults[0])
        obj._pfe_values = ""
        _guard_tick_density(obj, lo, hi)
    if "labels" in p:
        labels = str(p["labels"]).split("\n")
        if not isinstance(obj.get_major_locator(), FixedLocator):
            obj.set_major_locator(FixedLocator(obj.get_majorticklocs()))
        obj.set_ticklabels(labels)
        obj._pfe_labels = str(p["labels"])
    if "format" in p and p["format"]:
        if len(str(p["format"])) > 200:
            raise ValueError("Tick format must be at most 200 characters")
        formatter = StrMethodFormatter(str(p["format"]))
        formatter(1, 0)  # Reject malformed formats before the canvas renders.
        obj.set_major_formatter(formatter)
    elif "format" in p:
        obj.set_major_formatter(obj._pfe_tick_defaults[1])
    if "minor" in p:
        if p["minor"]:
            if obj.get_scale() == "log":
                obj.set_minor_locator(LogLocator(base=getattr(obj._scale, "base", 10), subs="auto"))
            elif obj.get_scale() == "linear":
                obj.set_minor_locator(AutoMinorLocator())
            else:
                obj.set_minor_locator(
                    SymmetricalLogLocator(transform=obj.get_transform(), subs=np.arange(2, 10))
                )
        else:
            obj.set_minor_locator(NullLocator())
    for tick in obj.get_major_ticks():
        for label in (tick.label1, tick.label2):
            if "family" in p:
                label.set_fontfamily(_families(p["family"]))
            if "mathfamily" in p:
                label.set_math_fontfamily(p["mathfamily"])
            if "weight" in p:
                label.set_fontweight(p["weight"])
    if "dx" in p or "dy" in p:
        _shift_tick_labels(fig, obj, p)
    if "family" in p:
        obj.get_offset_text().set_fontfamily(_families(p["family"]))
    if "mathfamily" in p:
        obj.get_offset_text().set_math_fontfamily(p["mathfamily"])
    colorbar = getattr(obj.axes, "_colorbar", None)
    if colorbar is not None:
        if any(k in p for k in ("step", "values", "labels")):
            colorbar.locator = obj.get_major_locator()
        if "format" in p or "labels" in p:
            colorbar.formatter = obj.get_major_formatter()


def _legend_handles(ax, implicit=False):
    """Inspect existing keys without asking users to make a mesh legend.

    Matplotlib skips an unhandled QuadMesh and warns even when the actual
    legend was explicitly built from lines alone. Let Matplotlib pick its
    usual handles, including registered custom handlers, without relabeling
    the heatmap or its colorbar.
    """
    import warnings

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", r"^Legend does not support handles for QuadMesh instances\.(?:\nSee: .*)?$",
            UserWarning,
        )
        if implicit:
            from matplotlib.legend import _get_legend_handles

            return list(_get_legend_handles([ax]))
        return ax.get_legend_handles_labels()


def _legend_sources(fig):
    pairs = []
    for owner in [fig] + _axes(fig):
        legends = _legends(owner)
        if not legends:
            continue
        handles, labels = ([], []) if owner is fig else _legend_handles(owner)
        if owner is fig:
            for ax in _axes(fig):
                h, l = _legend_handles(ax)
                handles.extend(h)
                labels.extend(l)
        for legend in legends:
            used = set()
            sources = []
            for proxy, text in zip(legend.legend_handles, legend.get_texts()):
                candidates = [
                    i
                    for i, handle in enumerate(handles)
                    if i not in used and _legend_matches(proxy, handle, legend)
                ]
                match = next(
                    (i for i in candidates if labels[i] == text.get_text()),
                    candidates[0] if candidates else None,
                )
                sources.append(handles[match] if match is not None else None)
                if match is not None:
                    used.add(match)
            pairs.append((legend, sources))
    return pairs


def _same_color(a, b):
    try:
        return bool(np.allclose(to_rgba(a), to_rgba(b), rtol=0, atol=1e-10))
    except (ValueError, TypeError):
        return False


def _same_marker(a, b):
    if a is b:
        return True
    try:
        return bool(np.array_equal(a, b))
    except (TypeError, ValueError):
        return False


def _legend_matches(proxy, source, legend):
    """Match visual sources conservatively; explicit distinct proxies stay authored."""
    if proxy is None:
        return False
    if isinstance(source, ErrorbarContainer):
        data_line, caps, bars = source.lines
        candidates = list(bars) + list(caps) + ([data_line] if data_line is not None else [])
        return any(_legend_matches(proxy, item, legend) for item in candidates)
    if isinstance(source, BarContainer):
        source = source.patches[0] if source.patches else None
    if isinstance(proxy, Line2D) and isinstance(source, Line2D):
        return (
            _same_color(proxy.get_color(), source.get_color())
            and _same_marker(proxy.get_marker(), source.get_marker())
            and proxy.get_linestyle() == source.get_linestyle()
            and np.isclose(proxy.get_markersize(), source.get_markersize() * legend.markerscale)
            and _same_color(proxy.get_markerfacecolor(), source.get_markerfacecolor())
            and _same_color(proxy.get_markeredgecolor(), source.get_markeredgecolor())
        )
    if isinstance(proxy, Patch) and isinstance(source, Patch):
        return (
            _same_color(proxy.get_facecolor(), source.get_facecolor())
            and _same_color(proxy.get_edgecolor(), source.get_edgecolor())
            and proxy.get_hatch() == source.get_hatch()
        )
    if isinstance(source, Collection):
        if isinstance(proxy, Collection):
            for prop in ("facecolors", "edgecolors"):
                a, b = getattr(proxy, "get_" + prop)(), getattr(source, "get_" + prop)()
                if len(a) and len(b) and not _same_color(a[0], b[0]):
                    return False
            return True
        if isinstance(proxy, Patch):
            face, edge = source.get_facecolors(), source.get_edgecolors()
            return (not len(face) or _same_color(proxy.get_facecolor(), face[0])) and (
                not len(edge) or _same_color(proxy.get_edgecolor(), edge[0])
            )
    return False


def _sync_legends(pairs, changes, override_labels=()):
    changed = {}
    for obj, props in changes:
        changed.setdefault(id(obj), {}).update(props)
    for legend, sources in pairs:
        areas = legend._legend_handle_box.findobj(lambda item: isinstance(item, DrawingArea))
        for index, (dest, text, source) in enumerate(
            zip(legend.legend_handles, legend.get_texts(), sources)
        ):
            if source is None or dest is None:
                continue
            p = changed.get(id(source), {})
            label = source.get_label()
            if isinstance(source, ErrorbarContainer):
                data_line, caps, bars = source.lines
                children = ([data_line] if data_line is not None else []) + list(caps) + list(bars)
                proxies = areas[index].get_children() if index < len(areas) else [dest]
                for proxy in proxies:
                    candidates = [item for item in children if isinstance(proxy, type(item))]
                    if isinstance(proxy, Line2D):
                        exact = [
                            item
                            for item in candidates
                            if _same_marker(item.get_marker(), proxy.get_marker())
                        ]
                        candidates = exact or candidates
                    if candidates:
                        original = candidates[0]
                        props = changed.get(id(original), {})
                        _copy_legend_style(proxy, original, props, legend.markerscale)
                if data_line is not None and "label" in changed.get(id(data_line), {}):
                    p = changed[id(data_line)]
                    label = source.get_label()
            if not p:
                continue
            if (
                "label" in p
                and legend not in override_labels
                and label
                and not label.startswith("_")
            ):
                text.set_text(label)
            if isinstance(source, BarContainer):
                source = source.patches[0] if source.patches else None
            _copy_legend_style(dest, source, p, legend.markerscale)


def _copy_legend_style(dest, source, p, markerscale):
    if isinstance(dest, Line2D) and isinstance(source, Line2D):
        props = set(p) & {
            "color",
            "linewidth",
            "linestyle",
            "marker",
            "markersize",
            "markerfacecolor",
            "markeredgecolor",
            "markeredgewidth",
            "alpha",
            "visible",
        }
        if "color" in props:
            props.update(("markerfacecolor", "markeredgecolor"))
        for prop in props:
            value = getattr(source, "get_" + prop)()
            if prop == "markersize":
                value *= markerscale
            getattr(dest, "set_" + prop)(value)
    elif isinstance(dest, Patch) and isinstance(source, (Patch, Collection)):
        for prop in set(p) & {
            "facecolor",
            "edgecolor",
            "linewidth",
            "linestyle",
            "hatch",
            "alpha",
            "visible",
        }:
            value = getattr(source, "get_" + prop)()
            if isinstance(source, Collection) and prop in (
                "facecolor",
                "edgecolor",
                "linewidth",
                "linestyle",
            ):
                value = value[0] if len(value) else "none"
            getattr(dest, "set_" + prop)(value)
    elif isinstance(dest, PathCollection) and isinstance(source, PathCollection):
        if "marker" in p:
            dest.set_paths(source.get_paths())
        if "linewidth" in p:
            dest.set_linewidth(source.get_linewidths()[:1])
        if any(key in p for key in ("color", "cmap", "vmin", "vmax")):
            source.update_scalarmappable()
            colors = source.get_facecolors()
            dest.set_facecolors(colors[:1])
        if "edgecolor" in p:
            dest.set_edgecolors(source.get_edgecolors()[:1])
        if "size" in p and len(source.get_sizes()):
            dest.set_sizes([source.get_sizes()[0] * markerscale**2])
        for prop in set(p) & {"alpha", "visible"}:
            getattr(dest, "set_" + prop)(getattr(source, "get_" + prop)())
    elif isinstance(dest, Collection) and isinstance(source, Collection):
        for prop in set(p) & {
            "color",
            "edgecolor",
            "facecolor",
            "linewidth",
            "linestyle",
            "alpha",
            "visible",
        }:
            getattr(dest, "set_" + prop)(getattr(source, "get_" + prop)())


def _edit_legend(fig, obj, p):
    if "ncols" in p:
        old_columns = obj._legend_handle_box.get_children()
        rows = [row for column in old_columns for row in column.get_children()]
        count = max(1, int(p["ncols"]))
        obj.set_ncols(count)
        q, r = divmod(len(rows), count)
        columns, start = [], 0
        for index in range(count):
            stop = start + q + (index < r)
            if stop > start:
                column = VPacker(
                    pad=0,
                    sep=obj.labelspacing * obj._fontsize,
                    align=old_columns[0].align if old_columns else "baseline",
                    children=rows[start:stop],
                )
                column.set_figure(fig)
                columns.append(column)
            start = stop
        obj._legend_handle_box._children = columns
        obj.stale = True
    if "loc" in p:
        obj.set_loc(p["loc"])
    if "labels" in p:
        for text, label in zip(obj.get_texts(), str(p["labels"]).split("\n")):
            text.set_text(label)
            if "$" in label:
                text.set_parse_math(True)
    for text in obj.get_texts():
        _edit_text(
            fig,
            text,
            {
                k: v
                for k, v in p.items()
                if k in ("size", "family", "color", "weight", "style", "mathfamily")
            },
        )
    if "entryfamilies" in p:
        obj._pfe_entryfamilies = p["entryfamilies"]
        for text, family in zip(obj.get_texts(), p["entryfamilies"].split("\n")):
            if _families(family):
                text.set_fontfamily(_families(family))
    if "title" in p:
        obj.set_title(str(p["title"]))
    if "titlefamily" in p:
        obj.get_title().set_fontfamily(_families(p["titlefamily"]))
    if "mathfamily" in p:
        obj.get_title().set_math_fontfamily(p["mathfamily"])
    if "titlesize" in p:
        obj.get_title().set_fontsize(p["titlesize"])
    if "frame" in p:
        obj.set_frame_on(bool(p["frame"]))
    for key, setter in (
        ("facecolor", "set_facecolor"),
        ("edgecolor", "set_edgecolor"),
        ("framealpha", "set_alpha"),
    ):
        if key in p:
            value = (
                _retain_color_alpha(obj.get_frame(), key, p[key])
                if key in ("facecolor", "edgecolor")
                else p[key]
            )
            getattr(obj.get_frame(), setter)(value)
    _common(obj, p, ("visible", "zorder"))
    if "dx" in p or "dy" in p:
        if obj._loc == 0:
            renderer = fig._get_renderer()
            fig.draw(renderer)
            bounds = obj.get_window_extent(renderer)
            owner_transform = obj.axes.transAxes if obj.axes is not None else fig.transFigure
            point = owner_transform.inverted().transform((bounds.x0, bounds.y0))
            obj.set_loc("lower left")
            obj.borderaxespad = 0
            obj.set_bbox_to_anchor(point, transform=owner_transform)
        if not hasattr(obj, "_pfe_anchor"):
            obj._pfe_anchor = obj.get_bbox_to_anchor()
        base = obj._pfe_anchor
        dx, dy = float(p.get("dx", 0)), float(p.get("dy", 0))
        obj.set_bbox_to_anchor(base, transform=_figure_translation(fig, dx, dy))
        obj._pfe_offset = (dx, dy)


def _edit_colorbar(fig, obj, p):
    if any(key in p for key in ("x", "y", "w", "h")):
        obj.ax.set_box_aspect(None)
    _position(fig, obj.ax, p)
    _mapped(obj.mappable, p)
    axis = obj.ax.yaxis if obj.orientation == "vertical" else obj.ax.xaxis
    if "label" in p:
        obj.set_label(p["label"])
    if "labelsize" in p:
        axis.label.set_fontsize(p["labelsize"])
    if "family" in p:
        axis.label.set_fontfamily(_families(p["family"]))
    if "mathfamily" in p:
        axis.label.set_math_fontfamily(p["mathfamily"])
    tick_props = {
        out: p[key]
        for key, out in (
            ("ticksize", "size"),
            ("tickcolor", "color"),
            ("tickpad", "pad"),
            ("step", "step"),
        )
        if key in p
    }
    if "tickfamily" in p:
        tick_props["family"] = p["tickfamily"]
    if "mathfamily" in p:
        tick_props["mathfamily"] = p["mathfamily"]
    if tick_props:
        _edit_ticks(fig, axis, tick_props)
        obj.locator = axis.get_major_locator()
    if "visible" in p:
        obj.ax.set_visible(bool(p["visible"]))


def _panel(fig, name):
    if not isinstance(name, str):
        raise ValueError("A data overlay requires a panel axes ID")
    obj = _resolve(fig, name)
    if not isinstance(obj, Axes) or hasattr(obj, "_colorbar"):
        raise ValueError("A data overlay requires a plotting axes")
    return obj


def _apply_fits(fig, specs):
    for mode in ("data", "window"):
        for key, p in sorted(specs.items()):
            obj = _resolve(fig, key)
            if not isinstance(obj, Axes):
                raise ValueError("Range fits require a plotting axes")
            if obj.name == "3d" or p.get("surface") or hasattr(obj, "_pfe_surface_axes"):
                continue
            for dimension in ("x", "y"):
                if p.get(dimension + "fit") == mode:
                    low, high = _fit_view(
                        obj, dimension, mode, float(p.get(dimension + "margin", 0.05))
                    )
                    _preserve_explicit_limits(
                        obj, {dimension + "min": low, dimension + "max": high}
                    )
                    getattr(obj, "set_" + dimension + "lim")(low, high)


def _apply_spatial_limits(fig, specs):
    """Apply XYZ ranges after the actual camera or derived surface exists."""
    targets = []
    for key, p in specs.items():
        owner = _resolve(fig, key)
        view = getattr(owner, "_pfe_surface_axes", owner)
        if getattr(view, "name", None) != "3d":
            if any(k in p for k in ("zmin", "zmax", "zfit", "zmargin")):
                raise ValueError("Z limits require a 3D view.")
            continue
        if sum(p.get(d + "fit") == "window" for d in "xyz") > 1:
            raise ValueError("Fit to the visible region on only one axis at a time.")
        targets.append((view, owner, p))

    def set_limits(view, owner, dim, low, high):
        axis = getattr(view, dim + "axis")
        if not np.isfinite([low, high]).all() or low == high:
            raise ValueError(f"Enter two distinct finite {dim.upper()} limits.")
        if axis.get_scale() == "log" and min(low, high) <= 0:
            raise ValueError(f"Logarithmic {dim.upper()} limits must be positive.")
        if axis.get_scale() == "logit" and not 0 < min(low, high) < max(low, high) < 1:
            raise ValueError("Logit limits must be between 0 and 1.")
        _guard_tick_density(axis, low, high)
        getattr(view, "set_" + dim + "lim")(low, high, view_margin=0)
        if owner is not view and dim != "z":
            getattr(owner, "set_" + dim + "lim")(low, high)

    # Explicit bounds precede global fits. A window then reads the final
    # visible intervals of both other dimensions, regardless of key order.
    for view, owner, p in targets:
        if "zmin" in p or "zmax" in p:
            left, right = view.get_zlim()
            set_limits(view, owner, "z", p.get("zmin", left), p.get("zmax", right))
    for mode in ("data", "window"):
        for view, owner, p in targets:
            for dim in "xyz":
                if p.get(dim + "fit") == mode:
                    ends = _fit_spatial(view, dim, mode, float(p.get(dim + "margin", 0.05)))
                    set_limits(view, owner, dim, *ends)
    for view, owner, p in targets:
        peers = {view}
        for dim in "xyz":
            if any(dim + k in p for k in ("min", "max", "fit")):
                peers.update(view._shared_axes[dim].get_siblings(view))
        for peer in peers:
            if peer.name != "3d":
                continue
            for obj in [*peer.lines, *peer.collections, *peer.texts]:
                _clip_artist_to_box(obj)


def _tag_overlay(obj, key, p):
    obj.set_gid(key)
    obj._pfe_new_props = dict(p)
    for child in obj.findobj():
        child._pfe_overlay_owner = key
    if isinstance(obj, Annotation) and obj.arrow_patch is not None:
        obj.arrow_patch._pfe_overlay_owner = key
    if "panel" in p or p.get("kind") in (
        "vline",
        "hline",
        "vspan",
        "hspan",
        "pointlabel",
        "scalebar",
        "inset",
    ):
        obj.set_in_layout(False)
    return obj


def _remove_overlay(fig, previous):
    p = previous._pfe_new_props
    if p.get("kind") == "inset":
        _remove_inset(previous._pfe_inset_parent, previous.get_gid())
        return
    axes = fig.findobj(lambda item: isinstance(item, Axes))
    containers = [fig.texts, fig.artists] + [
        items for ax in axes for items in (ax._children, ax.child_axes)
    ]
    for container in containers:
        if previous in container:
            previous._remove_method = container.remove
            break
    previous.remove()


def _overlay_specs(fig, specs, refresh_insets=False):
    """Capture inherited specs before replacing any parent inset."""
    specs = dict(specs)
    inherited = fig.findobj(lambda obj: hasattr(obj, "_pfe_new_props"))
    if refresh_insets:
        for item in inherited:
            if item._pfe_new_props.get("kind") == "inset":
                specs.setdefault(item.get_gid(), {})
    # An inset is replaced as a single connected group. Preserve attached
    # artwork even when a partial edit mentions only the parent inset.
    while True:
        before = len(specs)
        for item in inherited:
            if item._pfe_new_props.get("panel") in specs:
                specs.setdefault(item.get_gid(), {})
        if len(specs) == before:
            break
    merged = {}
    for key, p in specs.items():
        matches = fig.findobj(lambda item: item.get_gid() == key)
        if len(matches) > 1:
            raise ValueError(f"Overlay gid {key!r} is not unique")
        if matches:
            if not hasattr(matches[0], "_pfe_new_props"):
                raise ValueError(f"An authored artist already uses gid {key!r}")
            p = _merge_overlay_spec(matches[0]._pfe_new_props, p)
        merged[key] = p
    ordered, done, visiting = [], set(), set()

    def visit(key):
        if key in done:
            return
        if key in visiting:
            raise ValueError("Overlay panel references contain a cycle")
        visiting.add(key)
        parent = merged[key].get("panel")
        if parent in merged:
            visit(parent)
        visiting.remove(key)
        done.add(key)
        ordered.append((key, merged[key]))

    for key in sorted(merged):
        visit(key)
    return ordered


def _merge_overlay_spec(original, patch):
    if "kind" in patch and original.get("kind") != patch["kind"]:
        raise ValueError("An existing overlay's kind cannot be changed")
    merged = {**original, **patch}
    if original.get("kind") == "pointlabel":
        if "text" in patch and "autoText" not in patch:
            merged["autoText"] = False
        if "dataY" in patch and "followSample" not in patch and "sampleSource" in original:
            merged["followSample"] = False
    for prop in ("color", "facecolor", "edgecolor"):
        old, new = original.get(prop), patch.get(prop)
        if (
            isinstance(old, str)
            and isinstance(new, str)
            and old.startswith("#")
            and new.startswith("#")
            and len(old) == 9
            and len(new) == 7
            and old[-2:] != "00"
        ):
            merged[prop] = new + old[-2:]
    return merged


def _new_overlays(fig, specs, refresh_insets=False):
    for key, p in _overlay_specs(fig, specs, refresh_insets):
        _new(fig, key, p)


def _require_data_value(ax, axis, value):
    value = float(value)
    if not np.isfinite(value):
        raise ValueError("Overlay data coordinates must be finite")
    if getattr(ax, "get_" + axis + "scale")() == "log" and value <= 0:
        raise ValueError("Overlay data coordinates on a log axis must be positive")
    if getattr(ax, "get_" + axis + "scale")() == "logit" and not 0 < value < 1:
        raise ValueError("Overlay coordinates on a logit axis must lie between zero and one")
    return value


def _publication_overlay(fig, key, p, previous):
    kind = p["kind"]
    ax = _panel(fig, p.get("panel"))
    if kind == "inset":
        return _make_inset(ax, p, key)
    if ax.name != "rectilinear":
        raise ValueError("Publication data overlays require rectilinear axes")
    style = {k: p[k] for k in ("alpha", "visible", "zorder") if k in p}
    p = dict(p)
    if kind in ("vline", "hline", "vspan", "hspan"):
        axis = "x" if kind.startswith("v") else "y"
        transform = ax.get_xaxis_transform() if axis == "x" else ax.get_yaxis_transform()
        stroke = dict(linewidth=p.get("linewidth", 1), linestyle=p.get("linestyle", "-"), **style)
        if kind.endswith("line"):
            value = _require_data_value(ax, axis, p["value"])
            p["value"] = value
            obj = Line2D(
                [value, value] if axis == "x" else [0, 1],
                [0, 1] if axis == "x" else [value, value],
                transform=transform,
                color=p.get("color", "#333333"),
                **stroke,
            )
        else:
            start = _require_data_value(ax, axis, p["start"])
            end = _require_data_value(ax, axis, p["end"])
            if start == end:
                raise ValueError("A span requires distinct start and end values")
            p.update(start=start, end=end)
            obj = Rectangle(
                (start, 0) if axis == "x" else (0, start),
                end - start if axis == "x" else 1,
                1 if axis == "x" else end - start,
                transform=transform,
                facecolor=p.get("facecolor", "#b8cee8"),
                edgecolor=p.get("edgecolor", "none"),
                **stroke,
            )
    elif kind == "pointlabel":
        x = _require_data_value(ax, "x", p["dataX"])
        warning = ""
        if p.get("followSample", False):
            try:
                y = _require_data_value(ax, "y", _sample_at_x(ax, p.get("sampleSource", ""), x))
            except ValueError as exc:
                import warnings

                warning = f"Point annotation hidden. {exc} Check series name and X."
                if p.get("visible", True):
                    warnings.warn(warning, UserWarning, stacklevel=2)
                y = float(p["dataY"])
        else:
            y = _require_data_value(ax, "y", p["dataY"])
        if p.get("autoText", False):
            p["text"] = f"({_format_value(ax.xaxis, x)}, {_format_value(ax.yaxis, y)})"
        arrow = (
            dict(
                arrowstyle=p.get("arrowStyle", "->"),
                mutation_scale=p.get("headSize", p.get("size", 12)),
                connectionstyle=f"arc3,rad={p.get('curvature', 0)}",
                color=p.get("color", "#222222"),
                **{k: p[k] for k in ("alpha",) if k in p},
            )
            if p.get("arrow", False)
            else None
        )
        obj = Annotation(
            str(p.get("text", "Label")),
            (x, y),
            xytext=(x, y),
            xycoords="data",
            textcoords="data",
            arrowprops=arrow,
            ha=p.get("ha", "left"),
            va=p.get("va", "bottom"),
            **style,
        )
        _edit_text(fig, obj, p)
        if warning:
            obj.set_visible(False)
            if p.get("visible", True):
                obj._pfe_sample_warning = warning
        p.update(
            dataX=x,
            dataY=y,
            dx=float(p.get("dx", 0)),
            dy=float(p.get("dy", 0)),
            arrow=bool(p.get("arrow", False)),
        )
    elif kind == "scalebar":
        from matplotlib.font_manager import FontProperties
        from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar

        orientation = p.get("orientation", "x")
        if orientation not in ("x", "y"):
            raise ValueError("Scale bar orientation must be x or y")
        axis = getattr(ax, orientation + "axis")
        converter = axis.get_converter()
        is_sequence = (
            type(converter).__module__.startswith(("matplotlib.category", "matplotlib.dates"))
            or "date" in type(converter).__name__.lower()
        )
        if axis.get_scale() != "linear" or not axis.get_transform().is_affine or is_sequence:
            raise ValueError(
                "A scale bar requires a linear numeric axis; no nonlinear calibration is inferred"
            )
        length = float(p["length"])
        if not np.isfinite(length) or length <= 0:
            raise ValueError("Scale bar length must be a positive data distance")
        x, y = float(p.get("x", 0.1)), float(p.get("y", 0.9))
        dx, dy = float(p.get("dx", 0)), float(p.get("dy", 0))
        font = FontProperties(
            size=p.get("size", 10),
            family=_families(p.get("family", "sans-serif")),
            math_fontfamily=p.get("mathfamily"),
            weight=p.get("weight", "normal"),
        )
        label = str(p.get("text") or "{length}").replace("{length}", f"{length:g}")
        obj = AnchoredSizeBar(
            ax.transData,
            length if orientation == "x" else 0,
            label,
            "upper left",
            size_vertical=length if orientation == "y" else 0,
            pad=0,
            borderpad=0,
            frameon=False,
            color=p.get("color", "#222222"),
            fontproperties=font,
            bbox_to_anchor=(x, 1 - y),
            bbox_transform=ax.transAxes + _figure_translation(fig, dx, dy),
        )
        obj.txt_label.set_visible(p.get("showLabel", True))
        for patch in obj.size_bar.get_children():
            patch.set_linewidth(p.get("linewidth", 1.5))
            if "alpha" in p:
                patch.set_alpha(p["alpha"])
        if "alpha" in p:
            obj.txt_label._text.set_alpha(p["alpha"])
            obj.set_alpha(p["alpha"])
        _common(obj, p, ("visible", "zorder"))
        p.update(
            length=length,
            orientation=orientation,
            x=x,
            y=y,
            dx=dx,
            dy=dy,
            text=str(p.get("text") or ""),
        )
    else:
        raise ValueError(f"Unknown publication overlay kind {kind!r}")
    for item in previous:
        _remove_overlay(fig, item)
    ax.add_artist(obj)  # Deliberately avoids add_line/add_patch dataLim updates.
    return _tag_overlay(obj, key, p)


def _legend_entry(fig, key, p):
    """Give one label and its actual handle artwork an independent native legend."""
    import copy

    source = _resolve(fig, p["legendSource"])
    index = p["entryIndex"]
    if not isinstance(source, Legend) or type(index) is not int or index < 0:
        raise ValueError("Invalid source legend or entry index.")
    rows = [row for column in source._legend_handle_box.get_children()
            for row in column.get_children()]
    if index >= len(rows) or index >= len(source.texts):
        raise ValueError("Legend entry no longer exists.")
    owner = source.axes if source.axes is not None else fig
    transform = owner.transAxes if owner is not fig else fig.transFigure
    memo = {id(fig): fig, id(owner): owner, id(source): source}
    row = copy.deepcopy(rows[index], memo)
    text = memo[id(source.texts[index])]
    entry = Legend(
        owner, [Line2D([], [])], [text.get_text()], prop=text.get_fontproperties(),
        frameon=False, loc="upper left", borderpad=0, borderaxespad=0,
        bbox_to_anchor=(p["x"], 1 - p["y"]), bbox_transform=transform,
    )
    entry._legend_handle_box.get_children()[0]._children = [row]
    entry.texts = [text]
    entry.legend_handles = [memo.get(id(source.legend_handles[index]))]
    entry.set_zorder(source.get_zorder())
    owner.add_artist(entry)
    _edit_legend(fig, entry, p)
    return _tag_overlay(entry, key, p)


def _new(fig, key, p):
    previous_items = fig.findobj(lambda item: item.get_gid() == key)
    for previous in previous_items:
        if not hasattr(previous, "_pfe_new_props"):
            raise ValueError(f"An authored artist already uses gid {key!r}")
        p = _merge_overlay_spec(previous._pfe_new_props, p)
    if p.get("kind") in ("vline", "hline", "vspan", "hspan", "pointlabel", "scalebar", "inset"):
        return _publication_overlay(fig, key, p, previous_items)
    for previous in previous_items:
        _remove_overlay(fig, previous)
    kind = p.get("kind")
    x, y = float(p.get("x", 0.5)), float(p.get("y", 0.5))
    w, h = float(p.get("w", 0.1)), float(p.get("h", 0.1))
    style = {k: p[k] for k in ("alpha", "visible", "zorder") if k in p}
    if kind == "legend":
        return _legend_entry(fig, key, p)
    if kind == "panel":
        obj = fig._pyfigedit_place(fig, key, p)
    elif kind == "note":
        target, transform = fig, fig.transFigure
        if "panel" in p:
            target = _panel(fig, p["panel"])
            transform = target.transAxes
        draw_text = target.text2D if getattr(target, "name", None) == "3d" else target.text
        obj = draw_text(
            x,
            1 - y,
            str(p.get("text", "Text")),
            transform=transform,
            ha=p.get("ha", "left"),
            va=p.get("va", "top"),
            **style,
        )
        if "panel" in p:
            obj.set_in_layout(False)
        _edit_text(fig, obj, p)
    else:
        style.update(
            {
                "linewidth": p.get("linewidth", 1.5),
                "linestyle": p.get("linestyle", "-"),
                "edgecolor": p.get("color", "#000000"),
                "facecolor": p.get("facecolor", "none"),
            }
        )
        if kind in ("arrow", "segment"):
            head = p.get("arrowStyle", "->") if kind == "arrow" else "-"
            if "|" in head and style["facecolor"] == "none":
                style["facecolor"] = style["edgecolor"]
            obj = FancyArrowPatch(
                (x, 1 - y),
                (x + w, 1 - y - h),
                arrowstyle=head,
                mutation_scale=p.get("headSize", 12),
                connectionstyle=f"arc3,rad={p.get('curvature', 0)}",
                shrinkA=0,
                shrinkB=0,
                transform=fig.transFigure,
                **style,
            )
        elif kind == "rect":
            obj = Rectangle(
                (min(x, x + w), 1 - max(y, y + h)),
                abs(w),
                abs(h),
                transform=fig.transFigure,
                **style,
            )
        elif kind == "ellipse":
            obj = Ellipse(
                (x + w / 2, 1 - y - h / 2), abs(w), abs(h), transform=fig.transFigure, **style
            )
        else:
            raise ValueError(f"Unknown new element kind: {kind!r}")
        fig.add_artist(obj)
    obj.set_gid(key)
    obj._pfe_new_props = dict(p, kind=kind, x=x, y=y)
    if kind != "note":
        obj._pfe_new_props.update(w=w, h=h)
    return _tag_overlay(obj, key, obj._pfe_new_props)


def _edit_existing(fig, obj, p):
    handlers = {
        "figure": _edit_figure,
        "axes": _edit_axes,
        "ticks": _edit_ticks,
        "text": _edit_text,
        "line": _edit_line,
        "scatter": _edit_scatter,
        "image": _edit_image,
        "bar": _edit_bar,
        "patch": _edit_patch,
        "legend": _edit_legend,
        "colorbar": _edit_colorbar,
    }
    handlers[_kind(obj)](fig, obj, p)
