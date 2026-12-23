"""Structural identity checks on recompile and on applying saved layouts."""

from __future__ import annotations

from collections import Counter

from .artists import _index_records


def anchors(fig, *, records=None):
    from .artist_runtime import _line_identity, _units

    if records is None:
        records = _index_records(fig)
    by_id = {key: (kind, obj, name) for key, kind, obj, parent, name in records}
    # Count all native siblings, including those with explicit gids. Looking
    # up ax.lines for each anonymous trace is quadratic on dense figures.
    sizes, labels = Counter(), Counter()
    for _, kind, obj, parent, _ in records:
        if kind == "line":
            sizes[parent] += 1
            labels[parent, str(obj.get_label())] += 1
    result = {}
    for key, kind, obj, parent, name in records:
        descriptor = [kind, str(name)]
        if parent and parent in by_id and by_id[parent][0] == "axes":
            owner = by_id[parent][1]
            # A named axes without a gid needs a lineage check as well.
            if owner.get_label():
                descriptor.append(str(owner.get_label()))
        if kind == "axes":
            units = _units(obj)
            if any(units):
                descriptor += [""] * (3 - len(descriptor)) + list(units)
        elif kind == "line" and not explicit(key):
            signature = _line_identity(obj, (sizes[parent], labels[parent, str(obj.get_label())]))
            if signature:
                descriptor += [""] * (3 - len(descriptor)) + ["series", signature]
        elif (
            kind in {"line", "scatter", "image", "patch"}
            and explicit(key)
            and parent.startswith("gid:")
        ):
            descriptor += [""] * (3 - len(descriptor)) + ["parent", parent]
        result[key] = descriptor
    return result


def explicit(key):
    return key.startswith("gid:") and "/" not in key


def stale_ids(previous, current, ids):
    """An artist's own gid survives relabeling, unlike an indexed descendant."""
    named = {"line", "scatter", "image", "patch", "bar", "axes", "text", "annotation"}
    stale = []
    for key in ids:
        if key.startswith("new:"):
            continue
        old = previous.get(key)
        now = current.get(key)
        if not now or (
            old
            and (
                old[0] != now[0]
                or (len(old) == 5 and old[3:] != now[3:])
                or (len(now) == 5 and len(old) != 5 and now[0] == "line" and now[3] == "series")
                or (
                    not explicit(key)
                    and ((old[1] != now[1] and now[0] in named) or old[2:] != now[2:])
                )
            )
        ):
            stale.append(key)
    return stale


def stale_placements(edits, stale, current):
    """An attached annotation cannot outlive the axes that owns it."""
    skipped = set(stale)
    known = {key for key, record in current.items() if record[0] in {"axes", "inset"}}
    known.update(
        key
        for key, p in edits.items()
        if key.startswith("new:") and p.get("kind") in {"inset", "panel"}
    )
    removed = []
    # A generated inset itself can own guides or annotations. The file order
    # of the edits need not match the nesting order.
    while True:
        before = len(skipped)
        for key, p in edits.items():
            if not key.startswith("new:") or key in skipped:
                continue
            owner = p.get("panel")
            legend = p.get("legendSource")
            missing_legend = legend is not None and (
                not isinstance(legend, str)
                or legend in skipped
                or legend not in current
                or current[legend][0] != "legend"
            )
            if missing_legend or ("kind" not in p and key not in current) or (
                "panel" in p
                and (not isinstance(owner, str) or owner not in known or owner in skipped)
            ):
                skipped.add(key)
                removed.append(key)
        if len(skipped) == before:
            return removed


def unit_changes(previous, current, targets):
    messages = []
    for key in targets:
        old = previous.get(key, [])
        new = current.get(key, [])
        if old and new and old[0] == new[0] == "axes" and old[3:] != new[3:]:
            before, after = (" / ".join(v[3:]) or "unspecified" for v in (old, new))
            messages.append(
                f"{key} units changed from {before} to {after}. Recheck limits and attached guides."
            )
    return messages


def checked_edits(fig, doc):
    edits = doc.get("edits", doc)
    previous = doc.get("anchors", {})
    if not previous:
        return edits, []
    current = anchors(fig)
    targets = set(edits)
    targets.update(p["panel"] for p in edits.values() if isinstance(p.get("panel"), str))
    stale = stale_ids(previous, current, sorted(targets))
    stale.extend(stale_placements(edits, stale, current))
    return {key: p for key, p in edits.items() if key not in stale}, stale


def portable_guard(expected, roots):
    """Check the targets before portable code writes any part of the layout.

    The portable form has no editor to rematch ambiguous series or ask the
    user. Leave the entire plot alone and warn if its identity has changed.
    Use the same short selectors as the setters; no data arrays are embedded.
    """
    import re

    from .artists import _selector

    statements = []
    checked = set()
    names = {
        "line": "Line",
        "image": "Image",
        "mesh": "Heatmap",
        "bar": "Bars",
        "scatter": "Scatter",
        "patch": "Patch",
        "collection": "Fill",
        "text": "Text",
    }

    def check(key, expr):
        if expr not in checked:
            checked.add(expr)
            statements.extend((f"        if {expr}:", f"            raise KeyError({key!r})"))

    def resolve(key):
        selector, helpers = _selector(key)
        roots.update(helpers)
        return selector

    for key, identity in expected.items():
        if key == "fig" or key.startswith("new:") or len(identity) < 2:
            continue
        kind, original = identity[:2]
        if len(identity) == 5:
            if kind == "axes":
                roots.add("_units")
                check(key, f"_units({resolve(key)}) != {tuple(identity[3:])!r}")
            elif identity[3] == "series":
                roots.add("_line_identity")
                check(key, f"_line_identity({resolve(key)}) != {identity[4]!r}")
            elif identity[3] == "parent":
                check(key, f"{resolve(key)}.axes is not {resolve(identity[4])}")
        if explicit(key):
            roots.add("_kind")
            normalized = "text" if kind in ("title", "xlabel", "ylabel", "zlabel", "annotation") else kind
            check(key, f"_kind({resolve(key)}) != {normalized!r}")
            continue
        root, _, leaf = key.partition("/" if key.startswith("gid:") else ":")
        if leaf and root != "fig" and (root.startswith("ax") or len(identity) > 2):
            parent = identity[2] if len(identity) > 2 else ""
            check(root, f"str({resolve(root)}.get_label() or '') != {parent!r}")
        if kind == "axes" and root.startswith("ax"):
            fallback = f"Axes {int(root[2:]) + 1}"
            check(key, f"str({resolve(key)}.get_label() or {fallback!r}) != {original!r}")
        match = re.fullmatch(r"([a-z]+)(\d+)", leaf)
        if not match or match[1] not in names:
            continue
        fallback = f"{names[match[1]]} {int(match[2]) + 1}"
        obj = resolve(key)
        if match[1] == "text":
            check(key, f"str({obj}.get_text() or {fallback!r}) != {original!r}")
        else:
            check(key, f"_series_name({obj}, {fallback!r}) != {original!r}")
    if not statements:
        return []
    lines = ["    import warnings"]
    if any("_series_name(" in statement for statement in statements):
        lines += [
            "    def _series_name(item, fallback):",
            "        label = str(item.get_label())",
            "        return label if label and not label.startswith('_') else fallback",
        ]
    return lines + [
        "    try:",
        *statements,
        "    except (IndexError, KeyError, TypeError, AttributeError, ValueError) as changed:",
        "        warnings.warn(f'Figure targets changed. Layout skipped ({changed}). Check panel labels or use unique gids.', stacklevel=2)",
        "        return fig",
    ]
