"""Isolated file/parameter bindings for two reviewed paper scripts.

The climate archive also distributes this file as run_figure.py. Neither
the authors' source text nor any measurements are rewritten.
"""

from contextlib import contextmanager
from pathlib import Path
import os

ICE_DIRECTORY = "/nobackup/rossby24/proj/rossby/joint_exp/oseaice/OSeaIce_Paper/"
ICE_FILES = tuple(
    "vfx" + k + "_siconc0.npy" for k in ("ice", "bog", "opw", "dyn", "sni", "bom", "sum")
)


@contextmanager
def ice_inputs(root):
    """Map the seven known author paths inside one short-lived plot process."""
    import numpy as np

    paths = {ICE_DIRECTORY + name: Path(root) / name for name in ICE_FILES}
    load = np.load

    def read(filename, *args, **kwargs):
        if not isinstance(filename, str) or filename not in paths:
            raise ValueError("Unrecognized OSeaIce input")
        return load(paths[filename], *args, **kwargs)

    np.load = read
    try:
        # Author defaults in fig12-13.py (v4.2), used by fig11.py for tick selection.
        yield {"siconc_threshold": 0.0, "lat_threshold": 40.0}
    finally:
        np.load = load


@contextmanager
def paper_environment(key, folder):
    """Run in the original relative directory layout inside a private copy."""
    folder = Path(folder)
    if key == "seaice":
        with ice_inputs(folder) as variables:
            yield variables
    elif key == "merger":
        import shutil

        # fig3.py reads ../dataUpload/data/timescales_NSM.txt relative
        # to the script's working directory. Both paths remain private.
        cwd = Path.cwd()
        sub = folder / "dataUpload"
        (sub / "data").mkdir(parents=True)
        (sub / "figs").mkdir()
        shutil.copyfile(folder / "timescales_NSM.txt", sub / "data" / "timescales_NSM.txt")
        try:
            os.chdir(sub)
            yield {}
        finally:
            os.chdir(cwd)
    else:
        yield {}


def main():
    """Standalone launcher for the downloaded MIT-licensed fig11.py."""
    import runpy
    from unittest.mock import patch
    from matplotlib.figure import Figure
    import matplotlib.pyplot as plt

    root = Path(__file__).resolve().parent
    with ice_inputs(root) as variables, patch.object(Figure, "savefig", return_value=None):
        runpy.run_path(str(root / "fig11.py"), init_globals=variables, run_name="__main__")
    plt.show()


if __name__ == "__main__":
    main()
