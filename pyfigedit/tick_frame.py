"""Share one Matplotlib tick calculation across a fixed view's layout and draw."""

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


def _memo(axis):
    # No state crosses a draw boundary, DPI change, or export. The formatter
    # and locator remain Matplotlib's own, including offset text and log ticks.
    update = axis._update_ticks
    last = result = None

    def ticks():
        nonlocal last, result
        view = (
            *axis.get_view_interval(),
            *axis.axes.bbox.bounds,
            axis.axes.figure.dpi,
            axis.major.locator,
            axis.minor.locator,
            axis.major.formatter,
            axis.minor.formatter,
        )
        if view != last:
            result = update()
            last = view
        return result

    return ticks


@contextmanager
def frame_ticks(axes):
    """Memoize built-in locators only. Custom ticks remain callable every time."""
    saved = []
    try:
        for ax in axes:
            if (
                type(ax) is not Axes
                or ax.child_axes
                or ax.get_axes_locator() is not None
                or ax.get_xscale() not in ("linear", "log")
                or ax.get_yscale() not in ("linear", "log")
            ):
                continue
            for axis in (ax.xaxis, ax.yaxis):
                if (
                    type(axis) not in (XAxis, YAxis)
                    or "_update_ticks" in vars(axis)
                    or axis.have_units()
                    or any(
                        type(f.locator) not in _LOCATORS
                        or type(f.formatter) not in _FORMATTERS
                        for f in (axis.major, axis.minor)
                    )
                ):
                    continue
                axis._update_ticks = _memo(axis)
                saved.append(axis)
        yield
    finally:
        for axis in saved:
            del axis._update_ticks
