"""Preserve native 3D coordinates at the plot boundary, before any projection."""

import base64
import math
import re
import warnings
from contextlib import contextmanager
from functools import wraps

import numpy as np


@contextmanager
def capture_vectors():
    """Observe unprojected inputs to native quiver calls in a plot worker."""
    from matplotlib import __version_info__
    from matplotlib.axes import Axes
    from mpl_toolkits.mplot3d import Axes3D

    original = Axes3D.quiver

    @wraps(original)
    def quiver(ax, *args, **kwargs):
        result = original(ax, *args, **kwargs)
        if len(args) != 6 or kwargs.get("data") is not None:
            return result
        try:
            values = np.broadcast_arrays(*(np.ma.asarray(a) for a in args), subok=True)
            mask = np.logical_or.reduce([np.ma.getmaskarray(v) for v in values])
            matrix = np.column_stack([np.asarray(v, float).ravel() for v in values])[~mask.ravel()]
            if (
                len(matrix)
                and np.isfinite(matrix).all()
                and len(result._segments3d) == 3 * len(matrix)
            ):
                spec = {
                    "length": float(kwargs.get("length", 1)),
                    "arrow_length_ratio": float(kwargs.get("arrow_length_ratio", 0.3)),
                    "pivot": kwargs.get("pivot", "tail"),
                    "normalize": bool(kwargs.get("normalize", False)),
                }
                result._pfe_vectors = matrix[:, :3].copy(), matrix[:, 3:].copy(), spec
        except (TypeError, ValueError, AttributeError):
            # Keep Matplotlib's native segments for custom unit converters.
            pass
        return result

    def record_contour(method, spatial):
        @wraps(method)
        def draw(ax, *args, **kwargs):
            # Matplotlib 3.10 discards gid in the ContourSet constructor.
            # Keep the authored identity for selection and cross-version edits.
            gid = kwargs.pop("gid", None) if __version_info__[:2] == (3, 10) else None
            obj = method(ax, *args, **kwargs)
            if gid is not None:
                obj.set_gid(gid)
            if (
                spatial != (ax.name == "3d")
                or len(args) < 3
                or kwargs.get("offset") is not None
                or kwargs.get("zdir", "z") != "z"
                or kwargs.get("data") is not None
                or kwargs.get("transform") is not None
                or kwargs.get("extend3d")
                or obj.colors is not None
                or len(obj.levels) < 2
            ):
                return obj
            grid = tuple(np.asanyarray(a) for a in args[:3])
            if (
                all(a.dtype.kind in "iuf" and a.ndim in (1, 2) for a in grid)
                and grid[2].ndim == 2
                and sum(a.nbytes for a in grid) <= 32 * 1024**2
            ):
                obj._pfe_level_grid = tuple(a.copy() for a in grid)
            return obj

        return draw

    contour, spatial_contour = Axes.contour, Axes3D.contour
    Axes.contour = record_contour(contour, False)
    Axes3D.contour = record_contour(spatial_contour, True)
    Axes3D.quiver = quiver
    try:
        yield
    finally:
        Axes3D.quiver = original
        Axes.contour, Axes3D.contour = contour, spatial_contour


def _reads_svg(source):
    """An SVG export alone says nothing about the depth of the inputs."""
    if ".svg" not in source.lower():
        return False
    import ast

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False

    def filename(node):
        return (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and node.value.lower().endswith(".svg"))

    names = {
        target.id
        for assign in ast.walk(tree) if isinstance(assign, ast.Assign)
        if any(filename(n) for n in ast.walk(assign.value))
        for target in assign.targets if isinstance(target, ast.Name)
    }
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = getattr(call.func, "id", getattr(call.func, "attr", "")).lower()
        if name == "open":
            mode = call.args[1] if len(call.args) > 1 else next(
                (k.value for k in call.keywords if k.arg == "mode"), None
            )
            if isinstance(mode, ast.Constant) and any(c in str(mode.value) for c in "wax"):
                continue
        elif not name.startswith(("read", "load", "parse", "imread", "svg", "from_svg")):
            continue
        if any(filename(n) or isinstance(n, ast.Name) and n.id in names for n in ast.walk(call)):
            return True
    return False


def projection_notice(fig, source=""):
    """Find evidence of already flattened paths without evaluating helper code."""
    from matplotlib.collections import LineCollection, PolyCollection

    hints = re.search(
        r"\b(?:projected|camera_basis|orthographic|view_matrix|proj_transform|projection_matrix|"
        r"projected_xyz|projected_vertices|project_3d_to_2d|svg_paths)\b(?!\.svg\b)|"
        r"\bproject(?:_3d)?\s*\(|"
        r"@\s*projection\b",
        source,
        re.IGNORECASE,
    )
    hints = hints or _reads_svg(source)
    candidates = []
    for i, ax in enumerate(fig.axes, 1):
        if ax.name != "rectilinear" or hasattr(ax, "_colorbar"):
            continue
        strokes = [c for c in ax.collections if type(c) in (LineCollection, PolyCollection)]
        dense = not ax.axison and (
            any(len(c.get_paths()) >= 128 for c in strokes)
            or len(ax.patches) >= 128
            or sum(len(line.get_xdata()) for line in ax.lines) >= 8192
        )
        if dense or (hints and (strokes or ax.images or ax.lines or ax.patches)):
            candidates.append(str(ax.get_gid() or ax.get_label() or i))
    if not candidates:
        return ""
    return (
        "Possible flattened view. These panels contain 2D artwork only: "
        + ", ".join(candidates[:8])
        + ". If 3D was intended, request a deeper conversion from the upstream XYZ "
        "trajectories or positions and vector components, before projection."
    )


def from_spatial_data(*, paths=None, fields=None, cameras=None, columns=3):
    """Build 3D panels at the last numeric stage of a multi-step renderer.

    Paths are (time, particles, 3) or (time, 3). Fields may be (positions,
    vectors) pairs or sequences of {p: position, f: vector} records.
    """
    from matplotlib.figure import Figure

    paths, fields, cameras = paths or {}, fields or {}, cameras or {}
    keys = [*paths, *fields]
    if not keys or len(set(keys)) != len(keys) or not 1 <= columns <= 8:
        raise ValueError("Provide unique panel names and one to eight columns.")
    cols = min(len(keys), columns)
    rows = math.ceil(len(keys) / cols)
    fig = Figure(figsize=(4.3 * cols, 4.1 * rows), layout="none")
    for index, key in enumerate(keys):
        ax = fig.add_subplot(rows, cols, index + 1, projection="3d", gid=key, label=key)
        ax.set_title(key, fontsize=10)
        if key in paths:
            xyz = np.asarray(paths[key], float)
            if xyz.ndim == 2:
                xyz = xyz[:, None, :]
            if xyz.ndim != 3 or xyz.shape[-1] != 3 or not xyz.size:
                raise ValueError(
                    f"{key} requires XYZ before projection, with shape (time, particles, 3)."
                )
            for n, track in enumerate(xyz.transpose(1, 0, 2)):
                ax.plot(*track.T, gid=f"{key}.path{n + 1}", lw=0.8, alpha=0.8)
        else:
            values = fields[key]
            if isinstance(values, list) and values and isinstance(values[0], dict):
                values = ([a["p"] for a in values], [a["f"] for a in values])
            xyz, uvw = values
            vector_field(ax, xyz, uvw, gid=key + ".vectors", linewidths=0.85)
        cam = cameras.get(key, {})
        if isinstance(cam.get("appearance"), dict):
            cam = cam["appearance"].get("camera", {})
        projection = cam.get("projection", "ortho")
        ax.set_proj_type(
            {"orthographic": "ortho", "perspective": "persp"}.get(projection, projection)
        )
        ax.view_init(
            elev=cam.get("elevation", cam.get("elevationDeg", 30)),
            azim=cam.get("azimuth", cam.get("azimuthDeg", -60)),
            roll=cam.get("roll", cam.get("rollDeg", 0)),
        )
        spans = np.ptp(np.array([ax.get_xlim(), ax.get_ylim(), ax.get_zlim()]), axis=1)
        ax.set_box_aspect(spans)
    return fig


def vector_field(
    ax,
    origins,
    vectors,
    *,
    length=1.0,
    arrow_length_ratio=0.28,
    pivot="tail",
    normalize=False,
    **style,
):
    """Draw a native quiver and retain XYZ and UVW for portable numeric replay."""
    xyz = np.asarray(origins, dtype=float)
    uvw = np.asarray(vectors, dtype=float)
    if (
        ax.name != "3d"
        or xyz.ndim != 2
        or xyz.shape[1] != 3
        or xyz.shape != uvw.shape
        or not np.isfinite(xyz).all()
        or not np.isfinite(uvw).all()
    ):
        raise ValueError("Use a 3D axes and two finite (n, 3) arrays of origins and vectors.")
    spec = {
        "length": float(length),
        "arrow_length_ratio": float(arrow_length_ratio),
        "pivot": pivot,
        "normalize": bool(normalize),
    }
    collection = ax.quiver(*xyz.T, *uvw.T, **spec, **style)
    collection._pfe_vectors = (xyz.copy(), uvw.copy(), spec)
    return collection


def _values(value):
    """Read numeric lists, NumPy arrays and Plotly's typed-array JSON format."""
    if isinstance(value, dict) and "bdata" in value:
        if value.get("dtype") not in {"f4", "f8", "i1", "i2", "i4", "u1", "u2", "u4"}:
            raise ValueError("Unsupported Plotly array dtype.")
        data = np.frombuffer(base64.b64decode(value["bdata"], validate=True), dtype=value["dtype"])
        if "shape" in value:
            data = data.reshape(tuple(int(x) for x in value["shape"].split(",")))
        return data
    if value is None:
        raise ValueError("Missing coordinates. Provide the original 3D scene before projection.")
    return np.asarray(value, dtype=float)


def _camera(ax, camera):
    def vector(key, default):
        data = camera.get(key, {})
        return np.array([data.get(axis, v) for axis, v in zip("xyz", default)], float)

    eye = vector("eye", (1.25, 1.25, 1.25))
    up = vector("up", (0, 0, 1))
    right = np.cross(up, eye)
    if not np.isfinite([eye, up]).all() or np.linalg.norm(right) < 1e-10:
        raise ValueError("Choose a nonzero camera eye and a nonparallel up direction.")
    forward = eye / np.linalg.norm(eye)
    az = np.arctan2(eye[1], eye[0])
    el = np.arctan2(eye[2], np.hypot(*eye[:2]))
    reference = np.array([-np.sin(az), np.cos(az), 0.0])
    roll = -np.arctan2(forward @ np.cross(reference, right), reference @ right)
    ax.view_init(elev=np.degrees(el), azim=np.degrees(az), roll=np.degrees(roll))
    ax.set_proj_type(
        "ortho" if camera.get("projection", {}).get("type") == "orthographic" else "persp"
    )
    if np.any(vector("center", (0, 0, 0))) or not np.isclose(
        np.linalg.norm(eye), math.sqrt(3) * 1.25
    ):
        warnings.warn(
            "Plotly camera direction and projection were mapped. Check framing and zoom in Matplotlib.",
            UserWarning,
            stacklevel=3,
        )


def from_plotly_3d(figure):
    """Adapt supported Plotly scenes. Do not use rendered PNG, SVG or PDF paths."""
    from matplotlib.figure import Figure
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    spec = figure.to_plotly_json() if hasattr(figure, "to_plotly_json") else figure
    if not isinstance(spec, dict) or not spec.get("data") or spec.get("frames"):
        raise ValueError("Provide a static Plotly Figure or its full figure JSON object.")
    traces = spec["data"]
    supported = {"scatter3d", "cone", "surface", "mesh3d"}
    if any(t.get("type") not in supported for t in traces):
        raise ValueError(
            "Use only scatter3d, cone, surface or indexed mesh3d traces. No panels were dropped."
        )
    layout = spec.get("layout", {})
    keys = list(dict.fromkeys(t.get("scene", "scene") for t in traces))
    fig = Figure(figsize=(min(18, 6 * len(keys)), 5), layout="none")
    for i, key in enumerate(keys):
        conf = layout.get(key, {})
        ax = fig.add_subplot(1, len(keys), i + 1, projection="3d", gid=key)
        for j, trace in enumerate(traces):
            if trace.get("scene", "scene") != key:
                continue
            kind = trace["type"]
            name = trace.get("name", f"Series {j + 1}")
            style = {
                "label": name,
                "gid": f"{key}.trace{j + 1}",
                "visible": trace.get("visible", True) is True,
                "alpha": trace.get("opacity"),
            }
            if kind == "surface":
                z = _values(trace.get("z"))
                if z.ndim != 2:
                    raise ValueError("A surface needs a two-dimensional Z array.")
                x = _values(trace.get("x", np.arange(z.shape[1])))
                y = _values(trace.get("y", np.arange(z.shape[0])))
                if x.ndim == y.ndim == 1:
                    x, y = np.meshgrid(x, y)
                ax.plot_surface(x, y, z, rstride=1, cstride=1, cmap="viridis", **style)
                continue
            xyz = np.column_stack([_values(trace.get(k)) for k in "xyz"])
            if kind == "cone":
                uvw = np.column_stack([_values(trace.get(k)) for k in "uvw"])
                vector_field(ax, xyz, uvw, **style)
            elif kind == "mesh3d":
                faces = np.column_stack([_values(trace.get(k)) for k in "ijk"])
                if not (
                    np.isfinite(faces).all()
                    and (faces == np.floor(faces)).all()
                    and (faces >= 0).all()
                    and (faces < len(xyz)).all()
                ):
                    raise ValueError("Check mesh triangle indices.")
                ax.add_collection3d(Poly3DCollection(xyz[faces.astype(int)], **style))
                ax.auto_scale_xyz(*xyz.T)
            else:
                mode = trace.get("mode", "lines+markers")
                if mode not in ("lines", "markers", "lines+markers", "markers+lines"):
                    raise ValueError(
                        "Choose lines or markers. Text and animations require a dedicated adapter."
                    )
                if "lines" in mode:
                    line = trace.get("line", {})
                    color = line.get("color")
                    ax.plot(
                        *xyz.T,
                        lw=line.get("width", 2) * 0.75,
                        color=color if isinstance(color, str) and color.startswith("#") else None,
                        **style,
                    )
                if "markers" in mode:
                    marker = trace.get("marker", {})
                    if "lines" in mode:
                        style.update(gid=style["gid"] + ".markers", label="_markers")
                    size = _values(marker.get("size", 5))
                    ax.scatter(*xyz.T, s=(0.75 * size) ** 2, **style)
        for dim in "xyz":
            axis = conf.get(dim + "axis", {})
            title = axis.get("title", dim)
            getattr(ax, "set_" + dim + "label")(
                title.get("text", dim) if isinstance(title, dict) else title
            )
            if axis.get("type", "linear") != "linear":
                raise ValueError("Map non-linear Plotly 3D axes explicitly before conversion.")
            if axis.get("range") is not None:
                getattr(ax, "set_" + dim + "lim")(*axis["range"], view_margin=0)
        if conf.get("aspectratio"):
            ax.set_box_aspect([conf["aspectratio"].get(d, 1) for d in "xyz"])
        _camera(ax, conf.get("camera", {}))
        if layout.get("showlegend", True) and any(
            t.get("type") == "scatter3d" and t.get("scene", "scene") == key for t in traces
        ):
            ax.legend()
    return fig
