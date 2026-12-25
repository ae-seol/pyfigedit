"""A single retained plot and its discardable rendering copies (worker side)."""

from __future__ import annotations

import base64
import gc
import io
import math
import pickle
import time
from contextlib import contextmanager, nullcontext
from copy import deepcopy

import matplotlib as mpl
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg, RendererAgg
from PIL import Image

from . import artists
from .codes import versions
from .identity import anchors
from .markers import figure_markers, fixed_layout
from .panel_render import PanelRender
from .preflight import rendering_hints
from .presentation import source_dpi
from .segments import SegmentCache
from .snapshot import ImageStore, copy_figure, defer_collection, figure_snapshot, limit_callbacks
from .styles import source_categories
from .workspace import sanitize_edits


class _DetailCancelled(Exception):
    """An interactive edit superseded a disposable zoom crop."""


def _shape(fig):
    width, height = map(float, fig.get_size_inches())
    if not all(0 < x <= 400 and math.isfinite(x) for x in (width, height)):
        raise ValueError("Dimensions must be positive and at most 10,160 mm.")
    return width, height


def _check_bounds(fig, edits, targets):
    """Reject invalid endpoints that Matplotlib normally coerces silently."""
    if not edits:
        return
    for key, props in edits.items():
        obj = targets.get(key)
        if obj is None:
            if not key.startswith("new:"):
                raise ValueError(f"Missing object {key}")
            continue
        if obj is fig:
            if any(float(props.get(k, 1)) <= 0 for k in ("width", "height")):
                raise ValueError("Width and height must be positive.")
            continue
        if any(k in props for k in ("vmin", "vmax")):
            mapped = getattr(obj, "mappable", obj)
            if hasattr(mapped, "get_clim"):
                left, right = mapped.get_clim()
                left, right = props.get("vmin", left), props.get("vmax", right)
                if left is not None and right is not None and left >= right:
                    raise ValueError("Color limits must satisfy vmin < vmax.")
                use_log = props.get("normMode") == "log" or (
                    "normMode" not in props and isinstance(mapped.norm, mpl.colors.LogNorm)
                )
                if use_log and any(value is not None and value <= 0 for value in (left, right)):
                    raise ValueError("Log color limits must be positive.")
        for axis in ("x", "y", "z"):
            start, end, scale = axis + "min", axis + "max", axis + "scale"
            if not hasattr(obj, "get_" + axis + "lim") or not ({start, end, scale} & props.keys()):
                continue
            lo, hi = getattr(obj, "get_" + axis + "lim")()
            a, b = props.get(start, lo), props.get(end, hi)
            if a == b:
                raise ValueError("Use distinct limits. Reversed axes are supported.")
            if props.get(scale, getattr(obj, "get_" + axis + "scale")()) == "log":
                if any(props[k] <= 0 for k in (start, end) if k in props):
                    raise ValueError("Log axis limits must be positive.")
            if props.get(scale, getattr(obj, "get_" + axis + "scale")()) == "logit":
                if any(not 0 < props[k] < 1 for k in (start, end) if k in props):
                    raise ValueError("Logit limits must be between 0 and 1.")


def _json_ready(obj):
    """Handle numpy scalars, exotic marker types and empty bounds defensively."""
    if isinstance(obj, dict):
        return {k: _json_ready(v) for k, v in obj.items()}
    if isinstance(obj, (tuple, list)):
        return [_json_ready(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _json_ready(obj.tolist()) if obj.size <= 200 else None
    if isinstance(obj, np.generic):
        return _json_ready(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, (str, float, int, type(None))):
        return obj
    return str(obj)


def _image(canvas, strips=None):
    from .zoom import png_bytes

    data = png_bytes(np.asarray(canvas.buffer_rgba()), strips)
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _ready_nodes(nodes):
    from .scene_arrays import MarkerNode

    # _paths and scatter have already filtered invalid coordinates and
    # converted to plain floats. Avoid walking every vertex a second time.
    return [
        node if isinstance(node, MarkerNode) else
        {k: v if k in ("paths", "points") else _json_ready(v) for k, v in node.items()}
        for node in nodes
    ]


def _png(image, preview=True):
    return "data:image/png;base64," + base64.b64encode(_png_bytes(image, preview)).decode("ascii")


def _png_bytes(image, preview=True):
    output = io.BytesIO()
    image.save(output, format="PNG", compress_level=1 if preview else 3)
    return output.getvalue()


class FigureEngine:
    """Never call the plot builder during a style or layout change.

    A serialized snapshot is created locally inside this worker, from the
    already-constructed trusted Figure. No uploaded pickle is accepted. Lambda
    formatters and notebook classes often need the deepcopy fallback.
    """

    def __init__(self, fig, *, take_ownership=False):
        from matplotlib import pyplot as plt

        plt.close(fig)
        FigureCanvasAgg(fig)
        _shape(fig)
        self.dpi = source_dpi(fig.dpi)
        # A live engine solves again on every replay. A finished tight_layout()
        # cannot move an axes and takes the same fast paths as no engine.
        self._live = not fixed_layout(fig)
        many = len(fig.axes) >= 6 and not self._live
        self._bulk = take_ownership and (many or any(len(ax.lines) >= 1000 for ax in fig.axes))
        self._original = self._blob = self._first_copy = None
        self._images = None
        calibrated = False
        try:
            with limit_callbacks(fig) as calibrated:
                if take_ownership and any(ax.images for ax in fig.axes):
                    self._images = ImageStore(fig)
                self._blob = figure_snapshot(
                    fig, calibrated, lazy_segments=True, images=self._images,
                    compact_lines=take_ownership and self._bulk and not many,
                )
            # A disposable worker owns its input. The immutable snapshot is
            # still the baseline for undo and export. Avoid materializing a
            # second entire line ensemble just to draw its first frame.
            owned_lines = (
                take_ownership and not calibrated and PanelRender.candidate(fig)
                and any(len(ax.lines) >= 128 for ax in fig.axes)
                and all(ax.name == "rectilinear" and not ax.collections and not ax.child_axes
                        for ax in fig.axes)
            )
            owned_grid = (
                take_ownership and many and not calibrated
                and type(fig) is mpl.figure.Figure and not fig.subfigs
                and all(type(ax) is mpl.axes.Axes for ax in fig.axes)
                and not fig.canvas.callbacks.callbacks.get("draw_event")
            )
            self._first_copy = fig if owned_lines or owned_grid else self._restore()
        except Exception:
            if calibrated:
                raise ValueError(
                    "Cannot copy linked axis transforms. Check cloudpickle and referenced callbacks."
                )
            self._blob = self._images = None
            self._original = fig
            try:
                self._first_copy = self._restore()
            except Exception as exc:
                raise ValueError(
                    "Cannot clone this figure. Check open files and UI handles."
                ) from exc
        from .artist_runtime import _units
        from .artists import _index_records
        from .integrity import coordinates

        entries = _index_records(fig)
        self._coordinates = coordinates(fig, records=entries)
        panels = {key: obj for key, kind, obj, _, _ in entries if kind == "axes"}
        self._source_spines = {
            key: artists.visible_spines(ax) for key, ax in panels.items()
            if ax.name == "rectilinear"
        }
        panel_units = {key: _units(panel) for key, panel in panels.items()}
        # Undo may remove a property entirely. Capture native values before
        # applying a saved document's placements or camera settings.
        self._native_values = {}
        if PanelRender.candidate(fig):
            for key, ax in panels.items():
                if ax.name == "rectilinear" and ax.get_aspect() == "auto":
                    box = ax.get_position(original=True)
                    self._native_values[key] = {
                        "x": box.x0,
                        "y": 1 - box.y1,
                        "w": box.width,
                        "h": box.height,
                    }
                elif ax.name == "3d" and getattr(ax, "_vertical_axis", 2) == 2:
                    values = {"azimuth": ax.azim, "elevation": ax.elev, "roll": ax.roll}
                    # A custom focal length needs a full replay on projection reset.
                    focal = getattr(ax, "_focal_length", None)
                    if focal in (1, math.inf):
                        values["projection"] = "persp" if focal == 1 else "ortho"
                    self._native_values[key] = values
            for key, kind, obj, _, _ in entries:
                if kind == "text" and obj in fig.texts:
                    dx, dy = getattr(obj, "_pfe_offset", (0, 0))
                    self._native_values[key] = {"dx": dx, "dy": dy}
        self._bindings = [
            {
                "id": key,
                "panel": parent,
                "label": str(name),
                "kind": kind,
                "units": list(panel_units[parent]),
                "explicit": key.startswith("gid:") and "/" not in key,
            }
            for key, kind, obj, parent, name in entries
            if key in self._coordinates and parent in panels
        ]
        self.anchors = anchors(fig, records=entries)
        self._series = source_categories(fig, records=entries)
        # Objects already authored by an earlier exported function are part
        # of this run's baseline. Deleting them must hide the source artist.
        self._authored = {
            a.get_gid(): _json_ready(a._pfe_new_props) for a in artists._authored_objects(fig)
        }
        self._cache = None
        self._retained = None
        self._recent = []
        self._orbit_version = 0
        self._orbit_state = None
        self._orbit_cache = None
        self._layers = None
        self._nodes = []
        self._draft = None
        self._calls = 0
        self._strokes = SegmentCache()
        self._screen = None
        self._panels = {}
        self._panel_checks = {}
        self._panel_sizes = {}
        # An exported page can be opened from the code + DB pair as well as
        # its project. Validate the source results independently of the layout.
        from .integrity import verify_coordinates

        for name, child in getattr(fig, "_pyfigedit_panels", {}).items():
            if hasattr(child, "get_axes"):
                self._panel_checks[name] = verify_coordinates(child, coordinates(child))

    def set_panels(self, previews):
        """Update only changed source tabs. Each preview is decoded once."""
        from .composition import preview_array

        for name, item in previews.items():
            self._panels[name] = preview_array(item["image"])
            self._panel_checks[name] = item["integrity"]
            self._panel_sizes[name] = {"width": item.get("width"), "minFont": item.get("minFont")}
        self._draft = self._layers = self._cache = self._retained = None
        self._screen = None
        self._recent.clear()
        return {}

    def _restore(self):
        # Consume the initial frame exactly once, then restore from the baseline.
        if self._first_copy is not None:
            fig, self._first_copy = self._first_copy, None
            return fig
        with defer_collection(self._bulk):
            if self._images:
                fig = self._images.restore(self._blob)
            else:
                fig = pickle.loads(self._blob) if self._blob is not None else copy_figure(self._original)
        FigureCanvasAgg(fig)
        return fig

    def _changed(self, previous, edits):
        """Safe absolute setters for repeated gestures on a disposable preview."""
        # A derived view, inset or guide may depend on another artist. Replay
        # these from the snapshot even when only that other artist has changed.
        if any(
            k.startswith("new:") or any(a in p for a in ("xfit", "yfit", "zfit", "surface"))
            for k, p in edits.items()
        ):
            return None
        delta = {}
        allowed = {
            "xmin",
            "xmax",
            "ymin",
            "ymax",
            "zmin",
            "zmax",
            "linewidth",
            "markersize",
            "color",
            "facecolor",
            "edgecolor",
            "alpha",
            "rotation",
            "size",
            "ticksize",
            "labelsize",
            "tickpad",
            "length",
            "pad",
            "spinewidth",
            "gridwidth",
            "gridalpha",
            "dx",
            "dy",
            "markerfacecolor",
            "markeredgecolor",
            "titlesize",
        }
        if not previous.keys() <= edits.keys():
            return None
        for key, p in edits.items():
            old = previous.get(key, {})
            if not old.keys() <= p.keys():
                return None
            diff = {k: v for k, v in p.items() if k not in old or old[k] != v}
            if diff:
                if key.startswith("new:") or not diff.keys() <= allowed:
                    return None
                if "dx" in diff or "dy" in diff:
                    diff.update({k: p[k] for k in ("dx", "dy") if k in p})
                delta[key] = diff
        return delta

    def _compose(self, edits, preview=False, panels=None):
        sanitize_edits(edits)
        fig = delta = None
        if preview and self._draft:
            fig, prev = self._draft
            self._draft = None
            delta = self._changed(prev, edits)
        if delta is None:
            fig, delta = self._restore(), edits
        if panels is not None or self._panels:
            from .composition import place

            fig._pyfigedit_panels = self._panels if panels is None else panels
            fig._pyfigedit_place = place
        if delta:
            targets = artists.artist_map(fig)
            _check_bounds(fig, delta, targets)
            problems = artists.apply_edits(fig, delta, mapping=targets)
            if problems:
                raise ValueError("\n".join(problems[:12]))
        _shape(fig)
        return fig

    @staticmethod
    def _set_resolution(fig, width):
        w, h = _shape(fig)
        dpi = min((width + 0.01) / w, (3600 + 0.01) / h, math.sqrt(8_000_000 / (w * h)))
        if min(w, h) * dpi < 2:
            raise ValueError("Check the figure aspect ratio.")
        if fig.dpi != dpi:
            fig.set_dpi(dpi)

    def _resume_grid(self):
        """Reactivate an undo image only when new interaction needs its artists."""
        screen = self._screen
        if (self._retained is not None or not screen or not self._cache
                or (not self._bulk and len(screen.fig.axes) < 6) or screen.automatic or self._panels):
            return
        edits, _, scene = self._cache
        delta = screen.changes(screen.edits, edits)
        if not delta:
            return
        # No uncommitted pixels escape. Reuse the working copy only if it
        # exactly reproduces the already accepted frame, including the PNG.
        self._screen = self._layers = None
        try:
            dirty = screen.apply(delta, edits)
            with screen.reuse(dirty):
                self._strokes.draw(screen.fig.canvas)
            image = _image(screen.fig.canvas, screen.png_strips)
            if image != scene["image"]:
                return
            from .integrity import verify_coordinates

            verify_coordinates(screen.fig, self._coordinates)
            screen.image = image
            screen.edits = deepcopy(edits)
            self._screen = screen
            self._retained = screen.fig
        except (AttributeError, TypeError, RuntimeError, ValueError, IndexError, KeyError):
            # The original snapshot remains the authoritative fallback.
            return

    @property
    def _frame(self):
        # Undo only needs the cached pixels and inspector state. Reconstitute
        # a worker-side Figure lazily for layer, query and orbit operations.
        self._resume_grid()
        if self._retained is None and self._cache:
            self._screen = None
            edits, width, _ = self._cache
            fig = self._compose(edits)
            self._set_resolution(fig, width)
            self._strokes.draw(fig.canvas)
            self._retained = fig
        return self._retained

    def _keep_recent(self, next_nodes=None, screen=None):
        if not self._cache or self._panels:
            return
        scene = self._cache[2]
        # Keep a few bounded scenes, never the Matplotlib object graphs.
        nodes = scene["nodes"]
        cost = len(scene["image"])
        limit, node_cost = 4_000_000, 3200
        if node_cost * len(nodes) > limit:
            # A local repaint shares unchanged nodes with the next scene.
            # Retain at most one such predecessor. Discard it before a full
            # redraw so it can never keep an entire superseded graph alive.
            self._recent.clear()
            if next_nodes is None or len(nodes) != len(next_nodes):
                return
            if screen is not None and not screen.changes(screen.edits, self._cache[0]):
                return
            cost += nodes.__sizeof__()
            nodes = [a for a, b in zip(nodes, next_nodes) if a is not b]
        cost += node_cost * len(nodes)
        if cost > limit:
            return
        cost += sum(140 * len(path) for n in nodes for path in n.get("paths", ()))
        if cost > limit:
            return
        self._recent.insert(0, (cost, self._cache))
        while len(self._recent) > 5 or sum(n for n, _ in self._recent) > 6_000_000:
            self._recent.pop()

    def _orbit_info(self, edits, width, nodes):
        views = [
            n["id"]
            for n in nodes
            if n["kind"] == "axes" and (n["props"].get("native3D") or n["props"].get("surface"))
        ]
        if not views:
            self._orbit_state = self._orbit_cache = None
            return {}
        from .orbit import mesh_edits

        state = width, views, mesh_edits(edits)
        if state != self._orbit_state:
            self._orbit_version += 1
            self._orbit_cache = None
            self._orbit_state = deepcopy(state)
        return {"orbit": {"version": self._orbit_version, "panels": views}}

    def _turn(self, edits, width):
        """Reuse a fixed-layout frame only for absolute camera angle changes.

        The previous committed scene stays immutable. If a draw or validation
        fails, the worker recovers the previous frame from the accepted edits.
        """
        if (
            not self._orbit_state
            or not self._cache
            or not self._retained
            or width != self._cache[1]
            or self._retained.get_layout_engine() is not None
        ):
            return None
        original = self._cache[0]
        if not original.keys() <= edits.keys():
            return None
        turns = {}
        for key, props in edits.items():
            previous = original.get(key, {})
            if previous == props:
                continue
            if key not in self._orbit_state[1] or not previous.keys() <= props.keys():
                return None
            changed = {k: v for k, v in props.items() if previous.get(k) != v}
            if not changed or changed.keys() - {"azimuth", "elevation", "roll"}:
                return None
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in changed.values()):
                return None
            turns[key] = artists._validate(changed, "axes")
        if not turns:
            return None
        fig = self._retained
        mapping = artists.artist_map(fig)
        self._retained = self._screen = None
        for key, props in turns.items():
            ax = mapping[key]
            view = getattr(ax, "_pfe_surface_axes", ax)
            view.view_init(
                elev=props.get("elevation", view.elev),
                azim=props.get("azimuth", view.azim),
                roll=props.get("roll", view.roll),
                vertical_axis="xyz"[getattr(view, "_vertical_axis", 2)],
            )
        return fig

    def render(self, edits, width=1500, preview=False, include_ranges=False):
        start = time.perf_counter()
        width = min(3200, max(480, int(width)))
        sanitize_edits(edits)
        if preview and not include_ranges and self._cache and self._cache[:2] == (edits, width):
            # Crossing the committed slider value only needs the approved pixels.
            base = self._cache[2]
            return {"scene": {k: base[k] for k in ("image", "width", "height")},
                    "cached": True, "ms": 0}
        if not preview:
            if self._cache and self._cache[:2] == (edits, width):
                self._draft = None
                return {"scene": self._cache[2], "ms": 0, "cached": True}
            for index, (_, entry) in enumerate(self._recent):
                if entry[:2] == (edits, width):
                    self._recent.pop(index)
                    self._keep_recent(entry[2]["nodes"])
                    self._draft = self._layers = self._retained = None
                    # Keep a reversible screen as a working copy. The next
                    # render compares against screen.edits separately from
                    # the accepted scene. A layer request still uses _frame.
                    if self._screen and self._cache[1] == width and self._screen.edits == edits:
                        self._retained = self._screen.fig
                    elif not (self._screen and self._cache[1] == width
                              and self._screen.changes(self._screen.edits, edits)):
                        self._screen = None
                    self._nodes = entry[2]["nodes"]
                    scene = {**entry[2], **self._orbit_info(edits, width, self._nodes)}
                    self._cache = entry[0], width, scene
                    return {"scene": scene, "ms": 0, "cached": True}
        screen = self._screen
        changes = None
        update = None
        if screen and self._cache and width == self._cache[1] and not include_ranges:
            changes = screen.changes(self._cache[0], edits)
            if changes and screen.edits != edits:
                update = screen.changes(screen.edits, edits)
                if not update:
                    changes = None
        dirty = set()
        already_drawn = changes and screen.edits == edits
        if changes:
            # Invalidate first. A failed setter, draw or integrity check must
            # reconstruct the last accepted frame, including for layer drags.
            fig = screen.fig
            self._retained = self._screen = self._layers = None
            if not already_drawn:
                if any(p.keys() & {"xmin", "xmax", "ymin", "ymax"} for p in update.values()):
                    _check_bounds(fig, update, screen.mapping)
                dirty = screen.apply(update, edits)
        else:
            if preview:
                width = min(width, 1040)
            fig = None if preview else self._turn(edits, width)
        if fig is None:
            fig = self._compose(edits, preview)
        self._set_resolution(fig, width)
        if not changes:
            screen = (
                None
                if preview or self._authored
                else PanelRender.create(fig, edits, self._native_values, self._live)
            )
        nodes = records = None
        if already_drawn:
            image = screen.image
        elif screen:
            from .tick_frame import frame_ticks

            axes = dirty if dirty else fig.axes
            share_ticks = not screen.automatic and (self._bulk or len(fig.axes) >= 6)
            with frame_ticks(axes) if share_ticks else nullcontext():
                with screen.reuse(dirty):
                    self._strokes.draw(fig.canvas)
                if share_ticks and not changes:
                    # Describe a new screen while the ticks of this draw are at hand.
                    records = artists._index_records(fig)
                    nodes = artists.describe(fig, records=records)
            image = screen.image = _image(fig.canvas, screen.png_strips)
            screen.edits = deepcopy(edits)
        else:
            self._strokes.draw(fig.canvas)
            image = _image(fig.canvas)
        x, y = fig.canvas.get_width_height()
        scene = {"image": image, "width": x, "height": y}
        if preview:
            if include_ranges:
                from matplotlib.axes import Axes

                from .ranges import range_info

                elements = artists.artist_map(fig)
                scene["ranges"] = _json_ready(
                    {
                        key: range_info(panel)
                        for key, panel in elements.items()
                        if isinstance(panel, Axes) and panel.name in ("rectilinear", "3d")
                    }
                )
                scene["colorLimits"] = _json_ready(
                    {
                        key: getattr(element, "mappable", element).get_clim()
                        for key, element in elements.items()
                        if hasattr(getattr(element, "mappable", element), "get_clim")
                    }
                )
            if changes:
                self._screen = screen
                self._draft = None
            else:
                self._draft = fig, deepcopy(edits)
        else:
            self._draft = None
            from .integrity import DenseLineData, native_views, verify_coordinates

            if changes and screen.line_data and screen.line_data.matches(fig):
                scene["integrity"] = screen.line_data.integrity.copy()
            else:
                records = records or artists._index_records(fig)
                scene["integrity"] = verify_coordinates(fig, self._coordinates, records=records)
                if screen and not self._panel_checks:
                    screen.line_data = DenseLineData.capture(fig, scene["integrity"])
            if cameras := native_views(fig):
                scene["nativeViews"] = cameras
            scene["bindings"] = self._bindings
            if self._panel_checks:
                from .integrity import page_integrity

                placements = {
                    key: {**self._authored.get(key, {}), **edits.get(key, {})}
                    for key in self._authored.keys() | edits.keys()
                }
                scene["integrity"] = page_integrity(
                    scene["integrity"], placements, self._panel_checks
                )
            if nodes is None:
                nodes = screen.describe(changes, records) if changes else artists.describe(fig, records=records)
            nodes = _ready_nodes(nodes)
            rendering_hints(fig, nodes)
            for node in nodes:
                if node["id"] in self._source_spines:
                    node["sourceSpines"] = self._source_spines[node["id"]]
                if node["kind"] == "panel":
                    node["sourceSize"] = self._panel_sizes.get(node["props"].get("sourceTab"), {})
                if node["id"] in self._series:
                    node["seriesKey"], node["seriesLinks"] = self._series[node["id"]]
                if node["id"] in self._authored:
                    node["authored"] = self._authored[node["id"]]
            if nodes and nodes[0]["kind"] == "figure":
                nodes[0]["props"]["dpi"] = self.dpi
            if changes:
                updates = {n["id"]: n for n in nodes}
                nodes = [updates.get(n["id"], n) for n in self._nodes]
            scene["nodes"] = self._nodes = nodes
            scene.update(self._orbit_info(edits, width, nodes))
            self._keep_recent(nodes if changes else None, screen)
            self._cache = deepcopy(edits), width, scene
            self._retained = fig
            self._screen = screen
            self._layers = None
        # Matplotlib artists form large cycles. Limit resident memory on long
        # sessions without forcing a full collection on every pointer move.
        if not changes:
            self._calls += 1
            if self._calls % 14 == 0:
                gc.collect()
        return {"scene": scene, "ms": round((time.perf_counter() - start) * 1000), "cached": False}

    def orbit(self, panel, version):
        """Share a bounded preview of the committed view only, outside the render queue."""
        from .orbit import orbit_data

        if (
            not self._orbit_state
            or version != self._orbit_version
            or panel not in self._orbit_state[1]
        ):
            raise ValueError("The selected 3D view has changed.")
        if not self._orbit_cache or self._orbit_cache[0] != panel:
            ax = artists.artist_map(self._frame)[panel]
            self._orbit_cache = panel, orbit_data(self._frame, ax, self._screen)
        return self._orbit_cache[1]

    def range_request(self, operation):
        """Return a sparse proposal against the last committed renderer."""
        from .ranges import proposal

        if self._frame is None:
            raise ValueError("Run the plot first.")
        return _json_ready(proposal(self._frame, operation))

    @staticmethod
    def _page_tiles(fig, tiles):
        if not tiles:
            return
        from .composition import preview_array

        objects = artists.artist_map(fig)
        for key, tile in tiles.items():
            ax = objects[key]
            x, y, w, h = tile["box"]
            artist = ax.images[0]
            artist.set_data(preview_array(tile["image"]))
            artist.set_extent((x, x + w, 1 - y - h, 1 - y))
            ax.set(xlim=(0, 1), ylim=(0, 1))

    def selection_png(self, ids, tiles=None):
        """Draw the selection alone at print density, preserving relative placement."""
        from matplotlib.container import BarContainer

        if not self._cache or not isinstance(ids, list) or not ids or len(ids) > 5000:
            raise ValueError("Select one or more objects first.")
        nodes = {n["id"]: n for n in self._nodes}
        if any(not isinstance(k, str) or k not in nodes for k in ids):
            raise ValueError("The selection has changed.")
        fig = self._compose(self._cache[0])
        self._page_tiles(fig, tiles)
        self._set_resolution(fig, min(4200, max(1800, fig.get_figwidth() * 300)))
        fig.draw_without_rendering()
        objects = artists.artist_map(fig)
        selected = set(ids)
        width, height = fig.canvas.get_width_height()
        renderer = RendererAgg(width, height, fig.dpi)
        renderer.clear()
        layers = []
        for key in dict.fromkeys(ids):
            parent = nodes[key]["parent"]
            while parent and parent not in selected:
                parent = nodes[parent]["parent"]
            if parent:
                continue
            item = objects[key]
            if nodes[key]["kind"] == "colorbar":
                item = item.ax
            if isinstance(item, BarContainer):
                layers.extend(item.patches)
            else:
                layers.append(item)
        for item in sorted(layers, key=lambda a: a.get_zorder()):
            item.draw(renderer)
        image = Image.frombuffer("RGBA", (width, height), renderer.buffer_rgba(), "raw", "RGBA", 0, 1)
        box = image.getchannel("A").getbbox()
        if not box:
            raise ValueError("No visible pixels in this selection.")
        return _png_bytes(image.crop(box), False)

    def detail(self, box, width, tiles=None, stop=None):
        """Draw a bounded high-DPI viewport without replacing the accepted frame."""
        if (not self._cache or not isinstance(box, list) or len(box) != 4
                or not all(type(v) in (int, float) and math.isfinite(v) for v in box)
                or type(width) is not int):
            raise ValueError("Invalid zoom region.")
        x, y, w, h = box
        if min(x,y) < 0 or min(w,h) <= 0 or max(x+w,y+h) > 1.000001:
            raise ValueError("Zoom region is outside the figure.")
        if stop and stop():
            return {"cancelled": True}
        self._resume_grid()
        screen = self._screen
        # An uncommitted preview may have moved a panel outside this crop.
        if screen and (screen.edits != self._cache[0] or screen.fig is not self._retained):
            screen = None
        try:
            if stop and stop():
                raise _DetailCancelled
            with self._detail_frame(screen, tiles) as fig:
                return self._detail_png(fig, box, width, screen, stop)
        except _DetailCancelled:
            return {"cancelled": True}

    @contextmanager
    def _detail_frame(self, screen, tiles):
        from matplotlib.axes import Axes
        from .zoom import family, reusable_grid, settle

        # The worker serializes calls. A fixed rectilinear plot can lend its
        # transforms to a private Agg canvas without cloning thousands of
        # Line2Ds. A mixed grid needs an extra display-layout restore for its
        # legends, colorbars, inset axes, notes and transformed collections.
        fixed = screen and fixed_layout(screen.fig) and not tiles and not self._panels
        simple = fixed and all(
            type(ax) is Axes and ax.get_axes_locator() is None and not ax.child_axes
            and ax.get_aspect() == "auto" and not hasattr(ax, "_colorbar")
            and ax.get_legend() is None
            for ax in screen.fig.axes
        )
        # Dense plain Line2D scenes already meet the constraints above.
        # Mixed artists may retain scale-dependent state even without a legend.
        reuse = fixed and (simple or len(screen.fig.axes) >= 6) and (
            (simple and screen.line_data is not None) or reusable_grid(screen.fig)
        )
        if not reuse:
            fig = self._compose(self._cache[0])
            self._page_tiles(fig, tiles)
            self._set_resolution(fig, self._cache[1])
            yield fig
            return
        fig = screen.fig
        canvas, dpi = fig.canvas, fig.dpi
        original_dpi = fig._original_dpi
        visibility = [(item, item.get_visible()) for item in (*fig.axes, *fig.texts)]
        # Matplotlib stores some label positions in display pixels. A later
        # layer drag can read them before the native axes have drawn again.
        labels = [
            (text, text.get_position())
            for ax in family(fig.axes)
            for text in (ax.xaxis.label, ax.yaxis.label, ax.xaxis.offsetText,
                         ax.yaxis.offsetText, ax.title, ax._left_title, ax._right_title)
        ]
        try:
            FigureCanvasAgg(fig)
            yield fig
        except _DetailCancelled:
            raise
        except Exception:
            # A custom draw that fails can leave partial artist state.
            self._retained = self._screen = self._layers = None
            raise
        finally:
            crop = fig.canvas
            drawn = [ax for ax in fig.axes if ax.get_visible()]
            try:
                fig.set_dpi(dpi)
                fig.set_canvas(canvas)
                fig._original_dpi = original_dpi
                for text, position in labels:
                    text.set_position(position)
                for item, visible in visibility:
                    if item.get_visible() != visible:
                        item.set_visible(visible)
                if not simple:
                    settle(fig, drawn, canvas.get_renderer())
                # Each visible Text may retain the last renderer. Drop its
                # temporary pixel storage before the next pan.
                if crop is not canvas and getattr(crop, "renderer", None) is not None:
                    crop.renderer.__init__(1, 1, dpi)
            except Exception:
                self._retained = self._screen = self._layers = None
                raise

    @staticmethod
    def _detail_png(fig, box, width, screen, stop=None):
        from matplotlib._tight_bbox import adjust_bbox
        from matplotlib.transforms import Bbox

        x, y, w, h = box
        if not fixed_layout(fig):
            fig.draw_without_rendering()
            fig.set_layout_engine("none")
        elif screen:
            # A fixed panel wholly outside the requested region contributes
            # no pixels. Use the measured ink bounds, including its labels.
            cw, ch = fig.canvas.get_width_height()
            # Include colorbar axes, even though only their Colorbar is
            # exposed in the inspector. Use index correspondence only for
            # the same committed view with identical top-level structure.
            source = screen.fig
            pairs = []
            if len(source.axes) == len(fig.axes) and len(source.texts) == len(fig.texts):
                pairs = zip((*source.axes, *source.texts), (*fig.axes, *fig.texts))
            for item, target in pairs:
                cached = screen.layers.get(item)
                if cached:
                    rows, cols = cached[0]
                    if rows.start is not None:
                        dx = 8 + .02 * (cols.stop - cols.start)
                        dy = 8 + .02 * (rows.stop - rows.start)
                        if (rows.stop + dy < y * ch or rows.start - dy > (y+h) * ch
                                or cols.stop + dx < x * cw or cols.start - dx > (x+w) * cw):
                            target.set_visible(False)
        iw, ih = _shape(fig)
        dpi = min(max(480, width) / iw, 24000 / max(iw, ih), 4096 / (iw*w), 4096 / (ih*h),
                  math.sqrt(8_000_000 / (iw*ih*w*h)))
        if min(iw*w, ih*h) * dpi < 1:
            raise ValueError("Zoom region is too small.")
        bounds = Bbox.from_bounds(iw*x, ih*(1-y-h), iw*w, ih*h)
        renderer = fig.canvas.get_renderer()
        fig.set_dpi(dpi)
        import inspect
        # Matplotlib 3.11 added the renderer argument to adjust_bbox.
        extra = {"renderer": renderer} if "renderer" in inspect.signature(adjust_bbox).parameters else {}
        restore = adjust_bbox(fig, bounds, fixed_dpi=dpi, **extra)
        target = None
        try:
            if stop:
                # Agg opens a group for each axes and stroke. This canvas
                # belongs to the crop alone, so the callback cannot escape.
                target = fig.canvas.get_renderer()
                start_group = target.open_group

                def interruptible(*args, **kwargs):
                    if stop():
                        raise _DetailCancelled
                    return start_group(*args, **kwargs)

                target.open_group = interruptible
            # The proxies keep data coordinates and reference this axes'
            # live transforms. Only a crop of this exact frame can use them.
            blocks = screen.marker_blocks if screen and screen.fig is fig else None
            with figure_markers(fig, blocks):
                fig.canvas.draw()
            if stop and stop():
                raise _DetailCancelled
            from .zoom import png_bytes

            return png_bytes(np.asarray(fig.canvas.buffer_rgba()))
        finally:
            if target is not None and "open_group" in vars(target):
                del target.open_group
            restore()

    def layers(self, ids):
        """Render native draggable artists once, for local GPU compositing.

        The preview canvas is disposable. Export/replay always uses a new
        Figure from the untouched snapshot, never this compositing frame.
        """
        if not isinstance(ids, list) or not ids or len(ids) > 24:
            return {}
        if self._layers and self._layers[0] == ids:
            return self._layers[1]
        fig = self._frame
        if fig is None:
            return {}
        nodes = {n["id"]: n for n in self._nodes}
        mapping = artists.artist_map(fig)
        if not all(k in mapping and nodes.get(k, {}).get("move") for k in ids):
            return {}
        width, height = fig.canvas.get_width_height()
        targets = []
        for k in dict.fromkeys(ids):
            item = mapping[k]
            if nodes[k]["kind"] == "colorbar":
                item = item.ax
            if not item.get_visible():
                return {}
            if nodes[k]["kind"] == "ticks":
                items = [
                    label
                    for tick in item._update_ticks()
                    if tick._major
                    for label in (tick.label1, tick.label2)
                    if label.get_visible() and label.get_text()
                ]
                if not items:
                    return {}
                targets.append((k, items))
            else:
                targets.append((k, [item]))
        overlays = []
        restore = []
        renderer = RendererAgg(width, height, fig.dpi)
        layout = fig.get_layout_engine()
        try:
            # Automatic layout must keep the exact same axes boxes while
            # generating the background with an object temporarily absent.
            fig.set_layout_engine("none")
            for key, items in targets:
                renderer.clear()
                for item in items:
                    arrow = getattr(item, "arrow_patch", None)
                    visible = arrow is not None and arrow.get_visible()
                    try:
                        if visible:
                            arrow.set_visible(False)
                        item.draw(renderer)
                    finally:
                        if visible:
                            arrow.set_visible(True)
                layer = Image.frombuffer(
                    "RGBA", (width, height), renderer.buffer_rgba(), "raw", "RGBA", 0, 1
                )
                box = layer.getchannel("A").getbbox()
                if not box:
                    return {}
                x, y, r, b = box
                overlays.append(
                    {
                        "id": key,
                        "image": _png(layer.crop(box)),
                        "box": [x / width, y / height, (r - x) / width, (b - y) / height],
                    }
                )
            for key, items in targets:
                for item in items:
                    if nodes[key]["kind"] == "ticks":
                        restore.append((item.set_alpha, item.get_alpha()))
                        item.set_alpha(0)
                    else:
                        restore.append((item.set_visible, True))
                        item.set_visible(False)
            with self._screen.masked(ids) if self._screen else nullcontext():
                self._strokes.draw(fig.canvas)
            result = {"background": _image(fig.canvas), "layers": overlays}
        finally:
            for setter, value in restore:
                setter(value)
            # Reinstall exactly the authored engine, including None, without
            # resetting subplot params or opting in to an rcParams default.
            fig._layout_engine = layout
        self._layers = ids, result
        return result

    def code(self, doc, entry, edits):
        sanitize_edits(edits)
        return versions({**doc, "anchors": self.anchors}, entry, edits, self._nodes)

    def _crop_box(self, fig):
        # Measure once at a bounded resolution. Use this exact box for every
        # print backend so the dimensions shown in Export match the file.
        extras = [
            item
            for item in artists._authored_objects(fig)
            if item.get_visible()
            and not item.get_in_layout()
            and (item.axes is None or item.axes.get_visible())
        ]
        w, h = _shape(fig)
        fig.set_dpi(min(144, 2400 / max(w, h)))
        fig.canvas.draw()
        opts = {}
        if extras:
            opts["bbox_extra_artists"] = fig.get_default_bbox_extra_artists() + extras
        area = fig.get_tightbbox(fig.canvas.get_renderer(), **opts)
        if area is None or area.width <= 0 or area.height <= 0:
            from matplotlib.transforms import Bbox

            return Bbox.from_bounds(0, 0, w, h)
        return area.padded(0.1)

    def measure(self, edits):
        box = self._crop_box(self._compose(edits))
        return {"width": box.width * 25.4, "height": box.height * 25.4}

    def export(
        self,
        edits,
        format="pdf",
        dpi=300,
        transparent=False,
        tight=False,
        text=True,
        panels=None,
        progress=None,
    ):
        from .export_progress import PrintProgress

        watch = PrintProgress(progress)
        watch.update("preparing")
        if format not in {"png", "pdf", "svg", "tiff", "eps"}:
            raise ValueError("Unsupported figure format.")
        dpi = int(dpi)
        if not 36 <= dpi <= 2400:
            raise ValueError("Use 36 to 2400 dpi.")
        fig = self._compose(edits, panels=panels)
        w, h = _shape(fig)
        if w * h * dpi**2 > 120_000_000 or max(w, h) * dpi > 64000:
            raise ValueError("Output too large. Reduce dpi or page size.")
        out = io.BytesIO()
        opts = {
            "savefig.bbox": None,
            "savefig.transparent": False,
            "svg.fonttype": "none" if text else "path",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.hashsalt": "pyfigedit",
        }
        kw = {}
        crop = None
        if tight:
            watch.update("measuring")
            crop = self._crop_box(fig)
            px, py = crop.width * dpi, crop.height * dpi
            if not math.isfinite(px * py) or px * py > 120_000_000 or max(px, py) > 64000:
                raise ValueError("Output bounds are too large. Check off-page objects and dpi.")
        if format == "tiff":
            kw["pil_kwargs"] = {"compression": "tiff_lzw"}
        if format == "pdf":
            kw["metadata"] = {"CreationDate": None, "ModDate": None}
        elif format == "svg":
            kw["metadata"] = {"Date": None}
        origin = getattr(fig, "_pyfigedit_gallery_key", None)
        if isinstance(origin, str) and origin.startswith("paper:"):
            from .author_cases import notice

            source = notice(origin[6:])
            if format in {"pdf", "svg", "png"}:
                kw.setdefault("metadata", {})["Subject" if format == "pdf" else "Description"] = (
                    source
                )
            elif format == "tiff":
                kw["pil_kwargs"]["description"] = source.encode("ascii", "backslashreplace").decode(
                    "ascii"
                )
            elif format == "eps":
                kw["metadata"] = {"Creator": "PyFigEdit · source " + origin + " · see CREDIT.txt"}
        with mpl.rc_context(opts), watch.drawing(fig):
            fig.savefig(
                out,
                format=format,
                dpi=dpi,
                transparent=bool(transparent),
                bbox_inches=crop,
                facecolor="none" if transparent else fig.get_facecolor(),
                **kw,
            )
        return out.getvalue()
