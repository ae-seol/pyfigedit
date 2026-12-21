"""Normalize the original synthetic fixtures once, before opening each example."""

from __future__ import annotations

import math
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import numpy as np

from .transport import save_results


def _series(which, folder):
    if which == "lorenz":
        # Integrate the Lorenz equations using fourth-order Runge-Kutta.
        def derivative(point):
            x, y, z = point
            return np.array((10 * (y - x), x * (28 - z) - y, x * y - (8 / 3) * z))

        path = np.empty((7201, 3))
        path[0] = (1.0, 1.0, 1.0)
        dt = 0.008
        for i in range(len(path) - 1):
            p = path[i]
            a = derivative(p)
            b = derivative(p + a * dt / 2)
            c = derivative(p + b * dt / 2)
            d = derivative(p + c * dt)
            path[i + 1] = p + dt * (a + 2 * b + 2 * c + d) / 6
        x, y, z = path[600:].T
        return {"flow": {"orbit": dict(x=x, y=y, z=z)}}
    if which == "contours":
        x, y = np.meshgrid(np.linspace(-3.3, 3.3, 121), np.linspace(-2.6, 2.6, 101))
        left = np.exp(-((x + 1.35) ** 2 / 1.1 + (y - 0.5) ** 2 / 1.75))
        right = 0.77 * np.exp(-((x - 1.28) ** 2 / 1.4 + (y + 0.36) ** 2 / 1.15))
        z = (left + right) / (left + right).max()
        return {"landscape": {"signal": {"x": x, "y": y, "values": z, "levels": np.linspace(0, 1, 13)}}}
    if which == "wave":
        x, y = np.meshgrid(*[np.linspace(-3, 3, 57)] * 2)
        r = np.hypot(x - 1.1, y)
        s = np.hypot(x + 1.1, y)
        z = np.cos(5 * r) / (1 + r) + np.cos(5 * s) / (1 + s)
        return {"field": {"wave": dict(x=x, y=y, z=z)}}
    if which == "panels":
        uri = (folder / "panels.sqlite").as_uri() + "?mode=ro"
        results = {"voltage": {}, "current": {}}
        with closing(sqlite3.connect(uri, uri=True)) as db:
            for panel, runs in results.items():
                for run in ("baseline", "treated"):
                    rows = db.execute(
                        "SELECT seconds, value, sigma FROM samples "
                        "WHERE panel = ? AND run = ? ORDER BY seconds",
                        (panel, run),
                    ).fetchall()
                    x, y, sigma = np.asarray(rows, dtype=float).T
                    runs[run] = dict(
                        x=x,
                        y=y,
                        sigma=sigma,
                        x_unit="s",
                        y_unit="mV" if panel == "voltage" else "µA",
                    )
        return results
    if which == "kinetics":
        data = np.genfromtxt(folder / "kinetics.csv", delimiter=",", names=True)
        return {
            "conversion": {
                key: dict(x=data["minutes"], y=data[key], x_unit="min", y_unit="%")
                for key in ("Control", "Sample")
            }
        }
    if which == "points":
        sample = np.random.default_rng(123)
        x = sample.normal(size=450)
        y = x * 1.8 + sample.normal(0, 0.85, x.shape)
        weight = np.exp(-0.15 * x**2 - 0.5 * (y - 1.8 * x) ** 2)
        return {"signal": {"points": dict(x=x, y=y, weight=weight, x_unit="mm", y_unit="mV")}}
    if which == "measurements":
        rows = []
        for k in range(241):
            x = k / 20
            dt = max(x - 1.5, 0)
            a = 1 - math.exp(-dt / 2.1) + 0.018 * math.sin(8.5 * x)
            b = 0.72 * (1 - math.exp(-dt / 3.7)) + 0.011 * math.cos(6.5 * x)
            rows.append((x, a, b, 0.03 + 0.025 * math.sin(x * 0.82) ** 2))
        t, a, b, sigma = np.asarray(rows).T
        return {
            "response": {
                key: dict(x=t, y=values, sigma=sigma, x_unit="s", y_unit="V")
                for key, values in (("a", a), ("b", b))
            }
        }
    with np.load(folder / f"{which}.npz", allow_pickle=False) as arrays:
        if which == "comparison":
            return {
                name: {"response": dict(values=arrays[name], x_unit="ps", y_unit="eV")}
                for name in ("panel_1", "panel_2")
            }
        if which == "grid":
            return {
                key: {
                    name: dict(
                        x=arrays["frequency"] if key in "ac" else np.arange(4),
                        y=y,
                        x_unit="Hz" if key in "ac" else "",
                    )
                    for name, y in zip(("A", "B"), arrays[key], strict=True)
                }
                for key in "abcd"
            }
        return {
            "spectra": {
                str(i): dict(
                    x=arrays["spectra_x"],
                    y=y,
                    x_unit="THz" if which == "spectrum" else "eV",
                    y_unit="a.u.",
                )
                for i, y in enumerate(arrays["spectra_y"], start=1)
            },
            "map": {"field": dict(values=arrays["field"], x_unit="µm", y_unit="µm")},
        }


def database(which, folder):
    if which != "panels" and (folder / f"{which}.sqlite").is_file():
        return (folder / f"{which}.sqlite").read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        return save_results(Path(tmp) / "results.sqlite", _series(which, folder)).read_bytes()
