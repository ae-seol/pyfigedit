"""Declarative, reversible publication-inspired styling for described figures.

These are editorial starting points, not journal compliance certificates.  See
``docs/styles.md`` for source guidelines, font handling, and palette credits.
This module neither installs styles nor changes Matplotlib's global rcParams.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from copy import deepcopy
from functools import lru_cache
from typing import Any

_NATURE_COMMS = "https://www.nature.com/ncomms/submit/how-to-submit"
_NATURE = "https://www.nature.com/nature/for-authors/final-submission"
_APS = "https://journals.aps.org/files/styleguide-pr.pdf"
_PNAS = "https://www.overleaf.com/latex/templates/pnas-latex-template-for-preparing-invited-submissions-on-overleaf-2025/pdtvjfpyzjtp"
_IEEE = "https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/"
_TOL = "https://sronpersonalpages.nl/~pault/"
_OKABE_ITO = "https://jfly.uni-koeln.de/color/"
_GGSCI = "https://github.com/nanxstats/py-ggsci"

# NPG/AAAS color data: py-ggsci, Copyright (c) 2025 py-ggsci authors,
# MIT license.  Full notice is retained in docs/styles.md.
_PALETTES = [
    {
        "id": "okabe-ito",
        "name": "Okabe–Ito",
        "description": "8 accessible colors · check thin yellow lines",
        "colors": [
            "#0072b2",
            "#d55e00",
            "#009e73",
            "#cc79a7",
            "#e69f00",
            "#56b4e9",
            "#f0e442",
            "#000000",
        ],
        "source": _OKABE_ITO,
        "accessibility": "color-vision-conscious",
        "note": "Reordered for lines on white",
    },
    {
        "id": "tol-bright",
        "name": "Tol · Bright",
        "description": "7 colors for lines and categories",
        "colors": [
            "#4477aa",
            "#ee6677",
            "#228833",
            "#ccbb44",
            "#66ccee",
            "#aa3377",
            "#bbbbbb",
        ],
        "source": _TOL,
        "accessibility": "color-vision-conscious",
    },
    {
        "id": "tol-muted",
        "name": "Tol · Muted",
        "description": "9 muted categorical colors",
        "colors": [
            "#cc6677",
            "#332288",
            "#ddcc77",
            "#117733",
            "#88ccee",
            "#882255",
            "#44aa99",
            "#999933",
            "#aa4499",
        ],
        "source": _TOL,
        "accessibility": "color-vision-conscious",
    },
    {
        "id": "tol-high-contrast",
        "name": "Tol · High contrast",
        "description": "3 colors with distinct lightness",
        "colors": ["#004488", "#ddaa33", "#bb5566"],
        "source": _TOL,
        "accessibility": "color-vision-and-grayscale-conscious",
    },
    {
        "id": "npg",
        "name": "NPG-inspired",
        "description": "10 colors inspired by Nature Reviews Cancer via ggsci · check contrast",
        "colors": [
            "#e64b35",
            "#4dbbd5",
            "#00a087",
            "#3c5488",
            "#f39b7f",
            "#8491b4",
            "#91d1c2",
            "#dc0000",
            "#7e6148",
            "#b09c85",
        ],
        "source": _GGSCI,
        "license": "MIT",
        "accessibility": "review-required",
    },
    {
        "id": "aaas",
        "name": "AAAS-inspired",
        "description": "10 Science-inspired colors via ggsci · check contrast",
        "colors": [
            "#3b4992",
            "#ee0000",
            "#008b45",
            "#631879",
            "#008280",
            "#bb0021",
            "#5f559b",
            "#a20056",
            "#808180",
            "#1b1919",
        ],
        "source": _GGSCI,
        "license": "MIT",
        "accessibility": "review-required",
    },
    {
        "id": "grayscale",
        "name": "Grayscale",
        "description": "5 grays · keep markers and dashes",
        "colors": ["#202020", "#686868", "#999999", "#454545", "#b5b5b5"],
        "accessibility": "review-required",
        "note": "Use markers or direct labels to distinguish more categories.",
    },
]

_PRESETS = [
    {
        "id": "nature-communications",
        "name": "Nature Communications",
        "description": "Compact sans · open axes · NPG-inspired",
        "palette": "npg",
        "single": 88.0,
        "double": 180.0,
        "family": "sans",
        "label": 7.0,
        "tick": 6.5,
        "title": 8.0,
        "legend": 6.5,
        "line": 1.0,
        "spine": 0.5,
        "gridwidth": 0.35,
        "ticklength": 2.5,
        "tickpad": 2.0,
        "direction": "out",
        "frame": "open",
        "grid": False,
        "sources": [
            _NATURE_COMMS,
            "https://www.nature.com/documents/ncomms-submission-guide.pdf",
        ],
    },
    {
        "id": "nature",
        "name": "Nature",
        "description": "7 pt sans · light axes and lines · NPG-inspired",
        "palette": "npg",
        "single": 89.0,
        "double": 183.0,
        "family": "sans",
        "label": 7.0,
        "tick": 7.0,
        "title": 7.0,
        "legend": 7.0,
        "line": 1.0,
        "spine": 0.5,
        "gridwidth": 0.35,
        "ticklength": 2.5,
        "tickpad": 2.0,
        "direction": "out",
        "frame": "open",
        "grid": False,
        "sources": [_NATURE],
    },
    {
        "id": "pnas",
        "name": "PNAS",
        "description": "Compact sans · 7–9 pt · Okabe–Ito",
        "palette": "okabe-ito",
        "single": 87.0,
        "double": 178.0,
        "family": "sans",
        "label": 8.0,
        "tick": 7.0,
        "title": 9.0,
        "legend": 7.0,
        "line": 1.15,
        "spine": 0.6,
        "gridwidth": 0.35,
        "ticklength": 2.75,
        "tickpad": 2.0,
        "direction": "out",
        "frame": "open",
        "grid": False,
        "sources": [_PNAS],
    },
    {
        "id": "prl",
        "name": "PRL / APS",
        "description": "Serif · inward ticks · boxed axes · Okabe–Ito",
        "palette": "okabe-ito",
        "single": 86.0,
        "double": 178.0,
        "family": "serif",
        "label": 9.0,
        "tick": 8.0,
        "title": 9.0,
        "legend": 8.0,
        "line": 1.2,
        "spine": 0.7,
        "gridwidth": 0.4,
        "ticklength": 3.0,
        "tickpad": 3.0,
        "direction": "in",
        "frame": "box",
        "grid": False,
        "sources": [_APS, "https://journals.aps.org/prl/authors"],
    },
    {
        "id": "ieee",
        "name": "IEEE",
        "description": "9 pt serif · clear axes · Tol contrast",
        "palette": "tol-high-contrast",
        "single": 88.9,
        "double": 182.0,
        "family": "serif",
        "label": 9.0,
        "tick": 9.0,
        "title": 10.0,
        "legend": 9.0,
        "line": 1.25,
        "spine": 0.75,
        "gridwidth": 0.4,
        "ticklength": 3.0,
        "tickpad": 3.0,
        "direction": "in",
        "frame": "box",
        "grid": False,
        "sources": [
            _IEEE,
            "https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/file-formatting/",
        ],
    },
    {
        "id": "clean",
        "name": "Clean paper",
        "description": "Readable sans · light horizontal grid · Tol Bright",
        "palette": "tol-bright",
        "single": 90.0,
        "double": 180.0,
        "family": "sans",
        "label": 9.0,
        "tick": 8.0,
        "title": 10.0,
        "legend": 8.0,
        "line": 1.5,
        "spine": 0.65,
        "gridwidth": 0.4,
        "ticklength": 3.0,
        "tickpad": 3.0,
        "direction": "out",
        "frame": "open",
        "grid": True,
        "sources": [],
        "note": "General paper preset by PyFigEdit",
    },
    {
        "id": "presentation",
        "name": "Presentation",
        "description": "Large text · strong lines · Okabe–Ito",
        "palette": "okabe-ito",
        "single": 160.0,
        "double": 320.0,
        "family": "sans",
        "label": 15.0,
        "tick": 13.0,
        "title": 17.0,
        "legend": 13.0,
        "line": 2.2,
        "spine": 0.9,
        "gridwidth": 0.6,
        "ticklength": 4.0,
        "tickpad": 5.0,
        "direction": "out",
        "frame": "open",
        "grid": True,
        "sources": [],
        "note": "Presentation preset with suggested column widths",
    },
]

_SANS = ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans")
_SERIF = (
    "Times New Roman",
    "STIX Two Text",
    "Times",
    "Liberation Serif",
    "DejaVu Serif",
)
_CJK_SANS = (
    "Malgun Gothic",
    "Noto Sans CJK KR",
    "Noto Sans KR",
    "Apple SD Gothic Neo",
    "NanumGothic",
    "Arial Unicode MS",
)
_CJK_SERIF = (
    "Noto Serif CJK KR",
    "Noto Serif KR",
    "Batang",
    "AppleMyungjo",
    "NanumMyeongjo",
) + _CJK_SANS

_PRINT_DASHES = ("-", "--", "-.", ":")
_PRINT_MARKERS = ("o", "s", "^", "D", "v", "P")
_TEXT_KINDS = frozenset(
    {
        "title",
        "xlabel",
        "ylabel",
        "zlabel",
        "text",
        "annotation",
        "note",
        "pointlabel",
        "scalebar",
    }
)


def catalog() -> dict[str, Any]:
    """Return an independent, JSON-serializable preset and palette catalogue."""
    return deepcopy(
        {
            "presets": _PRESETS,
            "palettes": _PALETTES,
            "lineCycles": [
                {
                    "id": "print",
                    "name": "Print-friendly",
                    "linestyles": list(_PRINT_DASHES),
                }
            ],
            "markerCycles": [
                {
                    "id": "shapes",
                    "name": "Marker shapes",
                    "markers": list(_PRINT_MARKERS),
                }
            ],
            "typography": {"minScale": 0.25, "maxScale": 4.0},
            "notice": "Starting points based on journal guidance. Verify submission rules separately.",
            "checked": "2026-12-16",
            "fonts": {
                "sans": list(_SANS),
                "serif": list(_SERIF),
                "koreanSans": list(_CJK_SANS),
                "koreanSerif": list(_CJK_SERIF),
            },
        }
    )


@lru_cache(maxsize=1)
def _font_inventory() -> dict[str, str]:
    # Use actual installed families: comma-joined CSS font stacks are not valid
    # native Matplotlib family names in the sparse-edit protocol.
    from matplotlib import font_manager

    return {font.name.casefold(): font.name for font in font_manager.fontManager.ttflist}


def _font_family(style: str, text: str, current: Any) -> str | None:
    cjk = bool(re.search(r"[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff]", text))
    choices = (
        (_CJK_SERIF if style == "serif" else _CJK_SANS)
        if cjk
        else (_SERIF if style == "serif" else _SANS)
    )
    inventory = _font_inventory()
    for family in choices:
        if family.casefold() in inventory:
            return inventory[family.casefold()]
    # A generic Latin fallback must not overwrite a user's working CJK family.
    if cjk:
        return current if isinstance(current, str) and current else None
    return "DejaVu Serif" if style == "serif" else "DejaVu Sans"


def _validate_typography(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"family", "scale"}:
        raise ValueError("typography must contain exactly family and scale")
    family, scale = value["family"], value["scale"]
    if not isinstance(family, str) or not family or len(family) > 128:
        raise ValueError("typography family must be keep, sans, serif, or an installed font family")
    if family not in ("keep", "sans", "serif") and family.casefold() not in _font_inventory():
        raise ValueError(f"Unknown installed typography font family: {family}")
    if (
        isinstance(scale, bool)
        or not isinstance(scale, (int, float))
        or not math.isfinite(scale)
        or not 0.25 <= scale <= 4
    ):
        raise ValueError("typography scale must be a finite number between 0.25 and 4")
    return {"family": family, "scale": float(scale)}


@lru_cache(maxsize=128)
def _font_covers_cjk(family: str, characters: str) -> bool:
    from matplotlib import font_manager
    from matplotlib.ft2font import FT2Font

    try:
        path = font_manager.findfont(
            font_manager.FontProperties(family=[family]), fallback_to_default=False
        )
        charmap = FT2Font(path).get_charmap()
        return all(ord(char) in charmap for char in characters)
    except (ValueError, OSError, RuntimeError):
        return False


def _preferred_family(preference: str, text: str, current: Any) -> str | None:
    if preference == "keep":
        return None
    if preference in ("sans", "serif"):
        return _font_family(preference, text, current)
    family = _font_inventory()[preference.casefold()]
    cjk = "".join(
        sorted(set(re.findall(r"[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff]", text)))
    )
    if cjk and not _font_covers_cjk(family, cjk):
        serif = any(
            word in family.casefold()
            for word in ("serif", "times", "batang", "myungjo", "myeongjo")
        )
        return _font_family("serif" if serif else "sans", text, current)
    return family


def _typography_props(node: Mapping[str, Any], typography: Mapping[str, Any]) -> dict[str, Any]:
    kind, props = node.get("kind"), node.get("props", {})
    if kind in _TEXT_KINDS or kind == "ticks":
        keys = ("size",)
    elif kind == "legend":
        keys = ("size", "titlesize")
    elif kind == "colorbar":
        keys = ("labelsize", "ticksize")
    else:
        return {}
    result = {}
    for key in keys:
        current = props.get(key)
        if (
            isinstance(current, (int, float))
            and not isinstance(current, bool)
            and math.isfinite(current)
            and current > 0
        ):
            result[key] = current * typography["scale"]
    if "family" in props:
        text = " ".join(str(props.get(key, "")) for key in ("text", "labels", "title", "label"))
        for key in ("family", "titlefamily", "tickfamily"):
            if key in props:
                result[key] = _preferred_family(typography["family"], text, props[key])
    return result


def _lookup(
    items: list[dict[str, Any]], item_id: str | None, category: str
) -> dict[str, Any] | None:
    if item_id is None:
        return None
    if not isinstance(item_id, str):
        raise ValueError(f"{category} must be an id string")
    for item in items:
        if item["id"] == item_id:
            return item
    raise ValueError(f"Unknown {category}: {item_id}")


def _resolve_palette(palette: str | list[str] | None) -> dict[str, Any] | None:
    if isinstance(palette, list):
        if not 1 <= len(palette) <= 24 or any(
            not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color)
            for color in palette
        ):
            raise ValueError("Custom palette must contain 1–24 #rrggbb colors")
        return {
            "id": "custom",
            "name": "Custom palette",
            "colors": [color.lower() for color in palette],
        }
    return _lookup(_PALETTES, palette, "palette")


def _equal(left: Any, right: Any) -> bool:
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(left, right, rel_tol=1e-10, abs_tol=1e-10)
    if (
        isinstance(left, str)
        and isinstance(right, str)
        and left.startswith("#")
        and right.startswith("#")
    ):
        return left.casefold() == right.casefold()
    return left == right


def _palette_rgb(value: Any) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value):
        # Hue identity is independent of opacity: a confidence band and its
        # mean curve must receive the same color even with different alpha.
        if len(value) == 9 and value[-2:].lower() == "00":
            return None
        return value[:7].lower()
    return None


_COLOR_PROPERTIES = frozenset(
    {
        "color",
        "facecolor",
        "edgecolor",
        "markerfacecolor",
        "markeredgecolor",
        "spinecolor",
        "gridcolor",
        "tickcolor",
    }
)


def _rgba_color(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{8}", value))


def _safe_override(key: str, current: Any, categorical: bool = False) -> bool:
    # None means a mixed collection/container property in the scene protocol.
    # Replacing it with one number would erase encoded per-element values.
    if current is None or not isinstance(current, (str, bool, int, float)):
        return False
    if isinstance(current, float) and not math.isfinite(current):
        return False
    # A categorical RGB6 hue edit uses native alpha-retaining artist setters.
    # Other styling must not replace encoded alpha or transparent backgrounds.
    if key in _COLOR_PROPERTIES and (
        current == "none" or (_rgba_color(current) and not categorical)
    ):
        return False
    return True


def _series_property(node: Mapping[str, Any]) -> str | None:
    props = node.get("props", {})
    kind = node.get("kind")
    if props.get("visible") is False:
        return None
    if node.get("scalarMapped") or any(key in props for key in ("cmap", "vmin", "vmax")):
        return None
    if kind == "line":
        return "color" if _palette_rgb(props.get("color")) else None
    if kind == "scatter":
        return "color" if _palette_rgb(props.get("color")) else None
    if kind in ("bar", "patch"):
        if _palette_rgb(props.get("facecolor")):
            return "facecolor"
        # Errorbar LineCollections and unfilled outlines have only edgecolor.
        if props.get("facecolor") == "none" and _palette_rgb(props.get("edgecolor")):
            return "edgecolor"
    return None


def _series_color(node: Mapping[str, Any]) -> str | None:
    key = _series_property(node)
    return _palette_rgb(node.get("props", {}).get(key)) if key else None


def source_categories(fig, *, records=None):
    """Keep palette slots distinct even after mapping all traces to one hue."""
    from .artists import _color, _index_records, _props

    result = {}
    lines = {}
    for key, kind, obj, _, _ in (_index_records(fig) if records is None else records):
        if kind not in ("line", "bar", "scatter", "patch"):
            continue
        if kind == "line":
            if not obj.get_visible():
                continue
            # Only hue and its two marker links participate in a palette.
            # Reuse the decision for equivalent native colors in this figure.
            colors = (obj.get_color(), obj.get_markerfacecolor(), obj.get_markeredgecolor())
            reusable = all(isinstance(c, str) for c in colors)
            if reusable and colors in lines:
                chosen = lines[colors]
            else:
                value = _palette_rgb(_color(colors[0]))
                chosen = (value, [prop for prop, c in zip(
                    ("markerfacecolor", "markeredgecolor"), colors[1:]
                ) if _palette_rgb(_color(c)) == value]) if value else None
                if reusable and len(lines) < 256:
                    lines[colors] = chosen
            if chosen:
                result[key] = (chosen[0], chosen[1].copy())
            continue
        props = _props(fig, kind, obj)
        value = _series_color({"kind": kind, "props": props})
        if value:
            links = [
                k
                for k in ("markerfacecolor", "markeredgecolor", "edgecolor")
                if _palette_rgb(props.get(k)) == value
            ]
            result[key] = (value, links)
    return result


def _categories(items, by_label):
    # A user can explicitly group series by their Matplotlib legend label.
    # An unnamed confidence band follows the named line only when its source
    # hue identifies that series unambiguously.
    slots = {}
    names = {}
    links = {}
    for node in items:
        old = _series_color(node)
        if not old:
            continue
        slot = node.get("seriesKey") or old
        slots[node["id"]] = slot
        name = node.get("props", {}).get("label")
        if by_label and isinstance(name, str) and name.strip() and not name.startswith("_"):
            names[node["id"]] = "label:" + name.strip()
            links.setdefault(slot, set()).add(names[node["id"]])
    for key, slot in slots.items():
        if key in names:
            slots[key] = names[key]
        elif len(links.get(slot, ())) == 1:
            slots[key] = next(iter(links[slot]))
    return slots


def _cycle_slots(
    items: Iterable[Mapping[str, Any]], by_label: bool, markers: bool = False
) -> dict[str, int]:
    eligible = []
    for node in items:
        props = node.get("props", {})
        if node.get("kind") != "line" or node.get("styleProtected") or node.get("scalarMapped"):
            continue
        if props.get("visible") is False or props.get("alpha") == 0:
            continue
        connected = props.get("linestyle") in _PRINT_DASHES
        if markers:
            marker = props.get("marker")
            if not isinstance(marker, str) or not (
                connected or marker.lower() not in ("none", "", " ")
            ):
                continue
        elif not connected:
            continue  # Never join a marker-only series by applying a dash cycle.
        eligible.append(node)
    categories = _categories(eligible, by_label)
    slots, indices = {}, {}
    for node in eligible:
        props = node.get("props", {})
        name = props.get("label")
        named = by_label and isinstance(name, str) and name.strip() and not name.startswith("_")
        base = categories.get(node["id"], "label:" + name.strip() if named else "id:" + node["id"])
        # Keep an authored second dash/marker encoding distinct even when hue
        # is shared. Explicit label matching deliberately unifies those slots.
        slot = (base,) if named else (base, props.get("marker" if markers else "linestyle"))
        if slot not in indices:
            indices[slot] = len(indices)
        slots[node["id"]] = indices[slot]
    return slots


def _frame_spines(
    node: Mapping[str, Any],
    children: Mapping[str, list[Mapping[str, Any]]],
    boxed: bool,
) -> str:
    existing = node.get("props", {}).get("spines", "")
    if not isinstance(existing, str) or not existing:
        return existing  # Preserve a deliberately frameless axes.
    if boxed:
        return "lrtb"
    if existing == "lrtb":
        # A boxed preset may have added spines absent from the plot.
        existing = node.get("sourceSpines", existing)
    # A right or upper axis must retain its own baseline, including twinx/y.
    horizontal, vertical = "b", "l"
    for child in children.get(node["id"], []):
        props = child.get("props", {})
        if child.get("kind") == "ticks":
            if props.get("axis") == "x" and props.get("side") == "top":
                horizontal = "t"
            elif props.get("axis") == "y" and props.get("side") == "right":
                vertical = "r"
    # A previously hidden primary spine is intentional (e.g. image panels).
    return "".join(
        letter for letter in "lrtb" if letter in existing and letter in horizontal + vertical
    )


def _style_props(
    node: Mapping[str, Any],
    style: Mapping[str, Any],
    children: Mapping[str, list[Mapping[str, Any]]],
) -> dict[str, Any]:
    props = node.get("props", {})
    kind = node.get("kind")
    ink = "#222222"
    if kind == "figure":
        return {"facecolor": "#ffffff"}
    if kind == "axes":
        return {
            "spines": _frame_spines(node, children, style["frame"] == "box"),
            "spinecolor": ink,
            "spinewidth": style["spine"],
            "gridX": False,
            "gridY": style["grid"],
            "gridcolor": "#c6cbd2",
            "gridalpha": 0.5,
            "gridwidth": style["gridwidth"],
        }
    if kind == "line":
        return {"linewidth": style["line"]}
    if kind in ("bar", "patch"):
        return {"linewidth": style["spine"]}
    if kind == "ticks":
        return {
            "size": style["tick"],
            "color": ink,
            "weight": "normal",
            "family": _font_family(
                style["family"], str(props.get("labels", "")), props.get("family")
            ),
            "pad": style["tickpad"],
            "length": style["ticklength"],
            "width": style["spine"],
            "direction": style["direction"],
        }
    if kind in _TEXT_KINDS:
        return {
            "size": style["title"] if kind == "title" else style["label"],
            "family": _font_family(
                style["family"], str(props.get("text", "")), props.get("family")
            ),
        }
    if kind == "legend":
        text = str(props.get("labels", "")) + str(props.get("title", ""))
        return {
            "size": style["legend"],
            "titlesize": style["legend"],
            "family": _font_family(style["family"], text, props.get("family")),
            "titlefamily": _font_family(style["family"], text, props.get("titlefamily")),
            "frame": False,
        }
    if kind == "colorbar":
        return {
            "labelsize": style["label"],
            "family": _font_family(style["family"], str(props.get("label", "")), props.get("family")),
            "tickfamily": _font_family(style["family"], "", props.get("tickfamily")),
            "ticksize": style["tick"],
            "tickcolor": ink,
            "tickpad": style["tickpad"],
        }
    return {}


def style_edits(
    nodes: Iterable[Mapping[str, Any]],
    preset: str | None = None,
    palette: str | list[str] | None = None,
    column: str | None = None,
    targets: Iterable[str] | None = None,
    by_label: bool = False,
    line_cycle: str | None = None,
    marker_cycle: str | None = None,
    typography: dict[str, Any] | None = None,
    keep_colors: bool = False,
) -> dict[str, dict[str, Any]]:
    """Return changed, supported properties only; never mutate input nodes.

    ``preset`` includes its default palette unless ``palette`` overrides it.
    A palette is a catalogue id or a list of 1–24 RGB6 hex colors. A palette
    alone changes only categorical colors.  ``column`` (single or
    double) requires a preset and retains the figure's width/height ratio.
    ``None`` retains page size.  ``targets`` selects exact ids; an empty list
    selects nothing.  Expand group/axes selections in the caller if desired.
    Use by_label=True to give repeated explicit legend labels the same color.
    line_cycle='print' changes dash patterns only on connected, unprotected
    data lines. marker_cycle='shapes' deliberately changes marker shapes only.
    typography={family: keep/sans/serif/installed name, scale: 0.25..4} changes
    only supported text families and native font sizes. keep_colors=True skips
    a preset's implicit palette; an explicit palette remains authoritative.
    Unsupported node properties are deliberately omitted.
    """
    style = _lookup(_PRESETS, preset, "preset")
    if not isinstance(keep_colors, bool) or not isinstance(by_label, bool):
        raise ValueError("keep_colors and by_label must be booleans")
    if line_cycle not in (None, "print") or marker_cycle not in (None, "shapes"):
        raise ValueError("line_cycle must be 'print' and marker_cycle must be 'shapes', or None")
    typography = _validate_typography(typography)
    colors = _resolve_palette(
        palette
        if palette is not None
        else (style["palette"] if style and not keep_colors else None)
    )
    if column not in (None, "single", "double"):
        raise ValueError("column must be 'single', 'double', or None")
    if column is not None and style is None:
        raise ValueError("A preset is required for column sizing")
    if isinstance(targets, str):
        raise ValueError("targets must be an iterable of node ids, not a string")
    selected = None if targets is None else set(targets)
    items = list(nodes)
    children: dict[str, list[Mapping[str, Any]]] = {}
    for node in items:
        children.setdefault(node.get("parent"), []).append(node)

    # Keep existing equal colors equal across panels, fills and marker outlines.
    # Compute with all nodes so applying a subset retains the figure-wide map.
    color_map: dict[str, str] = {}
    slots = _categories(items, by_label) if colors else {}
    line_slots = _cycle_slots(items, by_label) if line_cycle else {}
    marker_slots = _cycle_slots(items, by_label, markers=True) if marker_cycle else {}
    if colors:
        for slot in slots.values():
            if slot not in color_map:
                color_map[slot] = colors["colors"][len(color_map) % len(colors["colors"])]

    edits: dict[str, dict[str, Any]] = {}
    for node in items:
        node_id = node["id"]
        if selected is not None and node_id not in selected:
            continue
        props = node.get("props", {})
        proposed = _style_props(node, style, children) if style else {}
        if node_id in line_slots:
            proposed["linestyle"] = _PRINT_DASHES[line_slots[node_id] % len(_PRINT_DASHES)]
        if node_id in marker_slots:
            proposed["marker"] = _PRINT_MARKERS[marker_slots[node_id] % len(_PRINT_MARKERS)]
        if typography:
            combined = {**node, "props": {**props, **proposed}}
            for key, value in _typography_props(combined, typography).items():
                if value is not None:
                    proposed[key] = value
        palette_keys: set[str] = set()
        old = _series_color(node)
        if node_id in slots:
            new = color_map[slots[node_id]]
            key = _series_property(node)
            proposed[key] = new
            palette_keys.add(key)
            # Keep open markers, black borders and independent accent colors.
            for dependent in ("markerfacecolor", "markeredgecolor", "edgecolor"):
                if (
                    dependent in node.get("seriesLinks", (dependent,))
                    and _palette_rgb(props.get(dependent)) == old
                ):
                    proposed[dependent] = new
                    palette_keys.add(dependent)
        if node.get("kind") == "figure" and column is not None:
            width, height = props.get("width"), props.get("height")
            if not all(
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
                and value > 0
                for value in (width, height)
            ):
                raise ValueError("Column sizing requires positive finite figure width and height")
            proposed.update(width=style[column], height=height * style[column] / width)
        changed = {
            key: value
            for key, value in proposed.items()
            if key in props
            and value is not None
            and _safe_override(key, props[key], categorical=key in palette_keys)
            and not _equal(props[key], value)
            and not (key in palette_keys and _palette_rgb(props[key]) == value)
        }
        if changed:
            edits[node_id] = changed
    return edits


__all__ = ["catalog", "style_edits"]
