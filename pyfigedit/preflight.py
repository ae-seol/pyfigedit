"""Print-size metadata from the committed renderer, without any raw image pixels."""

import math

from matplotlib.image import AxesImage
from matplotlib.patches import Rectangle

from .artists import _box, _tick_bounds, artist_map


def rendering_hints(fig, nodes):
    relevant = [n for n in nodes if n["kind"] in {"image", "inset", "scalebar"}]
    if not relevant:
        return
    mapping = artist_map(fig)
    renderer = fig.canvas.get_renderer()
    for node in relevant:
        artist = mapping.get(node["id"])
        if artist is None or not artist.get_visible():
            continue
        if node["kind"] == "image" and isinstance(artist, AxesImage):
            sample = artist.get_array()
            if sample is None or sample.ndim < 2:
                continue
            rows, cols = sample.shape[:2]
            node["sampleSize"] = [int(cols), int(rows)]
            node["rgbImage"] = sample.ndim == 3
            ax = artist.axes
            if (
                ax.get_xscale() == ax.get_yscale() == "linear"
                and artist.get_transform() is ax.transData
            ):
                width, height = map(abs, node["box"][2:])
                width *= fig.get_figwidth()
                height *= fig.get_figheight()
                if min(width, height) > 0 and all(map(math.isfinite, (width, height))):
                    node["sourcePpi"] = [round(cols / width, 1), round(rows / height, 1)]
        elif node["kind"] == "inset":
            for auxiliary in getattr(artist, "_pfe_inset_auxiliaries", ()):
                if isinstance(auxiliary, Rectangle) and auxiliary.get_visible():
                    node["roiBox"] = _box(fig, auxiliary.get_window_extent(renderer))
                    break
            boxes = []
            for axis in (artist.xaxis, artist.yaxis):
                boxes.extend(_box(fig, box) for box in _tick_bounds(axis, renderer))
                if axis.offsetText.get_visible() and axis.offsetText.get_text():
                    boxes.append(_box(fig, axis.offsetText.get_window_extent(renderer)))
            node["labelBoxes"] = boxes
        elif node["kind"] == "scalebar":
            text = artist.txt_label._text
            if artist.txt_label.get_visible() and text.get_visible() and text.get_text():
                node["labelBoxes"] = [_box(fig, text.get_window_extent(renderer))]
                node["renderedLabel"] = text.get_text()
            else:
                node["labelBoxes"] = []
            bar = artist.size_bar.get_children()[0].get_window_extent(renderer)
            node["barBox"] = _box(fig, bar)
