"""Ephemeral previews for data-only Open. Original files never enter a live figure's staging area."""

import tempfile
import threading
from pathlib import Path

from .process import Worker
from .workspace import MAX_BYTES, safe_name


class ImportSession:
    def __init__(self):
        self.lock = threading.RLock()
        self.worker = None
        self.temp = None

    def close(self, token=None):
        with self.lock:
            if token is not None and (not self.worker or token != self.worker.session):
                return
            if self.worker:
                self.worker.close()
                self.worker = None
            if self.temp:
                self.temp.cleanup()
                self.temp = None

    def open(self, workspace, name, content, timeout):
        name = safe_name(name)
        if not content or len(content) > MAX_BYTES:
            raise ValueError("Choose a nonempty data file up to 512 MiB.")
        with self.lock:
            self.close()
            try:
                self.temp = tempfile.TemporaryDirectory(
                    prefix="data-import-", dir=workspace.root, ignore_cleanup_errors=True
                )
                root = Path(self.temp.name)
                (root / "input").mkdir()
                (root / "input" / name).write_bytes(content)
                self.worker = Worker(root, timeout)
                info = self.worker.call("plot-open", name=name)
                return {"token": self.worker.session, **info}
            except Exception:
                self.close()
                raise

    def call(self, token, action, **params):
        with self.lock:
            if not self.worker or self.worker.closed or token != self.worker.session:
                raise ValueError("This file preview has expired. Reopen the data.")
            result = self.worker.call(action, **params)
            if action != "plot-finish":
                return result
            file = Path(self.temp.name) / "results.sqlite"
            if file.stat().st_size > MAX_BYTES:
                raise ValueError("Selected results exceed 512 MiB.")
            return result["settings"], file.read_bytes()
