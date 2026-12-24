"""Preserve data-axis calibrations in trusted, process-local snapshots only."""

import gc
from contextlib import contextmanager
from copy import deepcopy
from copyreg import dispatch_table
from io import BytesIO
from pickle import HIGHEST_PROTOCOL, Pickler, Unpickler


class ImageStore:
    """Private, immutable pixel buffers shared by one worker's replay frames.

    Store a large raster once. A replay gets a fresh ndarray header and mask
    backed by immutable bytes, so a new palette, extent or set_data call cannot
    affect any other frame. Never serialized to a user file or sent over RPC.
    """

    def __init__(self, fig):
        import numpy as np
        from matplotlib.colorbar import Colorbar
        from matplotlib.image import AxesImage

        self._ids = {}
        self._arrays = []
        if fig.canvas.callbacks.callbacks.get("draw_event"):
            return
        # User callbacks may intentionally mutate an array in place during
        # a view change. Colorbar's built-in extent hooks only update ticks.
        for ax in fig.axes:
            if ax.child_axes or any(
                callback is not None and not isinstance(getattr(callback, "__self__", None), Colorbar)
                for signal in ("xlim_changed", "ylim_changed")
                for ref in ax.callbacks.callbacks.get(signal, {}).values()
                for callback in [ref()]
            ):
                return
        for ax in fig.axes:
            for image in ax.images:
                if type(image) is not AxesImage:
                    continue
                array = image.get_array()
                if (type(array) is not np.ma.MaskedArray or array.nbytes < 1024**2
                        or array.dtype.kind not in "biuf" or array.dtype.metadata
                        or array._optinfo or array._basedict or id(array) in self._ids):
                    continue
                mask = array.mask
                if mask is not np.ma.nomask and type(mask) is not np.ndarray:
                    continue
                self._ids[id(array)] = len(self._arrays)
                self._arrays.append((
                    array.data.tobytes(), array.dtype, array.shape,
                    None if mask is np.ma.nomask else mask.tobytes(),
                    array._fill_value, array.hardmask,
                ))

    def __bool__(self):
        return bool(self._arrays)

    def persistent_id(self, obj):
        return self._ids.get(id(obj))

    def restore(self, payload):
        import numpy as np

        views = {}

        def fetch(index):
            if index not in views:
                raw, dtype, shape, mask, fill, hard = self._arrays[index]
                values = np.frombuffer(raw, dtype=dtype).reshape(shape)
                if mask is None:
                    mask = np.ma.nomask
                else:
                    mask = np.frombuffer(mask, dtype=bool).reshape(shape)
                views[index] = np.ma.array(values, mask=mask, copy=False,
                                           fill_value=fill, hard_mask=hard)
            return views[index]

        reader = Unpickler(BytesIO(payload))
        reader.persistent_load = fetch
        return reader.load()


@contextmanager
def defer_collection(enabled):
    """Avoid scanning a growing worker graph during bulk allocation."""
    resume = enabled and gc.isenabled()
    if resume:
        gc.disable()
    try:
        yield
    finally:
        if resume:
            gc.enable()


@contextmanager
def limit_callbacks(fig):
    """Include x/y limit callbacks without saving unrelated GUI event handlers.

    Matplotlib intentionally drops user callbacks when pickling an Axes. A
    calibration function may close over another axes in the same figure. Save
    those references in the *same* object graph so each clone owns its twins.
    No callback or serialized Python object is read from a project or an API.
    """
    changes = []
    calibrated = False
    try:
        axes = list(fig.axes)
        for ax in axes:
            axes.extend(
                child for child in getattr(ax, "child_axes", ()) if child not in axes
            )
            registry = ax.callbacks
            keep = {
                cid
                for event in ("xlim_changed", "ylim_changed")
                for cid, ref in registry.callbacks.get(event, {}).items()
                if ref() is not None
            }
            # An existing Figure handed over by edit(fig) is serialized once
            # in the host, then again for each worker's retained baseline.
            # Already-marked closures still need graph-aware serialization.
            if keep:
                calibrated = True
            if keep and not keep.issubset(registry._pickled_cids):
                changes.append((registry, registry._pickled_cids))
                registry._pickled_cids = registry._pickled_cids | keep
        yield calibrated
    finally:
        for registry, original in changes:
            registry._pickled_cids = original


def _reduce_unit_data(units):
    """Recreate the counter through Matplotlib's constructor.

    Python 3.14 disallows copying or pickling itertools.count. The mapping is
    still serialized once, shared with the category locator and formatter.
    """
    state = vars(units).copy()
    state.pop("_counter", None)
    return type(units), (list(units._mapping),), state


def _restore_transform(node, state):
    """Key the invalidation graph by the *new* parents' identities.

    Matplotlib serializes each transform's parents as {id(parent): parent}.
    Reusing the old ids lets a new transform created during a draw overwrite
    an unrelated parent. An artist can then keep a 144 dpi clip rectangle
    when the tight export switches to a different dpi.
    """
    state["_parents"] = {id(p): p for p in state["_parents"].values() if p is not None}
    node.__setstate__(state)


class _PackedSegments:
    """Replace thousands of identical Path constructors with one array in transit."""

    def __init__(self, block, template, lazy):
        self.args = block, template
        self.lazy = lazy

    def __reduce__(self):
        from .segments import SegmentPaths, expand_segments

        return (SegmentPaths if self.lazy else expand_segments), self.args


def _reduce_lines(obj, lazy):
    from .segments import SegmentPaths, segment_array

    spec = obj.__reduce_ex__(HIGHEST_PROTOCOL)
    block = segment_array(obj)
    if block is None or len(spec) != 5 or not isinstance(spec[2], dict):
        return spec
    paths = obj.get_paths()
    if isinstance(paths, SegmentPaths) and paths.block is not None:
        state = {**spec[2], "_paths": _PackedSegments(block, paths.template, lazy)}
        return (*spec[:2], state, *spec[3:])
    template = paths[0]
    if template.readonly or any(
        p.readonly
        or not p.vertices.flags.writeable
        or p.should_simplify != template.should_simplify
        or p.simplify_threshold != template.simplify_threshold
        or p._interpolation_steps != template._interpolation_steps
        or len(vars(p)) != 6
        for p in paths
    ):
        return spec
    state = {**spec[2], "_paths": _PackedSegments(block, template, lazy)}
    return (*spec[:2], state, *spec[3:])


def _restore_line(shared, label, gid, x, y, path):
    from matplotlib.cbook import CallbackRegistry
    from matplotlib.lines import Line2D

    line = Line2D.__new__(Line2D)
    xy = path.vertices
    line.__dict__ = dict(shared, _label=label, _gid=gid, _xorig=x, _yorig=y,
                         _xy=xy, _x=xy[:, 0], _y=xy[:, 1], _path=path,
                         _callbacks=CallbackRegistry(signals=["pchanged"]))
    return line


def _short_line(obj, templates):
    """Factor identical native state out of short generated Line2Ds.

    Only on the worker's private snapshot. Never collapse object identity,
    source data, or path metadata, and never modify the figure being saved.
    """
    import numpy as np

    xy = obj._xy
    if (obj._invalidx or obj._invalidy or obj._transformed_path is not None
            or obj._path is None or type(obj._x) is not np.ndarray or type(obj._y) is not np.ndarray
            or type(xy) is not np.ndarray or obj._path.vertices is not xy
            or obj._x.base is not xy or obj._y.base is not xy
            or obj._callbacks.callbacks or obj._callbacks._pickled_cids
            or obj._sticky_edges is not None or obj.axes is None):
        return NotImplemented
    state = obj.__getstate__()
    for field in ("_x", "_y", "_xy", "_xorig", "_yorig", "_path", "_callbacks", "_label", "_gid"):
        del state[field]
    key = id(obj.axes), id(obj._marker), id(obj.clipbox)
    if len(templates) >= 128 and key not in templates:
        return NotImplemented
    base = templates.setdefault(key, state)
    if len(base) != len(state) or any(base.get(k, base) is not v for k, v in state.items()):
        return NotImplemented
    return _restore_line, (base, obj._label, obj._gid, obj._xorig, obj._yorig, obj._path)


def figure_snapshot(data, calibrated=False, *, lazy_segments=False, detached=False, images=None,
                    compact_lines=False):
    """Use a private dispatch table, never process-wide copyreg hooks."""
    from matplotlib.category import UnitData
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from matplotlib.transforms import TransformNode

    base = Pickler
    table = dispatch_table
    if calibrated:
        import cloudpickle

        base = cloudpickle.CloudPickler
        table = base.dispatch_table

    templates = {}

    class FigurePickler(base):
        dispatch_table = {**table, UnitData: _reduce_unit_data}

        def reducer_override(self, obj):
            if compact_lines and not calibrated and type(obj) is Line2D:
                return _short_line(obj, templates)
            if detached and type(obj) is Figure:
                # Never register a temporary in-process conversion with pyplot.
                spec = obj.__reduce_ex__(HIGHEST_PROTOCOL)
                state = dict(spec[2])
                state.pop("_restore_to_pylab", None)
                return (*spec[:2], state, *spec[3:])
            if type(obj) is LineCollection:
                return _reduce_lines(obj, lazy_segments)
            if (
                isinstance(obj, TransformNode)
                and type(obj).__setstate__ is TransformNode.__setstate__
            ):
                spec = obj.__reduce_ex__(HIGHEST_PROTOCOL)
                if (
                    isinstance(spec, tuple)
                    and len(spec) == 5
                    and isinstance(spec[2], dict)
                    and isinstance(spec[2].get("_parents"), dict)
                ):
                    return (*spec, _restore_transform)
                return spec
            if calibrated:
                return super().reducer_override(obj)
            return NotImplemented

    stream = BytesIO()
    writer = FigurePickler(stream, protocol=HIGHEST_PROTOCOL)
    if images:
        writer.persistent_id = images.persistent_id
    writer.dump(data)
    return stream.getvalue()


def copy_figure(fig):
    """Deepcopy fallback for local functions that standard pickle cannot handle."""
    from matplotlib.axis import Axis
    from matplotlib.category import UnitData
    from matplotlib.transforms import TransformNode

    memo = {}
    for axis in fig.findobj(Axis):
        units = axis.get_units()
        if type(units) is UnitData and id(units) not in memo:
            new = UnitData(list(units._mapping))
            memo[id(units)] = new
            memo[id(units._mapping)] = new._mapping
    clone = deepcopy(fig, memo)
    for original_id, node in memo.items():
        if (
            isinstance(node, TransformNode)
            and id(node) != original_id
            and type(node).__setstate__ is TransformNode.__setstate__
        ):
            node._parents = {
                id(p): ref for ref in node._parents.values() if (p := ref()) is not None
            }
    return clone
