"""Cancelable, disposable rendering interpreter with a bounded diagnostic log."""

from __future__ import annotations

import json
import os
import queue
import secrets
import subprocess
import sys
import threading
from pathlib import Path


class WorkerError(RuntimeError):
    def __init__(self, message, trace="", log="", missing=""):
        super().__init__(message)
        self.trace = trace
        self.log = log
        self.missing = missing


class Worker:
    def __init__(self, root, timeout=120, *, rendering=False):
        self.session = secrets.token_urlsafe(14)
        self.timeout = timeout
        self._lock = threading.Lock()
        self._sending = threading.Lock()
        self._drawing_detail = False
        self._waiting = 0
        self._stop = threading.Lock()
        self._outbox = queue.Queue()
        self.closed = False
        self.log = ""
        # Windows pythonw may lack standard streams. Force the console interpreter
        # with a hidden child window, holding all three streams ourselves.
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe" and python.with_name("python.exe").exists():
            python = python.with_name("python.exe")
        package = Path(__file__).resolve().parent.parent
        # Import the renderer while the parent finishes staging large inputs.
        # No user code or data is sent until the checked snapshot is ready.
        preload = "import pyfigedit.engine;" if rendering else ""
        command = f"import sys;sys.path.insert(0,{str(package)!r});{preload}from pyfigedit.worker import main;main()"
        self._process = subprocess.Popen(
            [str(python), "-u", "-c", command],
            cwd=root,
            env={**os.environ, "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._reader = threading.Thread(target=self._receive, name="pyfigedit-rpc", daemon=True)
        self._logger = threading.Thread(target=self._diagnostics, name="pyfigedit-log", daemon=True)
        self._reader.start()
        self._logger.start()

    def _diagnostics(self):
        try:
            with self._process.stderr as stream:
                while chunk := stream.read1(4096):
                    self.log = (self.log + chunk.decode("utf-8", "replace"))[-12000:]
        except (OSError, ValueError):
            pass

    def _receive(self):
        try:
            with self._process.stdout as stream:
                while line := stream.readline():
                    answer = json.loads(line)
                    size = answer.get("bytes", 0)
                    if size:
                        content = stream.read(size)
                        if len(content) != size:
                            raise EOFError("Incomplete export")
                        answer["binary"] = content
                    self._outbox.put(answer)
        except (ValueError, EOFError, OSError) as exc:
            self.log += str(exc)
        finally:
            self._outbox.put(None)

    def _cancel_detail(self):
        """Caller holds _sending. Only optional screen crops may be interrupted."""
        if self._drawing_detail and not self.closed:
            self._drawing_detail = False
            try:
                self._process.stdin.write(b"cancel-detail\n")
                self._process.stdin.flush()
            except (OSError, ValueError):
                pass  # Report the disconnected worker below.

    def call(self, action, *, optional_detail=False, detail_id=None, supersedes=None, **params):
        # Only a browser zoom crop can yield. Page assembly and export also
        # request detail tiles and must always get the complete image.
        if optional_detail and action != "detail":
            raise ValueError("Only viewport detail is optional.")
        payload = (
            json.dumps(
                {"action": action, "params": params},
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
        if optional_detail:
            if not self._lock.acquire(blocking=False):
                # The browser knows the exact request it no longer needs.
                # Never interrupt a different view or wait behind an edit.
                if not detail_id or not supersedes or detail_id == supersedes:
                    return None
                with self._sending:
                    if self._waiting or not isinstance(supersedes, str) or supersedes != self._drawing_detail:
                        return None
                    self._cancel_detail()
                if not self._lock.acquire(timeout=0.12):
                    return None
        else:
            with self._sending:
                self._waiting += 1
                self._cancel_detail()
            self._lock.acquire()
        try:
            if self.closed:
                raise WorkerError("Execution interrupted.")
            try:
                with self._sending:
                    # An edit can arrive between taking the slot and writing
                    # the crop request. Never make it queue behind that crop.
                    if optional_detail and self._waiting:
                        return None
                    self._process.stdin.write(payload)
                    self._process.stdin.flush()
                    self._drawing_detail = (detail_id or True) if optional_detail else False
                result = self._outbox.get(timeout=self.timeout)
            except queue.Empty as exc:
                self.close()
                raise WorkerError(
                    f"Execution exceeded {self.timeout:g} seconds. Check code or increase --timeout.",
                    log=self.log,
                ) from exc
            except (OSError, ValueError) as exc:
                raise WorkerError("Worker disconnected. Run again.", log=self.log) from exc
            if result is None:
                message = "Run canceled." if self.closed else "The Python worker exited. Run again."
                raise WorkerError(message, log=self.log)
            if not result["ok"]:
                raise WorkerError(
                    result["error"],
                    result.get("trace", ""),
                    result.get("log", ""),
                    result.get("missing", ""),
                )
            if optional_detail and result["data"].get("cancelled"):
                return None
            if action in ("start", "render"):
                from .scene_wire import unpack_nodes

                data = result["data"]
                scene = data.get("scene") or {}
                if isinstance(scene.get("nodes"), dict):
                    scene["nodes"] = unpack_nodes(scene["nodes"])
                if isinstance(data.get("updates"), dict):
                    data["updates"] = unpack_nodes(data["updates"])
            return result.get("binary", result["data"])
        finally:
            with self._sending:
                self._drawing_detail = False
                if not optional_detail:
                    self._waiting -= 1
            self._lock.release()

    def close(self):
        with self._stop:
            if self.closed:
                return
            self.closed = True
            if self._process.poll() is None:
                self._process.kill()
            self._process.wait(timeout=10)
            try:
                self._process.stdin.close()
            except OSError:
                pass
            self._reader.join(timeout=0.5)
            self._logger.join(timeout=0.5)
