"""Independent, data-backed source tabs from a running, reviewed figure."""

import hashlib
import io
import json
import re
from zipfile import ZIP_STORED, ZipFile

from .presentation import clean_edits
from .workspace import MAX_BYTES


def _remap(doc, aliases, crop, context=()):
    """Carry only edits owned by this panel, in its new figure coordinates."""
    edits = {}
    for key, patch in doc["edits"].items():
        if (
            key.startswith("new:")
            and patch.get("panel") in aliases
            and patch.get("panel") not in context
        ):
            aliases[key] = key
    for key, patch in doc["edits"].items():
        if key not in aliases:
            continue
        p = dict(patch)
        for link in ("panel", "legendSource"):
            if link in p:
                if p[link] not in aliases:
                    raise ValueError("A linked overlay depends on another panel.")
                p[link] = aliases[p[link]]
        for field, scale in (("dx", crop.width), ("dy", crop.height)):
            if field in p:
                p[field] /= scale
        if not key.startswith("new:"):
            # The original page position is irrelevant in a stand-alone tab.
            for field in ("x", "y", "w", "h"):
                p.pop(field, None)
        if p:
            edits[aliases[key]] = p
    groups = []
    pending = list(doc["groups"])
    while pending:
        ready = [g for g in pending if all(k in aliases for k in g["children"])]
        if not ready:
            break
        for g in ready:
            groups.append({**g, "children": [aliases[k] for k in g["children"]]})
            aliases[g["id"]] = g["id"]
            pending.remove(g)
    return {
        "edits": edits,
        "groups": groups,
        "names": {aliases[k]: v for k, v in doc["names"].items() if k in aliases},
        "locked": [aliases[k] for k in doc["locked"] if k in aliases],
    }


def _members(records, related, scales):
    """Retain semantic IDs and renumber structural IDs in the new figure."""
    aliases = {}
    for key, kind, obj, parent, _ in records:
        if kind == "axes" and obj in related:
            aliases[key] = re.sub(r"^ax\d+", f"ax{related.index(obj)}", key)
        elif kind == "colorbar" and obj.ax in scales:
            aliases[key] = re.sub(r"^cb\d+", f"cb{scales.index(obj.ax)}", key)
        elif parent in aliases:
            aliases[key] = key.replace(parent + ":", aliases[parent] + ":", 1)
    return aliases


def _floating_label(fig, text, crop):
    from .artists import _text_props

    x, y = fig.transFigure.inverted().transform(
        text.get_transform().transform(text.get_unitless_position())
    )
    return {
        **_text_props(text),
        "kind": "note",
        "dx": 0,
        "dy": 0,
        "x": float((x - crop.x0) / crop.width),
        "y": float((crop.y1 - y) / crop.height),
        "zorder": float(text.get_zorder()),
    }


def _route_figure_items(records, axes, groups, renderer, kind):
    """Keep hand-drawn keys and shared figure legends in exactly one source."""
    owners = {key: i for i, group in enumerate(groups) for key in group["ids"]}
    routed = [[] for _ in groups]
    for key, item_kind, obj, parent, _ in records:
        if parent != "fig" or item_kind != kind or key.startswith("new:"):
            continue
        box = obj.get_window_extent(renderer)
        x, y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2

        def distance(axis_id):
            rect = axes[axis_id].bbox
            return max(rect.x0 - x, x - rect.x1, 0)**2 + max(rect.y0 - y, y - rect.y1, 0)**2

        candidates = owners if kind == "legend" else axes
        if not candidates:
            continue
        owner = min(candidates, key=distance)
        if owner in owners:
            routed[owners[owner]].append((key, obj, box))
    return routed


def split(engine, doc, plan, *, notebook=False):
    from matplotlib.transforms import Bbox
    from PIL import Image

    from . import artists
    from .artist_runtime import _axes
    from .transport import capture

    # The first, unedited fixed 2D frame already has the native positions,
    # ticks and transforms at the requested DPI. Keep it read-only. Title
    # detachment, routed layers, colorbar detachment and edited layouts still
    # require the independent, disposable copy below.
    screen = engine._screen
    reuse = (
        screen is not None
        and screen.fig is engine._retained
        and screen.fig.get_layout_engine() is None
        and screen.edits == engine._cache[0] == doc["edits"] == {}
        and not plan.get("detached")
        and not plan.get("excludedLayers")
        and not any(g.get("layers") for g in plan["groups"])
        and all(
            ax.name == "rectilinear" and not ax.child_axes and not hasattr(ax, "_colorbar")
            for ax in screen.fig.axes
        )
    )
    fig = screen.fig if reuse else engine._restore()
    if getattr(fig, "_pyfigedit_panels", None):
        raise ValueError("Open a source figure to split its axes.")
    # Measure native layout after applying the user's page and panel positions.
    positions = {
        key: {k: v for k, v in props.items() if k in ("x", "y", "w", "h", "width", "height")}
        for key, props in doc["edits"].items()
        if not key.startswith("new:")
    }
    records = list(screen.records.values()) if reuse else artists._index_records(fig)
    editable = {key for key, kind, *_ in records if kind in ("figure", "axes", "colorbar")}
    moves = {key: p for key, p in positions.items() if key in editable and p}
    if moves:
        issues = artists.apply_edits(fig, moves)
        if issues:
            raise ValueError(issues[0])
    if not reuse:
        engine._set_resolution(fig, engine._cache[1])
        fig.draw_without_rendering()
    axes = {key: ax for key, kind, ax, parent, _ in records if kind == "axes" and parent == "fig"}
    kinds = ("line", "scatter", "bar", "image", "patch", "legend", "text", "annotation")
    layers = {
        k: (o, parent) for k, kind, o, parent, _ in records if parent in axes and kind in kinds
    }
    routing = {key: i for i, g in enumerate(plan["groups"]) for key in g.get("layers", [])}
    routing.update({key: -1 for key in plan.get("excludedLayers", [])})
    if set(routing) - layers.keys():
        raise ValueError("Choose an object in the current axes.")
    if len(axes) < 2 and not routing:
        raise ValueError("Split requires two or more main axes.")
    scales_by_id = {key: obj.ax for key, kind, obj, _, _ in records if kind == "colorbar"}
    requested = [k for g in plan["groups"] for k in g.get("scales", [])]
    if set(requested) - scales_by_id.keys() or len(requested) != len(set(requested)):
        raise ValueError("Assign each colorbar to one tab.")
    detached = set(plan.get("detached", []))
    titles = {k: o for k, t, o, parent, _ in records if t == "title" and parent in axes}
    if detached - titles.keys():
        raise ValueError("Select a title from the current figure.")
    for key in detached:
        titles[key].set_text("")
    ids = [k for group in plan["groups"] for k in group["ids"]]
    if (not ids and not routing) or set(ids) - axes.keys():
        raise ValueError("Select top-level axes in the current source.")
    current = engine._frame
    current_records = records if reuse else artists._index_records(current)
    objects = {k: obj for k, _, obj, _, _ in current_records}
    floating = {
        key: obj
        for key, kind, obj, parent, _ in current_records
        if (parent == "fig" and kind in ("text", "note")) or key in detached
    }
    text_ids = plan["pageTexts"] + [k for g in plan["groups"] for k in g["texts"]]
    if set(text_ids) - floating.keys() or len(set(text_ids)) != len(text_ids):
        raise ValueError("Assign each floating title to one destination.")
    renderer = fig.canvas.get_renderer()
    symbols = _route_figure_items(records, axes, plan["groups"], renderer, "line")
    legends = _route_figure_items(records, axes, plan["groups"], renderer, "legend")
    native = set(_axes(fig))
    tight_boxes = {}
    nodes = {n["id"]: n for n in engine._nodes}
    # Keep measurement lines, caps and uncertainty intervals together.
    series_routes = {}
    for k, dest in routing.items():
        series = nodes[k].get("errorSeries")
        if series and series_routes.setdefault(series, dest) != dest:
            raise ValueError("Choose the measurement and its error bars together.")
    if series_routes:
        for other in layers:
            series = nodes[other].get("errorSeries")
            if series in series_routes:
                routing[other] = series_routes[series]
    page = {
        f"new:title-{i}": _floating_label(current, floating[k], Bbox.unit())
        for i, k in enumerate(plan["pageTexts"])
    }
    page_labels = {f"new:title-{i}": key for i, key in enumerate(plan["pageTexts"])}
    if page or plan.get("linked"):
        page["fig"] = {k: nodes["fig"]["props"][k] for k in ("width", "height")}
        if plan.get("linked"):
            page["fig"]["facecolor"] = nodes["fig"]["props"]["facecolor"]
    info = []
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_STORED) as z:
        for i, group in enumerate(plan["groups"]):
            owned = set(group["ids"])
            context = {layers[k][1] for k, d in routing.items() if d == i} - owned
            selected_ids = owned | context
            chosen = [k for k in axes if k in selected_ids]
            omit = {
                k
                for k, (_, parent) in layers.items()
                if parent in selected_ids and routing.get(k, i if parent in owned else -1) != i
            }
            hidden_objects = {layers[k][0] for k in omit}
            selected = [axes[k] for k in chosen]
            related = list(selected)
            for owner in related:
                related.extend(c for c in owner.child_axes if c in native and c not in related)
            scales = [
                a
                for a in fig.axes
                if hasattr(a, "_colorbar")
                and getattr(a._colorbar.mappable, "axes", None) in related
            ]
            if plan.get("routeBars"):
                scales = [a for key, a in scales_by_id.items() if key in group["scales"]]
            decorations = symbols[i] + legends[i]
            bounds = [box for _, _, box in decorations]
            for a in related + scales:
                bounds.append(a.bbox)
                if a not in tight_boxes:
                    tight_boxes[a] = a.get_tightbbox(renderer)
                tight = tight_boxes[a]
                if tight is not None:
                    bounds.append(tight)
            bounds.extend(
                floating[k].get_window_extent(current.canvas.get_renderer())
                for k in group["texts"]
                if floating[k].get_visible()
            )
            crop = (
                Bbox.union(bounds).padded(fig.dpi * 0.075).transformed(fig.transFigure.inverted())
            )
            if not (0 < crop.width <= 10 and 0 < crop.height <= 10):
                raise ValueError("Check off-page labels before splitting.")
            aliases = _members(records, related, scales)
            anchors = {}
            for j, (key, _, _) in enumerate(symbols[i]):
                aliases[key] = f"fig:line{j}" if key.startswith("fig:line") else key
            for j, (key, _, _) in enumerate(legends[i]):
                aliases[key] = f"fig:legend{j}" if key.startswith("fig:legend") else key
            for key, _, box in decorations:
                anchors[key] = [(box.x0 + box.x1) / (2 * fig.bbox.width),
                                1 - (box.y0 + box.y1) / (2 * fig.bbox.height)]
            for key in omit:
                aliases.pop(key, None)
            if omit:
                # Anonymous series are numbered by kind within each replayed axes.
                counts = {}
                by_object = {id(obj): k for k, (obj, _) in layers.items()}
                for structural, kind, obj, parent, _ in artists._records(fig):
                    key = by_object.get(id(obj))
                    suffix = re.search(r":([a-z]+)(\d+)$", structural)
                    if not suffix or key not in aliases:
                        continue
                    slot = parent, suffix[1]
                    at = counts.get(slot, 0)
                    counts[slot] = at + 1
                    if not key.startswith("gid:") or "/" in key:
                        aliases[key] = re.sub(r"\d+$", str(at), aliases[key])
            for key in detached:
                aliases.pop(key, None)
            labels = {}
            for j, label_id in enumerate(group["texts"]):
                alias = f"new:split-title-{j}"
                while alias in doc["edits"]:
                    alias += "_"
                aliases[label_id] = alias
                labels[alias] = _floating_label(current, floating[label_id], crop)
            layout = _remap(doc, aliases, crop, context)
            layout["edits"].update(labels)
            if notebook and "facecolor" in doc["edits"].get("fig", {}):
                layout["edits"]["fig"] = {"facecolor": doc["edits"]["fig"]["facecolor"]}
            digest = hashlib.sha256(
                "".join(
                    sorted(engine._coordinates[k] for k in aliases if k in engine._coordinates)
                ).encode("ascii")
            ).hexdigest()
            unset = []
            for cax in scales_by_id.values():
                cb = cax._colorbar
                if cax not in scales and getattr(cb.mappable, "colorbar", None) is cb:
                    unset.append(cb)
                    cb.mappable.colorbar = None
            try:
                pair = capture(
                    fig,
                    # The canvas DPI was adjusted to a pixel width for measuring
                    # this crop. The saved renderer must use the source figure DPI.
                    output_dpi=engine.dpi,
                    edits=layout["edits"] if notebook else None,
                    preserve_ids=True,
                    transient=True,
                    # Linked groups can overlap. Emit a transparent background
                    # in the child code without touching the live figure patch.
                    transparent=bool(plan.get("linked")),
                    panel_view=(selected, crop, scales, hidden_objects, {axes[k] for k in context},
                                [line for _, line, _ in symbols[i]],
                                [legend for _, legend, _ in legends[i]]),
                )
            finally:
                for cb in unset:
                    cb.mappable.colorbar = cb
            z.writestr(f"{i}.zip", pair)
            if notebook:
                # The notebook displays a fresh replay of each exported function.
                # No tabs, preview rasters or changes to the displayed frame are needed.
                info.append({"digest": digest, "views": group["views"]})
                if output.tell() > MAX_BYTES:
                    raise ValueError("The panel data exceeds the notebook size limit.")
                continue
            # Build a thumbnail with only this group's visible objects. Never
            # show an excluded neighbour between two non-adjacent axes.
            from matplotlib.backends.backend_agg import RendererAgg

            width, height = current.canvas.get_width_height()
            thumb = RendererAgg(width, height, current.dpi)
            if plan.get("linked"):
                thumb.clear()
            else:
                current.patch.draw(thumb)
            items = [objects[k] for k in chosen + group["texts"] if k not in context]
            items.extend(objects[k] for k, _, _ in decorations)
            for k, d in routing.items():
                if d == i and layers[k][1] in context:
                    obj = objects[k]
                    items.extend(obj.patches if hasattr(obj, "patches") else [obj])
            items.extend(
                objects[k].ax
                for k, kind, obj, _, _ in records
                if kind == "colorbar" and obj.ax in scales
            )
            for item in sorted(items, key=lambda a: a.get_zorder()):
                hidden = [
                    floating[k]
                    for k in detached
                    if floating[k].axes is item and floating[k].get_visible()
                ]
                for k in omit:
                    obj = objects[k]
                    for artist in getattr(obj, "patches", [obj]):
                        if artist.axes is item and artist.get_visible():
                            hidden.append(artist)
                if hidden:
                    try:
                        for title in hidden:
                            title.set_visible(False)
                        item.draw(thumb)
                    finally:
                        for title in hidden:
                            title.set_visible(True)
                elif engine._screen and engine._screen.fig is current:
                    engine._screen.draw_static(item, thumb)
                else:
                    item.draw(thumb)
            canvas = Image.frombuffer(
                "RGBA", (width, height), thumb.buffer_rgba(), "raw", "RGBA", 0, 1
            )
            # Bound off-page preview allocation independently of paper dimensions.
            rect = (
                max(-width, round(width * crop.x0)),
                max(-height, round(height * (1 - crop.y1))),
                min(width * 2, round(width * crop.x1)),
                min(height * 2, round(height * (1 - crop.y0))),
            )
            if rect[2] > rect[0] and rect[3] > rect[1]:
                preview = canvas.crop(rect)
                preview.thumbnail((1000, 780) if plan.get("linked") else (500, 360))
                buf = io.BytesIO()
                preview.save(buf, format="PNG")
                z.writestr(f"{i}.png", buf.getvalue())
            label = group["name"] or nodes[chosen[0]]["name"]
            info.append(
                {
                    "name": str(label)[:100],
                    "bounds": [float(v) for v in (crop.x0, 1 - crop.y1, crop.width, crop.height)],
                    "aliases": aliases,
                    "symbols": anchors,
                    "boxes": {
                        key: [nodes[key]["props"][prop] for prop in ("x", "y", "w", "h")]
                        for key in aliases
                        if key in nodes
                        and key not in context
                        and nodes[key]["kind"] in ("axes", "colorbar")
                        and nodes[key]["parent"] == "fig"
                    },
                    "labels": {aliases[k]: k for k in group["texts"]},
                    "layout": layout,
                    "digest": digest,
                    "native3D": sum(a.name == "3d" for a in related),
                }
            )
            if output.tell() > MAX_BYTES:
                raise ValueError("Split fewer axes at once to stay within the project size limit.")
        z.writestr(
            "info.json",
            json.dumps({"groups": info, "page": page, "labels": page_labels}, allow_nan=False),
        )
    return output.getvalue()


def merge_changes(before, after):
    """Remember just the fields written by this merge, including removals."""
    changes = {}
    for key in before.keys() | after.keys():
        a, b = before.get(key, {}), after.get(key, {})
        fields = {k for k in a.keys() | b.keys() if k not in a or k not in b or a[k] != b[k]}
        if fields:
            changes[key] = [{k: row[k] for k in fields if k in row} for row in (a, b)]
    return changes


def merge_metadata(doc):
    """Index layer metadata by object, so a merge only owns the entries it changed."""
    return {
        "locked": dict.fromkeys(doc["locked"], True),
        "groups": {g["id"]: g for g in doc["groups"]},
        "names": doc["names"],
    }


def _revert_fields(current_state, previous):
    if not previous:
        return current_state
    edits = current_state.copy()
    missing = object()
    for key, (before, applied) in previous.items():
        current = edits.get(key, {}).copy()
        for k in before.keys() | applied.keys():
            if current.get(k, missing) != applied.get(k, missing):
                continue  # The original was edited independently after the last merge.
            if k in before:
                current[k] = before[k]
            else:
                current.pop(k, None)
        if current:
            edits[key] = current
        else:
            edits.pop(key, None)
    return edits


def merge_origin(original, previous, metadata=None):
    """Undo a previous split contribution without undoing unrelated original edits."""
    result = {**original, "edits": _revert_fields(original["edits"], previous)}
    if metadata:
        fields = _revert_fields(merge_metadata(original), metadata)
        result.update(
            names=fields.get("names", {}),
            locked=sorted(fields.get("locked", {})),
            groups=list(fields.get("groups", {}).values()),
        )
    return result


def merge_layout(original, page, sources, plan):
    """Map independent tab edits to their original artists, in page coordinates."""
    from copy import deepcopy

    result = deepcopy({k: original[k] for k in ("edits", "names", "locked", "groups")})
    edits = result["edits"]
    groups = {g["id"]: g for g in result["groups"]}
    locked = set(result["locked"])
    placements = {}
    for item in page["edits"].values():
        if item.get("kind") != "panel":
            continue
        tab = item["sourceTab"]
        if tab not in sources or tab in placements:
            raise ValueError(
                "Merge needs one placement per split source. Use Function + DB for repeated or added panels."
            )
        placements[tab] = item

    def apply_part(doc, base, reverse, labels, original_box, target, boxes, is_page=False):
        # Compare the split baseline in the same units and precision as the
        # saved page. Converting inches to mm alone must not count as a resize.
        baseline = clean_edits(base["edits"], for_storage=True)
        # Use absolute coordinates to avoid accumulating offsets on a second merge.
        ox, oy, ow, oh = original_box
        x, y, w, h = target
        moved = any(abs(a - b) > 1e-10 for a, b in zip(original_box, target))
        if not is_page and any(
            k in doc["edits"].get("fig", {}) for k in ("width", "height", "facecolor")
        ):
            raise ValueError("Change the size and background on the layout page before merging.")
        for alias, source in labels.items():
            start = baseline[alias]
            patch = doc["edits"].get(alias)
            if patch == start and not moved:
                continue
            if patch is None:
                edits.setdefault(source, {})["visible"] = False
                continue
            style = edits.setdefault(source, {})
            for k in (
                "text",
                "size",
                "color",
                "family",
                "mathfamily",
                "weight",
                "style",
                "rotation",
                "ha",
                "va",
                "alpha",
                "visible",
            ):
                if patch.get(k) != start.get(k) and k in patch:
                    style[k] = patch[k]
            old = plan["labelOffsets"].get(source, [0, 0])
            for i, (dim, offset, a, b, span, original_span) in enumerate(
                (("x", "dx", x, ox, w, ow), ("y", "dy", y, oy, h, oh))
            ):
                shift = (
                    a
                    + span * (patch[dim] + patch.get(offset, 0))
                    - (b + original_span * start[dim])
                )
                if abs(shift) > 1e-10 or offset in style:
                    style[offset] = old[i] + shift
            if not style:
                edits.pop(source, None)

        for alias in baseline.keys() | doc["edits"].keys():
            if alias in labels or (not is_page and alias == "fig"):
                continue
            before = baseline.get(alias, {})
            now = doc["edits"].get(alias, {})
            if now.get("kind", before.get("kind")) == "panel":
                continue
            if alias not in reverse and alias != "fig" and not alias.startswith("new:"):
                raise ValueError(
                    "The source contents have changed. Re-split the original to map its new objects."
                )
            key = reverse.get(alias, alias)
            if not now and alias.startswith("new:"):
                edits.pop(key, None)
                continue
            changed = {k for k in before.keys() | now.keys() if before.get(k) != now.get(k)}
            if moved:
                changed |= now.keys() & {"dx", "dy"}
            if not changed and not (moved and alias.startswith("new:")):
                continue
            p = edits.setdefault(key, {})
            for field in changed:
                if field not in now:
                    p.pop(field, None)
                    continue
                value = now[field]
                if field in ("panel", "legendSource", "sampleSource"):
                    value = reverse.get(value, value)
                if field in ("dx", "dy"):
                    value *= w if field == "dx" else h
                p[field] = value
            if alias.startswith("new:") and not now.get("panel") and not is_page:
                for prop, origin, span in (("x", x, w), ("y", y, h), ("w", 0, w), ("h", 0, h)):
                    if prop in now:
                        p[prop] = origin + now[prop] * span
            if not p:
                edits.pop(key, None)

        forward = {v: k for k, v in reverse.items()}
        for key, bounds in boxes.items():
            patch = doc["edits"].get(forward[key], {})
            if not moved and not patch.keys() & {"x", "y", "w", "h"}:
                continue
            a, b, c, d = bounds
            p = edits.setdefault(key, {})
            p.update(
                x=x + w * patch.get("x", (a - ox) / ow),
                y=y + h * patch.get("y", (b - oy) / oh),
                w=w * patch.get("w", c / ow),
                h=h * patch.get("h", d / oh),
            )

        if not is_page:
            for k in base.get("names", {}).keys() | doc["names"].keys():
                if k in doc["names"]:
                    result["names"][reverse.get(k, k)] = doc["names"][k]
                else:
                    result["names"].pop(reverse.get(k, k), None)
            old_locks = set(base.get("locked", []))
            now_locks = set(doc["locked"])
            locked.difference_update(reverse.get(k, k) for k in old_locks - now_locks)
            locked.update(reverse.get(k, k) for k in now_locks - old_locks)
            for g in base.get("groups", []):
                groups.pop(reverse.get(g["id"], g["id"]), None)
            for g in doc["groups"]:
                gid = reverse.get(g["id"], g["id"])
                groups[gid] = {
                    **g,
                    "id": gid,
                    "children": [reverse.get(k, k) for k in g["children"]],
                }

    for tab, row in zip(plan["sources"], plan["pieces"], strict=True):
        place = placements.get(tab)
        bounds = row["bounds"]
        target = [place[k] for k in ("x", "y", "w", "h")] if place else bounds
        reverse = {v: k for k, v in row["aliases"].items()}
        apply_part(
            sources[tab], row["layout"], reverse, row["labels"], bounds, target, row["boxes"]
        )
        if target != bounds:
            for key, (cx, cy) in row.get("symbols", {}).items():
                p = edits.setdefault(key, {})
                for dim, name, center in ((0, "dx", cx), (1, "dy", cy)):
                    delta = (center - bounds[dim]) * target[dim+2] / bounds[dim+2]
                    p[name] = p.get(name, 0) + target[dim] + delta - center
        if (place and not place.get("visible", True)) or (not place and plan["linked"]):
            for k in set(row["boxes"]) | set(row["labels"].values()) | set(row.get("symbols", {})):
                edits.setdefault(k, {})["visible"] = False
    unit = [0, 0, 1, 1]
    apply_part(page, {"edits": plan["pageEdits"]}, {}, plan["labels"], unit, unit, {}, True)
    result["groups"] = list(groups.values())
    result["locked"] = sorted(locked)
    return result
