"""Build one tabbed project from final results or individually reviewed projects."""

from __future__ import annotations

import argparse
import io
import math
from pathlib import Path
from zipfile import ZipFile

from .documents import MAX_BOOK, MAX_TABS, Documents, unpack_book
from .studio import Studio
from .workspace import MAX_BYTES, MAX_TEXT, Workspace, project


def _source(value, reviewed):
    """Only file inputs require review. A supplied Figure is already in memory."""
    from matplotlib.figure import Figure

    if isinstance(value, Figure):
        from .integrity import coordinates, native_views, verify_coordinates
        from .transport import capture

        expected = {"digest": verify_coordinates(value, coordinates(value))["digest"],
                    "views": native_views(value)}
        pair = capture(value)
        with ZipFile(io.BytesIO(pair)) as z:
            source = z.read("figure.py").decode("utf8")
            files = {"results.sqlite": z.read("results.sqlite")}
        return Studio({"source": source, "filename": "figure.py"}, files), expected
    if not reviewed:
        raise ValueError("Review project Python before using reviewed=True or --reviewed.")
    path = Path(value).expanduser().resolve(strict=True)
    if path.is_dir():
        path = path / "figure.py"
    if not path.is_file() or path.stat().st_size > MAX_BOOK:
        raise ValueError("Choose a project or a folder containing the renderer and results.")
    if path.suffix.lower() == ".py":
        results = path.with_name("results.sqlite")
        if (
            path.stat().st_size > MAX_TEXT
            or not results.is_file()
            or results.stat().st_size > MAX_BYTES
        ):
            raise ValueError("Choose a prepared figure.py and results.sqlite pair.")
        return Studio(
            {
                "source": path.read_text(encoding="utf-8-sig"),
                "filename": path.name,
                "entry": "make_figure",
            },
            {"results.sqlite": results.read_bytes()},
        ), None
    raw = path.read_bytes()
    if unpack_book(raw):
        raise ValueError(
            "Select individual source tabs for assembly. Open a page project directly."
        )
    if raw.startswith(b"PK"):
        with ZipFile(io.BytesIO(raw)) as z:
            if sorted(z.namelist()) == ["figure.py", "results.sqlite"]:
                if (
                    z.getinfo("figure.py").file_size > MAX_TEXT
                    or z.getinfo("results.sqlite").file_size > MAX_BYTES
                ):
                    raise ValueError("Result files are too large.")
                return Studio(
                    {
                        "source": z.read("figure.py").decode("utf8"),
                        "filename": "figure.py",
                        "entry": "make_figure",
                    },
                    {"results.sqlite": z.read("results.sqlite")},
                ), None
    doc, files, metadata = Workspace.unpack_project(raw)
    if doc.get("sheet"):
        raise ValueError("Select a single figure for each placement.")
    if set(metadata) - set(files):
        raise ValueError("Relink missing files and save the source project first.")
    return Studio(doc, files, file_metadata=metadata), None


def assemble(sources, *, out, width=180.0, columns=2, labels=True, caption="", reviewed=False):
    """Save an editable page. Supply a mapping of titles to Figures or reviewed project paths."""
    if not isinstance(sources, dict):
        sources = {f"Panel {i + 1}": value for i, value in enumerate(sources)}
    count = len(sources)
    if not 1 <= count < MAX_TABS or not 20 <= float(width) <= 1000:
        raise ValueError(f"Use 1–{MAX_TABS - 1} figures, with a width of 20–1000 mm.")
    if type(columns) is not int or not 1 <= columns <= 8:
        raise ValueError("Choose between one and eight columns.")
    out = Path(out).expanduser().absolute()
    if not out.name.lower().endswith(".pyfig.zip"):
        raise ValueError("Choose a .pyfig.zip output path.")
    if out.exists():
        raise FileExistsError(out)
    width = float(width)
    root = Studio({"name": out.name[:-10], "sheet": True})
    docs = Documents(root)
    try:
        items = []
        for i, (label, value) in enumerate(sources.items()):
            key = f"panel_{i + 1}"
            studio, expected = _source(value, reviewed)
            docs._register(key, studio)
            studio.info["name"] = str(label)
            result = studio.run(width=1400)
            scene = result["scene"]
            if expected:
                from .transport import check_transfer, transfer_contract
                check_transfer(expected, transfer_contract(scene))
            if result.get("stale"):
                raise ValueError(f"Check the data and previous edits in {label}.")
            props = scene["nodes"][0]["props"]
            items.append((key, str(label), props["width"] / props["height"]))
        cols = min(count, columns)
        margin = min(5, width * 0.045)
        gap = min(4, (width - 2 * margin) / (cols * 3))
        lines = [items[i : i + cols] for i in range(0, count, cols)]
        panel_h = min(
            (width - 2 * margin - gap * (len(row) - 1)) / sum(x[2] for x in row) for row in lines
        )
        panel_h = min(panel_h, width * 1.25)
        top = 7 if labels else 3
        height = math.ceil(len(lines) * (panel_h + top + 3) * 10) / 10
        edits = {"fig": {"width": width, "height": height}}
        for i, line in enumerate(lines):
            left = (width - sum(x[2] for x in line) * panel_h - (len(line) - 1) * gap) / 2
            for j, (name, title, ratio) in enumerate(line):
                id_ = "new:" + name
                edits[id_] = {
                    "kind": "panel",
                    "sourceTab": name,
                    "panelName": title,
                    "ratio": ratio,
                    "x": left / width,
                    "y": (top + i * (panel_h + top + 3)) / height,
                    "w": ratio * panel_h / width,
                    "h": panel_h / height,
                    "visible": True,
                    "zorder": 1 + (i * cols + j) / 100,
                }
                if labels:
                    n = i * cols + j
                    letter = chr(97 + n) if n < 26 else "a" + chr(97 + n - 26)
                    edits["new:label_" + name] = {
                        "kind": "note",
                        "panel": id_,
                        "text": f"({letter})",
                        "x": 0,
                        "y": 0,
                        "dx": -1.6 / width,
                        "dy": -3.4 / height,
                        "ha": "left",
                        "va": "center",
                        "size": 9,
                        "family": "Liberation Sans",
                        "weight": "bold",
                        "color": "#161a20",
                        "zorder": 20,
                        "visible": True,
                    }
                left += ratio * panel_h + gap
        previous = {
            "name": root.info["name"],
            "label": "Assemble panels",
            "edits": {"fig": edits["fig"]},
        }
        root.info = project(
            {
                **root.info,
                "edits": edits,
                "history": {"undo": [previous], "redo": []},
                "paper": {"caption": caption, "columns": "double" if width > 100 else "single"},
            }
        )
        root.run(width=1400)
        raw = docs.archive(
            "main", [{"id": item} for item in [*(k for k in docs.tabs if k != "main"), "main"]]
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as file:
            file.write(raw)
        return out
    finally:
        docs.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--columns", type=int, default=2)
    parser.add_argument("--width", type=float, default=180, help="Page width in mm")
    parser.add_argument("--caption", default="")
    parser.add_argument("--no-labels", action="store_true")
    parser.add_argument("--reviewed", action="store_true", help="Run the reviewed drawing sources")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    title = {}
    for src in args.sources:
        name = src.name.removesuffix(".pyfig.zip").removesuffix(".zip")
        if name == "figure.py":
            name = src.parent.name
        if name in title:
            name += f" {len(title) + 1}"
        while name in title:
            name += " copy"
        title[name] = src
    try:
        path = assemble(
            title,
            out=args.out,
            width=args.width,
            columns=args.columns,
            caption=args.caption,
            labels=not args.no_labels,
            reviewed=args.reviewed,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(path)
    if args.open:
        from .app import edit

        edit(path)


if __name__ == "__main__":
    main()
