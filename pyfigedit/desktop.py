"""Open an independent loopback editor and return its private link to the caller."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from . import __version__


def _options(source=None, files=None, entry="", demo=None, trusted=False, **kwargs):
    if source and demo:
        raise ValueError("Choose a plot or a demo.")
    if not source and not demo:
        raise ValueError("Choose a local plot, a project or an example.")
    args = []
    if source:
        path = Path(source).expanduser().resolve(strict=True)
        if not path.is_file() or not path.name.lower().endswith(
            (
                ".py",
                ".csv",
                ".tsv",
                ".dat",
                ".txt",
                ".npy",
                ".npz",
                ".db",
                ".sqlite",
                ".sqlite3",
                ".pyfig.json",
                ".zip",
                ".pyfig",
                ".png",
                ".jpg",
                ".jpeg",
                ".tif",
                ".tiff",
                ".webp",
            )
        ):
            raise ValueError(
                "Choose a data file, Python source, image, results ZIP or PyFigEdit project."
            )
        args.append(str(path))
        if not trusted and path.suffix.lower() == ".py":
            args.append("--review")
        if not files and path.name == "figure.py" and (path.parent / "results.sqlite").is_file():
            files = [path.parent / "results.sqlite"]
    if demo:
        # The editor process reads the current gallery, even if this connector
        # started before new examples were installed. argparse checks choices.
        if not isinstance(demo, str) or not demo.isidentifier():
            raise ValueError("Unknown example")
        args.extend(["--demo", demo])
    for file in files or []:
        args.extend(["--data", str(Path(file).expanduser().resolve(strict=True))])
    if entry:
        args.extend(["--entry", entry])
    return args


def launch(**options):
    args = _options(**options)
    cmd = [sys.executable, "-I", "-X", "utf8", "-u", "-m", "pyfigedit", "--no-browser", *args]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        start_new_session=os.name != "nt",
    )
    result = []

    def read():
        for line in proc.stdout:
            if line.startswith("PyFigEdit http://127.0.0.1:"):
                result.append(line.split()[-1])
                return
            if line.strip():
                result[:] = [line.strip()[:250]]

    reader = Thread(target=read, daemon=True)
    reader.start()
    reader.join(timeout=30)
    try:
        if reader.is_alive() or not result or not result[-1].startswith("http://127.0.0.1:"):
            raise RuntimeError(result[-1] if result else "Editor did not start.")
        url = result[-1]
        base, key = url.split("#", 1)
        if urlsplit(base).hostname != "127.0.0.1" or not key:
            raise RuntimeError("Invalid editor address.")
        opener = build_opener(ProxyHandler({}))
        with opener.open(
            Request(base + "api/bootstrap", headers={"X-PyFigEdit-Key": key}), timeout=20
        ) as res:
            info = json.loads(res.read())
        if options.get("browser", True):
            import webbrowser

            webbrowser.open(url)
        return {
            "url": url,
            "name": info["project"]["name"],
            "review": not info["auto"],
            "quit": "File → Quit editor",
        }
    except Exception:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        raise
    finally:
        proc.stdout.close()


TOOLS = [
    {
        "name": "pyfigedit_status",
        "description": "Check the installed local figure editor.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "open_figure",
        "description": "Open a requested local plot in PyFigEdit. Return the private loopback link only to the requesting user. Use absolute file paths. Only mark trusted for a reviewed or newly authored script.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Absolute path to a CSV, TSV, SQLite, NPZ, NPY, Python figure, image, results ZIP or project",
                },
                "files": {"type": "array", "items": {"type": "string"}},
                "entry": {"type": "string"},
                "demo": {
                    "type": "string",
                    "description": "Example ID, such as panels or publication",
                },
                "trusted": {"type": "boolean", "default": False},
                "browser": {"type": "boolean", "default": True},
            },
        },
    },
]


def dispatch(method, params):
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "serverInfo": {"name": "pyfigedit", "version": __version__},
            "capabilities": {"tools": {"listChanged": False}},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        try:
            args = params.get("arguments") or {}
            if params["name"] == "pyfigedit_status":
                result = {"version": __version__, "python": sys.version.split()[0]}
            elif params["name"] == "open_figure":
                if not isinstance(args, dict) or set(args) - set(
                    TOOLS[1]["inputSchema"]["properties"]
                ):
                    raise ValueError("Unexpected editor options")
                for name in ("browser", "trusted"):
                    if name in args and not isinstance(args[name], bool):
                        raise ValueError("Boolean options required")
                result = launch(**args)
            else:
                raise ValueError("Unknown tool")
            return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
        except Exception as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    raise KeyError(method)


def serve():
    for line in sys.stdin.buffer:
        req = {}
        try:
            req = json.loads(line)
            if not isinstance(req, dict) or "id" not in req:
                continue
            data = dispatch(req["method"], req.get("params") or {})
            reply = {"result": data}
        except KeyError:
            reply = {"error": {"code": -32601, "message": "Method not found"}}
        except (ValueError, TypeError, AttributeError):
            reply = {"error": {"code": -32600, "message": "Invalid request"}}
        print(json.dumps({"jsonrpc": "2.0", "id": req.get("id"), **reply}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp", action="store_true")
    parser.add_argument("source", nargs="?")
    parser.add_argument("--demo")
    parser.add_argument("--data", dest="files", action="append")
    parser.add_argument("--entry", default="")
    parser.add_argument("--trusted", action="store_true")
    parser.add_argument("--no-browser", dest="browser", action="store_false")
    args = parser.parse_args()
    if args.mcp:
        serve()
    else:
        print(json.dumps(launch(**vars(args)), ensure_ascii=False))


if __name__ == "__main__":
    main()
