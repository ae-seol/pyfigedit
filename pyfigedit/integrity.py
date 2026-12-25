"""Strict result bindings and numerical checks independent of the storage backend."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from functools import lru_cache

import numpy as np


def _same(a, b):
    a, b = np.ma.asarray(a), np.ma.asarray(b)
    return (
        a.shape == b.shape
        and np.array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(b))
        and np.array_equal(np.ma.getdata(a), np.ma.getdata(b), equal_nan=True)
    )


def bind_data(fig, data):
    """Check named XY result series and attach their physical units to the corresponding axes."""
    if not isinstance(data, Mapping) or not data:
        raise ValueError("Provide a nonempty mapping of panels.")
    from matplotlib.collections import PathCollection

    def find(values, key):
        matches = [obj for obj in values if obj.get_gid() == key]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one artist with gid {key!r}.")
        return matches[0]

    verified = {}
    for panel, series in data.items():
        if not isinstance(panel, str) or not panel or not isinstance(series, Mapping) or not series:
            raise ValueError("Each named panel needs at least one series.")
        ax = find(fig.axes, panel)
        for key, values in series.items():
            if (
                not isinstance(key, str)
                or not key
                or not isinstance(values, Mapping)
                or not {"x", "y", "x_unit", "y_unit"}.issubset(values)
            ):
                raise ValueError(f"{panel}.{key} needs x, y, x_unit and y_unit.")
            units = (values["x_unit"], values["y_unit"])
            if (
                any(not isinstance(u, str) for u in units)
                or verified.setdefault(ax, units) != units
            ):
                raise ValueError(f"Mixed or invalid units on {panel}. Use separate axes.")
            gid = f"{panel}.{key}"
            artist = find(fig.findobj(), gid)
            if artist.axes is not ax:
                raise ValueError(f"{gid} is on the wrong panel.")
            if artist in ax.lines:
                actual = artist.get_xdata(), artist.get_ydata()
            elif isinstance(artist, PathCollection):
                actual = artist.get_offsets().T
            else:
                raise ValueError(f"{gid} must identify a line or scatter series.")
            for field, observed in zip(("x", "y"), actual):
                expected = np.asanyarray(values[field])
                if (
                    expected.ndim != 1
                    or expected.dtype.kind not in "iuf"
                    or not _same(expected, observed)
                ):
                    raise ValueError(f"Data mismatch for {gid}.{field}.")
    for ax, units in verified.items():
        ax._pyfigedit_units = units
    return fig


def contour_geometry(obj):
    """Keep one path per level, including empty paths, rings and disjoint islands.

    Matplotlib replaces the 2D paths on each 3D projection. The original
    vertices and path codes are the only camera-independent representation.
    """
    spatial = getattr(obj.axes, "name", None) == "3d"
    if spatial:
        paths = getattr(obj, "_3dverts_codes", None)
        if paths is None:
            raise ValueError("Matplotlib did not expose XYZ paths for this contour.")
    else:
        paths = [(path.vertices, path.codes) for path in obj.get_paths()]
    vertices, codes = [], []
    for points, kinds in paths:
        if points.ndim != 2 or points.shape[1] != (3 if spatial else 2):
            raise ValueError("Unexpected contour coordinates.")
        vertices.append(points)
        codes.append(np.zeros(len(points), dtype=np.uint8) if kinds is None else kinds)
    if not vertices:
        raise ValueError("The contour has no levels.")
    return {
        "levels": np.asarray(obj.levels),
        "vertices": np.ma.concatenate(vertices),
        "sizes": np.array([len(v) for v in vertices], dtype=np.int64),
        "codes": np.concatenate(codes),
        "coded": np.array([kinds is not None for _, kinds in paths], dtype=bool),
    }


def geometry_3d(obj):
    """Native XYZ arrays, independent of depth sorting and screen projection."""
    if hasattr(obj, "get_data_3d"):
        return list(obj.get_data_3d())
    if hasattr(obj, "_offsets3d"):
        return [*obj._offsets3d, obj.get_array()]
    if hasattr(obj, "_3dverts_codes") and hasattr(obj, "levels"):
        return list(contour_geometry(obj).values())
    if hasattr(obj, "_segments3d"):
        return [obj.get_array(), *obj._segments3d]
    if hasattr(obj, "_faces") and getattr(obj.axes, "name", "") == "3d":
        mask = getattr(obj, "_invalid_vertices", False)
        return [
            obj.get_array(),
            *[face[~mask[i]] if np.ndim(mask) == 2 else face for i, face in enumerate(obj._faces)],
        ]
    if hasattr(obj, "_vec") and hasattr(obj, "_segslices"):
        return [obj.get_array(), *[obj._vec[:3, s].T for s in obj._segslices]]
    return None


def transfer_line_records(fig):
    """Index plain transfer panels in one pass, with identical coordinate IDs.

    transfer() needs neither tree labels nor hit geometry. Rebuild this list
    independently on each side of draw. Fall back to the complete artist
    index on duplicate or ambiguous IDs, overlays, or any mixed content.
    """
    from urllib.parse import quote

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    if (type(fig) is not Figure or fig.lines or fig.artists or fig.legends or fig.images
            or fig.texts or fig.patches or fig.subfigs or fig.get_gid()
            or "get_children" in vars(fig) or not fig.axes
            or len(fig.axes[0]._children) < 512):
        return None
    seen = set()
    result = []
    for index, ax in enumerate(fig.axes):
        if (type(ax) is not Axes or ax.child_axes or ax.containers or ax.get_legend() is not None
                or "get_children" in vars(ax) or hasattr(ax, "_colorbar")
                or hasattr(ax, "_pfe_overlay_owner") or hasattr(ax, "_pfe_new_props")
                or any(obj.get_gid() or hasattr(obj, "_pfe_new_props") for obj in (
                    ax.title, ax._left_title, ax._right_title, ax.xaxis, ax.yaxis,
                    ax.xaxis.label, ax.yaxis.label, ax.patch, *ax.spines.values()))):
            return None
        gid = ax.get_gid()
        if gid:
            if type(gid) is not str or gid in seen:
                return None
            seen.add(gid)
            prefix = "gid:" + quote(gid, safe="") + "/line"
        else:
            prefix = f"ax{index}:line"
        for i, line in enumerate(ax._children):
            if (type(line) is not Line2D or line.axes is not ax
                    or hasattr(line, "_pfe_overlay_owner") or hasattr(line, "_pfe_new_props")):
                return None
            gid = line.get_gid()
            if gid:
                if type(gid) is not str or gid in seen:
                    return None
                seen.add(gid)
                key = "gid:" + quote(gid, safe="")
            else:
                key = prefix + str(i)
            result.append((key, "line", line, None, ""))
    return result


@lru_cache(maxsize=128)
def _line_header(length):
    """Cache the digest format only. Re-read both arrays on every check."""
    return repr((np.dtype(float).str, (length,))).encode("ascii")


def coordinates(fig, *, records=None):
    """Hash data arrays and masks, omitting style, transforms, tick text and editor overlays."""
    from matplotlib.collections import (
        LineCollection,
        PathCollection,
        PolyCollection,
        QuadMesh,
    )
    from matplotlib.container import BarContainer
    from matplotlib.contour import ContourSet
    from matplotlib.patches import Ellipse, FancyArrowPatch, PathPatch, Polygon, Rectangle, StepPatch
    from matplotlib.quiver import Quiver

    from .artists import _index_records
    from .segments import SegmentPaths, hash_segments, segment_array

    values = {}
    for key, kind, obj, _, _ in (_index_records(fig) if records is None else records):
        if key.startswith("new:"):
            continue
        xyz = segments = None
        if getattr(getattr(obj, "axes", None), "name", None) == "3d":
            faces = getattr(obj, "_faces", None)
            if hasattr(obj, "_pfe_vectors"):
                # Arrowheads and normalized lengths are display settings. Bind
                # the location, direction, magnitude and optional scalar data.
                origins, vectors, _ = obj._pfe_vectors
                xyz = (origins, vectors, obj.get_array())
            elif isinstance(faces, np.ndarray) and not np.any(
                getattr(obj, "_invalid_vertices", False)
            ):
                # Hash the full (faces, corners, xyz) shape and buffer once.
                # Camera depth sorting never changes native face order.
                xyz = (obj.get_array(), faces)
            else:
                xyz = geometry_3d(obj)
        if xyz is not None:
            arrays = xyz
        elif isinstance(obj, ContourSet):
            arrays = contour_geometry(obj).values()
        elif kind == "line":
            x, y = obj.get_xdata(orig=False), obj.get_ydata(orig=False)
            if (type(x) is np.ndarray and type(y) is np.ndarray and x.ndim == 1
                    and x.shape == y.shape and len(x) <= 1000
                    and x.dtype == y.dtype == np.dtype(float)):
                # Matplotlib's converted columns are strided views of _xy.
                # tobytes() takes the same C-order snapshot as ascontiguousarray
                # without allocating an intermediate ndarray per short vector.
                header = _line_header(len(x))
                values[key] = hashlib.sha256(header + x.tobytes() + header + y.tobytes()).hexdigest()
                continue
            arrays = [x, y]
        elif kind == "bar" and isinstance(obj, BarContainer):
            arrays = [
                np.asarray([(*p.get_xy(), p.get_width(), p.get_height()) for p in obj.patches])
            ]
        elif kind == "patch" and isinstance(obj, StepPatch):
            arrays = list(obj.get_data())
        elif kind == "patch" and isinstance(obj, Polygon):
            arrays = [obj.get_xy()]
        elif kind == "patch" and isinstance(obj, Ellipse):
            arrays = [np.asarray([*obj.center, obj.width, obj.height, obj.angle], dtype=float)]
        elif kind == "patch" and type(obj) is FancyArrowPatch:
            # Streamplot arrowheads change shape with the renderer DPI. Only
            # their unprojected data coordinates belong to the transfer check.
            points = getattr(obj, "_posA_posB", None)
            if points is None or obj.axes is None or obj.get_data_transform() != obj.axes.transData:
                continue
            endpoints = np.asarray(points)
            if endpoints.dtype.kind not in "iuf":
                continue
            arrays = [endpoints]
        elif kind == "patch" and isinstance(obj, PathPatch):
            arrays = [obj.get_path().vertices, obj.get_path().codes]
        elif kind == "patch" and isinstance(obj, Rectangle):
            arrays = [(*obj.get_xy(), obj.get_width(), obj.get_height())]
        elif isinstance(obj, QuadMesh):
            arrays = [obj.get_coordinates(), obj.get_array()]
        elif kind == "image":
            arrays = [obj.get_array(), obj.get_extent()]
        elif isinstance(obj, PathCollection):
            arrays = [obj.get_offsets(), obj.get_array()]
        elif isinstance(obj, Quiver):
            # The arrow polygons are empty until the first draw and depend on DPI.
            arrays = [obj.get_offsets(), obj.U, obj.V, obj.Umask, obj.get_array()]
            if not isinstance(obj.angles, str):
                arrays.append(obj.angles)
        elif isinstance(obj, (LineCollection, PolyCollection)):
            paths = obj.get_paths()
            # A hexbin reuses one polygon at data-valued bin centers. Matplotlib
            # returns a synthetic zero for get_offsets() when none were set.
            offsets = getattr(obj, "_offsets", None)
            if (
                isinstance(paths, SegmentPaths)
                and paths.block is not None
                and obj.get_array() is None
                and offsets is None
            ):
                values[key] = paths.fingerprint
                continue
            segments = segment_array(obj)
            arrays = [obj.get_array(), offsets]
            if segments is None:
                arrays.extend(path.vertices for path in obj.get_paths())
        else:
            continue
        digest = hashlib.sha256()
        for array in arrays:
            if array is None:
                continue
            plain = type(array) is np.ndarray
            a = np.ascontiguousarray(array if plain else np.ma.getdata(array))
            if a.dtype.hasobject:
                raise ValueError(f"Cannot verify object-dtype coordinates on {key}.")
            digest.update(repr((a.dtype.str, a.shape)).encode("ascii"))
            digest.update(a.view(np.uint8))
            if not plain and np.ma.is_masked(array):
                digest.update(np.ma.getmaskarray(array).tobytes())
        if segments is not None:
            hash_segments(digest, segments)
        values[key] = digest.hexdigest()
    return values


def native_views(fig):
    """Record actual 3D cameras separately from the display-independent data digest."""
    return [
        {
            "panel": str(ax.get_gid() or ""),
            "angles": [float(ax.azim), float(ax.elev), float(ax.roll)],
            "projection": "ortho" if np.isinf(ax._focal_length) else "persp",
            "focal": None if np.isinf(ax._focal_length) else float(ax._focal_length),
            "vertical": int(getattr(ax, "_vertical_axis", 2)),
        }
        for ax in fig.axes
        if ax.name == "3d" and not hasattr(ax, "_pfe_overlay_owner")
    ]


def verify_coordinates(fig, baseline, *, records=None):
    current = coordinates(fig, records=records)
    changed = sorted(
        key for key in current.keys() | baseline.keys() if current.get(key) != baseline.get(key)
    )
    if changed:
        raise ValueError("Plot values changed. Edit canceled for " + ", ".join(changed[:10]))
    signature = hashlib.sha256("".join(sorted(current.values())).encode("ascii")).hexdigest()
    return {"checked": len(current), "algorithm": "sha256", "digest": signature}


class DenseLineData:
    """Compare every byte of a uniform line ensemble on a style-only redraw.

    The digest belongs to the last fully verified frame. Only reuse it when
    axes, artists, IDs, dtypes, shapes and both coordinate buffers still match.
    Any structural or numerical difference takes the normal verification path.
    """

    @staticmethod
    def _pack(lines, length):
        parts = []
        for line in lines:
            for values in (line.get_xdata(orig=False), line.get_ydata(orig=False)):
                if (
                    type(values) is not np.ndarray
                    or values.shape != (length,)
                    or values.dtype != np.float64
                ):
                    return None
                parts.append(values.tobytes())
        return b"".join(parts)

    @classmethod
    def capture(cls, fig, integrity):
        from matplotlib.axes import Axes
        from matplotlib.lines import Line2D

        count = integrity["checked"]
        if count < 1000 or count > 100_000:
            return None
        result = cls()
        result.blocks = []
        remaining = 12 * 1024**2
        for ax in fig.axes:
            if (
                type(ax) is not Axes
                or ax.child_axes
                or ax.containers
                or not ax._children
                or any(type(o) is not Line2D for o in ax._children)
            ):
                return None
            lines = tuple(ax._children)
            length = len(lines[0].get_xdata(orig=False))
            remaining -= length * len(lines) * 16
            if not length or remaining < 0:
                return None
            data = cls._pack(lines, length)
            if data is None:
                return None
            result.blocks.append(
                (
                    ax,
                    ax.get_gid(),
                    lines,
                    tuple(o.get_gid() for o in lines),
                    length,
                    data,
                )
            )
            count -= len(lines)
        result.integrity = integrity.copy()
        return result if count == 0 else None

    def matches(self, fig):
        if fig.lines or fig.artists or len(fig.axes) != len(self.blocks):
            return False
        for ax, (owner, gid, lines, ids, length, original) in zip(
            fig.axes, self.blocks
        ):
            if (
                ax is not owner
                or ax.get_gid() != gid
                or ax.child_axes
                or ax.containers
                or tuple(ax._children) != lines
                or any(o.get_gid() != k for o, k in zip(lines, ids))
                or self._pack(lines, length) != original
            ):
                return False
        return True


def page_integrity(base, placements, sources):
    """Bind each displayed panel to its own source digest, including duplicates."""
    signature = hashlib.sha256(base["digest"].encode("ascii"))
    count = base["checked"]
    ready = True
    panels = 0
    for key, spec in sorted(placements.items()):
        if spec.get("kind") != "panel":
            continue
        info = sources.get(spec.get("sourceTab"), {})
        if not info.get("digest"):
            ready = False
        count += info.get("checked", 0)
        signature.update(key.encode("utf8"))
        signature.update(info.get("digest", "").encode("ascii"))
        panels += 1
    return (
        {
            "algorithm": "sha256",
            "checked": count,
            "panels": panels,
            "complete": ready,
            "digest": signature.hexdigest(),
        }
        if panels
        else base
    )
