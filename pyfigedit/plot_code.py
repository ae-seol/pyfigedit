"""Short, self-contained Matplotlib code for edits on the bundled data templates."""

from __future__ import annotations

import re
from textwrap import indent

from .presentation import clean_edits

# Never interpolate identifiers from files. Parameter values are literals and
# edit keys must be a subset of the known properties of that template.
_LINE = {
    "color",
    "linewidth",
    "linestyle",
    "marker",
    "markersize",
    "markevery",
    "markerfacecolor",
    "markeredgecolor",
    "alpha",
    "visible",
    "zorder",
    "rasterized",
}
_CAMERA = {"azimuth", "elevation", "roll", "zLabel", "projection", "zAspect"}
_LIMITS = {d + k for d in "xyz" for k in ("min", "max")}
_LABELS = {"gid:plot/" + key: key for key in ("title", "xlabel", "ylabel", "zlabel")}
_LABELS["cb0:barlabel"] = "colorbar"


def portable_plot(mapping, edits, nodes=()):
    """Allow further style edits on a previously exported native plot."""
    initial = mapping.get("rendered", {})
    combined = {**initial, **{k: {**initial.get(k, {}), **p} for k, p in edits.items()}}
    # Editing through the camera and through the Z label layer are equivalent.
    for active, field, other, alias in (
        ("gid:plot", "zLabel", "gid:plot/zlabel", "text"),
        ("gid:plot/zlabel", "text", "gid:plot", "zLabel"),
    ):
        if field in edits.get(active, {}) and alias in combined.get(other, {}):
            combined[other] = {k: v for k, v in combined[other].items() if k != alias}
            if not combined[other]:
                combined.pop(other)
    combined = clean_edits(combined)
    source = simple_source(mapping, combined)
    targets = {}
    if source is None:
        # Native chart IDs are fixed by the template. Extra edits still use
        # the validated layout generator without nesting another renderer.
        from .artists import generate_code
        from .data_plots import drawing_project

        targets = dict(mapping.get("targets", {}))
        targets.update({n["id"]: n["kind"] for n in nodes if n["id"] in combined})
        layout = generate_code(combined, nodes=[{"id": k, "kind": v} for k, v in targets.items()])
        base = drawing_project(mapping["settings"])["source"]
        head, sep, _ = base.rpartition("    return fig")
        if not sep:
            raise ValueError("Could not combine the edits into a standalone drawing function.")
        source = head + indent(layout, "    ") + "\n    return apply_pyfigedit(fig)\n"
    return source, combined, targets


def simple_source(mapping, edits):
    """Return None when the full layout engine is needed for faithful replay."""
    from .data_plots import drawing_project

    settings = mapping["settings"]
    source = drawing_project(settings)["source"]
    if not edits:
        return source
    if not isinstance(edits, dict):
        return None
    kind = settings["kind"]
    spatial = kind in ("surface", "contour3d", "points3d")
    operations = []
    line_changes = []
    clipping = False
    for key, patch in edits.items():
        if not isinstance(patch, dict) or any(
            not isinstance(v, (str, int, float)) for v in patch.values()
        ):
            return None
        if key in _LABELS and set(patch) == {"text"}:
            label = _LABELS[key]
            if label == "zlabel" and not spatial:
                return None
            if label == "colorbar":
                if "field" not in mapping["fields"]:
                    return None
                operations.append(f"bar.set_label({patch['text']!r})")
            else:
                operations.append(f"ax.set_{label}({patch['text']!r})")
        elif key == "gid:plot":
            if set(patch) - (_LIMITS | _CAMERA):
                return None
            if not spatial and (set(patch) & (_CAMERA | {"zmin", "zmax"})):
                return None
            if set(patch) & {"elevation", "azimuth", "roll"}:
                vals = [
                    repr(patch[k]) if k in patch else f"ax.{ref}"
                    for k, ref in (("elevation", "elev"), ("azimuth", "azim"), ("roll", "roll"))
                ]
                operations.append(f"ax.view_init(elev={vals[0]}, azim={vals[1]}, roll={vals[2]})")
            if "projection" in patch:
                operations.append(f"ax.set_proj_type({patch['projection']!r})")
            if "zAspect" in patch:
                operations.extend(
                    [
                        "aspect = ax.get_box_aspect()",
                        f"ax.set_box_aspect((aspect[0], aspect[1], aspect[0] * {patch['zAspect']!r}))",
                    ]
                )
            if "zLabel" in patch:
                operations.append(f"ax.set_zlabel({patch['zLabel']!r})")
            for d in "xyz":
                if not {d + "min", d + "max"} & set(patch):
                    continue
                args = [
                    repr(patch[d + k]) if d + k in patch else f"ax.get_{d}lim()[{i}]"
                    for i, k in enumerate(("min", "max"))
                ]
                if spatial:
                    args.append("view_margin=0")
                    clipping = True
                operations.append(f"ax.set_{d}lim({', '.join(args)})")
        elif (
            kind == "line"
            and re.fullmatch(r"gid:plot\.series[0-9]{2}", key)
            and key[9:] in mapping["fields"]
            and set(patch) <= _LINE
            and "error" not in mapping["fields"][key[9:]]
        ):
            line_changes.append((key[4:], patch))
        else:
            return None

    if line_changes:
        # Make the legend from already styled artists, just like the canvas.
        lines = ["lines = {line.get_gid(): line for line in ax.lines}"]
        for gid, changes in line_changes:
            for k, v in changes.items():
                lines.append(f"lines[{gid!r}].set_{k}({v!r})")
        pos = source.rfind("\n    if len(data)")
        if pos < 0:
            return None
        source = source[:pos] + "\n" + indent("\n".join(lines), "    ") + source[pos:]
    if clipping:
        if kind == "points3d":
            operations.extend(["for points in ax.collections:", "    points._axlim_clip = True"])
        elif kind == "surface":
            # Only the projection is clipped. A subsequent set_xlim can still
            # reveal the complete original mesh, including partial edge faces.
            from .artists import _helper_source

            operations.extend(
                [
                    "",
                    _helper_source(["_project_surface"]),
                    "",
                    "from functools import partial",
                    "artist._axlim_clip = True",
                    "artist.do_3d_projection = partial(_project_surface, artist, artist.do_3d_projection)",
                    "artist._pfe_box_clip = True",
                ]
            )
        else:
            return None
    head, sep, tail = source.rpartition("    return fig")
    if not sep:
        return None
    result = head + indent("\n".join(operations), "    ") + "\n" + sep + tail
    compile(result, "figure.py", "exec")
    return result
