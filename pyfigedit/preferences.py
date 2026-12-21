"""Per-user editor settings. Project files cannot change these preferences."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

MAX_FONT = 32 * 1024**2
BUNDLED = Path(__file__).with_name("fonts")
_registered = set()
_lock = RLock()


def home():
    return Path(os.environ.get("PYFIGEDIT_HOME") or Path.home() / ".pyfigedit").expanduser()


def _store(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def register_fonts():
    """Matplotlib's addfont registry is per process, including each plot worker."""
    from matplotlib import font_manager

    from .styles import _font_covers_cjk, _font_inventory

    with _lock:
        changed = False
        for root in (BUNDLED, home() / "fonts"):
            if not root.is_dir():
                continue
            for path in sorted(root.iterdir()):
                if path in _registered or path.suffix.lower() not in {".ttf", ".otf"}:
                    continue
                if path.is_symlink() or not path.is_file():
                    continue
                try:
                    font_manager.fontManager.addfont(str(path))
                except (OSError, ValueError, RuntimeError):
                    continue
                _registered.add(path)
                changed = True
        if changed:
            _font_inventory.cache_clear()
            _font_covers_cjk.cache_clear()
        return sorted(_font_inventory().values(), key=str.casefold)


def journal_fonts():
    """A short list of print families and any explicit user additions."""
    from matplotlib import font_manager

    register_fonts()
    choices = (
        "Arial",
        "Helvetica",
        "Helvetica Neue",
        "Liberation Sans",
        "Times New Roman",
        "Times",
        "Liberation Serif",
        "STIX Two Text",
        "STIXGeneral",
        "DejaVu Sans",
        "DejaVu Serif",
        "Latin Modern Roman",
        "CMU Serif",
        "Liberation Mono",
    )
    names = {f.name for f in font_manager.fontManager.ttflist}
    custom = {
        f.name for f in font_manager.fontManager.ttflist if Path(f.fname).parent == home() / "fonts"
    }
    return [name for name in choices if name in names] + sorted(custom.difference(choices))


def add_font(name, raw):
    """Validate before writing. Only a content hash is used as a file name."""
    from io import BytesIO

    from matplotlib.ft2font import FT2Font

    ext = Path(name).suffix.lower()
    if (
        ext not in {".ttf", ".otf"}
        or not 0 < len(raw) <= MAX_FONT
        or raw[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true")
    ):
        raise ValueError("Choose a TTF or OTF font up to 32 MiB.")
    try:
        face = FT2Font(BytesIO(raw))
        family = face.family_name
        if not family or len(family) > 128 or not face.get_charmap():
            raise ValueError
    except (RuntimeError, ValueError, OSError, TypeError) as exc:
        raise ValueError("Invalid or unsupported font file.") from exc
    with _lock:
        path = home() / "fonts" / (hashlib.sha256(raw).hexdigest() + ext)
        if not path.exists():
            _store(path, raw)
        fonts = journal_fonts()
        if path not in _registered:
            raise ValueError("Matplotlib could not register this font.")
        return {"family": family, "fonts": fonts}


def validate(value):
    from .styles import style_edits

    allowed = {
        "preset",
        "palette",
        "column",
        "by_label",
        "keep_colors",
        "line_cycle",
        "marker_cycle",
        "typography",
    }
    if not isinstance(value, dict) or set(value) - {"auto", "style"}:
        raise ValueError("Invalid preferences.")
    style = value.get("style", {})
    if (
        not isinstance(style, dict)
        or set(style) - allowed
        or not isinstance(value.get("auto", False), bool)
    ):
        raise ValueError("Invalid style defaults.")
    style_edits([], **style)
    return {"auto": value.get("auto", False), "style": style}


def defaults(value=None):
    path = home() / "defaults.json"
    with _lock:
        if value is not None:
            settings = validate(value)
            _store(path, json.dumps(settings, ensure_ascii=False, indent=2).encode("utf8"))
            return settings
        try:
            return validate(json.loads(path.read_text(encoding="utf8")))
        except (OSError, ValueError, KeyError, TypeError):
            return {"auto": False, "style": {}}
