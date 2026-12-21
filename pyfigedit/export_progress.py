"""Tab-scoped status and cooperative cancellation for an in-flight artwork export.

The plotting interpreter owns its current figure. Interrupting a render should
discard the print copy and keep the interactive worker and its data available.
"""

from contextlib import contextmanager
from functools import wraps
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
import time


class ExportJobs:
    def __init__(self):
        self.lock = Lock()
        self.active = {}

    @staticmethod
    def _key(studio, session, job):
        if not isinstance(job, str) or not re.fullmatch("[0-9a-f]{16}", job):
            raise ValueError("Invalid export job.")
        if not isinstance(session, str) or not session:
            raise ValueError("Invalid export session.")
        return studio, session, job

    @contextmanager
    def track(self, studio, session, job):
        if job is None:
            yield None
            return
        key = self._key(studio, session, job)
        # Only a server-generated directory enters the worker. Client ids
        # are lookup keys and never become filenames.
        with TemporaryDirectory(prefix="pyfigedit-print-") as tmp:
            with self.lock:
                if key in self.active:
                    raise ValueError("This export is already running.")
                self.active[key] = Path(tmp)
            try:
                yield tmp
            finally:
                with self.lock:
                    self.active.pop(key, None)

    def status(self, studio, session, job, cancel=False):
        key = self._key(studio, session, job)
        with self.lock:
            folder = self.active.get(key)
            if folder is None:
                return {"active": False}
            if cancel:
                (folder / "stop").touch()
            try:
                status = json.loads((folder / "state").read_bytes())
            except (FileNotFoundError, PermissionError, ValueError):
                status = {"phase": "preparing"}
            return {"active": True, "stopping": (folder / "stop").exists(), **status}


class PrintProgress:
    """Report completed operations rather than guessing a completion percentage."""

    def __init__(self, folder):
        self.folder = Path(folder) if folder else None
        self.phase = "preparing"
        self.labels = 0
        self.panels = 0
        self.tex = False
        self.next_check = 0.0

    def update(self, phase=None):
        if self.folder is None:
            return
        now = time.monotonic()
        if phase is None and now < self.next_check:
            return
        self.next_check = now + 0.10
        if (self.folder / "stop").exists():
            raise InterruptedError("Export canceled.")
        self.phase = phase or self.phase
        status = dict(phase=self.phase, labels=self.labels, panels=self.panels, tex=self.tex)
        path = self.folder / "next"
        try:
            path.write_text(json.dumps(status), encoding="utf8")
            path.replace(self.folder / "state")
        except PermissionError:
            # A simultaneous Windows status read can briefly block replace.
            pass

    def _watch(self, artist, field):
        draw = artist.draw

        @wraps(draw)
        def counted(*args, **kwargs):
            self.update()
            result = draw(*args, **kwargs)
            if artist.get_visible() and (field == "panels" or artist.get_text()):
                setattr(self, field, getattr(self, field) + 1)
            self.update()
            return result

        return counted

    @contextmanager
    def drawing(self, fig):
        if self.folder is None:
            yield
            return
        from matplotlib.text import Text

        labels = fig.findobj(Text)
        self.tex = any(t.get_usetex() and t.get_visible() and t.get_text() for t in labels)
        self.update("drawing")
        # Instrument only the private print copy. Keep every class and
        # other figure untouched, including user-supplied draw methods.
        previous = []
        try:
            for field, artists in (("panels", fig.axes), ("labels", labels)):
                for artist in artists:
                    previous.append((artist, vars(artist).get("draw")))
                    artist.draw = self._watch(artist, field)
            yield
            self.update("finishing")
        finally:
            for artist, old in reversed(previous):
                if old is None:
                    vars(artist).pop("draw", None)
                else:
                    artist.draw = old
