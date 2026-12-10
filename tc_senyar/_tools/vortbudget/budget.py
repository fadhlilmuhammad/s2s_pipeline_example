"""Relative vorticity budget terms on a regular lat-lon grid in pressure coordinates.

Input: an xarray Dataset in the standard form written by 02_standardise:
    dims (time, level, lat, lon); level in hPa; lat ascending; variables u, v (m s-1), omega (Pa s-1).
Output: a Dataset with the term names of _shared/budget_equations.md.
"""
import numpy as np
import xarray as xr

A_EARTH = 6.371e6
OMEGA_EARTH = 7.2921e-5
G = 9.80665
RD = 287.04

TERM_ATTRS = {
    "vr": ("Relative vorticity", "s-1"),
    "div": ("Divergence", "s-1"),
    "dvr_dt": ("Local tendency of relative vorticity", "s-2"),
    "adv_vr_zonal": ("Zonal advection of relative vorticity", "s-2"),
    "adv_vr_meridional": ("Meridional advection of relative vorticity", "s-2"),
    "adv_vr_vertical": ("Vertical advection of relative vorticity", "s-2"),
    "adv_vr": ("Advection of relative vorticity (zonal + meridional + vertical)", "s-2"),
    "vr_planetary_adv": ("Planetary vorticity advection (-beta v)", "s-2"),
    "vrD": ("Stretching of relative vorticity (-zeta D)", "s-2"),
    "fD": ("Stretching of planetary vorticity (-f D)", "s-2"),
    "vr_stretch": ("Stretching (-(zeta + f) D)", "s-2"),
    "vr_tilt": ("Tilting (domega/dy du/dp - domega/dx dv/dp)", "s-2"),
    "vr_total_source": ("Planetary sources (-beta v - f D)", "s-2"),
    "residual": ("Residual (dvr_dt - advection - planetary adv - stretching - tilting)", "s-2"),
}

BUDGET_TERMS = ["dvr_dt", "adv_vr_zonal", "adv_vr_meridional", "adv_vr_vertical",
                "vr_planetary_adv", "vr_stretch", "vr_tilt", "residual"]


def w_to_omega(w, t, p_pa):
    """Convert vertical velocity in m s-1 to omega in Pa s-1 (hydrostatic, dry air)."""
    rho = p_pa / (RD * t)
    return -rho * G * w


def _is_global_lon(lon):
    dlon = float(np.abs(np.diff(lon[:2]))[0])
    return abs((float(lon[-1]) - float(lon[0])) + dlon - 360.0) < 1e-3 * dlon + 1e-6


def _grad(arr, coord, axis, cyclic=False):
    """Second-order centred derivative along axis; one-sided at edges unless cyclic."""
    if not cyclic:
        return np.gradient(arr, coord, axis=axis, edge_order=2) if arr.shape[axis] > 2 \
            else np.gradient(arr, coord, axis=axis)
    d = float(coord[1] - coord[0])
    return (np.roll(arr, -1, axis=axis) - np.roll(arr, 1, axis=axis)) / (2.0 * d)


def horizontal_derivs(field, lat, lon, cyclic):
    """Return (d/dx, d/dy) of field (..., lat, lon) in m-1 on the sphere."""
    phi = np.deg2rad(lat)
    lam = np.deg2rad(lon)
    coslat = np.cos(phi)[:, None]
    ddlam = _grad(field, lam, axis=-1, cyclic=cyclic)
    ddphi = _grad(field, phi, axis=-2)
    return ddlam / (A_EARTH * coslat), ddphi / A_EARTH


def vorticity_divergence(u, v, lat, lon, cyclic):
    phi = np.deg2rad(lat)
    lam = np.deg2rad(lon)
    coslat = np.cos(phi)[:, None]
    dv_dlam = _grad(v, lam, axis=-1, cyclic=cyclic)
    du_dlam = _grad(u, lam, axis=-1, cyclic=cyclic)
    ducos_dphi = _grad(u * coslat, phi, axis=-2)
    dvcos_dphi = _grad(v * coslat, phi, axis=-2)
    vr = (dv_dlam - ducos_dphi) / (A_EARTH * coslat)
    div = (du_dlam + dvcos_dphi) / (A_EARTH * coslat)
    return vr, div


def time_derivative(field, time, method="centred"):
    """d/dt along axis 0. time is numpy datetime64. Ends with no centred difference are NaN."""
    t = (time - time[0]) / np.timedelta64(1, "s")
    t = t.astype("float64")
    if field.shape[0] < 2:
        return np.full_like(field, np.nan)
    if method == "centred":
        out = np.gradient(field, t, axis=0)
        out[0] = np.nan      # one-sided ends are first-order and dominate the residual: drop them
        out[-1] = np.nan
        return out
    if method == "backward":
        out = np.empty_like(field)
        out[1:] = np.diff(field, axis=0) / np.diff(t)[(slice(None),) + (None,) * (field.ndim - 1)]
        out[0] = np.nan
        return out
    raise ValueError(f"unknown time_derivative method {method!r}")


def compute_budget(ds, time_method="centred"):
    """Compute all budget terms. ds: standard Dataset (see module docstring)."""
    for name in ("u", "v", "omega"):
        if name not in ds:
            raise KeyError(f"standard dataset is missing {name!r}")
    ds = ds.transpose("time", "level", "lat", "lon")
    lat = ds["lat"].values.astype("float64")
    lon = ds["lon"].values.astype("float64")
    p_pa = ds["level"].values.astype("float64") * 100.0
    cyclic = _is_global_lon(lon)

    u = ds["u"].values.astype("float64")
    v = ds["v"].values.astype("float64")
    om = ds["omega"].values.astype("float64")
    # Below-ground points stay NaN, so terms there are NaN and drop out of the storm averages.
    vr, div = vorticity_divergence(u, v, lat, lon, cyclic)
    dvr_dt = time_derivative(vr, ds["time"].values, time_method)

    dvr_dx, dvr_dy = horizontal_derivs(vr, lat, lon, cyclic)
    nlev = len(p_pa)
    if nlev < 2:
        raise ValueError("need at least two pressure levels for vertical derivatives")
    dvr_dp = np.gradient(vr, p_pa, axis=1)
    du_dp = np.gradient(u, p_pa, axis=1)
    dv_dp = np.gradient(v, p_pa, axis=1)
    dom_dx, dom_dy = horizontal_derivs(om, lat, lon, cyclic)

    phi = np.deg2rad(lat)[None, None, :, None]
    f = 2.0 * OMEGA_EARTH * np.sin(phi)
    beta = 2.0 * OMEGA_EARTH * np.cos(phi) / A_EARTH

    terms = {
        "vr": vr,
        "div": div,
        "dvr_dt": dvr_dt,
        "adv_vr_zonal": -u * dvr_dx,
        "adv_vr_meridional": -v * dvr_dy,
        "adv_vr_vertical": -om * dvr_dp,
        "vr_planetary_adv": -beta * v,
        "vrD": -vr * div,
        "fD": -f * div,
        "vr_tilt": dom_dy * du_dp - dom_dx * dv_dp,
    }
    terms["adv_vr"] = terms["adv_vr_zonal"] + terms["adv_vr_meridional"] + terms["adv_vr_vertical"]
    terms["vr_stretch"] = terms["vrD"] + terms["fD"]
    terms["vr_total_source"] = terms["vr_planetary_adv"] + terms["fD"]
    terms["residual"] = dvr_dt - (terms["adv_vr"] + terms["vr_planetary_adv"]
                                  + terms["vr_stretch"] + terms["vr_tilt"])

    coords = {k: ds[k] for k in ("time", "level", "lat", "lon")}
    out = xr.Dataset(coords=coords)
    dims = ("time", "level", "lat", "lon")
    for name, arr in terms.items():
        long_name, units = TERM_ATTRS[name]
        out[name] = xr.DataArray(arr.astype("float32"), dims=dims,
                                 attrs={"long_name": long_name, "units": units})
    for k in ("init_time", "lead_time"):
        if k in ds.coords:
            out = out.assign_coords({k: ds[k]})
    out.attrs.update(ds.attrs)
    out.attrs["budget_time_derivative"] = time_method
    out.attrs["budget_reference"] = "_shared/budget_equations.md"
    return out
