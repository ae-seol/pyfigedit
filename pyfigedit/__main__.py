"""python -m pyfigedit"""

import argparse
import json
import sys

from . import __version__
from .app import edit
from .workspace import DEMOS


def main():
    parser = argparse.ArgumentParser(
        prog="pyfigedit",
        description="Local Matplotlib figure editor. Only run trusted plotting code.",
    )
    parser.add_argument(
        "script",
        nargs="?",
        help="CSV, TSV, SQLite, NPY, NPZ, image, trusted .py or a .pyfig.zip project for review",
    )
    parser.add_argument(
        "--entry", default="", help="plotting function to call (default: automatic)"
    )
    parser.add_argument("--cwd", help="working directory for relative loaders")
    parser.add_argument(
        "--data", action="append", default=[], help="stage a data file; repeat for more files"
    )
    parser.add_argument(
        "--layout", help="reuse presentation settings from .pyfig-layout.json or .pyfig.json"
    )
    parser.add_argument(
        "--arguments", type=json.loads, help='JSON parameters, for example {"x":"$values","k":2}'
    )
    parser.add_argument("--demo", choices=list(DEMOS), default="spectrum")
    parser.add_argument("--port", type=int, default=0, help="loopback port, automatic by default")
    parser.add_argument("--timeout", type=float, default=120, help="per-operation timeout, seconds")
    parser.add_argument("--review", action="store_true", help="show source before running it")
    parser.add_argument(
        "--no-browser", action="store_true", help="print a private URL without opening a window"
    )
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    try:
        print(
            "Only run trusted code. Use File > Quit or Ctrl+C to stop the local server.", flush=True
        )
        edit(
            args.script,
            entry=args.entry,
            arguments=args.arguments,
            files=args.data,
            cwd=args.cwd,
            layout=args.layout,
            port=args.port,
            timeout=args.timeout,
            open_browser=not args.no_browser,
            block=True,
            example=args.demo,
            auto=not args.review,
            print_url=True,
        )
    except (OSError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
