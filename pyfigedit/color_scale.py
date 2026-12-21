"""Portable scalar-color summaries and normalization edits.

These helpers can be embedded in independent figure functions. No helper
assigns a mappable's data or mask.
"""

from .range_math import _guard_tick_density


def _color_mode(norm):
    from matplotlib.colors import LogNorm, Normalize, SymLogNorm, TwoSlopeNorm

    return {
        Normalize: "linear",
        LogNorm: "log",
        TwoSlopeNorm: "twoslope",
        SymLogNorm: "symlog",
    }.get(type(norm), "custom")


def _color_eligibility(obj):
    import numpy as np
    from matplotlib.image import AxesImage

    mode = _color_mode(obj.norm)
    if mode == "custom":
        return (
            False,
            "Boundary and custom normalizations retain their authored calibration; only the colormap can be changed",
        )
    array = obj.get_array()
    if array is None:
        return False, "No scalar array is attached to this color scale"
    if isinstance(obj, AxesImage) and array.ndim == 3:
        return (
            False,
            "RGB/RGBA images contain literal colors and have no editable scalar normalization",
        )
    if not np.issubdtype(array.dtype, np.number) and not np.issubdtype(array.dtype, np.bool_):
        return False, "Color normalization requires a real numeric scalar array"
    if np.issubdtype(array.dtype, np.complexfloating):
        return False, "Complex-valued color arrays require an authored normalization"
    return True, ""


def _color_info(obj):
    import numpy as np

    mode = _color_mode(obj.norm)
    eligible, reason = _color_eligibility(obj)
    info = {
        "norm": mode,
        "min": None,
        "max": None,
        "positiveMin": None,
        "nonpositive": 0,
        "count": 0,
        "eligible": eligible,
    }
    if mode == "twoslope":
        info["vcenter"] = float(obj.norm.vcenter)
    if mode == "symlog":
        info["linthresh"] = float(obj.norm.linthresh)
        info["base"] = float(obj.norm._scale.base)
        info["linscale"] = float(obj.norm._scale.linscale)
    if not eligible:
        info["reason"] = reason
        return info
    array = np.ma.asarray(obj.get_array())
    data = np.ma.getdata(array)
    valid = np.isfinite(data)
    mask = np.ma.getmask(array)
    if np.ndim(mask):
        valid &= ~mask
    elif bool(mask):
        valid = np.zeros_like(valid, dtype=bool)
    values = data[valid]
    info["count"] = int(values.size)
    if values.size:
        low, high = values.min(), values.max()
        positive = values > 0
        info.update(
            min=float(low),
            max=float(high),
            nonpositive=int(values.size - np.count_nonzero(positive)),
        )
        if np.any(positive):
            info["positiveMin"] = float(values.min(where=positive, initial=high))
    else:
        info["reason"] = "The scalar array has no finite unmasked samples"
    return info


def _color_settings(obj):
    eligible, _ = _color_eligibility(obj)
    if not eligible:
        return {}
    mode = _color_mode(obj.norm)
    settings = {"normMode": mode}
    if mode == "twoslope":
        settings["vcenter"] = float(obj.norm.vcenter)
    if mode == "symlog":
        settings["linthresh"] = float(obj.norm.linthresh)
    for key in ("cfit", "cgroup"):
        if key in getattr(obj, "_pfe_color_spec", {}):
            settings[key] = obj._pfe_color_spec[key]
    return settings


def _color_members(fig):
    from matplotlib.cm import ScalarMappable

    result, seen = [], set()
    for obj in fig.findobj():
        if isinstance(obj, ScalarMappable) and not hasattr(getattr(obj, "axes", None), "_colorbar"):
            if id(obj) not in seen:
                result.append(obj)
                seen.add(id(obj))
    for ax in fig.axes:
        if hasattr(ax, "_colorbar"):
            obj = ax._colorbar.mappable
            if id(obj) not in seen:
                result.append(obj)
                seen.add(id(obj))
    return result


def _merge_color_spec(original, patch):
    merged = dict(original)
    if "cfit" in patch:
        for key in ("vmin", "vmax"):
            if key not in patch:
                merged.pop(key, None)
    elif any(key in patch for key in ("vmin", "vmax")):
        merged.pop("cfit", None)
        if "cgroup" not in patch:
            merged.pop("cgroup", None)
    merged.update(patch)
    mode = merged.get("normMode")
    if mode is not None:
        if mode != "twoslope" and "vcenter" not in patch:
            merged.pop("vcenter", None)
        if mode != "symlog" and "linthresh" not in patch:
            merged.pop("linthresh", None)
    return merged


def _color_config(obj, spec):
    import math

    mode = spec.get("normMode", _color_mode(obj.norm))
    if mode not in ("linear", "log", "twoslope", "symlog"):
        raise ValueError("Color normalization must be linear, log, twoslope, or symlog")
    if spec.get("cfit", "data") not in ("data", "symmetric"):
        raise ValueError("Color fit must be data or symmetric")
    for key in ("vmin", "vmax", "vcenter", "linthresh"):
        if key in spec and (
            isinstance(spec[key], bool)
            or not isinstance(spec[key], (int, float))
            or not math.isfinite(spec[key])
        ):
            raise ValueError(f"{key} must be a finite number")
    if "vcenter" in spec and mode != "twoslope":
        raise ValueError("vcenter applies only to a TwoSlope normalization")
    if "linthresh" in spec and mode != "symlog":
        raise ValueError("linthresh applies only to a symmetric-log normalization")
    center = float(spec.get("vcenter", getattr(obj.norm, "vcenter", 0)))
    threshold = float(spec.get("linthresh", getattr(obj.norm, "linthresh", 1)))
    if mode == "symlog" and threshold <= 0:
        raise ValueError("Symmetric-log linthresh must be positive")
    return mode, center, threshold


def _color_bounds(mode, center, low, high):
    import math

    if (
        low is None
        or high is None
        or not math.isfinite(low)
        or not math.isfinite(high)
        or low >= high
    ):
        raise ValueError("Color range requires finite vmin < vmax")
    if mode == "log" and low <= 0:
        raise ValueError("Log color ranges require strictly positive vmin and vmax")
    if mode == "twoslope" and not low < center < high:
        raise ValueError("TwoSlope color range must satisfy vmin < vcenter < vmax")
    return float(low), float(high)


def _color_fitted_bounds(infos, mode, center, fit):
    import math

    usable = [info for info in infos if info["count"]]
    if not usable:
        raise ValueError("Cannot fit a color range without finite unmasked scalar samples")
    if mode == "log":
        if fit == "symmetric":
            raise ValueError("Zero-symmetric color ranges are incompatible with log normalization")
        positive = [info["positiveMin"] for info in usable if info["positiveMin"] is not None]
        if not positive:
            raise ValueError("Log color fitting requires positive finite samples")
        low, high = min(positive), max(info["max"] for info in usable)
    else:
        low, high = min(info["min"] for info in usable), max(info["max"] for info in usable)
    if fit == "symmetric":
        radius = max(abs(low), abs(high))
        if mode == "twoslope" and radius <= abs(center):
            radius = max(radius, 2 * abs(center))
        radius = radius or 1.0
        low, high = -radius, radius
    elif mode == "twoslope" and not low < center < high:
        radius = max(abs(low - center), abs(high - center)) or max(abs(center) * 0.05, 1.0)
        low, high = center - radius, center + radius
    elif low == high:
        if mode == "log":
            low, high = low / math.sqrt(10), high * math.sqrt(10)
        else:
            pad = abs(low) * 0.05 or 0.05
            low, high = low - pad, high + pad
    return _color_bounds(mode, center, low, high)


def _make_color_norm(original, mode, center, threshold, low, high):
    from matplotlib.colors import LogNorm, Normalize, SymLogNorm, TwoSlopeNorm

    clip = original.clip
    if mode == "linear":
        return Normalize(low, high, clip=clip)
    if mode == "log":
        return LogNorm(low, high, clip=clip)
    if mode == "twoslope":
        norm = TwoSlopeNorm(center, low, high)
        norm.clip = clip
        return norm
    native = _color_mode(original) == "symlog"
    return SymLogNorm(
        threshold,
        linscale=original._scale.linscale if native else 1,
        base=original._scale.base if native else 10,
        vmin=low,
        vmax=high,
        clip=clip,
    )


def _repair_color_callbacks(members):
    """Rebind built-in weak callbacks retained by Matplotlib deepcopy."""
    from matplotlib.cm import ScalarMappable
    from matplotlib.colorizer import Colorizer

    colorizers = {obj._colorizer for obj in members if hasattr(obj, "_colorizer")}
    for obj in members:
        colorizer = getattr(obj, "_colorizer", None)
        if colorizer is None:
            continue
        registry = colorizer.callbacks
        for cid, ref in list(registry.callbacks.get("changed", {}).items()):
            owner = getattr(ref(), "__self__", None)
            if isinstance(owner, ScalarMappable) and owner not in members:
                registry.disconnect(cid)
        obj._id_colorizer = registry.connect("changed", obj.changed)
    for colorizer in colorizers:
        registry = colorizer.norm.callbacks
        for cid, ref in list(registry.callbacks.get("changed", {}).items()):
            owner = getattr(ref(), "__self__", None)
            if isinstance(owner, Colorizer) and owner not in colorizers:
                registry.disconnect(cid)
        colorizer._id_norm = registry.connect("changed", colorizer.changed)


def _colorbar_symlog_states(fig, plans):
    import numpy as np
    from matplotlib.ticker import (
        AutoLocator,
        LogFormatterMathtext,
        LogFormatterSciNotation,
        LogLocator,
        ScalarFormatter,
        SymmetricalLogLocator,
    )

    states = []
    for ax in fig.axes:
        if not hasattr(ax, "_colorbar"):
            continue
        cb = ax._colorbar
        for unit, replacement, reuse, low, high in plans:
            if cb.mappable not in unit["members"]:
                continue
            if reuse or _color_mode(replacement) == "symlog":
                _guard_tick_density(
                    ax.yaxis if cb.orientation == "vertical" else ax.xaxis, low, high
                )
            if reuse or _color_mode(replacement) != "symlog":
                continue
            locator, formatter = cb.locator, cb.formatter
            old_mode = _color_mode(unit["norm"])
            expected = {
                "linear": AutoLocator,
                "twoslope": AutoLocator,
                "log": LogLocator,
                "symlog": SymmetricalLogLocator,
            }.get(old_mode)
            custom = type(locator) is not expected
            if type(locator) is AutoLocator and getattr(locator, "_nbins", "auto") != "auto":
                custom = True
            if (
                old_mode == "symlog"
                and type(locator) is SymmetricalLogLocator
                and locator is not getattr(cb, "_pfe_color_auto_locator", None)
            ):
                custom |= (
                    not np.isclose(locator._linthresh, unit["norm"].linthresh)
                    or not np.isclose(locator._base, unit["norm"]._scale.base)
                    or locator.numticks != 15
                )
            if type(locator) is LogLocator and old_mode == "log":
                custom |= not np.isclose(locator._base, unit["norm"]._scale.base)
            custom_formatter = type(formatter) not in (
                ScalarFormatter,
                LogFormatterSciNotation,
                LogFormatterMathtext,
            )
            states.append(
                (
                    cb,
                    locator if custom else None,
                    formatter if custom_formatter else None,
                    replacement,
                )
            )
    return states


def _finish_symlog_ticks(states):
    import math

    from matplotlib.ticker import SymmetricalLogLocator

    for cb, authored, formatter, norm in states:
        if authored is None:
            base = norm._scale.base
            threshold = base ** math.ceil(math.log(norm.linthresh, base) - 1e-12)
            locator = SymmetricalLogLocator(base=base, linthresh=threshold)
            locator.set_params(numticks=9)
            cb._pfe_color_auto_locator = locator
        else:
            locator = authored
        cb.locator = locator
        if formatter is not None:
            cb.formatter = formatter


def _set_color_scales(fig, entries):
    """Validate every requested range before mutating any native normalization."""
    members = _color_members(fig)
    for obj, _ in entries:
        if obj not in members:
            members.append(obj)
    units = {}
    for obj in members:
        unit = units.setdefault(
            id(obj.norm), {"norm": obj.norm, "members": [], "patch": {}, "original": {}}
        )
        unit["members"].append(obj)
        if not unit["original"]:
            unit["original"] = dict(getattr(obj, "_pfe_color_spec", {}))
    touched = set()
    for obj, patch in entries:
        eligible, reason = _color_eligibility(obj)
        if not eligible:
            raise ValueError(reason)
        unit = units[id(obj.norm)]
        for key, value in patch.items():
            if key in unit["patch"] and unit["patch"][key] != value:
                raise ValueError(f"Linked/shared color scales have conflicting {key} requests")
            unit["patch"][key] = value
        touched.add(id(obj.norm))
    for unit in units.values():
        unit["spec"] = _merge_color_spec(unit["original"], unit["patch"])
    groups = {units[key]["spec"].get("cgroup") for key in touched}
    groups.discard(None)
    groups.discard("")
    for key, unit in units.items():
        if unit["spec"].get("cgroup") in groups:
            touched.add(key)
    batches = {}
    for key in sorted(touched):
        unit = units[key]
        group = unit["spec"].get("cgroup")
        batches.setdefault(("group", group) if group else ("norm", key), []).append(unit)
    cache, plans = {}, []
    for batch in batches.values():
        fits = {unit["spec"]["cfit"] for unit in batch if "cfit" in unit["spec"]}
        if len(fits) > 1:
            raise ValueError("Grouped color scales must use the same data/symmetric fit")
        fit = next(iter(fits), None)
        pool = [obj for unit in batch for obj in unit["members"] if _color_eligibility(obj)[0]]
        common_bounds = None
        if fit:
            for obj in pool:
                if id(obj) not in cache:
                    cache[id(obj)] = _color_info(obj)
            if len(batch) > 1:
                if any("vmin" in item["spec"] or "vmax" in item["spec"] for item in batch):
                    raise ValueError("Grouped fitted ranges cannot also specify manual endpoints")
                configs = [
                    _color_config(
                        next(item for item in unit["members"] if _color_eligibility(item)[0]),
                        unit["spec"],
                    )
                    for unit in batch
                ]
                pooled_mode = "log" if all(config[0] == "log" for config in configs) else "linear"
                low, high = _color_fitted_bounds(
                    [cache[id(item)] for item in pool], pooled_mode, 0, fit
                )
                for mode, center, _ in configs:
                    if mode == "twoslope" and not low < center < high:
                        if fit == "symmetric":
                            radius = max(abs(low), abs(high), 2 * abs(center)) or 1
                            low, high = -radius, radius
                        else:
                            radius = max(abs(low - center), abs(high - center)) or 1
                            low, high = center - radius, center + radius
                common_bounds = (low, high)
        for unit in batch:
            obj = next(item for item in unit["members"] if _color_eligibility(item)[0])
            spec, original = unit["spec"], unit["norm"]
            mode, center, threshold = _color_config(obj, spec)
            if spec.get("normMode") == "log":
                for item in unit["members"]:
                    if _color_eligibility(item)[0]:
                        if id(item) not in cache:
                            cache[id(item)] = _color_info(item)
                        if cache[id(item)]["nonpositive"]:
                            raise ValueError(
                                "Explicit log normalization requires strictly positive unmasked data; mask or remove nonpositive samples first"
                            )
            low, high = original.vmin, original.vmax
            if fit:
                low, high = (
                    common_bounds
                    if common_bounds is not None
                    else _color_fitted_bounds([cache[id(item)] for item in pool], mode, center, fit)
                )
            if low is None or high is None:
                if id(obj) not in cache:
                    cache[id(obj)] = _color_info(obj)
                low, high = _color_fitted_bounds([cache[id(obj)]], mode, center, "data")
            low, high = spec.get("vmin", low), spec.get("vmax", high)
            low, high = _color_bounds(mode, center, low, high)
            replacement = _make_color_norm(original, mode, center, threshold, low, high)
            reuse = (
                _color_mode(original) == mode
                and (mode != "twoslope" or original.vcenter == center)
                and (mode != "symlog" or original.linthresh == threshold)
            )
            plans.append((unit, replacement, reuse, low, high))
    changed = []
    symlog_ticks = _colorbar_symlog_states(fig, plans)
    _repair_color_callbacks(members)
    for unit, replacement, reuse, low, high in plans:
        if reuse:
            original = unit["norm"]
            with original.callbacks.blocked():
                original.vmin, original.vmax = low, high
            original.callbacks.process("changed")
        else:
            for obj in unit["members"]:
                obj.set_norm(replacement)
        for obj in unit["members"]:
            obj._pfe_color_spec = dict(unit["spec"])
            changed.append(obj)
    _finish_symlog_ticks(symlog_ticks)
    return changed
