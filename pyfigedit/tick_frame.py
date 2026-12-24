"""Share one Matplotlib tick calculation across a fixed view's layout, draw and description."""

from contextlib import contextmanager

from matplotlib.axes import Axes
from matplotlib.axis import XAxis, YAxis
from matplotlib.ticker import (
    AutoLocator,
    AutoMinorLocator,
    FixedFormatter,
    FixedLocator,
    LogFormatter,
    LogFormatterMathtext,
    LogFormatterSciNotation,
    LogLocator,
    MaxNLocator,
    MultipleLocator,
    NullFormatter,
    NullLocator,
    ScalarFormatter,
)

_LOCATORS = {
    AutoLocator,
    AutoMinorLocator,
    FixedLocator,
    LogLocator,
    MaxNLocator,
    MultipleLocator,
    NullLocator,
}
_FORMATTERS = {
    FixedFormatter,
    LogFormatter,
    LogFormatterMathtext,
    LogFormatterSciNotation,
    NullFormatter,
    ScalarFormatter,
}
# Titles, axis labels, the draw and the scene nodes all ask for these again.
_SHARED = ("get_majorticklocs", "_update_ticks", "_get_ticklabel_bboxes")


def _memo(axis, name):
    # No state crosses a draw boundary, DPI change, or export. The formatter
    # and locator remain Matplotlib's own, including offset text and log ticks.
    call = getattr(axis, name)
    last = result = None

    def shared(*args, **kwargs):
        nonlocal last, result
        if kwargs:
            return call(*args, **kwargs)
        view = (
            *args,
            *axis.get_view_interval(),
            *axis.axes.bbox.bounds,
            axis.axes.figure.dpi,
            axis.major.locator,
            axis.minor.locator,
            axis.major.formatter,
            axis.minor.formatter,
        )
        if view != last:
            result = call(*args)
            last = view
        return result

    return shared


def ordinary_ticks(axis):
    """Only the built-in, side-effect-free tick machinery."""
    return (
        type(axis) in (XAxis, YAxis)
        and all(hasattr(axis, name) and name not in vars(axis) for name in _SHARED)
        and not axis.have_units()
        and all(
            type(f.locator) in _LOCATORS and type(f.formatter) in _FORMATTERS
            for f in (axis.major, axis.minor)
        )
    )


@contextmanager
def frame_ticks(axes):
    """Memoize built-in locators only. Custom ticks remain callable every time."""
    saved = []
    try:
        for ax in axes:
            if (
                type(ax) is not Axes
                or ax.child_axes
                # A colorbar's locator only places its box, which is in the key.
                or (ax.get_axes_locator() is not None and not hasattr(ax, "_colorbar"))
                or ax.get_xscale() not in ("linear", "log")
                or ax.get_yscale() not in ("linear", "log")
            ):
                continue
            for axis in (ax.xaxis, ax.yaxis):
                if not ordinary_ticks(axis):
                    continue
                vars(axis).update({name: _memo(axis, name) for name in _SHARED})
                saved.append(axis)
        yield
    finally:
        for axis in saved:
            for name in _SHARED:
                delattr(axis, name)
