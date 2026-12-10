"""Stage 06: figures."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)

TERMS = [  # (name, label, colour) - one colour per term, kept the same in every figure
    ("dvr_dt", "tendency", "#000000"),
    ("adv_vr_zonal", "zonal adv", "#1f77b4"),
    ("adv_vr_meridional", "merid adv", "#17becf"),
    ("adv_vr_vertical", "vert adv", "#9467bd"),
    ("vr_planetary_adv", "-beta v", "#8c564b"),
    ("vr_stretch", "stretching", "#d62728"),
    ("vr_tilt", "tilting", "#2ca02c"),
    ("residual", "residual", "#7f7f7f"),
]
SCALE = 1e9  # plot in 1e-9 s-2


def track_map(tracks, best, path, domain):
    """tracks: {label: DataFrame(time, lat, lon)}; best: IBTrACS DataFrame."""
    fig, ax = plt.subplots(figsize=(7, 5))
    if not best.empty:
        ax.plot(best["lon"], best["lat"], "k-", lw=2.5, label="IBTrACS")
    for label, df in tracks.items():
        ax.plot(df["lon"], df["lat"], "-", lw=1, alpha=0.8, label=label)
    ax.set_xlim(domain["lon"]); ax.set_ylim(domain["lat"])
    ax.set_xlabel("Longitude (E)"); ax.set_ylabel("Latitude (N)")
    ax.grid(alpha=0.3); ax.legend(fontsize=7, ncol=2)
    ax.set_title("Storm centres: 850 hPa vorticity maximum vs best track")
    _save(fig, path)


def budget_timeseries(avg, level, radius_km, path, title, storm_relative=True):
    a = avg.sel(level=level, radius_km=radius_km)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for name, label, colour in TERMS:
        if name == "dvr_dt" and storm_relative and "dvr_dt_storm" in a:
            name, label = "dvr_dt_storm", "tendency (storm-following)"
        if name in a:
            ax.plot(a["time"].values, a[name].values * SCALE, color=colour, label=label,
                    lw=2.2 if name.startswith("dvr_dt") else 1.3,
                    ls="--" if name == "residual" else "-")
    if storm_relative and "storm_motion_adv" in a:
        ax.plot(a["time"].values, a["storm_motion_adv"].values * SCALE, color="#ff7f0e", lw=1, ls=":",
                label="frame motion c.grad(zeta)")
    ax.axhline(0, color="k", lw=0.5)
    ax.set_ylabel("1e-9 s-2"); ax.set_title(f"{title}: {level:g} hPa, r <= {radius_km:g} km")
    ax.grid(alpha=0.3); ax.legend(fontsize=7, ncol=3)
    fig.autofmt_xdate()
    _save(fig, path)


def budget_profile(avg, radius_km, path, title, tslice=None):
    a = avg.sel(radius_km=radius_km)
    if tslice is not None:
        a = a.sel(time=tslice)
    a = a.mean("time")
    fig, ax = plt.subplots(figsize=(5, 6))
    for name, label, colour in TERMS:
        if name in a:
            ax.plot(a[name].values * SCALE, a["level"].values, color=colour, label=label,
                    ls="--" if name == "residual" else "-", marker="o", ms=3)
    ax.axvline(0, color="k", lw=0.5)
    ax.invert_yaxis(); ax.set_ylabel("hPa"); ax.set_xlabel("1e-9 s-2")
    ax.set_title(f"{title}\nmean profile, r <= {radius_km:g} km", fontsize=9)
    ax.grid(alpha=0.3); ax.legend(fontsize=7)
    _save(fig, path)


def source_comparison(avgs, level, radius_km, path, term="vr"):
    """One line per run for one term, all sources on one axis."""
    fig, ax = plt.subplots(figsize=(9, 4))
    for label, avg in avgs.items():
        a = avg.sel(level=level, radius_km=radius_km)
        if term in a:
            ax.plot(a["time"].values, a[term].values * (1e5 if term == "vr" else SCALE), label=label, lw=1)
    ax.set_ylabel("1e-5 s-1" if term == "vr" else "1e-9 s-2")
    ax.set_title(f"{term}, {level:g} hPa, r <= {radius_km:g} km, all runs")
    ax.grid(alpha=0.3); ax.legend(fontsize=6, ncol=3)
    fig.autofmt_xdate()
    _save(fig, path)
