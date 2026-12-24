"""Build reusable Agg panel tiles in one traversal of each artist tree.

A pixel that looks unchanged can still be ink (e.g. a white tick on a white
background). Track the renderer's coverage independently of the pixel delta.
For clipped data the entire clip rectangle is a conservative bound. Only
uncropped decorations need a second low-level paint on transparent pixels.
"""

from contextlib import contextmanager

import numpy as np
from matplotlib.backends.backend_agg import RendererAgg

from .segments import clip_region


class PanelRaster:
    """Shared scratch space for one draw, never retained by the figure."""

    methods = (
        "draw_path",
        "draw_markers",
        "draw_path_collection",
        "draw_quad_mesh",
        "draw_gouraud_triangles",
        "draw_image",
        "draw_text",
        "draw_tex",
    )

    def __init__(self, renderer):
        self.coverage = RendererAgg(renderer.width, renderer.height, renderer.dpi)
        self.coverage.mathtext_parser = renderer.mathtext_parser
        self.mask = np.asarray(self.coverage.buffer_rgba())
        self.words = self.mask.view(np.uint32)[..., 0]
        self.blank = self.words[0, 0]
        self.background = np.empty_like(self.mask)
        self.changed = np.empty(self.mask.shape[:2], dtype=bool)
        self.nested = False

    def _mirror(self, name, draw):
        trace = getattr(self.coverage, name)

        def paint(gc, *args, **kwargs):
            if self.nested or not self.valid:
                return draw(gc, *args, **kwargs)
            self.nested = True
            try:
                try:
                    clip = gc.get_clip_rectangle()
                    if clip is not None and np.all(
                        np.abs(clip.extents - self.bounds) < 1e-6
                    ):
                        self.clipped = True
                    else:
                        trace(gc, *args, **kwargs)
                except (TypeError, RuntimeError, AttributeError, ValueError):
                    self.valid = False
                return draw(gc, *args, **kwargs)
            finally:
                self.nested = False

        return paint

    @contextmanager
    def _record(self, renderer):
        own = vars(renderer)
        saved = {k: own[k] for k in self.methods if k in own}
        hooks = {k: self._mirror(k, getattr(renderer, k)) for k in self.methods}
        own.update(hooks)
        try:
            yield
        finally:
            for k, hook in hooks.items():
                # A filter may have swapped the backend during a draw.
                if own.get(k) is not hook:
                    self.valid = False
                elif k in saved:
                    own[k] = saved[k]
                else:
                    del own[k]

    def capture(self, item, renderer, draw, synced=False):
        """Paint an item and return its tile, or None if its ink is uncertain.

        With a tile, the background is again equal to the canvas. The next
        capture can start from it (synced) if nothing else painted in between.
        """
        pixels = np.asarray(renderer.buffer_rgba())
        if not synced:
            self.background[:] = pixels
        self.valid, self.clipped = True, False
        box = getattr(item, "bbox", None)  # Figure text has no data area.
        self.bounds = np.nan if box is None else box.extents.copy()
        with self._record(renderer):
            draw(renderer)
        if not self.valid:
            self.coverage.clear()
            return None
        if self.clipped:
            area = clip_region(item.bbox, pixels)
            if area is not None:
                self.mask[area][:, :, 3] = 255
        ink = np.not_equal(self.words, self.blank, out=self.changed)
        rows = np.flatnonzero(ink.any(axis=1))
        if rows.size:
            top, bottom = rows[0], rows[-1] + 1
            cols = np.flatnonzero(ink[top:bottom].any(axis=0))
            region = np.s_[top:bottom, cols[0] : cols[-1] + 1]
            self.words[region] = self.blank
        else:
            region = np.s_[0:0, 0:0]
        mask = ink[region][..., None].copy()
        # Custom artists may write directly to Agg. No cached tile may lose
        # even a single changed pixel. Use the standard measurement if so.
        np.not_equal(
            pixels.view(np.uint32)[..., 0],
            self.background.view(np.uint32)[..., 0],
            out=self.changed,
        )
        self.changed[region] &= ~mask[..., 0]
        if self.changed.any():
            return None
        before, after = self.background[region].copy(), pixels[region].copy()
        self.background[region] = after
        return region, before, after, mask
