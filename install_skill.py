"""Install the included PyFigEdit skill for this Codex user. No pip install or app launch."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = "pyfigedit"
RESOURCES = (
    "SKILL.md",
    "agents/openai.yaml",
    "assets/mark.svg",
    "assets/plot.py",
    "references/authoring.md",
    "references/delivery.md",
    "scripts/prepare.py",
    "scripts/pyfig.py",
)


def payload() -> dict[str, bytes]:
    source = ROOT / "skills" / SKILL
    result = {}
    for relative in RESOURCES:
        file = source / relative
        if not file.is_file() or file.resolve() != file:
            raise ValueError(f"Missing or linked resource: {relative}")
        result[relative] = file.read_bytes()
        if file.suffix == ".py":
            compile(result[relative], relative, "exec")
    if b"name: pyfigedit" not in result["SKILL.md"]:
        raise ValueError("Wrong skill metadata")
    return result


def install(check: bool = False) -> Path:
    files = payload()
    if not (ROOT / "pyfigedit" / "studio.py").is_file():
        raise FileNotFoundError("Extract the complete PyFigEdit folder before installing.")
    # Generated here, never included in either distribution.
    files["scripts/.editor-root"] = (str(ROOT) + "\n").encode("utf8")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    parent = (home / "skills").resolve()
    target = parent / SKILL
    receipt = target / "scripts" / ".installed.json"
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in files.items()}
    if os.path.lexists(target):
        if not target.is_dir() or target.resolve() != target:
            raise ValueError(f"Existing destination is not a regular skill folder: {target}")
        if receipt.is_symlink():
            raise ValueError("Invalid skill receipt")
        previous = json.loads(receipt.read_text(encoding="utf8")) if receipt.is_file() else {}
        changed = []
        for relative, expected in files.items():
            path = target / relative
            if path.resolve() != path:
                raise ValueError(f"Linked skill file: {relative}")
            if not check and previous and relative != "scripts/.editor-root":
                if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == previous.get(
                    relative
                ):
                    if path.read_bytes() != expected:
                        changed.append(relative)
                    continue
                if not path.exists() and relative not in previous:
                    changed.append(relative)
                    continue
            if path.resolve() != path or not path.is_file() or path.read_bytes() != expected:
                raise FileExistsError(
                    f"Existing skill differs at {relative}. No changes made. "
                    f"Back up {target} outside the skills directory before reinstalling."
                )
        if not check:
            for relative in changed:
                dest = target / relative
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(files[relative])
            receipt.write_text(json.dumps(hashes, sort_keys=True), encoding="utf8")
        return target
    if check:
        raise FileNotFoundError(f"Skill is not installed at {target}")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".pfe-") as tmp:
        staged = Path(tmp) / SKILL
        for relative, content in files.items():
            dest = staged / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            if dest.read_bytes() != content:
                raise OSError(f"Incomplete skill file: {relative}")
        (staged / "scripts" / ".installed.json").write_text(
            json.dumps(hashes, sort_keys=True), encoding="utf8"
        )
        if staged.resolve().parent.parent != parent or os.path.lexists(target):
            raise OSError("The skill destination changed while installing")
        staged.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify without writing files")
    args = parser.parse_args()
    try:
        folder = install(args.check)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"PyFigEdit skill ready: {folder}")
    print("Start a new Codex chat to use $pyfigedit. Keep this PyFigEdit folder in place.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
