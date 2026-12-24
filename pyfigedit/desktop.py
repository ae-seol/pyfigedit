"""Open a local editor or convert a reviewed plot to a verified pair of files."""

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


def convert_figure(source, trusted=False, files=None, entry="", out=None, require_3d=False):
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
    if script.suffix.lower() not in (".py", ".pyw") or not script.is_file():
        raise ValueError("Choose a local Python plot. For an image alone, use open_figure.")
    data = [absolute(name) for name in files]
    for path in data:
        if not path.is_file():
            raise ValueError(f"Missing input file: {path}")
    if len({os.path.normcase(path.name) for path in data}) != len(data):
        raise ValueError("Use distinct filenames for staged data.")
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
        script, out=target, files=data, entry=entry, require_3d=require_3d, _report=report
    )
    return {"figure": str(renderer), "database": str(database), "verified": True, **report}


TOOLS = [
    {
        "name": "pyfigedit_status",
        "description": "Check the installed local figure editor.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "open_figure",
        "description": "Open a plot for interactive editing. Use absolute paths. For editable curves, pass the plotting script and final inputs. An image alone is one layer. Only mark reviewed or newly authored scripts trusted. Return the private link to the requester. For files only use convert_figure.",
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
    {
        "name": "convert_figure",
        "description": "Convert a reviewed local Matplotlib Python plot and final data to editable figure.py and results.sqlite. No browser. Run once. A verified result already includes independent replay and data checks. Return the two paths directly without rerunning, screenshots or exports unless requested.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["source", "trusted"],
            "properties": {
                "source": {"type": "string", "description": "Absolute path of the plotting .py file."},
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
    parser.add_argument("--no-browser", dest="browser", action="store_false")
    args = parser.parse_args()
    if args.mcp:
        serve()
    else:
        print(json.dumps(launch(**vars(args)), ensure_ascii=False))


if __name__ == "__main__":
    main()
