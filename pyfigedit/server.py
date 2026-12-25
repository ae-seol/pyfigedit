"""Loopback-only interface for a single local editor."""

from __future__ import annotations

import json
import secrets
import traceback
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .process import WorkerError
from .source import list_entries
from .workspace import MAX_BYTES, MAX_TEXT, load_json

STATIC = Path(__file__).resolve().parent / "static"
_DISCONNECTED = (ConnectionAbortedError, BrokenPipeError, ConnectionResetError, TimeoutError)
# https://fetch.spec.whatwg.org/#port-blocking
# A system with a custom ephemeral range can hand out these numbers even on
# loopback. Port 0 here asks the OS to choose a free port and is never a URL.
BROWSER_BLOCKED_PORTS = frozenset(
    (
        1,
        7,
        9,
        11,
        13,
        15,
        17,
        19,
        20,
        21,
        22,
        23,
        25,
        37,
        42,
        43,
        53,
        69,
        77,
        79,
        87,
        95,
        101,
        102,
        103,
        104,
        109,
        110,
        111,
        113,
        115,
        117,
        119,
        123,
        135,
        137,
        139,
        143,
        161,
        179,
        389,
        427,
        465,
        512,
        513,
        514,
        515,
        526,
        530,
        531,
        532,
        540,
        548,
        554,
        556,
        563,
        587,
        601,
        636,
        989,
        990,
        993,
        995,
        1719,
        1720,
        1723,
        2049,
        3659,
        4045,
        4190,
        5060,
        5061,
        6000,
        6566,
        6665,
        6666,
        6667,
        6668,
        6669,
        6679,
        6697,
        10080,
    )
)
MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}
EXPORTS = {
    "pdf": "application/pdf",
    "svg": "image/svg+xml",
    "png": "image/png",
    "tiff": "image/tiff",
    "eps": "application/postscript",
}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 48
    allow_reuse_address = False

    def __init__(self, studio, port=0):
        from .documents import Documents
        from .export_progress import ExportJobs

        if port in BROWSER_BLOCKED_PORTS:
            raise ValueError(f"Browsers block port {port}. Use --port 0 for automatic selection.")
        self.studio = studio
        self.documents = Documents(studio)
        self.exports = ExportJobs()
        self.key = secrets.token_urlsafe(32)
        for _ in range(16):
            super().__init__(("127.0.0.1", port), Handler)
            if self.server_address[1] not in BROWSER_BLOCKED_PORTS:
                break
            self.server_close()
        else:
            raise OSError(
                "No browser-compatible loopback port available. Choose --port explicitly."
            )
        self.host = f"127.0.0.1:{self.server_address[1]}"
        self.origin = "http://" + self.host
        self.url = self.origin + "/#" + self.key


class Handler(BaseHTTPRequestHandler):
    # One request per connection avoids lingering keep-alive threads on exit.
    server_version = "PyFigEdit"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(max(30, self.server.studio.timeout + 15))

    def log_message(self, *args):
        return

    def _send(self, raw, mime, status=200, name=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; img-src 'self' data: blob:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if name:
            self.send_header(
                "Content-Disposition", "attachment; filename*=UTF-8''" + quote(name, safe="")
            )
        # A canceled crop can finish after the browser has closed its socket.
        # Writes also happen inside the error handlers below.
        try:
            self.end_headers()
            self.wfile.write(raw)
        except _DISCONNECTED:
            self.close_connection = True

    def _json(self, value, status=200):
        protocol = self.headers.get("X-PyFigEdit-Scene")
        if protocol in ("blocks-1", "blocks-2") and isinstance(value, dict):
            scene = value.get("scene")
            if isinstance(scene, dict) and hasattr(scene.get("nodes"), "wire"):
                value = {**value, "scene": {**scene, "nodes": scene["nodes"].wire}}
            if protocol == "blocks-2" and hasattr(value.get("updates"), "wire"):
                value = {**value, "updates": value["updates"].wire}
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
            "utf-8"
        )
        self._send(raw, "application/json; charset=utf-8", status)

    def _auth(self, api):
        if self.headers.get("Host") != self.server.host:
            return False
        if not api:
            return True
        if self.headers.get("Origin", self.server.origin) != self.server.origin:
            return False
        if self.headers.get("Sec-Fetch-Site", "same-origin") not in {"same-origin", "none"}:
            return False
        return secrets.compare_digest(
            self.headers.get("X-PyFigEdit-Key", "").encode("utf-8"), self.server.key.encode("ascii")
        )

    def _serve_static(self, path):
        resource = "index.html" if path == "/" else path.removeprefix("/static/")
        if resource in ("STIXGeneral.ttf","STIXGeneralBol.ttf","STIXGeneralItalic.ttf"):
            # The renderer and browser share the copy installed by Matplotlib.
            from matplotlib import get_data_path

            font = Path(get_data_path()) / "fonts" / "ttf" / resource
            if font.is_file():
                return self._send(font.read_bytes(), "font/ttf")
        if path != "/" and not path.startswith("/static/"):
            return self._json({"error": "Not found"}, 404)
        parts = unquote(resource).split("/")
        if any(i in ("", ".", "..") or "\\" in i or ":" in i for i in parts):
            return self._json({"error": "Not found"}, 404)
        target = STATIC.joinpath(*parts).resolve()
        if not (target.is_relative_to(STATIC) and target.suffix in MIME and target.is_file()):
            return self._json({"error": "Not found"}, 404)
        self._send(target.read_bytes(), MIME[target.suffix])

    def _read(self, limit):
        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > limit or "Transfer-Encoding" in self.headers:
            raise ValueError(f"Invalid request or payload over {limit // 1024**2} MiB.")
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise ValueError("Incomplete transfer.")
        return raw

    def _route(self):
        url = urlsplit(self.path)
        path = url.path
        api = path.startswith("/api/")
        if not self._auth(api):
            # Drain a small buffered POST body before closing the socket. A TCP
            # reset can otherwise discard the denial response on Windows.
            length = self.headers.get("Content-Length", "")
            if self.command == "POST" and length.isdecimal() and len(length) <= 4:
                self.connection.settimeout(0.25)
                try:
                    self.rfile.read(int(length))
                except (OSError, TimeoutError):
                    pass
            return self._json({"error": "Reconnect with the full URL from the launcher."}, 403)
        documents = self.server.documents
        tab = self.headers.get("X-PyFigEdit-Tab", "main")
        if tab == "main" and tab not in documents.tabs and not self.headers.get("X-PyFigEdit-Tab"):
            tab = next(iter(documents.tabs))
        studio = documents.get(tab)
        ws = studio.workspace
        query = {k: v[0] for k, v in parse_qs(url.query, max_num_fields=10).items()}
        if self.command == "GET":
            if not api:
                return self._serve_static(path)
            if path == "/api/bootstrap":
                if self.headers.get("X-PyFigEdit-Scene"):
                    documents.visited()  # The page itself, not a launcher.
                documents.prime_renderer(tab)
                return self._json(documents.state(tab))
            if path == "/api/papers":
                from .author_cases import catalog

                return self._json(list(catalog().values()))
            if path == "/api/papers/code":
                from .author_cases import presentation

                return self._json(presentation(query.get("id", "")))
            if path == "/api/papers/download":
                from .author_cases import archive

                key = query.get("id", "")
                kind = query.get("kind", "")
                return self._send(archive(key, kind), "application/zip", name=f"{key}-{kind}.zip")
            if path == "/api/file":
                name = query.get("name", "")
                return self._send(ws.get_file(name), "application/octet-stream", name=name)
            return self._json({"error": "Not found"}, 404)
        if path == "/api/tabs/image":
            return self._json(
                documents.image(query.get("name", "image.png"), self._read(MAX_BYTES))
            )
        if path == "/api/plot/open":
            return self._json(
                studio.imports.open(
                    ws, query.get("name", ""), self._read(MAX_BYTES), studio.timeout
                )
            )
        if path == "/api/tabs/open":
            state = documents.load(self._read(MAX_BYTES + MAX_TEXT + 1024**2))
            documents.prime_renderer(state["tab"])
            return self._json(state)
        if path == "/api/fonts":
            from .preferences import MAX_FONT

            response = studio.add_font(query.get("name", ""), self._read(MAX_FONT))
            for item in list(documents.tabs.values()):
                if item is not studio and item.active:
                    item.active.worker.call("fonts")
            return self._json(response)
        if path == "/api/file/upload":
            ws.stage(
                query.get("name", ""),
                self._read(MAX_BYTES),
                query.get("mode", "auto"),
                query.get("variable", ""),
            )
            return self._json({"files": ws.entries()})
        if path == "/api/project/open":
            return self._json(studio.open_project(self._read(MAX_BYTES + MAX_TEXT + 1024 * 1024)))
        if path == "/api/tabs/save":
            body = load_json(self._read(MAX_TEXT * 4) or b"{}")
            return self._send(
                documents.archive(tab, body["tabs"], body.get("all", True)),
                "application/zip",
                name="project.pyfig.zip",
            )
        obj = load_json(self._read(MAX_TEXT * 2) or b"{}")
        if path == "/api/plot/staged":
            name = obj["name"]
            return self._json(studio.imports.open(ws, name, ws.get_file(name), studio.timeout))
        if path == "/api/plot/table":
            return self._json(
                studio.imports.call(
                    obj["token"], "plot-table", table=obj.get("table"), header=obj.get("header")
                )
            )
        if path == "/api/plot/preview":
            return self._json(studio.imports.call(obj["token"], "plot-preview", spec=obj["spec"]))
        if path == "/api/plot/create":
            settings, data = studio.imports.call(
                obj["token"], "plot-finish", preview=obj["preview"]
            )
            result = documents.plot(settings, data)
            studio.imports.close(obj["token"])
            return self._json(result)
        if path == "/api/plot/close":
            if not isinstance(obj.get("token"), str):
                raise ValueError("Expected a preview token.")
            studio.imports.close(obj["token"])
            return self._json({"closed": True})
        session = obj.get("session", "")
        width = int(obj.get("width", 1500))
        if path == "/api/tabs/new":
            return self._json(documents.create(obj.get("kind", "blank"), obj.get("example")))
        if path == "/api/tabs/add":
            return self._json(documents.add(obj))
        if path == "/api/tabs/arrivals":
            return self._json({"added": documents.collect()})
        if path == "/api/tabs/split":
            return self._json(documents.split_axes(studio, session, obj.get("plan")))
        if path == "/api/tabs/split-action":
            return self._json(documents.split_action(obj["page"],obj["action"]))
        if path == "/api/tabs/close":
            return self._json({"tabs": documents.remove(obj["id"])})
        if path == "/api/tabs/close-all":
            return self._json(documents.close_all(obj["tabs"]))
        if path == "/api/defaults":
            from .preferences import defaults

            return self._json(defaults(obj))
        if path == "/api/start":
            result = studio.run(width=width)
        elif path == "/api/run":
            result = studio.run(obj["project"], width)
        elif path == "/api/example":
            result = studio.stage_example(obj["id"], width)
        elif path == "/api/render":
            result = studio.render(
                session,
                obj["edits"],
                width,
                obj.get("preview", False),
                obj.get("meta"),
                obj.get("includeRanges", False),
                base=obj.get("base"),
            )
        elif path == "/api/range":
            result = studio.range_request(session, obj["operation"])
        elif path == "/api/style":
            result = studio.style(
                session,
                **{
                    k: obj[k]
                    for k in (
                        "preset",
                        "palette",
                        "column",
                        "targets",
                        "by_label",
                        "line_cycle",
                        "marker_cycle",
                        "typography",
                        "keep_colors",
                    )
                    if k in obj
                },
            )
        elif path == "/api/orbit":
            result = studio.orbit(session, obj["panel"], obj["version"])
        elif path == "/api/pick3d":
            result = studio.pick3d(session, obj["panel"], obj["point"], obj["scale"])
        elif path == "/api/layers":
            result = studio.layers(session, obj["ids"])
        elif path == "/api/selection-png":
            return self._send(studio.selection_png(session, obj["ids"]), "image/png")
        elif path == "/api/detail":
            crop = studio.detail(
                session, obj["box"], width, frame=obj.get("frame"),
                detail_id=obj.get("detailId"), supersedes=obj.get("supersedes"),
            )
            if isinstance(crop, dict) and crop.get("stale"):
                return self._json(
                    {"error": "The figure changed in another window. Reopen the editor link for the latest view."},
                    409,
                )
            return self._send(crop or b"", "image/png", 204 if crop is None else 200)
        elif path == "/api/code":
            result = studio.generate(session)
        elif path == "/api/layout/save":
            result = studio.save_layout(session)
        elif path == "/api/layout/open":
            result = studio.match_layout(session, obj["layout"])
        elif path == "/api/export/measure":
            result = studio.measure(session)
        elif path == "/api/export/status":
            result = self.server.exports.status(
                studio, session, obj.get("job"), cancel=obj.get("cancel") is True
            )
        elif path == "/api/export":
            fmt = obj.get("format", "pdf")
            if fmt not in EXPORTS:
                raise ValueError("Unsupported image format.")
            options = {k: obj[k] for k in ("dpi", "transparent", "tight", "text") if k in obj}
            with self.server.exports.track(studio, session, obj.get("job")) as progress:
                if progress:
                    options["progress"] = progress
                payload = studio.export(session, format=fmt, **options)
            return self._send(payload, EXPORTS[fmt], name="figure." + fmt)
        elif path == "/api/capture":
            if obj.get("notebook") is True:
                if obj.get("database") or obj.get("points"):
                    raise ValueError("Choose one notebook or database export.")
                from .notebook_export import export_notebook

                return self._send(
                    export_notebook(studio, session), "application/zip", name="notebook.zip"
                )
            from .transport import write_pair
            import tempfile
            import io
            from zipfile import ZipFile

            with studio._lock:
                current = studio._check(session)
                from .transport import transfer_contract
                expected = transfer_contract(current.result["scene"])
                view = current.result["scene"]["image"]
            data_only = obj.get("database") is True
            if data_only and current.document.get("sheet"):
                raise ValueError("Choose a source figure to export a single database.")
            if data_only and current.result.get("plotKind"):
                database = current.worker.call("database")
                return self._send(database, "application/vnd.sqlite3", name="results.sqlite")
            package = studio.capture(session, points=obj.get("points") is True or data_only)
            with tempfile.TemporaryDirectory() as folder:
                write_pair(package, Path(folder) / "check", expected)
            if data_only:
                with ZipFile(io.BytesIO(package)) as pair:
                    return self._send(
                        pair.read("results.sqlite"),
                        "application/vnd.sqlite3",
                        name="results.sqlite",
                    )
            documents.remember_pair(package, view)
            return self._send(package, "application/zip", name="results.zip")
        elif path == "/api/bundle":
            return self._send(studio.bundle(session), "application/zip", name="figure-code.zip")
        elif path == "/api/project/save":
            files = bool(obj.get("includeFiles"))
            return self._send(
                ws.archive(obj["project"], files),
                "application/zip" if files else "application/json",
                name="figure.pyfig.zip" if files else "figure.pyfig.json",
            )
        elif path == "/api/entries":
            from .inputs import referenced_inputs

            result = {
                "entries": list_entries(obj["source"]),
                "references": referenced_inputs(obj["source"]),
            }
        elif path == "/api/file/remove":
            ws.discard(obj["name"])
            result = {"files": ws.entries()}
        elif path == "/api/file/configure":
            ws.configure(obj["name"], obj["mode"], obj["variable"])
            result = {"files": ws.entries()}
        elif path == "/api/cancel":
            result = studio.cancel()
        elif path == "/api/quit":
            self._json({"closed": True})
            Thread(target=self.server.shutdown, daemon=True).start()
            return
        else:
            return self._json({"error": "Not found"}, 404)
        self._json(result)

    def _handle_request(self):
        try:
            self._route()
        except _DISCONNECTED:
            self.close_connection = True
        except WorkerError as exc:
            self._json(
                {"error": str(exc), "trace": exc.trace, "log": exc.log, "missing": exc.missing}, 422
            )
        except (
            ValueError,
            TypeError,
            KeyError,
            SyntaxError,
            FileNotFoundError,
            zipfile.BadZipFile,
        ) as exc:
            self._json({"error": str(exc) or type(exc).__name__}, 400)
        except Exception as exc:
            self._json(
                {
                    "error": f"{type(exc).__name__} · {exc}",
                    "trace": traceback.format_exc()[-10000:],
                },
                500,
            )

    do_GET = _handle_request
    do_POST = _handle_request
