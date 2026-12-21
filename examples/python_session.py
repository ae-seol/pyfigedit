"""Run with python examples/python_session.py from an installed package or a checkout.

A normal Python script waits for File > Quit. In a notebook simply call
session = edit(plot_response, time, signal) and keep using the kernel.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pyfigedit import edit


def plot_response(time, signal, *, unit="mV"):
    """One Python builder, called only on Run. Arrays stay outside its source."""
    fig, ax = plt.subplots(figsize=(5.8, 3.55), layout="constrained")
    ax.set_gid("response")
    ax.plot(time, signal, color="#1863a1", linewidth=1.4, gid="trace", label="Response")
    ax.axhline(0, color="#929eab", lw=0.7, ls="--", gid="reference")
    ax.set(xlabel="Time (ms)", ylabel=f"Voltage ({unit})")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    return fig


def main():
    time = np.linspace(0, 12, 900)
    signal = np.exp(-time / 3.8) * np.sin(2.6 * time)
    session = edit(plot_response, time, signal, block=True)
    if session.edits:
        print("Edited function, ready to copy")
        print(session.get_code("function"))
        # A new run can reuse the JSON-compatible session.layout dictionary.
        # For a fresh plot use session.apply_to(plot_response(time,signal)).


if __name__ == "__main__":
    main()
