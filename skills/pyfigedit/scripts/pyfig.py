"""Use the installed editor's Python interpreter, retaining the caller's working directory."""

from pathlib import Path
import os
import subprocess
import sys


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {
        "open",
        "link",
        "freeze",
        "assemble",
        "deliver",
        "check",
    }:
        sys.exit("Usage: python pyfig.py open|link|freeze|assemble|deliver|check [options]")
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
