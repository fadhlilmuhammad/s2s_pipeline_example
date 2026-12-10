"""Stage 01 (fetch) and stage 02 (standardise): get each source onto the standard form.

Standard form (one file per run): dims (time, level, lat, lon); level in hPa, descending
(1000 first); lat ascending; lon as in the source (0-360 or -180-180, never mixed);
variables u, v (m s-1), omega (Pa s-1), t (K, when available). Forecast runs carry
init_time and lead_time coordinates.
"""
import calendar
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from . import config as C
from .budget import w_to_omega

RENAME = {"latitude": "lat", "longitude": "lon", "isobaricInhPa": "level",
          "pressure_level": "level", "plev": "level", "valid_time": "time"}


# ----------------------------------------------------------------------------- fetch

def fetch_aifs(cfg, run, overwrite=False):
    s = cfg["sources"]["aifs"]
    target = C.resolve(s["raw_dir"]) / s["file_pattern"].format(init=run.init)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not overwrite:
        return target, "exists"
    from ecmwf.opendata import Client  # pip install ecmwf-opendata
    client = Client(source="aws", model="aifs-single")
    client.retrieve(
        date=run.init.strftime("%Y%m%d"), time=run.init.hour, type="fc",
        step=list(range(0, s["max_step_h"] + 1, s["step_h"])),
        levtype="pl", levelist=cfg["levels_hpa"],
        param=list(s["varnames"].values()), target=str(target),
    )
    return target, "downloaded"


def fetch_era5_cds(cfg, run, overwrite=False):
    s = cfg["sources"]["obs"]
    t0, t1 = C.case_times(cfg)
    target = C.resolve(s["raw_dir"]) / f"era5_{t0:%Y%m%d}_{t1:%Y%m%d}.nc"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not overwrite:
        return target, "exists"
    import cdsapi  # needs ~/.cdsapirc
    days = pd.date_range(t0.normalize(), t1.normalize(), freq="D")
    la, lo = cfg["domain"]["lat"], cfg["domain"]["lon"]
    cdsapi.Client().retrieve("reanalysis-era5-pressure-levels", {
        "product_type": ["reanalysis"],
        "variable": ["u_component_of_wind", "v_component_of_wind", "vertical_velocity", "temperature"],
        "year": sorted({f"{d:%Y}" for d in days}), "month": sorted({f"{d:%m}" for d in days}),
        "day": sorted({f"{d:%d}" for d in days}),
        "time": [f"{h:02d}:00" for h in s["hours"]],
        "pressure_level": [str(p) for p in cfg["levels_hpa"]],
        "area": [la[1], lo[0], la[0], lo[1]],
        "data_format": "netcdf",
    }, str(target))
    return target, "downloaded"


def gadi_paths(cfg, run):
    """Files a Gadi-in-place source would read for this run, keyed by standard variable name."""
    s = cfg["sources"][run.source]
    t0, t1 = C.case_times(cfg)
    months = pd.period_range(t0, t1, freq="M")
    out = {}
    for std, v in s["varnames"].items():
        out[std] = [Path(s["file_pattern"].format(
            var=v, time=m.to_timestamp(),
            days_in_month=calendar.monthrange(m.year, m.month)[1])) for m in months]
    return out


def fetch_ibtracs(cfg, overwrite=False):
    s = cfg["sources"]["ibtracs"]
    target = C.resolve(s["raw_file"])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not overwrite:
        return target, "exists"
    urllib.request.urlretrieve(s["url"], target)
    return target, "downloaded"


def fetch(cfg, sources, overwrite=False):
    """Run stage 01. Returns the lines of output/inventory.md."""
    lines = ["# 01_fetch inventory", "", "| source | run | file | status |", "|---|---|---|---|"]
    try:
        p, st = fetch_ibtracs(cfg, overwrite)
        lines.append(f"| ibtracs | - | `{p}` | {st} |")
    except Exception as e:  # network may be blocked; the tracker can fall back to first_guess_point
        lines.append(f"| ibtracs | - | - | FAILED: {e} |")
    for src in sources:
        method = cfg["sources"][src]["fetch"]
        for run in C.runs(cfg, src):
            try:
                if method == "ecmwf_opendata":
                    p, st = fetch_aifs(cfg, run, overwrite)
                    lines.append(f"| {src} | {run.id} | `{p}` | {st} |")
                elif method == "cds":
                    p, st = fetch_era5_cds(cfg, run, overwrite)
                    lines.append(f"| {src} | {run.id} | `{p}` | {st} |")
                elif method == "gadi_inplace":
                    for std, paths in gadi_paths(cfg, run).items():
                        for p in paths:
                            lines.append(f"| {src} | {run.id} | `{p}` | {'found' if p.exists() else 'MISSING'} |")
                else:
                    raise ValueError(f"unknown fetch method {method}")
            except Exception as e:
                lines.append(f"| {src} | {run.id} | - | FAILED: {e} |")
    return lines


# ----------------------------------------------------------------------------- standardise

def _rename(ds, level_coord=None):
    names = dict(RENAME)
    if level_coord:
        names[level_coord] = "level"
    return ds.rename({k: v for k, v in names.items() if k in ds.variables or k in ds.dims})


def _finish(ds, cfg, s, run, varnames):
    """Common tail: names, units, sorting, subsetting, omega."""
    ds = ds.rename({v: k for k, v in varnames.items() if v in ds and v != k})
    if float(ds["level"].max()) > 2000:          # Pa -> hPa
        ds = ds.assign_coords(level=ds["level"] / 100.0)
    ds = ds.sortby("lat").sortby("level", ascending=False)
    la, lo = cfg["domain"]["lat"], cfg["domain"]["lon"]
    lon_vals = ds["lon"].values
    lo = [x % 360 for x in lo] if lon_vals.max() > 180 else lo
    ds = ds.sel(lat=slice(la[0], la[1]), lon=slice(lo[0], lo[1]))
    want = [p for p in cfg["levels_hpa"] if np.isclose(ds["level"].values, p).any()]
    missing = sorted(set(cfg["levels_hpa"]) - set(want))
    ds = ds.sel(level=want)
    t0, t1 = C.case_times(cfg)
    ds = ds.sel(time=slice(t0, t1))
    if s.get("w_units", "Pa s-1") != "Pa s-1":
        if "t" not in ds:
            raise KeyError(f"{run.source}: w is in {s['w_units']} but no temperature to convert it to omega")
        p_pa = ds["level"] * 100.0
        ds["omega"] = w_to_omega(ds["w"], ds["t"], p_pa)
        ds = ds.drop_vars("w")
    else:
        ds = ds.rename({"w": "omega"})
    ds["omega"].attrs = {"long_name": "Pressure vertical velocity", "units": "Pa s-1"}
    keep = [v for v in ("u", "v", "omega", "t") if v in ds]
    ds = ds[keep].transpose("time", "level", "lat", "lon").astype("float32")
    if run.init is not None:
        ds = ds.assign_coords(init_time=np.datetime64(run.init),
                              lead_time=ds["time"] - np.datetime64(run.init))
    ds.attrs = {"source": s["label"], "run": run.id, "missing_levels_hpa": str(missing)}
    return ds


def _open_aifs(cfg, s, run):
    path = C.resolve(s["raw_dir"]) / s["file_pattern"].format(init=run.init)
    ds = xr.open_dataset(path, engine="cfgrib",
                         backend_kwargs={"filter_by_keys": {"typeOfLevel": "isobaricInhPa"},
                                         "indexpath": ""})
    ds = ds.swap_dims({"step": "valid_time"}).drop_vars(["time", "step"], errors="ignore")
    return _rename(ds)


def _open_era5(cfg, s, run):
    if s["fetch"] == "cds":
        t0, t1 = C.case_times(cfg)
        ds = xr.open_dataset(C.resolve(s["raw_dir"]) / f"era5_{t0:%Y%m%d}_{t1:%Y%m%d}.nc")
        ds = _rename(ds, s.get("level_coord"))
    else:
        la, lo = cfg["domain"]["lat"], cfg["domain"]["lon"]
        parts = []
        for std, paths in gadi_paths(cfg, run).items():
            da = xr.open_mfdataset([str(p) for p in paths], combine="by_coords")[s["varnames"][std]]
            da = _rename(da.to_dataset(), s.get("level_coord"))[s["varnames"][std]]
            da = da.sortby("lat").sel(lat=slice(la[0], la[1]), lon=slice(lo[0] % 360 if da.lon.max() > 180 else lo[0],
                                                                         lo[1] % 360 if da.lon.max() > 180 else lo[1]))
            parts.append(da)
        ds = xr.merge(parts)
    hours = s.get("hours")
    if hours:
        ds = ds.sel(time=ds["time"].dt.hour.isin(hours))
    return ds


OPENERS = {"aifs": _open_aifs, "obs": _open_era5}


def standardise(cfg, run):
    s = cfg["sources"][run.source]
    ds = OPENERS[run.source](cfg, s, run)
    ds = _finish(ds, cfg, s, run, s["varnames"]).load()
    if ds.sizes["time"] == 0:
        raise ValueError(f"{run.id}: no times inside the case window")
    return ds
