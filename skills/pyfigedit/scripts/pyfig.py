"""Use the installed editor's Python interpreter, retaining the caller's working directory."""

from pathlib import Path
import os
import subprocess
import sys


def show_cells(args):
    """Read the notebook as JSON without importing project code or printing outputs."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Inspect notebook sources without running them.")
    parser.add_argument("notebook", type=Path)
    parser.add_argument("--show", type=int, nargs="+", help="Print full source for these cells.")
    opts = parser.parse_args(args)
    try:
        if opts.notebook.stat().st_size > 512 * 1024**2:
            parser.error("Notebook exceeds 512 MiB.")
        book = json.loads(opts.notebook.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not isinstance(book, dict) or book.get("nbformat") != 4 or not isinstance(book.get("cells"), list):
        parser.error("Choose a Jupyter notebook in format 4.")
    cells = book["cells"]
    if opts.show and any(i < 1 or i > len(cells) for i in opts.show):
        parser.error(f"Cell numbers run from 1 to {len(cells)}, including Markdown.")
    for i, row in enumerate(cells, 1):
        if opts.show and i not in opts.show:
            continue
        if not isinstance(row, dict):
            parser.error(f"Invalid cell {i}.")
        text = row.get("source", "")
        if isinstance(text, list) and all(isinstance(part, str) for part in text):
            text = "".join(text)
        if not isinstance(text, str):
            parser.error(f"Invalid source in cell {i}.")
        label = f"{i} {row.get('cell_type', '?')}"
        if opts.show:
            print(f"# %% {label}\n{text}\n")
        else:
            print(f"{label} ({len(text.splitlines())} lines)  {' '.join(text.split())[:110]}")


def main():
    if sys.argv[1:2] == ["cells"]:
        return show_cells(sys.argv[2:])
    if len(sys.argv) < 2 or sys.argv[1] not in {
        "open",
        "link",
        "freeze",
        "assemble",
        "deliver",
        "check",
    }:
        sys.exit("Usage: python pyfig.py open|link|freeze|cells|assemble|deliver|check [options]")
    here = Path(__file__).resolve().parent
    link = here / ".editor-root"
    root = Path(
        os.environ.get("PYFIGEDIT_ROOT")
        or (link.read_text(encoding="utf8").strip() if link.exists() else here.parents[2])
    )
    py = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    py = py if py.exists() else Path(sys.executable)
    task, args = sys.argv[1], sys.argv[2:]
    if task == "check":
        command = [
            "-c",
            "import pyfigedit, matplotlib; print('PyFigEdit', pyfigedit.__version__, pyfigedit.__file__)",
        ]
    elif task == "link":
        command = ["-I", "-m", "pyfigedit.desktop"]
    elif task == "assemble":
        command = ["-m", "pyfigedit.assembly"]
    elif task == "deliver":
        command = [str(here / "prepare.py")]
    else:
        command = ["-m", "pyfigedit.transport" if task == "freeze" else "pyfigedit"]
    env = dict(os.environ)
    if (root / "pyfigedit" / "worker.py").is_file():
        env["PYTHONPATH"] = os.pathsep.join(
            filter(None, [str(root.resolve()), env.get("PYTHONPATH")])
        )
    return subprocess.call([str(py), "-X", "utf8", *command, *args], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
