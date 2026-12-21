"""Prepare a local PyFigEdit handoff from a trusted plot or a reviewed project.

Uses the PyFigEdit 0.4 Studio worker without starting a server or opening a GUI.
"""

from __future__ import annotations

import argparse
import ast
import copy
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import tokenize
import zipfile
from contextlib import closing
from urllib.parse import quote


def options(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Trusted .py, .pyfig.zip, .pyfig or .pyfig.json")
    p.add_argument("--out", type=Path, required=True, help="New directory to create")
    p.add_argument("--name", help="Output filename stem")
    p.add_argument("--entry", help="Name of the plotting function")
    p.add_argument("--layout", type=Path, help="Saved layout to apply to the original .py")
    values = p.add_mutually_exclusive_group()
    values.add_argument("--arguments", type=json.loads, help="Non-secret JSON keyword arguments")
    values.add_argument(
        "--arguments-file", type=Path, help="Read non-secret keyword arguments from this JSON file"
    )
    p.add_argument(
        "--data", type=Path, action="append", default=[], help="File to stage, repeatable"
    )
    p.add_argument(
        "--data-as",
        nargs=2,
        metavar=("STAGED_NAME", "FILE"),
        action="append",
        default=[],
        help="Stage FILE under a loader's existing basename, repeatable",
    )
    p.add_argument(
        "--replace-data",
        nargs=2,
        metavar=("OLD_NAME", "FILE"),
        action="append",
        default=[],
        help="Replace a project input and save the new basename, retaining its variable and mode",
    )
    p.add_argument("--cwd", type=Path, help="Local loader directory, omitted from saved project")
    p.add_argument(
        "--reviewed", action="store_true", help="Run a project whose embedded code was reviewed"
    )
    p.add_argument(
        "--preset",
        choices=["nature-communications", "nature", "prl", "ieee", "clean", "presentation"],
    )
    p.add_argument("--column", choices=["single", "double"])
    c = p.add_mutually_exclusive_group()
    c.add_argument(
        "--palette",
        choices=[
            "okabe-ito",
            "tol-bright",
            "tol-muted",
            "tol-high-contrast",
            "npg",
            "aaas",
            "grayscale",
        ],
    )
    c.add_argument(
        "--keep-colors",
        action="store_true",
        help="Apply preset typography without categorical recoloring",
    )
    p.add_argument(
        "--by-label", action="store_true", help="Match categorical styles by series label"
    )
    p.add_argument("--panel", help="Axes ID or unique gid for labels and limits")
    p.add_argument("--xlabel", help="Persist X label and units as editable layout text")
    p.add_argument("--ylabel", help="Persist Y label and units as editable layout text")
    p.add_argument("--xlim", nargs=2, type=float, metavar=("LEFT", "RIGHT"))
    y = p.add_mutually_exclusive_group()
    y.add_argument("--ylim", nargs=2, type=float, metavar=("BOTTOM", "TOP"))
    y.add_argument("--fit-y", action="store_true", help="Fit y to the visible x window on each run")
    p.add_argument(
        "--formats", nargs="+", choices=["png", "pdf", "svg", "tiff", "eps"], default=["png", "pdf"]
    )
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument(
        "--layout-only",
        action="store_true",
        help="Only figures and layout, omit source, arguments and files",
    )
    p.add_argument(
        "--include-data",
        action="store_true",
        help="Include ALL staged files, including files already inside the project",
    )
    p.add_argument("--bundle", action="store_true", help="Also produce a standalone run.py ZIP")
    p.add_argument(
        "--short", action="store_true", help="Also save the short function requiring pyfigedit"
    )
    p.add_argument(
        "--verify",
        action="store_true",
        help="Rerun once and compare all RGBA pixels and saved edits",
    )
    p.add_argument("--editor-root", type=Path, help="Path to the PyFigEdit checkout")
    p.add_argument("--timeout", type=float, default=120, help="Seconds per worker operation")
    a = p.parse_args(argv)
    if a.layout_only and (a.include_data or a.bundle or a.short):
        p.error("--layout-only cannot emit code, bundles or staged inputs")
    if (a.column or a.keep_colors) and not a.preset:
        p.error("--column and --keep-colors require --preset")
    if a.arguments_file:
        a.arguments = json.loads(a.arguments_file.read_text(encoding="utf-8-sig"))
    if a.arguments is not None and not isinstance(a.arguments, dict):
        p.error("--arguments must be a JSON object")
    if a.arguments is not None:
        json.dumps(a.arguments, allow_nan=False)
    if not 36 <= a.dpi <= 2400 or not math.isfinite(a.timeout) or a.timeout <= 0:
        p.error("Use 36–2400 dpi and a positive timeout")
    a.axis_edits = bool(a.xlim or a.ylim or a.fit_y or a.xlabel is not None or a.ylabel is not None)
    if a.panel and not a.axis_edits:
        p.error("--panel targets axis labels and limits")
    for limits in (a.xlim, a.ylim):
        if limits and (not all(map(math.isfinite, limits)) or limits[0] == limits[1]):
            p.error("Limits need two distinct finite numbers")
    return a


def find_editor(explicit):
    folder = Path(__file__).resolve().parent
    pointer = folder / ".editor-root"
    configured = explicit or os.environ.get("PYFIGEDIT_ROOT")
    roots = [Path(configured).expanduser()] if configured else [folder.parent.parent.parent]
    if not configured and pointer.is_file():
        roots.append(Path(pointer.read_text(encoding="utf8").strip()))
    for root in roots:
        if (root / "pyfigedit" / "studio.py").is_file() and (
            root / "pyfigedit" / "worker.py"
        ).is_file():
            sys.path.insert(0, str(root.resolve()))
            break
    else:
        if configured:
            raise ValueError("No PyFigEdit checkout at --editor-root or PYFIGEDIT_ROOT")
        if importlib.util.find_spec("pyfigedit") is None:
            raise RuntimeError(
                "Install PyFigEdit in this Python environment or pass --editor-root."
            )
    import pyfigedit

    if not pyfigedit.__version__.startswith("0.4."):
        raise RuntimeError("This skill uses the PyFigEdit 0.4 Studio API. Use the matching editor.")
    return pyfigedit.__version__


def read_input(a):
    from pyfigedit.workspace import MAX_BYTES, MAX_TEXT, Workspace, project, read_layout, safe_name

    source = a.source.expanduser().resolve(strict=True)
    lower = source.name.lower()
    files, metadata = {}, {}
    is_project = lower.endswith((".pyfig.zip", ".pyfig.json", ".pyfig"))
    if is_project:
        if not a.reviewed:
            raise ValueError(
                "Inspect the embedded source and inputs first. Use --reviewed only for trusted projects."
            )
        if a.layout:
            raise ValueError(
                "Project already has a layout. Use --layout with the original .py file."
            )
        if source.stat().st_size > MAX_BYTES + MAX_TEXT + 1024**2:
            raise ValueError("Project exceeds the supported size")
        doc, files, metadata = Workspace.unpack_project(source.read_bytes())
    elif lower.endswith(".py"):
        if source.stat().st_size > MAX_TEXT:
            raise ValueError("Source exceeds the supported size")
        with tokenize.open(source) as stream:
            doc = project(dict(source=stream.read(), name=source.stem, filename=source.name))
        if a.layout:
            doc.update(read_layout(a.layout))
    else:
        raise ValueError("Use a .py file or a saved PyFigEdit project")
    stem = safe_name(
        a.name or (source.name[: lower.rfind(".pyfig")] if is_project else source.stem)
    )
    safe_name(stem + ".pyfig-layout.json")
    if a.arguments is not None:
        doc["arguments"] = a.arguments
    if a.entry:
        doc["entry"] = a.entry
    # The old project may point to another machine. Never apply its cwd implicitly.
    doc["cwd"] = ""
    if a.cwd:
        doc["cwd"] = str(a.cwd.expanduser().resolve(strict=True))
    active_names = set()
    # A renamed dataset keeps its old argument/loader binding, but its own filename
    # is shown when the user reconnects files in the exported project.
    replacements = []
    for old_name, new_file in a.replace_data:
        if old_name not in metadata:
            raise ValueError(f"No project input named {old_name!r}")
        original = metadata.pop(old_name)
        files.pop(old_name, None)
        path = Path(new_file)
        name = safe_name(path.name)
        if name.casefold() in {n.casefold() for n in (*metadata, *files)}:
            raise ValueError(f"Cannot replace an unrelated input named {name!r}")
        metadata[name] = {**original, "name": name}
        replacements.append((name, path))
    total = sum(map(len, files.values()))
    paths = (
        replacements + [(p.name, p) for p in a.data] + [(name, Path(p)) for name, p in a.data_as]
    )
    for name, path in paths:
        name = safe_name(name)
        path = path.expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Expected an input file: {path}")
        if name.casefold() in active_names:
            raise ValueError(f"Duplicate staged basename: {name}")
        active_names.add(name.casefold())
        total += path.stat().st_size - len(files.get(name, b""))
        if total > MAX_BYTES:
            raise ValueError("Staged data exceed PyFigEdit's size limit")
        files[name] = path.read_bytes()
    if missing := sorted(set(metadata) - set(files)):
        raise ValueError(
            "Relink project inputs with --data or --data-as NAME FILE: " + ", ".join(missing)
        )
    if files and a.bundle and not a.include_data:
        raise ValueError(
            "A runnable ZIP would include staged inputs. Omit --bundle or explicitly permit --include-data."
        )
    if not files and not a.cwd:
        doc["cwd"] = str(source.parent)
    return stem, project(doc), files, metadata, source.parent


def apply_options(studio, state, a):
    session = state["session"]
    edits = copy.deepcopy(studio.info["edits"])
    meta = {}
    if a.preset or a.palette:
        patch = studio.style(
            session,
            preset=a.preset,
            palette=a.palette,
            column=a.column,
            keep_colors=a.keep_colors,
            by_label=a.by_label,
        )["patch"]
        for key, props in patch.items():
            edits.setdefault(key, {}).update(props)
        if a.preset:
            meta["preset"] = a.preset
            if not a.keep_colors and not a.palette:
                from pyfigedit.styles import catalog

                meta["palette"] = next(
                    p["palette"] for p in catalog()["presets"] if p["id"] == a.preset
                )
        if a.palette:
            meta["palette"] = a.palette

    target = None
    panels = {n["id"]: n for n in state["scene"]["nodes"] if n["kind"] == "axes"}
    if a.axis_edits:
        if not a.panel and len(panels) == 1:
            target = next(iter(panels))
        elif a.panel:
            target = a.panel if a.panel in panels else "gid:" + quote(a.panel, safe="")
        if target not in panels:
            raise ValueError("Choose one --panel from " + ", ".join(panels))
        for key, text in (("xlabel", a.xlabel), ("ylabel", a.ylabel)):
            if text is not None:
                labels = [
                    n["id"]
                    for n in state["scene"]["nodes"]
                    if n["parent"] == target and n["kind"] == key
                ]
                if len(labels) != 1:
                    raise ValueError(f"Cannot identify a single {key} for {target}")
                edits.setdefault(labels[0], {})["text"] = text
        if (a.xlim or a.ylim or a.fit_y) and panels[target].get("rangeInfo", {}).get(
            "projection"
        ) not in (None, "rectilinear"):
            raise ValueError("Numeric range edits require rectilinear axes")
        for dim, limits in (("x", a.xlim), ("y", a.ylim)):
            if not limits and not (dim == "y" and a.fit_y):
                continue
            owners = [target, *panels[target].get("shared" + dim.upper(), [])]
            margin = next(
                (edits[k][dim + "margin"] for k in owners if dim + "margin" in edits.get(k, {})),
                None,
            )
            for k in owners:
                if dim == "y" and a.fit_y:
                    shared_x = [k, *panels.get(k, {}).get("sharedX", [])]
                    if any(edits.get(x, {}).get("xfit") == "window" for x in shared_x):
                        raise ValueError(
                            "Dependent X and Y fits conflict. Set the X range explicitly first."
                        )
                for prop in ("min", "max", "fit", "margin"):
                    edits.get(k, {}).pop(dim + prop, None)
            values = edits.setdefault(target, {})
            if limits:
                values[dim + "min"], values[dim + "max"] = limits
            else:
                values["yfit"] = "window"
                if margin is not None:
                    values["ymargin"] = margin
    if meta or target:
        result = studio.render(session, {k: v for k, v in edits.items() if v}, meta=meta)
        state["scene"] = result["scene"]
        state["warnings"].extend(result.get("warnings", []))
    if target:
        props = next(n["props"] for n in state["scene"]["nodes"] if n["id"] == target)
        for dim, limits in (("x", a.xlim), ("y", a.ylim)):
            if limits and not all(
                math.isclose(props[dim + k], v, rel_tol=1e-10, abs_tol=1e-14)
                for k, v in zip(("min", "max"), limits)
            ):
                raise ValueError(
                    f"Matplotlib adjusted the requested {dim} range. Check aspect and shared axes."
                )


def assert_state(state):
    if state.get("stale"):
        raise ValueError("Changed or missing layout targets: " + ", ".join(state["stale"][:20]))
    if any(n.get("sampleWarning") for n in state["scene"]["nodes"]):
        raise ValueError(
            "A linked annotation lost its sample. Check the series gid and X coordinate."
        )


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf8")


def pixels(raw):
    import hashlib
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as image:
        rgba = image.convert("RGBA")
        return rgba.size, hashlib.sha256(rgba.tobytes()).hexdigest()


def check_again(a, path, studio, files, metadata, digest):
    from pyfigedit.studio import Studio
    from pyfigedit.workspace import Workspace, read_layout, layout_only

    if a.layout_only:
        doc = {**studio.info, **read_layout(path)}
    else:
        doc, attached, metadata = Workspace.unpack_project(path.read_bytes())
        if a.include_data and attached != files:
            raise ValueError("Attached files differ from the staged inputs")
        if not a.include_data and attached:
            raise ValueError("Unexpected project attachment")
        if a.include_data:
            files = attached
    with tempfile.TemporaryDirectory(prefix="pfe-replay-") as scratch:
        with closing(Studio(doc, files, file_metadata=metadata, timeout=a.timeout)) as replay:
            # Test the reopened project away from the authoring folder.
            replay.launch_dir = Path(scratch)
            result = replay.run()
            assert_state(result)
            if layout_only(replay.info) != layout_only(studio.info):
                raise ValueError("Saved edit targets, groups or settings changed after reopening")
            if pixels(replay.export(result["session"], format="png", dpi=a.dpi)) != digest:
                raise ValueError(
                    "Reopening changed PNG pixels. Check random input, dependencies and external loaders."
                )
            return result.get("warnings", [])


def example_call(code, files, aliases):
    """Document the real invocation, without running it when pasted into a notebook."""
    if not code.get("runnable") or not code.get("function"):
        return ""
    function = code["function"].rstrip()
    script = code["runnable"]
    if not script.startswith(function):
        return ""
    example = script[len(function) :].strip()
    tree = ast.parse(example)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.If):
        return ""
    lines = [
        line.removeprefix("    ")
        for line in example.split("\n")[1:]
        if not line.strip().startswith("# fig.savefig(")
    ]
    if aliases:
        # A loader may use literal filenames internally. Recreate those names on
        # temporary copies rather than loading an older file of the same name.
        mapping = {key: aliases.get(key, key) for key in files}
        # Do not make a plausible-looking example that silently uses the same file
        # twice when two source folders contain different runs with the same name.
        if len({name.casefold() for name in mapping.values()}) < len(mapping):
            return ""
        lines = [
            "import os as _pfe_os, tempfile as _pfe_tmp, shutil as _pfe_copy",
            "from pathlib import Path as _pfe_Path",
            "_pfe_home = _pfe_Path.cwd()",
            "with _pfe_tmp.TemporaryDirectory() as _pfe_folder:",
            f"    for _pfe_staged, _pfe_local in {mapping!r}.items():",
            "        _pfe_copy.copyfile(_pfe_home / _pfe_local, _pfe_Path(_pfe_folder) / _pfe_staged)",
            "    try:",
            "        _pfe_os.chdir(_pfe_folder)",
            *["        " + line for line in lines],
            "    finally:",
            "        _pfe_os.chdir(_pfe_home)",
        ]
    compile("\n".join(lines), "last-call.py", "exec")
    return "\n\n# Last call. Reconnect the input files or supply the same arguments.\n" + "".join(
        "# " + line + "\n" for line in lines
    )


def render_book(a, stage, version, book):
    """Render just the active figure and its reviewed dependencies, without a server."""
    from pyfigedit.documents import Documents, references, versions
    from pyfigedit.studio import Studio
    from pyfigedit.transport import write_pair
    from pyfigedit.workspace import safe_name

    if not a.reviewed:
        raise ValueError("Inspect the tab sources before using --reviewed.")
    if a.bundle and not a.include_data:
        raise ValueError(
            "A page results ZIP contains plotted data. Use --include-data to request it."
        )
    if any((a.data, a.data_as, a.replace_data, a.layout, a.arguments, a.cwd, a.entry)):
        raise ValueError("Edit inputs on a source tab before exporting a linked page.")
    key, records = book
    doc, raw, metadata, _ = records[key]
    title = safe_name(a.name or doc["name"])
    root = Studio(doc, raw, file_metadata=metadata, timeout=a.timeout, auto=False)
    root.pending_tabs = book
    with closing(Documents(root)) as docs:
        for child in references(root.info["edits"]):
            studio = docs.get(child)
            assert_state(studio.run(studio.info))
        result = root.run(root.info)
        assert_state(result)
        apply_options(root, result, a)
        token = result["session"]
        page = result["scene"]["nodes"][0]["props"]
        for fmt in dict.fromkeys(a.formats):
            (stage / (title + "." + fmt)).write_bytes(
                root.export(token, format=fmt, dpi=a.dpi, text=True)
            )
        if a.layout_only:
            (stage / (title + ".pyfig-layout.json")).write_bytes(
                json_bytes(root.save_layout(token))
            )
        elif a.include_data:
            needed = {"main"}
            for edits in versions(root.info):
                needed.update(references(edits))
            rows = [
                {"id": name, "project": s.info} for name, s in docs.tabs.items() if name in needed
            ]
            (stage / (title + ".pyfig.zip")).write_bytes(docs.archive("main", rows, False))
        if a.bundle or a.verify:
            pair = root.capture(token)
            with tempfile.TemporaryDirectory() as temp:
                renderer, db = write_pair(
                    pair, Path(temp) / "pair", result["scene"]["integrity"]["digest"]
                )
                if a.verify:
                    with closing(
                        Studio(
                            {"source": renderer.read_text(encoding="utf8"), "entry": "make_figure"},
                            {"results.sqlite": db.read_bytes()},
                        )
                    ) as replay:
                        check = replay.run()
                        if pixels(root.export(token, format="png", dpi=a.dpi)) != (
                            pixels(replay.export(check["session"], format="png", dpi=a.dpi))
                        ):
                            raise ValueError(
                                "Replay differs. Inspect the renderer and source panel settings."
                            )
            if a.bundle:
                (stage / (title + "_results.zip")).write_bytes(pair)
        if a.short:
            (stage / (title + "_function.py")).write_text(
                root.generate(token)["paste"], encoding="utf8"
            )
        return {
            "pyfigedit": version,
            "mode": "tabs",
            "files": sorted(p.name for p in stage.iterdir()),
            "width_mm": round(page["width"], 3),
            "height_mm": round(page["height"], 3),
            "verified_pixels": bool(a.verify),
            "warnings": result["warnings"],
        }


def render_to(a, stage, version):
    from pyfigedit.studio import Studio
    from pyfigedit.workspace import Workspace, read_layout

    if a.source.name.lower().endswith(".pyfig.zip"):
        from pyfigedit.documents import MAX_BOOK, unpack_book

        if a.source.stat().st_size > MAX_BOOK:
            raise ValueError("Project file too large.")
        book = unpack_book(a.source.read_bytes())
        if book:
            return render_book(a, stage, version, book)
    stem, doc, files, metadata, module_dir = read_input(a)
    aliases = {key: Path(path).name for key, path in a.data_as if key != Path(path).name}

    def dest(ext):
        return stage / (stem + ext)

    with closing(
        Studio(doc, files, timeout=a.timeout, module_dir=str(module_dir), file_metadata=metadata)
    ) as studio:
        result = studio.run()
        if result.get("stale"):
            assert_state(result)
        apply_options(studio, result, a)
        assert_state(result)
        token = result["session"]
        nodes = result["scene"]["nodes"]
        page = next(n["props"] for n in nodes if n["kind"] == "figure")
        layout = studio.save_layout(token)
        path = dest(".pyfig-layout.json")
        path.write_bytes(json_bytes(layout))
        if read_layout(path) != read_layout(layout):
            raise ValueError("Layout did not round-trip")
        digest = None
        for fmt in dict.fromkeys(a.formats):
            raw = studio.export(token, format=fmt, dpi=a.dpi, text=True)
            if fmt == "png":
                digest = pixels(raw)
            if not raw:
                raise ValueError("Empty export")
            dest("." + fmt).write_bytes(raw)
        if not a.layout_only:
            portable = {**studio.info, "cwd": ""}
            embed = bool(a.include_data or not files)
            path = dest(".pyfig.zip" if embed else ".pyfig.json")
            path.write_bytes(studio.workspace.archive(portable, include_files=embed))
            saved, attached, index = Workspace.unpack_project(path.read_bytes())
            if (
                saved != portable
                or attached != (files if embed else {})
                or set(index) != set(files)
            ):
                raise ValueError("Saved project or file manifest differs from the captured session")
            code = studio.generate(token)
            result["warnings"].extend(code.get("warnings", []))
            kinds = (
                [("function", "_function.py")]
                if code.get("function")
                else [("edited", "_edited.py")]
            )
            if a.short:
                kinds.append(
                    ("compact_function", "_short.py")
                    if code.get("compact_function")
                    else ("compact", "_compact.py")
                )
            call = example_call(code, files, aliases)
            if not call and (files or doc["arguments"]):
                result["warnings"].append(
                    "Call example omitted. Check the original arguments and mappings of staged filenames."
                )
            for mode, suffix in kinds:
                script = code[mode] + (call if mode in {"function", "compact_function"} else "")
                compile(script, suffix, "exec")
                dest(suffix).write_text(script, encoding="utf8")
            if a.bundle:
                data = studio.bundle(token)
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    if archive.testzip() or set(
                        f for f in archive.namelist() if f.startswith("data/") and f != "data/"
                    ) != {"data/" + n for n in files}:
                        raise ValueError("Unexpected file in the standalone ZIP")
                    for name, original in files.items():
                        if archive.read("data/" + name) != original:
                            raise ValueError(
                                "An input was modified during the plotting call. Use read-only loaders."
                            )
                dest("_python.zip").write_bytes(data)
        if a.verify:
            digest = digest or pixels(studio.export(token, format="png", dpi=a.dpi))
            result["warnings"].extend(check_again(a, path, studio, files, metadata, digest))
        mode = (
            "layout-only"
            if a.layout_only
            else ("relink" if files and not a.include_data else "project")
        )
        return {
            "pyfigedit": version,
            "mode": mode,
            "files": sorted(f.name for f in stage.iterdir()),
            "width_mm": round(page["width"], 3),
            "height_mm": round(page["height"], 3),
            "entry": result["entry"] if not a.layout_only else None,
            "edit_count": len(layout["edits"]),
            "axes": [n["id"] for n in nodes if n["kind"] == "axes"],
            "indexed_targets": [
                n["id"]
                for n in nodes
                if n["kind"] in ("axes", "line", "image", "scatter")
                and (not n["id"].startswith("gid:") or "/" in n["id"])
            ],
            "input_count": len(files),
            "relink_names": sorted(files) if mode == "relink" else [],
            "staged_to_local": {} if a.layout_only else aliases,
            "verified_pixels": bool(a.verify),
            "warnings": list(dict.fromkeys(result["warnings"])),
        }


def main(argv=None):
    a = options(argv)
    out = a.out.expanduser().absolute()
    if os.path.lexists(out):
        raise FileExistsError(f"Choose a new --out folder. Already exists: {out}")
    version = find_editor(a.editor_root)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pyfigedit-", dir=out.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        report = render_to(a, stage, version)
        if os.path.lexists(out):
            raise FileExistsError(f"Output appeared while rendering: {out}")
        stage.rename(out)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    # Preserve non-ASCII filenames and axis labels when invoked from another
    # process on Windows, even when its console uses a legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf8")
    try:
        main()
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
