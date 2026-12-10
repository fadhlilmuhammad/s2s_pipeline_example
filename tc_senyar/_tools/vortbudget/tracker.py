"""Stage 03: find the storm centre in each run, and read the observed best track."""
import numpy as np
import pandas as pd
from scipy import ndimage

from . import config as C
from .budget import A_EARTH


def great_circle_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.deg2rad(lat1), np.deg2rad(lat2)
    dl = np.deg2rad(np.asarray(lon2) - np.asarray(lon1))
    c = np.sin(p1) * np.sin(p2) + np.cos(p1) * np.cos(p2) * np.cos(dl)
    return A_EARTH / 1000.0 * np.arccos(np.clip(c, -1.0, 1.0))


def load_ibtracs(cfg):
    """Best track of the case storm: DataFrame(time, lat, lon, wind_kt, pres_hpa). Empty if unavailable."""
    path = C.resolve(cfg["sources"]["ibtracs"]["raw_file"])
    if not path.exists():
        return pd.DataFrame(columns=["time", "lat", "lon", "wind_kt", "pres_hpa"])
    df = pd.read_csv(path, skiprows=[1], low_memory=False, keep_default_na=False)
    sid = cfg["case"].get("ibtracs_sid")
    if sid:
        df = df[df["SID"] == sid]
    else:
        df = df[df["NAME"].str.upper() == cfg["case"]["ibtracs_name"].upper()]
        t0, _ = C.case_times(cfg)
        df = df[df["SEASON"].astype(str) == str(t0.year)]
        if df["SID"].nunique() > 1:
            raise ValueError(f"several IBTrACS storms named {cfg['case']['ibtracs_name']}: "
                             f"{sorted(df['SID'].unique())}; set case.ibtracs_sid")
    num = lambda col: pd.to_numeric(df.get(col, pd.Series(index=df.index, dtype=float)), errors="coerce")
    out = pd.DataFrame({
        "time": pd.to_datetime(df["ISO_TIME"]),
        "lat": num("LAT"), "lon": num("LON"),
        "wind_kt": num("WMO_WIND").fillna(num("USA_WIND")),
        "pres_hpa": num("WMO_PRES").fillna(num("USA_PRES")),
    })
    return out.dropna(subset=["lat", "lon"]).sort_values("time").reset_index(drop=True)


def ibtracs_at(best, time, max_gap_h=6):
    """Best-track position interpolated to time, or None if time is outside the track."""
    if best.empty:
        return None
    t = pd.Timestamp(time)
    if t < best["time"].iloc[0] - pd.Timedelta(hours=max_gap_h) or t > best["time"].iloc[-1] + pd.Timedelta(hours=max_gap_h):
        return None
    x = best["time"].astype("int64").to_numpy()
    tt = t.value
    return float(np.interp(tt, x, best["lat"])), float(np.interp(tt, x, best["lon"]))


def _smooth(field, lat, lon, km):
    dlat_km = abs(float(lat[1] - lat[0])) * 111.2
    dlon_km = abs(float(lon[1] - lon[0])) * 111.2 * np.cos(np.deg2rad(np.mean(lat)))
    ny = max(1, int(round(2 * km / dlat_km)) | 1)
    nx = max(1, int(round(2 * km / dlon_km)) | 1)
    return ndimage.uniform_filter(np.nan_to_num(field), size=(ny, nx), mode="nearest")


def _parabolic_peak(field, lat, lon, j):
    out = []
    for axis, coord in ((0, lat), (1, lon)):
        k = j[axis]
        if 0 < k < len(coord) - 1:
            idx = list(j)
            idx[axis] = k - 1; fm = field[tuple(idx)]
            idx[axis] = k + 1; fp = field[tuple(idx)]
            f0 = field[j]
            den = fm - 2 * f0 + fp
            off = 0.5 * (fm - fp) / den if np.isfinite(den) and den < 0 else 0.0
            off = float(np.clip(off, -0.5, 0.5))
            out.append(float(coord[k] + off * (coord[1] - coord[0])))
        else:
            out.append(float(coord[k]))
    return out[0], out[1]


def track(vr_level, cfg, best):
    """Follow the smoothed vorticity maximum of vr_level (DataArray time, lat, lon).

    First guess: IBTrACS at the first time (or tracker.first_guess_point); after that, the previous centre.
    """
    tc = cfg["tracker"]
    lat = vr_level["lat"].values
    lon = vr_level["lon"].values
    lon2d, lat2d = np.meshgrid(lon, lat)
    rows = []
    guess = None
    for i, t in enumerate(vr_level["time"].values):
        if guess is None:
            guess = ibtracs_at(best, t) if tc.get("first_guess") == "ibtracs" else None
            guess = guess or tuple(tc["first_guess_point"])
            method = "first_guess"
        else:
            method = "previous_centre"
        glon = guess[1] % 360 if lon.max() > 180 else guess[1]
        hemi = 1.0 if guess[0] >= 0 else -1.0
        sm = hemi * _smooth(vr_level.isel(time=i).values, lat, lon, tc["smooth_km"])
        dist = great_circle_km(lat2d, lon2d, guess[0], glon)
        sm = np.where(dist <= tc["search_radius_km"], sm, -np.inf)
        j = np.unravel_index(np.argmax(sm), sm.shape)
        peak = sm[j]
        # sub-grid centre: parabola through the maximum and its neighbours in each direction,
        # so the storm motion is not quantised to whole grid steps
        clat, clon = _parabolic_peak(sm, lat, lon, j)
        rows.append({"time": pd.Timestamp(t), "lat": clat, "lon": clon,
                     "vr_smoothed": float(hemi * peak), "guess": method})
        guess = (rows[-1]["lat"], rows[-1]["lon"])
    df = pd.DataFrame(rows)
    return add_motion(df)


def add_motion(df):
    """Storm translation velocity (m s-1) from centred differences of the track."""
    if len(df) < 2:
        df["c_u"] = np.nan
        df["c_v"] = np.nan
        return df
    t = (df["time"] - df["time"].iloc[0]).dt.total_seconds().to_numpy()
    lat = np.deg2rad(df["lat"].to_numpy())
    lon = np.deg2rad(np.unwrap(df["lon"].to_numpy(), period=360.0))
    df["c_u"] = A_EARTH * np.cos(lat) * np.gradient(lon, t)
    df["c_v"] = A_EARTH * np.gradient(lat, t)
    return df
