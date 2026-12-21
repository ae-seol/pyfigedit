"""Windows double-click launcher. No changes to the caller's Python environment."""

import importlib.util
import sys


def launch():
    if sys.version_info < (3, 10):
        sys.exit("PyFigEdit requires Python 3.10 or later.")
    missing = [
        name
        for name in ("matplotlib", "PIL", "numpy", "cloudpickle")
        if importlib.util.find_spec(name) is None
    ]
    if missing:
        sys.exit("Missing runtime libraries: " + ", ".join(missing))
    import matplotlib

    if not (3, 10) <= tuple(int(n) for n in matplotlib.__version__.split(".")[:2]) < (3, 12):
        sys.exit(
            f"Matplotlib {matplotlib.__version__} is installed. PyFigEdit supports Matplotlib 3.10 and 3.11."
        )
    from pyfigedit.__main__ import main

    return main()


if __name__ == "__main__":
    raise SystemExit(launch())
