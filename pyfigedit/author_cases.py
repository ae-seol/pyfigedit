"""Reviewed research scripts and their independently verified, frozen drawings."""

from __future__ import annotations

import hashlib
import io
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).with_name("papers")
KEYS = ("resonance", "lattice", "seaice", "merger", "erbium")
CATALOG_SHA256 = "4ac6931d2b95673af56156e5674238b806c6536f758f4ac9ca4d0082875e7c17"
CREDIT_FILE = "CREDIT.txt"


def digest(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=1)
def catalog():
    raw = (ROOT / "catalog.json").read_bytes()
    if digest(raw) != CATALOG_SHA256:
        raise ValueError("The paper catalog has changed. Restore its reviewed version.")
    rows = json.loads(raw)
    if tuple(r["id"] for r in rows) != KEYS:
        raise ValueError("Unexpected paper example list.")
    return {row["id"]: row for row in rows}


def entry(key):
    if key not in KEYS:
        raise ValueError("Unknown paper example.")
    return catalog()[key]


def archive(key, kind):
    row = entry(key)
    if kind not in ("original", "generated"):
        raise ValueError("Unknown paper download.")
    generated = kind == "generated"
    raw = (ROOT / (key + ("-generated" if generated else "") + ".zip")).read_bytes()
    if digest(raw) != row["generatedHash" if generated else "packageHash"]:
        raise ValueError("The example package differs from its verified copy.")
    return raw


def downloaded_original(raw):
    """Recognize only an exact, bundled original. Require review on file open."""
    if len(raw) > 1024**2:
        return None
    signature = digest(raw)
    for key, row in catalog().items():
        if signature == row["packageHash"]:
            doc, files = example("paper:" + key + ":original")
            return doc, files, {}
    return None


def contents(key):
    row = entry(key)
    with ZipFile(io.BytesIO(archive(key, "original"))) as z:
        # Do not extract paths from an archive. Only the reviewed inputs
        # enter the flat workspace. The adapter is separate from the author.
        source = z.read(row["sourcePath"] if key == "merger" else row["script"])
        inputs = {n: z.read(row["inputPaths"][n] if key == "merger" else n) for n in row["inputs"]}
        inputs[CREDIT_FILE] = z.read(CREDIT_FILE)
        if row["codeLicense"] == "MIT":
            inputs["LICENSE-MIT.txt"] = z.read("LICENSE-MIT.txt")
    if digest(source) != row["sha256"] or any(
        digest(inputs[n]) != row["inputHashes"][n] for n in row["inputs"]
    ):
        raise ValueError("Unverified paper inputs.")
    return source.decode("utf8"), inputs


def presentation(key):
    """Static text for the viewer. Reading an example never runs Python."""
    source, files = contents(key)
    with ZipFile(io.BytesIO(archive(key, "generated"))) as z:
        code = z.read("figure.py").decode("utf8")
    return dict(original=source, generated=code, notice=files[CREDIT_FILE].decode("utf8"))


def example(name):
    from .workspace import project

    _, key, stage = name.split(":")
    row = entry(key)
    if stage == "generated":
        from .documents import result_input

        doc, files, _ = result_input(archive(key, "generated"))
        doc["name"] = "Replay · " + row["label"]
        return doc, files
    if stage not in ("original", "edited"):
        raise ValueError("Unknown paper example view.")
    source, files = contents(key)
    edited = stage == "edited"
    title = ("Edited · " if edited else "Original · ") + row["label"]
    doc = dict(name=title, filename=row["script"], entry="", source=source)
    if edited:
        doc["edits"] = deepcopy(row["edits"])
        doc["history"] = {
            "undo": [{"name": title, "label": "Restyle " + row["label"], "edits": {}}],
            "redo": [],
        }
    return project(doc), files


def identify(doc, folder, files):
    """Recognize the complete reviewed input, never a filename or client flag."""
    if doc.get("cwd") or doc.get("entry") or doc.get("arguments"):
        return None
    staged = {file["name"] for file in files}
    if not doc["filename"].endswith(".py") or doc["filename"] not in {
        "DatPlot_pentacene_ISE.py",
        "plot_fig1.py",
        "fig11.py",
        "fig3.py",
        "Data_supp_resonances.py",
    }:
        return None
    source = doc["source"].replace("\r\n", "\n").encode("utf8")
    for key, row in catalog().items():
        if row["script"] != doc["filename"] or digest(source) != row["sourceLF"]:
            continue
        _, expected = contents(key)
        if set(row["inputs"]) <= staged <= set(expected) and all(
            (folder / n).stat().st_size == len(expected[n])
            and (folder / n).read_bytes() == expected[n]
            for n in staged
        ):
            return key
    return None


def notice(key):
    return contents(key)[1][CREDIT_FILE].decode("utf8")


def source_row(key):
    row = entry(key)
    return row["dataAuthors"], "https://doi.org/" + row["dataDOI"], row["dataTerms"], notice(key)
