"""Start PyFigEdit from the checkout environment without shell activation."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    python = root / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.is_file():
        sys.exit("Run python install.py first.")
    args = sys.argv[1:]
    module = {
        "freeze": "pyfigedit.transport",
        "link": "pyfigedit.desktop",
        "assemble": "pyfigedit.assembly",
    }.get(args[0] if args else "", "pyfigedit")
    if module != "pyfigedit":
        args = args[1:]
    raise SystemExit(subprocess.call([str(python), "-X", "utf8", "-I", "-m", module, *args]))
