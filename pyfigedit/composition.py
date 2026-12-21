"""Compose native Matplotlib figures on a page, without running their analysis again.

The interactive page uses each tab's last committed image. Print output uses the
source Figure on a native backend. No serialized Python objects enter projects.
"""

from __future__ import annotations

import base64
import io
from contextlib import contextmanager

import numpy as np
from matplotlib.artist import Artist
from matplotlib.backends.backend_agg import FigureCanvasAgg
from PIL import Image


def preview_array(url):
    if not url.startswith("data:image/png;base64,"):
        raise ValueError("Invalid panel preview.")
    with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1], validate=True))) as image:
        if image.format != "PNG" or image.width * image.height > 12_000_000:
            raise ValueError("Panel preview is too large.")
        return np.asarray(image.convert("RGBA")).copy()


@contextmanager
def _child_state(child, dpi, prefix, transparent):
    old_dpi = child.dpi
    original = []
    try:
        child.set_dpi(dpi)
        if prefix:
            for item in child.findobj():
                gid = item.get_gid()
                if gid:
                    original.append((item.set_gid, gid))
                    item.set_gid(prefix + str(gid))
        if transparent:
            for patch in [child.patch, *(ax.patch for ax in child.axes)]:
                original.append((patch.set_visible, patch.get_visible()))
                patch.set_visible(False)
        yield
    finally:
        for setter, previous in reversed(original):
            setter(previous)
        child.set_dpi(old_dpi)


class PanelDrawing(Artist):
    """Draw the child at its own physical coordinates inside a scaled output viewport."""

    def __init__(self, child, token):
        super().__init__()
        self.child = child
        self.token = token
        self.set_in_layout(False)
        self.set_zorder(0.5)

    def draw(self, renderer):
        if not self.get_visible():
            return
        child = self.child
        box = self.axes.bbox
        w, h = child.get_size_inches()
        vector = getattr(renderer, "_vector_renderer", renderer)
        backend = type(vector).__name__
        page = self.get_figure(root=True)
        transparent = page.patch.get_facecolor()[-1] == 0
        scale_x = box.width / (72 * w)
        scale_y = box.height / (72 * h)
        if backend in ("RendererPdf", "RendererSVG"):
            # Child clip paths, embedded bitmaps and text use their own origin and dpi.
            from matplotlib.backends.backend_mixed import MixedModeRenderer

            dpi = max(1, float(vector.image_dpi) * max(scale_x, scale_y))
            with _child_state(
                child, 72, self.token + "-" if backend == "RendererSVG" else "", transparent
            ):
                if backend == "RendererPdf":
                    from matplotlib.backends.backend_pdf import Op, RendererPdf

                    vector.check_gc(vector.new_gc())
                    stream = vector.file
                    stream.output(
                        Op.gsave, scale_x, 0, 0, scale_y, box.x0, box.y0, Op.concat_matrix
                    )
                    try:
                        stream.output(0, 0, w * 72, h * 72, Op.rectangle, Op.clip, Op.endpath)
                        native = RendererPdf(stream, dpi, h, w)
                        drawing = MixedModeRenderer(child, w, h, dpi, native)
                        child.draw(drawing)
                        drawing.finalize()
                    finally:
                        stream.output(Op.grestore)
                else:
                    # Share the parent's font/clip caches so all references remain
                    # document-local and IDs stay unique for repeated panels.
                    writer = vector.writer
                    x, y = box.x0, vector.height - box.y1
                    old = vector.width, vector.height, vector.image_dpi
                    writer.start(
                        "svg",
                        x=str(x),
                        y=str(y),
                        width=str(box.width),
                        height=str(box.height),
                        viewBox=f"0 0 {72 * w} {72 * h}",
                        preserveAspectRatio="none",
                        overflow="hidden",
                    )
                    try:
                        vector.width, vector.height, vector.image_dpi = w * 72, h * 72, dpi
                        drawing = MixedModeRenderer(child, w, h, dpi, vector)
                        child.draw(drawing)
                    finally:
                        vector.width, vector.height, vector.image_dpi = old
                        writer.end("svg")
            return
        # Render raster output at the requested pixel size, not the preview resolution.
        factor = float(renderer.get_image_magnification())
        width, height = max(1, round(box.width * factor)), max(1, round(box.height * factor))
        dpi = min(width / w, height / h)
        if width * height > 120_000_000 or max(width, height) > 64000:
            raise ValueError("Panel is too large for this export resolution.")
        with _child_state(child, dpi, "", transparent):
            if not isinstance(child.canvas, FigureCanvasAgg):
                FigureCanvasAgg(child)
            child.canvas.draw()
            rgba = np.asarray(child.canvas.buffer_rgba())
            if rgba.shape[:2] != (height, width):
                rgba = np.asarray(
                    Image.fromarray(rgba).resize((width, height), Image.Resampling.LANCZOS)
                )
            gc = renderer.new_gc()
            try:
                gc.set_clip_rectangle(box)
                renderer.draw_image(gc, box.x0, box.y0, np.ascontiguousarray(rgba[::-1]))
            finally:
                gc.restore()


def place(fig, key, p):
    source = getattr(fig, "_pyfigedit_panels", {}).get(p["sourceTab"])
    if source is None:
        raise ValueError("This panel needs its source tab. Open that tab and run the figure.")
    x, y, w, h = (float(p[k]) for k in ("x", "y", "w", "h"))
    if not all(np.isfinite((x, y, w, h))) or not (0 < w <= 10 and 0 < h <= 10):
        raise ValueError("Choose a positive panel size.")
    ax = fig.add_axes(
        [x, 1 - y - h, w, h],
        label=key,
        visible=p.get("visible", True),
        zorder=float(p.get("zorder", 1)),
    )
    ax.set_axis_off()
    if isinstance(source, np.ndarray):
        ax.imshow(
            source,
            aspect="auto",
            origin="upper",
            interpolation="bilinear",
            extent=(0, 1, 0, 1),
            zorder=0.5,
        )
    else:
        ax.add_artist(PanelDrawing(source, key.replace(":", "-")))
    return ax


def make_page(sources, edits, size=(180, 120)):
    """Return an editable page from already drawn figures and a placement map."""
    from matplotlib import pyplot as plt

    from . import apply_layout

    fig = plt.figure(figsize=(size[0] / 25.4, size[1] / 25.4), layout="none")
    fig._pyfigedit_panels = sources
    fig._pyfigedit_place = place
    for child in sources.values():
        plt.close(child)
    return apply_layout(fig, edits)
