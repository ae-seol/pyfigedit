"""PyFigEdit public API. Importing this module does not choose a Matplotlib backend."""

__version__ = "0.4.14"


def load_results(database="results.sqlite"):
    """Read the final numeric arrays as results[panel][series][field]."""
    import json
    import sqlite3
    from contextlib import closing
    from io import BytesIO
    from pathlib import Path

    import numpy as np

    results = {}
    uri = Path(database).expanduser().resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        rows = db.execute(
            "SELECT panel, series, field, data, mask, dtype, shape FROM results "
            "ORDER BY panel, series, field"
        )
        for panel, series, field, data, mask, dtype, shape in rows:
            array = np.load(BytesIO(data), allow_pickle=False)
            if str(array.dtype) != dtype or list(array.shape) != json.loads(shape):
                raise ValueError(f"Invalid array metadata for {panel}/{series}/{field}")
            if mask is not None:
                mask = np.load(BytesIO(mask), allow_pickle=False)
                if mask.dtype != bool or mask.shape != array.shape:
                    raise ValueError(f"Invalid mask for {panel}/{series}/{field}")
                array = np.ma.array(array, mask=mask)
            results.setdefault(panel, {}).setdefault(series, {})[field] = array
    return results


def save_results(path, panels):
    """Write final arrays from one or more sources to a new results database."""
    from .transport import save_results as save

    return save(path, panels)


def from_spatial_data(**options):
    """Build editable 3D axes from pre-projection trajectories and vector fields."""
    from .native3d import from_spatial_data as build

    return build(**options)


def from_plotly_3d(figure):
    """Convert static Plotly 3D trace data to editable Matplotlib objects."""
    from .native3d import from_plotly_3d as convert

    return convert(figure)


def vector_field(ax, origins, vectors, **options):
    """Create a native quiver with portable origins and vector components."""
    from .native3d import vector_field as draw

    return draw(ax, origins, vectors, **options)


def edit(source=None, /, *args, **options):
    """Start a local editor for a plotting callable, Figure, .py path or source text.

    Use options data, arguments, files, layout, entry, cwd, port, open_browser and block.
    Positional arguments are bound to the plotting function by name. The editor
    never writes to your plotting function or modifies your original Figure.
    """
    from .app import edit as launch

    if hasattr(source, "to_plotly_json") or (isinstance(source, dict) and "data" in source):
        source = from_plotly_3d(source)
    return launch(source, *args, **options)


def bind_data(fig, data):
    """Verify panel.series links, XY arrays and units against structured final results."""
    from .integrity import bind_data as check

    return check(fig, data)


def assemble(sources, *, out, **options):
    """Create an editable page from a list of Figures or reviewed project files."""
    from .assembly import assemble as collect

    return collect(sources, out=out, **options)


def freeze(source, /, *args, out, **options):
    """Capture a trusted function, Figure, script or selected Python notebook cells as a renderer and data."""
    from .transport import freeze as convert

    return convert(source, *args, out=out, **options)


def apply_layout(fig, project):
    """Apply settings from a layout, project dictionary or saved JSON to a new figure."""
    import json
    import warnings
    from pathlib import Path

    from .preferences import register_fonts

    register_fonts()
    from .artists import apply_edits
    from .identity import checked_edits
    from .integrity import DenseLineData, coordinates, verify_coordinates

    if isinstance(project, (str, Path)):
        project = json.loads(Path(project).read_text(encoding="utf-8-sig"))
    edits, stale = checked_edits(fig, project)
    # A common generated layout only changes the canvas background. There
    # is no need to resolve twenty thousand artist keys to find the figure.
    # Still compare every coordinate byte on either side of the setter.
    canvas_only = (
        type(edits) is dict and edits.keys() == {"fig"}
        and type(edits["fig"]) is dict and edits["fig"].keys() == {"facecolor"}
        and not fig.lines and not fig.artists
    )
    dense = None
    if canvas_only:
        dense = DenseLineData.capture(fig, {"checked": sum(len(ax.lines) for ax in fig.axes)})
    if dense is None:
        before = coordinates(fig)
    if stale:
        warnings.warn(
            "Skipped changed units, ambiguous series, or missing targets: " + ", ".join(stale),
            stacklevel=2,
        )
    for warning in apply_edits(fig, edits, mapping={"fig": fig} if dense else None):
        warnings.warn(warning, stacklevel=2)
    if dense:
        if not dense.matches(fig):
            raise ValueError("Plot values changed. Edit canceled.")
    else:
        verify_coordinates(fig, before)
    return fig
