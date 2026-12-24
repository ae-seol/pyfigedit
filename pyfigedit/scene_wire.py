"""Lossless transport for long runs of independent marker series.

Only private workers and clients negotiating this representation see blocks.
Saved files and the default HTTP API always use ordinary scene nodes.
"""

from __future__ import annotations

import base64
from itertools import chain


class SceneNodes(list):
    """An immutable-frame node list with its transfer representation for the initial response."""


def pack_nodes(nodes):
    from .scene_arrays import MarkerNode

    if len(nodes) < 256:
        return nodes
    output, run = [], []
    template = None

    # A frame can have a different source palette or label for every row.
    # Only combine adjacent nodes identical in every field except these four.
    def flush():
        if len(run) < 24:
            output.extend(run)
        else:
            import numpy as np

            boxes = np.asarray([row["box"] for row in run], dtype="<f8")
            sizes = [len(row["paths"]) for row in run]
            points = np.fromiter(
                chain.from_iterable(p[0] for row in run for p in row["paths"]),
                dtype="<f8",
                count=2 * sum(sizes),
            )
            output.append(
                {
                    "markers": template,
                    "ids": [row["id"] for row in run],
                    "names": [row["name"] for row in run],
                    "sizes": sizes,
                    "data": base64.b64encode(boxes.tobytes() + points.tobytes()).decode(
                        "ascii"
                    ),
                }
            )
        run.clear()

    for row in nodes:
        if not isinstance(row, MarkerNode):
            if run:
                flush()
            output.append(row)
            continue
        shared = {
            k: v for k, v in row.items() if k not in ("id", "name", "box", "paths")
        }
        if run and (len(run) == 512 or shared != template):
            flush()
        template = shared
        run.append(row)
    if run:
        flush()
    if len(output) == len(nodes):
        return nodes
    return {"markerBlocks": output}


def unpack_nodes(wire):
    from .snapshot import defer_collection

    # A short-lived block can create hundreds of thousands of small Python
    # lists. Avoid scanning the other tabs once per collection generation.
    with defer_collection(True):
        return _expand_nodes(wire)


def _expand_nodes(wire):
    import numpy as np

    result = SceneNodes()
    result.wire = wire
    for block in wire["markerBlocks"]:
        if "markers" not in block:
            result.append(block)
            continue
        data = np.frombuffer(
            base64.b64decode(block["data"], validate=True), dtype="<f8"
        )
        sizes = block["sizes"]
        n = len(sizes)
        if n > 512 or any(type(v) is not int or not 0 <= v <= 64 for v in sizes):
            raise ValueError("Invalid marker count")
        if len(data) != n * 4 + 2 * sum(sizes):
            raise ValueError("Invalid marker data length")
        boxes = data[: 4 * n].reshape(-1, 4).tolist()
        points = data[4 * n :].reshape(-1, 1, 2).tolist()
        template = block["markers"]
        offset = 0
        for key, name, size, box in zip(
            block["ids"], block["names"], sizes, boxes, strict=True
        ):
            node = {
                **template,
                "id": key,
                "name": name,
                "box": box,
                "paths": points[offset : offset + size],
                "props": template["props"].copy(),
                "clipBox": template["clipBox"].copy(),
            }
            if "seriesLinks" in template:
                node["seriesLinks"] = template["seriesLinks"].copy()
            result.append(node)
            offset += size
    return result
