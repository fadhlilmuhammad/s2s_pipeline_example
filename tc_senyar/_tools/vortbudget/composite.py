"""Stage 05: storm-centred area averages of every budget term."""
import numpy as np
import pandas as pd
import xarray as xr

from .budget import BUDGET_TERMS, horizontal_derivs, _is_global_lon
from .tracker import great_circle_km

AVERAGED = ["vr", "div"] + BUDGET_TERMS + ["adv_vr", "vrD", "fD", "vr_total_source"]


def storm_average(budget, track_df, radii_km, storm_relative=True):
    """Area-weighted (cos lat) mean of each term inside each radius around the track centre.

    Returns Dataset(time, level, radius_km). Times without a track centre are dropped.
    With storm_relative, adds storm_motion_adv = c . grad(zeta) and dvr_dt_storm = dvr_dt + storm_motion_adv,
    the tendency an observer moving with the storm sees.
    """
    tr = track_df.set_index("time")
    times = [t for t in pd.to_datetime(budget["time"].values) if t in tr.index]
    budget = budget.sel(time=times)
    lat = budget["lat"].values
    lon = budget["lon"].values
    lon2d, lat2d = np.meshgrid(lon, lat)
    w = np.cos(np.deg2rad(lat2d))

    extra = {}
    if storm_relative:
        dx, dy = horizontal_derivs(budget["vr"].values.astype("float64"), lat, lon, _is_global_lon(lon))
        cu = tr.loc[times, "c_u"].to_numpy()[:, None, None, None]
        cv = tr.loc[times, "c_v"].to_numpy()[:, None, None, None]
        extra["storm_motion_adv"] = cu * dx + cv * dy
        extra["dvr_dt_storm"] = budget["dvr_dt"].values + extra["storm_motion_adv"]

    names = [n for n in AVERAGED if n in budget] + list(extra)
    out = {n: np.full((len(times), budget.sizes["level"], len(radii_km)), np.nan) for n in names}
    for it, t in enumerate(times):
        clat, clon = tr.loc[t, "lat"], tr.loc[t, "lon"]
        dist = great_circle_km(lat2d, lon2d, clat, clon)
        for ir, r in enumerate(radii_km):
            mask = dist <= r
            if not mask.any():
                continue
            for n in names:
                arr = extra[n][it] if n in extra else budget[n].values[it]
                vals = arr[:, mask]                      # (level, npoints)
                ww = np.broadcast_to(w[mask], vals.shape)
                good = np.isfinite(vals)
                num = np.where(good, vals * ww, 0.0).sum(axis=1)
                den = np.where(good, ww, 0.0).sum(axis=1)
                out[n][it, :, ir] = np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)

    ds = xr.Dataset(
        {n: (("time", "level", "radius_km"), out[n].astype("float32"),
             {"units": budget[n].attrs.get("units", "s-2") if n in budget else "s-2",
              "long_name": budget[n].attrs.get("long_name", n) if n in budget else n})
         for n in names},
        coords={"time": times, "level": budget["level"].values, "radius_km": list(radii_km),
                "centre_lat": ("time", tr.loc[times, "lat"].to_numpy()),
                "centre_lon": ("time", tr.loc[times, "lon"].to_numpy())},
        attrs=dict(budget.attrs),
    )
    if "storm_motion_adv" in ds:
        ds["storm_motion_adv"].attrs["long_name"] = "Storm-motion term c . grad(zeta)"
        ds["dvr_dt_storm"].attrs["long_name"] = "Tendency following the storm (dvr_dt + c . grad(zeta))"
    for k in ("init_time",):
        if k in budget.coords:
            ds = ds.assign_coords({k: budget[k]})
    return ds


def closure_table(avg, level, radius_km):
    """RMS over time of the tendency, the resolved sum, the residual, and the largest single term.

    residual_ratio = RMS residual / max(RMS tendency, RMS of each resolved term), so a steady storm
    with a near-zero tendency is not flagged just because the tendency is small.
    """
    a = avg.sel(level=level, radius_km=radius_km)
    resolved = a["dvr_dt"] - a["residual"]
    rms = lambda x: float(np.sqrt(np.nanmean(x.values ** 2)))
    parts = ["adv_vr_zonal", "adv_vr_meridional", "adv_vr_vertical", "vr_planetary_adv", "vr_stretch", "vr_tilt"]
    scale = max([rms(a["dvr_dt"])] + [rms(a[p]) for p in parts if p in a])
    res = rms(a["residual"])
    return {"level": level, "radius_km": radius_km, "rms_tendency": rms(a["dvr_dt"]),
            "rms_resolved": rms(resolved), "rms_residual": res, "rms_largest_term": scale,
            "residual_ratio": res / scale if scale > 0 else np.nan}
