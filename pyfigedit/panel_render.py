"""Retain draw order and native Agg pixels for fixed multi-panel figures."""

import re
from collections import Counter
from contextlib import contextmanager

import numpy as np
from matplotlib.axes import Axes
from matplotlib.axis import XAxis, YAxis
from matplotlib.collections import LineCollection, PathCollection, PolyCollection, QuadMesh
from matplotlib.figure import Figure
from matplotlib.image import AxesImage
from matplotlib.layout_engine import ConstrainedLayoutEngine, TightLayoutEngine
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.offsetbox import DrawingArea, TextArea
from matplotlib.text import Text
from mpl_toolkits.mplot3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Line3D, Line3DCollection
from PIL import Image

from . import artist_runtime as rt
from . import artists
from .markers import fixed_layout, marker_batches
from .restyle import NativeStyles
from .segments import SegmentPaths, clip_region

_SPINE_FIELDS = {"spines": "visible", "spinecolor": "edgecolor", "spinewidth": "linewidth"}


class PanelRender:
    """Cache only disposable screen pixels. Never used by print or code generation."""

    @staticmethod
    def candidate(fig):
        axes = fig.axes
        layout = fig.get_layout_engine()
        if not fixed_layout(fig):
            # The first draw computes the layout. Later reuse is restricted
            # to clipped line styles that cannot move ticks or decorations.
            return (
                type(layout) in (ConstrainedLayoutEngine, TightLayoutEngine)
                and any(len(ax.lines) for ax in axes)
                and all(type(ax) is Axes and ax.get_legend() is None
                        and not ax.child_axes and not hasattr(ax, "_colorbar") for ax in axes)
            )
        if len(axes) >= 6 or getattr(fig, "_pfe_split_view", False):
            return True
        # A single panel can contain thousands of independently styled lines.
        # A fixed grid also benefits from reusing the other panels on edits.
        return all(type(ax) is Axes for ax in axes) and (
            len(axes) >= 2 or any(len(ax.lines) or len(ax.images) for ax in axes)
        )

    def __init__(self, fig, native_values):
        self.fig = fig
        self.native_values = native_values
        self.automatic = type(fig.get_layout_engine()) in (ConstrainedLayoutEngine, TightLayoutEngine)
        self.live = self.automatic
        self.layers = {}
        self.cost = 0
        self.records = {rec[0]: rec for rec in artists._index_records(fig)}
        self.mapping = {key: rec[2] for key, rec in self.records.items()}
        self.insets = {
            child.get_gid(): ax for ax in fig.axes for child in ax.child_axes
            if getattr(child, "_pfe_inset_parent", None) is ax
        }
        # A native inset has its own artists, unlike an editor-created
        # inset which duplicates a series. It shares its parent's raster.
        self.embedded = {
            child: ax for ax in fig.axes for child in ax.child_axes
            if not hasattr(child, "_pfe_inset_parent")
        }
        self.raster = None
        self.synced = False
        self.positions = {}
        self.spine_styles = {}
        self.initial_spines = set()
        self.owners = {
            obj: ax
            for ax in (*fig.axes, *self.embedded)
            for obj in (
                ax.title,
                ax._left_title,
                ax._right_title,
                ax.xaxis.label,
                ax.yaxis.label,
            )
        }
        self.legends = rt._legend_sources(fig)
        self.spatial_boxes = {
            ax: ax.get_position(original=True).frozen()
            for ax in fig.axes
            if type(ax) is Axes3D and ax.get_axes_locator() is None
        }
        # A screen created from an already positioned axes has no unedited
        # layout to return to. Leave those resets to a complete replay.
        self.initial_positions = set()
        self.png_strips = {}
        self.edits = None
        self.image = None
        self.line_data = None
        self.marker_blocks = {}
        self.defaults = NativeStyles()
        self.handles = {}
        for legend, sources in self.legends:
            for handle, source in zip(legend.legend_handles, sources):
                if source is not None:
                    self.handles.setdefault(id(source), []).append(handle)
        self.initial_keys = set()
        self.image_maps = {}

    @classmethod
    def create(cls, fig, edits, native_values, live=False):
        if (
            not cls.candidate(fig)
            or type(fig) is not Figure
            or fig.legends
            or fig.subfigs
            or fig.images
            or fig.artists
            or fig.lines
            or fig.patches
            or fig.canvas.callbacks.callbacks.get("draw_event")
            or any(type(t) is not Text for t in fig.texts)
            or any(
                type(ax) not in (Axes, Axes3D)
                or hasattr(ax, "_pfe_surface_axes")
                or len(ax.child_axes) > 1
                or any(
                    child.child_axes
                    or not (
                        (getattr(child, "_pfe_inset_parent", None) is ax
                         and edits.get(child.get_gid(), {}).get("kind") == "inset")
                        or (type(child) is Axes and rt._native(child)
                            and not hasattr(child, "_pfe_inset_parent")
                            and not child.get_agg_filter() and "draw" not in vars(child))
                    )
                    for child in ax.child_axes
                )
                or any(not isinstance(child, Legend) for child in ax.artists)
                or ax.get_agg_filter()
                or "draw" in vars(ax)
                for ax in fig.axes
            )
            or any(
                k.startswith("new:")
                and p.get("kind") not in ("inset", "legend")
                and not (
                    p.get("kind") == "note"
                    and "panel" not in p
                )
                for k, p in edits.items()
            )
            or fig.bbox.width * fig.bbox.height > 3_000_000
        ):
            return None
        screen = cls(fig, native_values)
        screen.live = live or screen.automatic
        screen.initial_keys = set(edits)
        screen.initial_spines = {
            (key, prop) for key, props in edits.items() for prop in props.keys() & _SPINE_FIELDS.keys()
        }
        # Only independent raster layers can change palette in place. Shared
        # normalizations, colorbars and pre-edited maps need full replay.
        images = [im for ax in fig.axes for im in (*ax.images, *ax.collections)
                  if hasattr(im, "norm")]
        norm_counts = Counter(id(im.norm) for im in images)
        for im in images:
            if (type(im) in (AxesImage, QuadMesh) and im.colorbar is None and not screen.insets
                    and norm_counts[id(im.norm)] == 1):
                screen.image_maps[im] = im.get_cmap()
        for key, props in edits.items():
            if "cmap" in props:
                screen.image_maps.pop(screen.mapping.get(key), None)
        screen.initial_positions = {k for k, p in edits.items() if p.keys() & {"x", "y", "w", "h"}}
        return screen

    def _placed(self, key, old, props):
        """Replay solves a live layout first and applies manual placements after it."""
        item = self.mapping.get(key)
        return (
            isinstance(item, (Axes, Text, Legend))
            and not self.automatic
            and not key.startswith("new:")
            and old.keys() <= props.keys()
            and {k for k in props if old.get(k) != props[k]} <= artists._manual_keys(rt._kind(item))
        )

    def changes(self, before, after):
        """Only independent absolute setters. Structural changes still replay."""
        if self.cost > 48 * 1024**2:
            return None
        changed = {}
        for key in before.keys() | after.keys():
            props = after.get(key, {})
            old = before.get(key, {})
            if old == props:
                continue
            # RGB setters retain the source alpha. An earlier 'none' or
            # explicit RGBA can change it. Replay from the source in that
            # case, and when a scatter marker may have changed its border.
            resettable = self.mapping.get(key) in self.defaults.saved
            if not resettable and any(k in old and old[k] != props.get(k)
                   and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(old[k]))
                   for k in ("color", "markerfacecolor", "markeredgecolor",
                             "facecolor", "edgecolor")):
                return None
            if not resettable and "marker" in old and old["marker"] != props.get("marker"):
                return None
            # Moving an object freezes a live layout on this screen only. Export
            # solves it again, so text and tick sizes must replay here as well.
            if self.live and not self._placed(key, old, props):
                line = self.mapping.get(key)
                if (type(line) is not Line2D or not line.get_clip_on()
                        or line.get_clip_box() is None or line.get_path_effects()
                        or not np.array_equal(line.get_clip_box().extents, line.axes.bbox.extents)
                        or not props.keys() <= {"color", "alpha", "markerfacecolor",
                                                "markeredgecolor", "linewidth", "linestyle", "markersize"}):
                    return None
            if key.startswith("new:") and isinstance(self.mapping.get(key), Legend):
                if not old.keys() <= props.keys() or any(
                    old.get(field) != value
                    and field
                    not in {
                        "dx",
                        "dy",
                        "labels",
                        "visible",
                        "size",
                        "color",
                        "weight",
                        "family",
                        "style",
                        "frame",
                    }
                    for field, value in props.items()
                ):
                    return None
                changed[key] = artists._validate(props, "new")
                continue
            if key.startswith("new:"):
                if (
                    key not in self.insets
                    or props.get("kind") != "inset"
                    or props.get("panel") != old.get("panel")
                ):
                    return None
                changed[key] = artists._validate(props, "new")
                continue
            removed = {k for k in old.keys() - props.keys() if (key, k) not in self.spine_styles}
            if removed and not resettable:
                initial = self.native_values.get(key, {})
                if not removed <= initial.keys():
                    return None
                props = {
                    **props,
                    **{k: initial[k] if k == "projection" else float(initial[k]) for k in removed},
                }
            item = self.mapping.get(key)
            if type(item) is Axes:
                locator = item.get_axes_locator()
                native_inset = item in self.embedded and (
                    locator is None or type(locator).__name__ == "_TransformedBoundsLocator"
                )
                if (
                    key not in self.native_values
                    or item.get_aspect() != "auto"
                    or (locator is not None and not native_inset)
                    or (item in self.embedded and (not native_inset or key in self.initial_positions))
                    or len(item._twinned_axes.get_siblings(item)) > 1
                ):
                    return None
                allowed = {"x", "y", "w", "h", "facecolor", "spines", "spinewidth",
                           "spinecolor", "gridX", "gridY", "gridwidth", "gridcolor",
                           "gridstyle", "gridalpha"}
                if any(k in old and old[k] != props.get(k)
                       and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(old[k]))
                       for k in ("gridcolor", "spinecolor")):
                    return None
                limits = {"xmin", "xmax", "ymin", "ymax"}
                if props.keys() & limits:
                    # Shared axes, annotations and custom callbacks can move
                    # work into other panels. Replay those as a complete unit.
                    if (
                        item.child_axes or item.containers
                        or any(type(child) is not Line2D for child in item._children)
                        or any(k.startswith("new:") for k in after)
                        or any(
                            item.callbacks.callbacks.get(axis + "lim_changed")
                            or len(getattr(item, f"get_shared_{axis}_axes")().get_siblings(item)) != 1
                            for axis in ("x", "y")
                        )
                    ):
                        return None
                    allowed |= limits
            elif type(item) in (XAxis, YAxis) and type(item.axes) is Axes:
                if (item.axes.child_axes or item.axes.get_axes_locator() is not None
                        or any(len(g.get_siblings(item.axes)) > 1
                               for g in getattr(self.fig, "_align_label_groups", {}).values())):
                    return None
                allowed = {"size", "rotation", "pad", "length", "width", "direction", "color"}
            elif type(item) is Axes3D:
                allowed = {"azimuth", "elevation", "roll", "projection"}
                if item in self.spatial_boxes and key not in self.initial_positions:
                    allowed |= {"x", "y", "w", "h"}
            elif type(item) in (Line2D, Line3D):
                allowed = {
                    "linewidth",
                    "color",
                    "linestyle",
                    "alpha",
                    "markersize",
                    "markerfacecolor",
                    "markeredgecolor",
                    "visible",
                }
                if type(item) is Line2D:
                    allowed |= {"marker", "markeredgewidth", "markevery"}
            elif (
                type(item) in (LineCollection, Line3DCollection, PolyCollection, PathCollection)
                and item.get_array() is None
            ):
                allowed = {"edgecolor", "linewidth", "alpha", "visible"}
                if type(item) is PathCollection:
                    allowed.add("marker")
                if type(item) is Line3DCollection and hasattr(item, "_pfe_vectors"):
                    allowed |= {"vectorLength", "headRatio", "pivot", "normalize", "linestyle"}
                allowed |= {"color", "size"} if type(item) is PathCollection else {"facecolor"}
            elif item in self.image_maps:
                allowed = {"alpha", "visible", "cmap"}
                if type(item) is AxesImage:
                    allowed.add("interpolation")
            elif isinstance(item, Legend):
                allowed = {
                    "dx",
                    "dy",
                    "visible",
                    "size",
                    "family",
                    "weight",
                    "style",
                    "color",
                    "labels",
                    "frame",
                }
                if item._loc == 0:
                    return None
            elif type(item) is Text:
                allowed = {
                    "color",
                    "alpha",
                    "size",
                    "weight",
                    "style",
                    "rotation",
                    "dx",
                    "dy",
                    "text",
                    "visible",
                    "family",
                    "mathfamily",
                }
            else:
                return None
            if not props.keys() <= allowed or any(v is None for v in props.values()):
                return None
            owner = self.owners.get(item, item.axes or item)
            if owner not in self.embedded and owner not in self.fig.axes and owner not in self.fig.texts:
                return None
            if (
                isinstance(owner, Axes3D)
                and item is not owner
                and not isinstance(item, (Legend, Line3D, Line3DCollection))
            ):
                return None
            changed[key] = artists._validate(props, rt._kind(item))
        # Split handles are copies. Rebuild only when their source panel changes.
        split_axes = {p.get("panel") for p in after.values() if p.get("kind") == "legend"}
        if split_axes and any(
            self.records[k][3] in split_axes
            and isinstance(
                self.mapping[k], (Line2D, LineCollection, PathCollection, PolyCollection)
            )
            for k in changed
        ):
            return None
        return changed or None

    def apply(self, changes, edits):
        dirty = set()
        series = []
        self.line_only = True
        for key, props in changes.items():
            if key in self.insets:
                dirty.add(self.insets[key])
                self.line_only = False
                continue
            item = self.mapping[key]
            if type(item) is Axes:
                # Each spine may have a different authored style. Keep only
                # the overridden fields and restore them when the edit clears.
                for name, attr in _SPINE_FIELDS.items():
                    slot = key, name
                    # A saved color need not invalidate a later width undo.
                    if slot in self.initial_spines:
                        continue
                    if name in props:
                        if slot not in self.spine_styles:
                            self.spine_styles[slot] = [
                                (getattr(s, "set_" + attr), getattr(s, "get_" + attr)())
                                for s in item.spines.values()
                            ]
                    else:
                        for setter, value in self.spine_styles.pop(slot, ()):
                            setter(value)
            # Capture only touched, independent styles. A key already
            # present on the initial screen has no pristine value here.
            if (key not in self.initial_keys and not self.insets
                    and (item in self.defaults.saved or len(self.defaults.saved) < 1024)
                    and self.defaults.supports(item)
                    and not (item.axes and item.axes.containers)):
                handles = self.handles.get(id(item), ())
                if all(self.defaults.supports(h) for h in handles):
                    self.defaults.restore(item)
                    for proxy in handles:
                        self.defaults.restore(proxy)
            if type(item) is Axes3D:
                if props.keys() & {"x", "y", "w", "h"}:
                    # Restore the authored aspect box before every absolute
                    # resize so a previous square crop cannot accumulate.
                    item.set_position(self.spatial_boxes[item])
                    rt._position(self.fig, item, props)
                if props.keys() & {"azimuth", "elevation", "roll", "projection"}:
                    rt._set_camera(self.fig, item, props)
            else:
                if (type(item) is Axes and key not in self.initial_positions
                        and props.keys() & {"x", "y", "w", "h"}):
                    # Always derive a partial placement from the exact authored
                    # box. Converting y and height back and forth loses an ulp
                    # and can move a marker by a pixel on the next edit.
                    if item not in self.positions:
                        self.positions[item] = (item.get_position(original=True).frozen(),
                                                item.get_in_layout(), item.get_axes_locator())
                    box, in_layout, locator = self.positions[item]
                    item.set_position(box)
                    if locator is not None:
                        item.set_axes_locator(locator)
                    item.set_in_layout(in_layout)
                    original = edits.get(key, {})
                    props = {k: v for k, v in props.items()
                             if k not in ("x", "y", "w", "h") or k in original}
                if item in self.image_maps and "cmap" in props:
                    item.set_cmap(self.image_maps[item])
                rt._edit_existing(self.fig, item, props)
            owner = self.owners.get(item, item.axes or item)
            dirty.add(self.embedded.get(owner, owner))
            if owner in self.embedded:
                self.line_only = False
            if not isinstance(item, (Text, Axes, Legend, AxesImage, QuadMesh, XAxis, YAxis)):
                series.append((item, props))
            if type(item) is not Line2D:
                self.line_only = False
            elif item.axes in self.marker_blocks:
                self.marker_blocks[item.axes].invalidate(item)
        # Batches hold live artists and transforms. Labels, ticks and frames
        # leave them valid. Clips with equal pixels can part in a moved panel.
        for key in self._moved_panels(changes):
            self.marker_blocks.pop(self.mapping[key], None)
        if series:
            rt._sync_legends(self.legends, series)
        # Insets own private copies of the source artists. Replace only those
        # attached to dirty panels, including their ROI and connectors.
        for key, parent in self.insets.items():
            if key in changes or any(item.axes is parent for item, _ in series):
                self.mapping[key] = rt._make_inset(
                    parent, artists._validate(edits[key], "new"), key
                )
        return dirty

    def _moved_panels(self, changes):
        """Axes whose transforms or clipping bounds may have changed."""
        return {k for k, p in changes.items()
                if self.records[k][1] == "axes"
                and p.keys() - {"spines", "spinecolor", "spinewidth", "facecolor",
                                "gridX", "gridY", "gridwidth", "gridstyle", "gridalpha",
                                "gridcolor"}}

    def describe(self, changes, records=None):
        # A full integrity check already indexed the just-drawn figure.
        # DenseLineData instead verified the identity and order of the
        # retained lines directly. Then only a text named by its own content
        # can differ. An emptied one takes a positional name from a new index.
        texts = [key for key in changes if type(self.mapping[key]) is Text]
        if records is None and not self.insets and all(self.mapping[k].get_text() for k in texts):
            for key in texts:
                if self.records[key][1] == "text":
                    self.records[key] = (*self.records[key][:4], self.mapping[key].get_text())
            records = self.records.values()
        panels = self._moved_panels(changes)
        ticked = {self.records[k][3] for k in changes if self.records[k][1] == "ticks"}
        if panels and self.embedded:
            # A native inset moves along with its parent, including its own
            # labels and hit paths. Recompute both levels without splitting.
            panels.update(k for k, rec in self.records.items()
                          if rec[1] == "axes" and rec[3] in panels)
        if panels or ticked or texts:
            affected = set(changes)
            # New ticks can shift labels. Ordinary data lines keep their exact
            # geometry. Keep custom artists and transforms on the general path.
            affected.update(
                k for k, (_, _, obj, parent, _) in self.records.items()
                if parent in panels or (parent in ticked and not (
                    type(obj) is Line2D and obj.get_transform() is obj.axes.transData
                    and "get_window_extent" not in vars(obj)
                ))
            )
            for key in changes:
                _, kind, _, parent, _ = self.records[key]
                if kind in ("xlabel", "ylabel", "title"):
                    affected.add(parent)
            return artists.describe(self.fig, records=records, only=affected)
        if self.insets or any(self.records[key][1] == "axes" for key in changes):
            return artists.describe(self.fig, records=records, only=changes)
        return artists.describe(self.fig, records=[self.records[key] for key in changes])

    def draw_static(self, item, renderer, draw=None):
        """Copy matching tiles to a temporary drag buffer without changing the cache."""
        old = self.layers.get(item)
        if old:
            region, before, after, _ = old
            target = np.asarray(renderer.buffer_rgba())[region]
            if np.array_equal(target, before):
                target[:] = after
                return
        with marker_batches(item):
            (draw or item.draw)(renderer)

    def masked(self, ids):
        """Leave the hidden object and its owning panel to Matplotlib."""
        dirty = set()
        for key in ids:
            while self.records[key][3] != "fig":
                key = self.records[key][3]
            item = self.mapping[key]
            target = item.ax if self.records[key][1] == "colorbar" else item
            dirty.add(self.embedded.get(target, target))
        return self.reuse(dirty, temporary=True)

    @contextmanager
    def reuse(self, dirty, *, temporary=False):
        """Let Figure.draw perform its normal ordering, clipping and callbacks."""
        items = [*self.fig.axes, *self.fig.texts]
        if temporary:
            items = [item for item in items if item not in dirty]
        elif dirty and self.line_only:
            for ax in dirty:
                items.extend([ax.xaxis, ax.yaxis])
        elif dirty:
            for ax in dirty:
                if isinstance(ax, Axes):
                    for axis in (ax.xaxis, ax.yaxis):
                        if axis in self.layers:
                            self.cost -= self.layers.pop(axis)[1].nbytes * 2
        saved = {}
        self.repainted = False
        layout = self.fig.get_layout_engine()
        try:
            if self.automatic and dirty and not temporary:
                self.fig._layout_engine = None
            if not temporary and dirty and self.line_only:
                for ax in dirty:
                    legend = ax.get_legend()
                    if (
                        legend is None
                        or not legend.get_visible()
                        or legend.shadow
                        or legend._loc == 0
                        or legend.get_agg_filter()
                        or not ax.get_visible()
                    ):
                        continue
                    # A fixed legend's layout is unchanged by a stroke edit.
                    # Its key artists still need to draw the updated line.
                    saved[legend] = vars(legend).get("draw")
                    legend.draw = lambda renderer, lg=legend: self._legend(lg, renderer)
            for item in items:
                saved[item] = vars(item).get("draw")
                draw = item.draw

                def paint(renderer, item=item, draw=draw):
                    if temporary:
                        self.draw_static(item, renderer, draw)
                    else:
                        self._paint(item, draw, renderer, item in dirty)

                item.draw = paint
            yield
        finally:
            self.raster = None
            self.fig._layout_engine = layout
            for item, original in saved.items():
                if original is None:
                    del item.draw
                else:
                    item.draw = original

    @staticmethod
    def _legend(legend, renderer):
        def paint(box):
            if not box.get_visible():
                return
            if isinstance(box, (DrawingArea, TextArea)):
                box.draw(renderer)
            else:
                for child in box.get_children():
                    paint(child)

        legend.legendPatch.draw(renderer)
        paint(legend._legend_box)

    @staticmethod
    def _footprint(item, draw, renderer, pixels):
        # A dense panel's data can cost much more to draw than the actual
        # frame. For plain clipped lines the entire clip rectangle is a safe
        # upper bound. Still measure all ticks, spines and titles on transparent
        # pixels. The real draw below always uses the original artists.
        if (
            type(item) is Axes
            and (len(item._children) >= 32 or len(item.images))
            and item.get_legend() is None
            and not item.child_axes
            and "get_children" not in vars(item)
            and all(
                type(line) in (Line2D, AxesImage)
                and "draw" not in vars(line)
                and line.get_clip_on()
                and line.get_clip_box() is not None
                and np.array_equal(line.get_clip_box().extents, item.bbox.extents)
                and not line.get_agg_filter()
                and not line.get_path_effects()
                for line in item._children
            )
        ):
            children = item.get_children()
            frame = [child for child in children if type(child) not in (Line2D, AxesImage)]
            item.get_children = lambda: frame.copy()
            try:
                draw(renderer)
            finally:
                del item.get_children
            region = clip_region(item.bbox, pixels)
            if region is not None:
                pixels[region][:, :, 3] = 255
        else:
            draw(renderer)

    def _paint(self, item, draw, renderer, dirty):
        # The raster's background is current only directly after its own capture.
        synced, self.synced = self.synced, False
        # A single ordinary axis has no neighbouring panel to reuse.
        if type(item) is Axes and len(self.fig.axes) == 1 and len(item.lines) < 64:
            self.repainted = True
            return draw(renderer)
        pixels = np.asarray(renderer.buffer_rgba())
        old = self.layers.get(item)
        if old and not dirty:
            region, before, after, mask = old
            if not self.repainted or np.array_equal(pixels[region], before):
                pixels[region] = after
                return
            if mask is not None:
                # Changes in transparent corners of the bounding rectangle
                # (e.g. beside a tick label) do not require repainting an inset.
                changed = pixels[region].view(np.uint32) != before.view(np.uint32)
                if not np.any(changed & mask):
                    np.copyto(pixels[region], after, where=mask)
                    np.copyto(before, pixels[region], where=changed)
                    np.copyto(after, pixels[region], where=changed)
                    self.repainted = True
                    return
        self.repainted = True
        if dirty:
            # During an adjustment only record the panel once it becomes static.
            if old:
                self.cost -= old[1].nbytes * 2
                del self.layers[item]
            with marker_batches(item, self.marker_blocks):
                return draw(renderer)
        if self.cost > 48 * 1024**2:
            with marker_batches(item, self.marker_blocks):
                return draw(renderer)
        # Only LineCollections hold packed segments. QuadMesh.get_paths()
        # would allocate one new Path per heatmap cell.
        segments = not old and isinstance(item, Axes) and any(
            isinstance(c, LineCollection) and isinstance(c.get_paths(), SegmentPaths) for c in item.collections
        )
        plain = type(item) is Text or (type(item) is Axes and not item.child_axes and not segments)
        if (not old and plain and not self.automatic
                and (len(self.fig.axes) >= 6 or len(getattr(item, "lines", ())) >= 512)):
            from .raster import PanelRaster

            if self.raster is None:
                self.raster, synced = PanelRaster(renderer), False
            with marker_batches(item, self.marker_blocks):
                tile = self.raster.capture(item, renderer, draw, synced)
            if tile is not None:
                self.synced = True
                self.layers[item] = tile
                self.cost += tile[1].nbytes * 2
                return
            pixels[:] = self.raster.background
        if old:
            self.cost -= old[1].nbytes * 2
            region, mask = old[0], old[3]
        elif segments:
            # Only cache the clip rectangle when all artwork (including the
            # endpoints of trajectories) is confined to a frameless panel.
            region = np.s_[:, :]
            if (
                not item.axison
                and not item.get_legend()
                and not any(t.get_text() for t in (item.title, item._left_title, item._right_title))
                and all(
                    c.get_clip_on()
                    and c.get_clip_box() is not None
                    and np.array_equal(c.get_clip_box().extents, item.bbox.extents)
                    and not c.get_agg_filter()
                    and not c.get_path_effects()
                    for c in item._children
                )
            ):
                region = clip_region(item.bbox, pixels) or region
            mask = None
        else:
            # A white tick on a white panel is still ink when another panel
            # moves beneath it. Measure the footprint on transparent pixels.
            background = pixels.copy()
            renderer.clear()
            self._footprint(item, draw, renderer, pixels)
            image = Image.frombuffer(
                "RGBA", (pixels.shape[1], pixels.shape[0]), pixels, "raw", "RGBA", 0, 1
            )
            left, top, right, bottom = image.getchannel("A").getbbox() or (0, 0, 0, 0)
            region = np.s_[top:bottom, left:right]
            mask = pixels[region][:, :, 3:] != 0
            pixels[:] = background
        before = pixels[region].copy()
        with marker_batches(item, self.marker_blocks):
            draw(renderer)
        self.layers[item] = region, before, pixels[region].copy(), mask
        self.cost += before.nbytes * 2
