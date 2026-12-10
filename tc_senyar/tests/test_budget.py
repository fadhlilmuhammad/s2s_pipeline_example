"""Synthetic checks of the budget maths. Run from tc_senyar/: python -m pytest tests -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_tools"))
from vortbudget.budget import compute_budget, vorticity_divergence, w_to_omega, A_EARTH, OMEGA_EARTH  # noqa: E402
from vortbudget import tracker, composite  # noqa: E402


def test_solid_body_rotation_vorticity():
    lat = np.arange(-60, 60.1, 1.0)
    lon = np.arange(0, 360, 1.0)
    u0 = 20.0
    u = np.broadcast_to(u0 * np.cos(np.deg2rad(lat))[:, None], (lat.size, lon.size))
    v = np.zeros_like(u)
    vr, div = vorticity_divergence(u, v, lat, lon, cyclic=True)
    expect = 2 * u0 / A_EARTH * np.sin(np.deg2rad(lat))[:, None]
    inner = slice(2, -2)
    assert np.allclose(vr[inner], expect[inner], atol=2e-9)  # 2nd-order error at 1 deg
    assert np.abs(div).max() < 1e-10


def test_w_to_omega_sign_and_size():
    # 0.1 m/s rising at 850 hPa, 290 K: omega about -1 Pa/s
    om = w_to_omega(0.1, 290.0, 85000.0)
    assert -1.1 < om < -0.9


def _translating_vortex(U=5.0, dt_h=6, nt=9, nlev=3):
    """Gaussian streamfunction vortex carried east at U, no vertical motion, near the equator."""
    lat = np.arange(-5, 15.01, 0.25)
    lon = np.arange(90, 115.01, 0.25)
    times = pd.date_range("2025-11-25", periods=nt, freq=f"{dt_h}h")
    lev = np.array([925.0, 850.0, 700.0][:nlev])
    R = 150e3
    psi0 = -2.0e6
    lon2, lat2 = np.meshgrid(lon, lat)
    u = np.zeros((nt, nlev, lat.size, lon.size))
    v = np.zeros_like(u)
    for i, t in enumerate(times):
        sec = (t - times[0]).total_seconds()
        lonc = 100.0 + np.rad2deg(U * sec / (A_EARTH * np.cos(np.deg2rad(5.0))))
        x = A_EARTH * np.cos(np.deg2rad(lat2)) * np.deg2rad(lon2 - lonc)
        y = A_EARTH * np.deg2rad(lat2 - 5.0)
        psi = psi0 * np.exp(-(x ** 2 + y ** 2) / R ** 2)
        # u = -dpsi/dy, v = dpsi/dx (planar, fine on this small domain)
        uu = U - psi * (-2 * y / R ** 2)
        vv = psi * (-2 * x / R ** 2)
        u[i] = uu
        v[i] = vv
    ds = xr.Dataset(
        {"u": (("time", "level", "lat", "lon"), u.astype("float32")),
         "v": (("time", "level", "lat", "lon"), v.astype("float32")),
         "omega": (("time", "level", "lat", "lon"), np.zeros_like(u, dtype="float32"))},
        coords={"time": times, "level": lev, "lat": lat, "lon": lon})
    return ds, U


def test_translating_vortex_tendency_matches_advection():
    ds, U = _translating_vortex(dt_h=1)  # hourly, so time-differencing error is small
    b = compute_budget(ds).isel(time=slice(1, -1)).sel(level=850)  # ends are NaN by design
    box = dict(lat=slice(0, 10), lon=slice(95, 110))
    tend = b["dvr_dt"].sel(**box).values
    adv = b["adv_vr"].sel(**box).values
    corr = np.corrcoef(tend.ravel(), adv.ravel())[0, 1]
    assert corr > 0.97, corr
    # no vertical motion -> no vertical advection or tilting
    assert np.abs(b["adv_vr_vertical"]).max() == 0 and np.abs(b["vr_tilt"]).max() == 0
    # terms sum to the tendency by construction
    total = b["adv_vr"] + b["vr_planetary_adv"] + b["vr_stretch"] + b["vr_tilt"] + b["residual"]
    assert np.allclose(total, b["dvr_dt"], atol=1e-14, equal_nan=True)


def test_tracker_and_storm_relative_average():
    ds, U = _translating_vortex(dt_h=1)
    cfg = {"tracker": {"smooth_km": 50, "search_radius_km": 400, "first_guess": "point",
                       "first_guess_point": [5.0, 100.0]}}
    b = compute_budget(ds)
    df = tracker.track(b["vr"].sel(level=850), cfg, pd.DataFrame(columns=["time", "lat", "lon"]))
    assert np.allclose(df["lat"], 5.0, atol=0.3)
    assert np.allclose(df["c_u"].iloc[1:-1], U, atol=1.0)
    avg = composite.storm_average(b, df, [200], storm_relative=True)
    a = avg.sel(level=850, radius_km=200).isel(time=slice(1, -1))
    # following the steady vortex its vorticity barely changes, but the local tendency does not vanish
    assert np.nanmax(np.abs(a["dvr_dt_storm"])) < 0.35 * np.nanmax(np.abs(b["dvr_dt"].sel(level=850)))
