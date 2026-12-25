"""Numerical policy for visual layout only. Never round scientific inputs."""

from __future__ import annotations

import json
import math

# Match the browser's committed visual edits. In particular, dataX/dataY,
# limits, scale parameters, tick locations, color scales and cameras stay exact.
LAYOUT_FIELDS = frozenset(
    {
        "x",
        "y",
        "w",
        "h",
        "dx",
        "dy",
        "width",
        "height",
        "ratio",
        "pad",
        "size",
        "fontsize",
        "labelsize",
        "titlesize",
        "markersize",
        "markeredgewidth",
        "linewidth",
        "spinewidth",
        "gridwidth",
        "meshWidth",
        "ticksize",
        "tickpad",
        "rotation",
        "headSize",
        "labelpad",
        "borderaxespad",
        "borderpad",
        "labelspacing",
        "handlelength",
        "handleheight",
        "handletextpad",
        "columnspacing",
    }
)


def layout_number(value):
    """Use four decimal places for layout literals without erasing tiny dimensions."""
    if not isinstance(value, float) or not math.isfinite(value) or value.is_integer():
        return value
    rounded = round(value, 4)
    return rounded if rounded else float(format(value, ".4g"))


def source_dpi(value):
    """Use integer DPI when integral up to arithmetic noise, preserving custom DPI."""
    value = float(value)
    nearest = round(value)
    return nearest if nearest > 0 and abs(value - nearest) <= 4 * math.ulp(value) else value


RELATIVE_FIELDS = frozenset({"x", "y", "w", "h", "dx", "dy", "ratio"})


def clean_edits(edits, *, for_storage=False):
    """Store physical sizes as displayed. Keep the precision of relative positions.

    The full relative position is needed when rejoining a split plot and when
    translating a physical nudge to a fraction of the figure width.
    """
    result = edits
    for key, patch in edits.items():
        if not isinstance(patch, dict):
            continue
        for prop, value in patch.items():
            if prop in LAYOUT_FIELDS and isinstance(value, float):
                number = layout_number(value)
                if (
                    for_storage
                    and prop in RELATIVE_FIELDS
                    and abs(number - value) > 4 * math.ulp(value)
                ):
                    continue
                if number != value:
                    if result is edits:
                        result = edits.copy()
                    if result[key] is patch:
                        result[key] = patch.copy()
                    result[key][prop] = number
    return result


# Included only in generated renderers which have higher-precision values.
# A user can still edit one number in the call without quantizing its neighbours.
_VIEW_HELPER = '''    exact_view = {}

    def view(key, shown):
        """Keep the original precision for unchanged numbers in the example."""
        if key not in exact_view:
            return shown
        original, rounded = exact_view[key]
        return tuple(x if x != r else v for x, r, v in zip(shown, rounded, original, strict=True))

'''
_READ_VIEW = """        if not exact_view and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='view_precision'"
        ).fetchone():
            row = db.execute("SELECT settings FROM view_precision WHERE panel=?", (panel,)).fetchone()
            if row:
                exact_view.update(json.loads(row[0]))
"""

VIEW_TABLE = "CREATE TABLE IF NOT EXISTS view_precision(panel TEXT PRIMARY KEY, settings TEXT)"


class ViewLiterals:
    """Short coordinates in the code, lossless replay from the paired database."""

    def __init__(self):
        self.values = {}

    def __call__(self, values, label="box"):
        exact = tuple(map(float, values))
        short = tuple(layout_number(x) for x in exact)
        text = repr(list(short) if isinstance(values, list) else short)
        if short == exact:
            return text
        key = f"{label}_{len(self.values) + 1}"
        self.values[key] = (exact, short)
        return f"view({key!r}, {text})"

    def save(self, db, panel, header):
        if not self.values:
            return header
        db.execute(VIEW_TABLE)
        db.execute(
            "INSERT INTO view_precision VALUES(?,?)",
            (panel, json.dumps(self.values, allow_nan=False, separators=(",", ":"))),
        )
        signature = "    def load_panel(db, panel, expected):\n"
        if header.count(signature) != 1:
            raise ValueError("Missing results loader for the saved layout.")
        return header.replace(signature, _VIEW_HELPER + signature + _READ_VIEW)
