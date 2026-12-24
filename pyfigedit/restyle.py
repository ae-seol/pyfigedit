"""Return private preview artists to their native style without another figure copy.

The setters in artist_runtime replace attributes. They never modify the stored
colors, dashes, paths or arrays, so keeping the original references of a fixed
list of fields is enough to undo a style exactly. Font properties are the one
object changed in place. Their own fields are saved as well.

These fields are not a documented Matplotlib interface. Each artist type is
checked once on a scratch object. If a supported setter writes any other field,
the type is reported as unsupported and the caller replays the source snapshot.
"""

from __future__ import annotations

from functools import lru_cache, cache
from types import SimpleNamespace

from matplotlib.collections import LineCollection, PathCollection, PolyCollection
from matplotlib.lines import Line2D
from matplotlib.path import Path
from matplotlib.text import Text
from matplotlib.transforms import IdentityTransform

from . import artist_runtime as rt

_ABSENT = object()
_COLLECTION = (
    "_alpha",
    "_visible",
    "_us_lw",
    "_us_linestyles",
    "_linewidths",
    "_linestyles",
    "_original_facecolor",
    "_facecolors",
    "_original_edgecolor",
    "_edgecolors",
    "_original_hatchcolor",
    "_hatchcolors",
    "_hatch_color",
    "_original_gapcolor",
    "_gapcolor",
)
FIELDS = {
    Line2D: (
        "_alpha",
        "_visible",
        "_color",
        "_linewidth",
        "_linestyle",
        "_unscaled_dash_pattern",
        "_dash_pattern",
        "_marker",
        "_markersize",
        "_markevery",
        "_markerfacecolor",
        "_markeredgecolor",
        "_markeredgewidth",
    ),
    LineCollection: _COLLECTION,
    PolyCollection: _COLLECTION,
    PathCollection: (*_COLLECTION, "_paths", "_sizes", "_transforms"),
    Text: (
        "_alpha",
        "_visible",
        "_text",
        "_color",
        "_rotation",
        "_parse_math",
        "_transform",
        "_transformSet",
        "_pfe_transform",
        "_pfe_offset",
    ),
}


def _sample(kind):
    """A scratch artist with every property PanelRender can edit and undo."""
    common = {"alpha": 0.4, "visible": False}
    if kind is Line2D:
        return Line2D([0, 1], [0, 1], marker="o"), {
            **common,
            "color": "#123456",
            "linewidth": 3.5,
            "linestyle": "--",
            "marker": "s",
            "markersize": 4.5,
            "markevery": 2,
            "markerfacecolor": "#654321",
            "markeredgecolor": "#abcdef",
            "markeredgewidth": 2.5,
        }
    if kind is Text:
        return Text(0, 0, "Sample"), {
            **common,
            "text": "$x$",
            "color": "#123456",
            "size": 17.0,
            "weight": "bold",
            "style": "italic",
            "rotation": 30.0,
            "family": "serif",
            "mathfamily": "stix",
            "dx": 0.1,
            "dy": 0.1,
        }
    stroke = {**common, "edgecolor": "#123456", "linewidth": 3.5}
    if kind is PathCollection:
        points = PathCollection([Path.unit_circle()], sizes=[20.0])
        return points, {**stroke, "color": "#654321", "size": 30.0, "marker": "s"}
    if kind is PolyCollection:
        return PolyCollection([[(0, 0), (1, 0), (1, 1)]]), {
            **stroke,
            "facecolor": "#654321",
        }
    return LineCollection([[(0, 0), (1, 1)]]), {**stroke, "facecolor": "#654321"}


@cache
def _covered(kind):
    """Compare the fields written by all supported setters with the saved list."""
    try:
        obj, props = _sample(kind)
        before = dict(vars(obj))
        rt._edit_existing(SimpleNamespace(transFigure=IdentityTransform()), obj, props)
    except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
        return False
    after = vars(obj)
    changed = {
        name
        for name in before.keys() | after.keys()
        if before.get(name, _ABSENT) is not after.get(name, _ABSENT)
    }
    return changed <= {*FIELDS[kind], "_stale"}


class NativeStyles:
    """Styles of one figure's artists, recorded before their first edit."""

    def __init__(self):
        self.saved = {}

    @staticmethod
    def supports(obj):
        kind = type(obj)
        return (
            kind in FIELDS
            and _covered(kind)
            and (kind in (Line2D, Text) or obj.get_array() is None)
        )

    def observe(self, fig, targets):
        """Record edited artists and legend keys while they are still native."""
        keys = [
            handle
            for owner in (fig, *rt._axes(fig))
            for legend in rt._legends(owner)
            for handle in legend.legend_handles
        ]
        for obj in (*targets, *keys):
            if self.supports(obj) and obj not in self.saved:
                self.restore(obj)

    def restore(self, obj):
        """Undo all supported edits. The first call only records the native style."""
        values = vars(obj)
        fields = FIELDS[type(obj)]
        font = vars(obj.get_fontproperties()) if type(obj) is Text else None
        saved = self.saved.get(obj)
        if saved is None:
            self.saved[obj] = (
                tuple(values.get(name, _ABSENT) for name in fields),
                None if font is None else dict(font),
            )
            return
        for name, value in zip(fields, saved[0]):
            if value is _ABSENT:
                values.pop(name, None)
            else:
                values[name] = value
        if font is not None:
            font.clear()
            font.update(saved[1])
        obj.stale = True
