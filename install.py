"""Cross-platform bootstrap for a Git checkout. Uses only the standard library."""

import argparse
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--codex", action="store_true", help="Install both the skill and the local Codex plugin"
    )
    parser.add_argument("--skill", action="store_true", help="Install the bundled Codex skill")
    parser.add_argument(
        "--open", action="store_true", help="Start the browser editor after installation"
    )
    parser.add_argument(
        "--check", action="store_true", help="Check the installation without installing"
    )
    flags = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("Use Python 3.10 or newer.")
    env = ROOT / ".venv"
    py = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not py.is_file():
        if flags.check:
            parser.error("Missing local environment. Run python install.py first.")
        venv.EnvBuilder(with_pip=True).create(env)

    def run(*args):
        subprocess.run([str(py), "-X", "utf8", *args], check=True, cwd=ROOT)

    if not flags.check:
        run("-m", "pip", "install", "--disable-pip-version-check", "-e", ".[tables]")
    run("-m", "pip", "check")
    run(
        "-I",
        "-c",
        "import pyfigedit, matplotlib, pandas, cloudpickle; print('PyFigEdit', pyfigedit.__version__)",
    )
    if flags.skill or flags.codex:
        run("install_skill.py", *(["--check"] if flags.check else []))
    if flags.codex:
        run("install_plugin.py", *(["--check"] if flags.check else []))
    print("Ready. Use python launch.py to open the editor.", flush=True)
    if flags.open:
        run("-m", "pyfigedit")


if __name__ == "__main__":
    main()
