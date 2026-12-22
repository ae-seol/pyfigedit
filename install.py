"""Install a checkout, or run this file alone with --codex to install or update PyFigEdit."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPOSITORY = "https://github.com/ae-seol/pyfigedit.git"
PYTHON = "Scripts/python.exe" if os.name == "nt" else "bin/python"


def codex_home():
    return (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
    )


def registered_root():
    """Read the receipt written by install_skill.py, including releases before this updater."""
    skill = codex_home() / "skills" / "pyfigedit"
    if not os.path.lexists(skill):
        return None
    receipt = skill / "scripts/.installed.json"
    if not receipt.is_file() or receipt.resolve() != receipt:
        raise ValueError(f"Unrecognized PyFigEdit skill at {skill}. No changes made.")
    files = json.loads(receipt.read_text(encoding="utf8"))
    link = "scripts/.editor-root"
    if (
        not isinstance(files, dict)
        or not {link, "SKILL.md", "scripts/pyfig.py"} <= files.keys()
    ):
        raise ValueError("Incomplete PyFigEdit skill receipt.")
    for name, digest in files.items():
        path = skill / name
        if (
            not path.is_relative_to(skill)
            or path.resolve() != path
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != digest
        ):
            raise ValueError(f"Locally changed skill file at {path}. No changes made.")
    root = Path((skill / link).read_text(encoding="utf8").strip())
    if not root.is_absolute() or root.resolve() != root or not is_source(root):
        raise ValueError(
            f"PyFigEdit installation moved or missing at {root}. Check the skill path."
        )
    return root


def is_source(root):
    return all(
        (root / n).is_file()
        for n in ("install.py", "pyproject.toml", "pyfigedit/studio.py")
    )


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], encoding="utf8", errors="replace"
    ).strip()


def official(root):
    if not (root / ".git").exists():
        return False
    try:
        origin = git(root, "config", "--get", "remote.origin.url")
    except subprocess.CalledProcessError:
        return False
    return origin.lower().rstrip("/").removesuffix(".git") in {
        REPOSITORY.lower().removesuffix(".git"),
        "git@github.com:ae-seol/pyfigedit",
        "ssh://git@github.com/ae-seol/pyfigedit",
    }


def clone(dest):
    subprocess.run(
        [
            "git",
            "clone",
            "--quiet",
            "-c",
            "core.autocrlf=false",
            "--branch",
            "main",
            "--",
            REPOSITORY,
            str(dest),
        ],
        check=True,
    )


def adopt_archive(root):
    """Attach Git history only to a registered source ZIP matching a published tag."""
    metadata = (root / "pyproject.toml").read_text(encoding="utf8")
    version = re.search(r'^version = "(\d+\.\d+\.\d+)"$', metadata, re.MULTILINE)
    if not version or not (root / ".venv/pyvenv.cfg").is_file():
        raise ValueError("Expected an installed PyFigEdit source archive.")
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".pyfigedit-") as tmp:
        clean = Path(tmp) / "release"
        clone(clean)
        tag = "refs/tags/v" + version[1]
        git(clean, "switch", "--quiet", "-C", "main", tag)
        for name in git(clean, "ls-files", "-z").split("\0"):
            if not name:
                continue
            path = root / name
            if (
                path.resolve() != path
                or not path.is_file()
                or path.read_bytes() != (clean / name).read_bytes()
            ):
                raise ValueError(
                    f"Local file differs from {tag} at {path}. No changes made."
                )
        if os.path.lexists(root / ".git"):
            raise ValueError("The installation changed during verification.")
        (clean / ".git").rename(root / ".git")


def run_installer(root, *, check=False):
    cmd = [sys.executable, "-X", "utf8", str(root / "install.py"), "--codex"]
    if check:
        cmd.append("--check")
    # Pass the re-entry guard only to this child. Older installers may lack --local.
    env = {**os.environ, "_PYFIGEDIT_INSTALL_ROOT": str(root)}
    subprocess.run(cmd, cwd=root, check=True, env=env)


def clean_checkout(root):
    if git(root, "branch", "--show-current") != "main":
        raise ValueError(
            f"Expected the main branch at {root}. Your branch was left intact."
        )
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError(
            f"Local changes at {root}. Save or commit your edits before updating."
        )


def update(root, registered):
    """Update just the official main checkout. Git protects untracked files on fast-forward."""
    if not os.path.lexists(root):
        root.parent.mkdir(parents=True, exist_ok=True)
        clone(root)
    elif registered and not os.path.lexists(root / ".git"):
        adopt_archive(root)
    if not is_source(root) or not official(root):
        raise ValueError(
            f"Not the official PyFigEdit checkout at {root}. No files replaced."
        )
    clean_checkout(root)
    old = git(root, "rev-parse", "HEAD")
    git(
        root,
        "fetch",
        "--quiet",
        "--no-tags",
        REPOSITORY,
        "refs/heads/main:refs/remotes/origin/main",
    )
    new = git(root, "rev-parse", "refs/remotes/origin/main")
    if old == new:
        if registered:
            try:
                run_installer(root, check=True)
            except subprocess.CalledProcessError:
                print("Repairing the existing installation.", flush=True)
            else:
                print(f"Already up to date at {root} ({new[:10]}).")
                return
    else:
        git(root, "merge-base", "--is-ancestor", old, new)
        git(root, "merge", "--ff-only", "--no-overwrite-ignore", new)
    try:
        run_installer(root)
        run_installer(root, check=True)
    except (OSError, subprocess.CalledProcessError):
        if old != new and git(root, "rev-parse", "HEAD") == new:
            clean_checkout(root)
            git(root, "reset", "--keep", old)
            print(
                f"Restored source {old[:10]} after an unsuccessful update.",
                file=sys.stderr,
            )
            if registered:
                run_installer(root)
                run_installer(root, check=True)
        raise
    print(f"PyFigEdit ready at {root} ({new[:10]}).")


def install_local(flags):
    env = ROOT / ".venv"
    py = env / PYTHON
    if not py.is_file():
        if flags.check:
            raise ValueError("Missing local environment. Run python install.py first.")
        venv.EnvBuilder(with_pip=True).create(env)

    def run(*args):
        subprocess.run([str(py), "-X", "utf8", *args], check=True, cwd=ROOT)

    if not flags.check:
        run("-m", "pip", "install", "--disable-pip-version-check", "-e", ".[tables]")
    run("-m", "pip", "check")
    run(
        "-I",
        "-c",
        "import pyfigedit, matplotlib, pandas, cloudpickle; "
        "from importlib.metadata import version; from pathlib import Path; "
        "assert Path(pyfigedit.__file__).resolve().parent == Path.cwd() / 'pyfigedit'; "
        "assert version('pyfigedit') == pyfigedit.__version__; "
        "print('PyFigEdit', pyfigedit.__version__)",
    )
    if flags.skill or flags.codex:
        run("install_skill.py", *(["--check"] if flags.check else []))
    if flags.codex:
        run("install_plugin.py", *(["--check"] if flags.check else []))
    print("Ready. Use python launch.py to open the editor.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--codex",
        action="store_true",
        help="Install or update the editor, skill and plugin",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Use only this checkout, without fetching Git updates",
    )
    parser.add_argument(
        "--skill", action="store_true", help="Install the bundled Codex skill"
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Start the browser editor after installation",
    )
    parser.add_argument(
        "--check", action="store_true", help="Check without fetching or installing"
    )
    flags = parser.parse_args()
    if sys.version_info < (3, 10):  # noqa: UP036 - the standalone installer runs before pip
        parser.error("Use Python 3.10 or newer.")
    root = ROOT
    try:
        local = flags.local or os.environ.get("_PYFIGEDIT_INSTALL_ROOT") == str(ROOT)
        if flags.codex and not local:
            previous = registered_root()
            if previous:
                root = previous
            elif not is_source(ROOT):
                root = codex_home() / "tools" / "pyfigedit"
            if flags.check:
                if not previous:
                    raise ValueError("No registered PyFigEdit installation.")
                if root == ROOT:
                    install_local(flags)
                else:
                    run_installer(root, check=True)
            elif (
                root == ROOT
                and not official(ROOT)
                and (not previous or (ROOT / ".git").exists())
            ):
                # Support a first installation from a ZIP and explicit use of a development tree.
                install_local(flags)
            else:
                update(root, previous is not None)
        elif is_source(ROOT):
            install_local(flags)
        else:
            parser.error("Run the standalone installer with --codex.")
        if flags.open:
            subprocess.run(
                [str(root / ".venv" / PYTHON), "-I", "-m", "pyfigedit"],
                cwd=root,
                check=True,
            )
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"PyFigEdit installation failed. {exc}\n")


if __name__ == "__main__":
    main()
