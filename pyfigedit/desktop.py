"""Open a local editor or convert a reviewed plot to a verified pair of files."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import __version__


def _request(source=None, files=None, entry="", demo=None, trusted=False):
    """Check a plot before starting an editor or adding it to an open one."""
    if source and demo:
        raise ValueError("Choose a plot or a demo.")
    if not source and not demo:
        raise ValueError("Choose a local plot, a project or an example.")
    path = None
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
        if not files and path.name == "figure.py" and (path.parent / "results.sqlite").is_file():
            files = [path.parent / "results.sqlite"]
    if demo:
        # The editor process reads the current gallery, even if this connector
        # started before new examples were installed. argparse checks choices.
        if not isinstance(demo, str) or not demo.isidentifier():
            raise ValueError("Unknown example")
    return {
        "source": str(path) if path else None,
        "demo": demo,
        "files": [str(Path(file).expanduser().resolve(strict=True)) for file in files or []],
        "entry": entry or "",
        "trusted": trusted is True,
    }


class _NoRedirect(HTTPRedirectHandler):
    """Keep the editor key and plot paths on the original local connection."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _call(url, route, body=None, timeout=20):
    """Send one request to a local editor named by its private link."""
    base, key = url.split("#", 1)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    req = Request(
        base + "api/" + route,
        data=None if body is None else json.dumps(body).encode("utf8"),
        headers={"X-PyFigEdit-Key": key, "Content-Type": "application/json"},
    )
    with opener.open(req, timeout=timeout) as res:
        return json.loads(res.read())


def _window(link):
    """Accept only the complete private link of an editor on this computer."""
    try:
        parts = urlsplit(link)
        port = parts.port
    except (AttributeError, TypeError, ValueError):
        parts = port = None
    if (
        not port
        or parts.scheme != "http"
        or parts.netloc != f"127.0.0.1:{port}"
        or parts.path not in ("", "/")
        or parts.query
        or not re.fullmatch(r"[A-Za-z0-9_-]{20,}", parts.fragment)
    ):
        raise ValueError("Use the complete private link of the open editor, including the part after #.")
    return f"http://127.0.0.1:{port}/#{parts.fragment}"


def add_tab(window, browser=True, **options):
    """Open a plot as a tab of an editor that is already running."""
    url = _window(window)
    request = _request(**options)
    try:
        # Reading and staging the inputs happens before the reply.
        result = _call(url, "tabs/add", request, timeout=120)
    except HTTPError as exc:
        with exc:
            try:
                reason = json.loads(exc.read())["error"]
            except (ValueError, KeyError, TypeError):
                reason = str(exc)
        if exc.code == 404:
            reason = "This editor was started by an earlier version. Save your work, quit it and open the figure again."
        elif exc.code == 403:
            reason = "This link does not match the open editor. Use the latest private link."
        raise ValueError(reason) from None
    except (URLError, OSError):
        raise ValueError(
            "The editor at this link is closed. Call open_figure without window to start a new one."
        ) from None
    if result.pop("reopen") and browser:
        import webbrowser

        webbrowser.open(url)
    return {"url": url, **result}


def launch(window=None, browser=True, **options):
    if window is not None:
        return add_tab(window, browser, **options)
    request = _request(**options)
    args = []
    if request["source"]:
        args.append(request["source"])
        if not request["trusted"] and request["source"].lower().endswith(".py"):
            args.append("--review")
    if request["demo"]:
        args.extend(["--demo", request["demo"]])
    for file in request["files"]:
        args.extend(["--data", file])
    if request["entry"]:
        args.extend(["--entry", request["entry"]])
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
        url = _window(result[-1])
        info = _call(url, "bootstrap")
        if browser:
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


def convert_figure(source, trusted=False, files=None, entry="", out=None, require_3d=False,
                   cells=None, figure_index=None, cwd=None, arguments=None):
    """Run the ordinary verified transfer without opening a browser or a listener."""
    if trusted is not True:
        raise ValueError("Review the requested plotting code before setting trusted=true.")
    if not isinstance(require_3d, bool) or not isinstance(entry, str):
        raise ValueError("Use a boolean require_3d and a string entry.")
    if files is None:
        files = []
    if not isinstance(files, list):
        raise ValueError("files must be a list of absolute input paths.")

    def absolute(value):
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError("Use absolute local paths for the script, inputs and output folder.")
        return Path(value)

    script = absolute(source)
    if script.suffix.lower() not in (".py", ".pyw", ".ipynb") or not script.is_file():
        raise ValueError("Choose a Python plot or reviewed notebook cells. For an image alone use open_figure.")
    if cwd is not None:
        cwd = absolute(cwd)
        if not cwd.is_dir():
            raise ValueError(f"Missing working directory: {cwd}")
    if arguments is not None and not isinstance(arguments, dict):
        raise ValueError("Use a JSON object for named plotting arguments.")
    data = [absolute(name) for name in files]
    for path in data:
        if not path.is_file():
            raise ValueError(f"Missing input file: {path}")
    if out is not None:
        target = absolute(out)
    else:
        stem = script.stem + "-pyfigedit"
        target = script.with_name(stem)
        number = 1
        while os.path.lexists(target):
            number += 1
            target = script.with_name(f"{stem}-{number}")
    from .transport import freeze

    report = {}
    renderer, database = freeze(
        script, out=target, files=data, entry=entry, require_3d=require_3d,
        cells=cells, figure_index=figure_index, cwd=cwd, arguments=arguments, _report=report,
    )
    if cells is not None:
        report["cells"] = cells
    if figure_index is not None:
        report["figure_index"] = figure_index
    return {"figure": str(renderer), "database": str(database), "verified": True, **report}


TOOLS = [
    {
        "name": "pyfigedit_status",
        "description": "Check the installed local figure editor.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "open_figure",
        "description": "Open a plot for interactive editing. Use absolute paths. For editable curves, pass the plotting script and final inputs. An image alone is one layer. Only mark reviewed or newly authored scripts trusted. To add a plot to an editor that is already open, pass its private link as window. Return the private link to the requester. For files only use convert_figure.",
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
                "window": {
                    "type": "string",
                    "description": "Complete private link returned earlier. Adds the plot as a new tab in that open editor. Omit to open a separate editor.",
                },
            },
        },
    },
    {
        "name": "convert_figure",
        "description": "Convert a reviewed Matplotlib script or selected Python notebook cells and final data to editable figure.py and results.sqlite. No browser. Use figure_index for a particular output. One verified call includes independent replay and data checks. Return the paths without extra runs or exports unless requested.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["source", "trusted"],
            "properties": {
                "source": {"type": "string", "description": "Absolute path of a plotting script or .ipynb notebook."},
                "cells": {
                    "type": "array", "items": {"type": "integer", "minimum": 1},
                    "minItems": 1, "uniqueItems": True,
                    "description": "Required only for .ipynb. Reviewed code cells in order, counting all cells from 1 including Markdown.",
                },
                "figure_index": {"type": "integer", "minimum": 1, "description": "Optional populated figure number in creation order, starting at 1. This is not the paper's figure number."},
                "cwd": {"type": "string", "description": "Optional absolute working directory for a trusted project with relative paths."},
                "arguments": {"type": "object", "description": "Optional named arguments for the plotting function. Use $name for a staged input."},
                "trusted": {"type": "boolean", "description": "True only after reviewing the code or authoring it. Python runs locally."},
                "files": {"type": "array", "items": {"type": "string"}, "description": "Absolute paths to final inputs used by the plot."},
                "entry": {"type": "string", "description": "Optional function name. Auto-detected when omitted."},
                "out": {"type": "string", "description": "New absolute folder. Defaults to a new folder beside the script. Existing files are never replaced."},
                "require_3d": {"type": "boolean", "description": "Reject a flat result if native depth is required.", "default": False},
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
            elif params["name"] == "convert_figure":
                if not isinstance(args, dict) or set(args) - set(TOOLS[2]["inputSchema"]["properties"]):
                    raise ValueError("Unexpected conversion options")
                if "source" not in args:
                    raise ValueError("Choose a local Python plot.")
                result = convert_figure(**args)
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
    parser.add_argument("--window", help="private link of an open editor; adds the plot as a tab")
    parser.add_argument("--no-browser", dest="browser", action="store_false")
    args = vars(parser.parse_args())
    if args.pop("mcp"):
        serve()
    else:
        print(json.dumps(launch(**args), ensure_ascii=False))


if __name__ == "__main__":
    main()
