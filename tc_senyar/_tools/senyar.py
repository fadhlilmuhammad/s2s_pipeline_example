#!/usr/bin/env python3
"""TC Senyar vorticity budget pipeline: one command per stage. Run from tc_senyar/.

    python _tools/senyar.py fetch       [--source aifs obs]
    python _tools/senyar.py standardise [--source ...]
    python _tools/senyar.py track       [--source ...]
    python _tools/senyar.py budget      [--source ...]
    python _tools/senyar.py average     [--source ...]
    python _tools/senyar.py plots
    python _tools/senyar.py all         [--source ...]   # every stage, stopping at the first failed check

Every stage writes its products to stages/NN_*/output/<source>/<run>.<ext> and a check.md
whose first line is `pass` or `fail: <why>`.
"""
import argparse
import sys
import traceback
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vortbudget import config as C  # noqa: E402
from vortbudget import sources, tracker, composite, plotting  # noqa: E402
from vortbudget.budget import compute_budget, vorticity_divergence, _is_global_lon  # noqa: E402


def write_check(stage, ok, why, lines):
    path = C.STAGE_DIRS[stage] / "check.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    head = "pass" if ok else f"fail: {why}"
    path.write_text("\n".join([head, ""] + lines) + "\n")
    print(f"[{stage}] {head}  ->  {path.relative_to(C.ROOT)}")
    return ok


def _each_run(cfg, srcs, stage, fn, need=None):
    """Apply fn(run) to every run; collect (run, error)."""
    errors = []
    for src in srcs:
        for run in C.runs(cfg, src):
            if need is not None and not C.stage_file(need, run, need_suffix(need)).exists():
                errors.append((run, f"missing input from {need}"))
                continue
            try:
                fn(run)
                print(f"[{stage}] {run.source}/{run.id} done")
            except Exception as e:
                traceback.print_exc()
                errors.append((run, f"{type(e).__name__}: {e}"))
    return errors


def need_suffix(stage):
    return ".csv" if stage == "track" else ".nc"


# ------------------------------------------------------------------ stages

def do_fetch(cfg, srcs):
    lines = sources.fetch(cfg, srcs)
    (C.STAGE_DIRS["fetch"] / "inventory.md").write_text("\n".join(lines) + "\n")
    bad = [l for l in lines if "MISSING" in l or "FAILED" in l]
    ib_only = all("| ibtracs |" in l for l in bad)
    ok = not bad or (ib_only and cfg["tracker"]["first_guess"] != "ibtracs")
    return write_check("fetch", ok, f"{len(bad)} missing or failed inputs, see inventory.md", bad or ["all inputs present"])


def do_standardise(cfg, srcs):
    report = ["| run | times | levels | lat x lon | max abs u | max abs omega | NaN % | missing levels |", "|---|---|---|---|---|---|---|---|"]
    problems = []

    def one(run):
        ds = sources.standardise(cfg, run)
        nan = 100 * float(np.isnan(ds["u"].values).mean())
        umax = float(np.nanmax(np.abs(ds["u"].values)))
        omax = float(np.nanmax(np.abs(ds["omega"].values)))
        report.append(f"| {run.source}/{run.id} | {ds.sizes['time']} | {ds.sizes['level']} | "
                      f"{ds.sizes['lat']}x{ds.sizes['lon']} | {umax:.0f} | {omax:.2f} | {nan:.1f} | {ds.attrs['missing_levels_hpa']} |")
        if umax > 150 or omax > 20 or nan > 20 or ds.sizes["level"] < 2:
            problems.append(f"{run.source}/{run.id}: implausible values (u {umax:.0f}, omega {omax:.1f}, NaN {nan:.0f}%)")
        ds.to_netcdf(C.stage_file("standardise", run))

    errors = _each_run(cfg, srcs, "standardise", one)
    problems += [f"{r.source}/{r.id}: {e}" for r, e in errors]
    return write_check("standardise", not problems, f"{len(problems)} runs failed", problems + [""] + report)


def do_track(cfg, srcs):
    best = tracker.load_ibtracs(cfg)
    if not best.empty:
        best.to_csv(C.STAGE_DIRS["track"] / "ibtracs_senyar.csv", index=False)
    lev = cfg["track_level_hpa"]
    report = ["| run | times | mean distance to IBTrACS (km) | max (km) |", "|---|---|---|---|"]
    problems = []
    tracks = {}

    def one(run):
        ds = xr.open_dataset(C.stage_file("standardise", run)).sel(level=lev)
        vr, _ = vorticity_divergence(ds["u"].values.astype("float64"), ds["v"].values.astype("float64"),
                                     ds["lat"].values, ds["lon"].values, _is_global_lon(ds["lon"].values))
        vr_da = xr.DataArray(vr, coords={"time": ds["time"], "lat": ds["lat"], "lon": ds["lon"]},
                             dims=("time", "lat", "lon"))
        df = tracker.track(vr_da, cfg, best)
        d = [tracker.great_circle_km(r.lat, r.lon, *p) for r in df.itertuples()
             if (p := tracker.ibtracs_at(best, r.time, max_gap_h=0)) is not None]
        mean_d = float(np.mean(d)) if d else np.nan
        df.to_csv(C.stage_file("track", run, ".csv"), index=False)
        tracks[f"{run.source}/{run.id}"] = df
        report.append(f"| {run.source}/{run.id} | {len(df)} | {mean_d:.0f} | {np.max(d) if d else np.nan:.0f} |")
        if run.source == "obs" and d and mean_d > cfg.get("checks", {}).get("max_obs_track_error_km", 250):
            problems.append(f"obs centre is {mean_d:.0f} km from IBTrACS on average: check tracker settings")

    errors = _each_run(cfg, srcs, "track", one, need="standardise")
    problems += [f"{r.source}/{r.id}: {e}" for r, e in errors]
    if tracks:
        plotting.track_map(tracks, best, C.STAGE_DIRS["track"] / "track_map.png", cfg["domain"])
    note = ["", "Person check: open track_map.png and confirm each run follows Senyar, not a neighbouring vortex."]
    if best.empty:
        note.append("IBTrACS not available: distances are blank and the trackers started from tracker.first_guess_point.")
    return write_check("track", not problems, "; ".join(problems[:3]), problems + [""] + report + note)


def do_budget(cfg, srcs):
    method = cfg["budget"]["time_derivative"]
    report = ["| run | level 850: RMS tendency | RMS residual | max abs vr | NaN % |", "|---|---|---|---|---|"]
    problems = []

    def one(run):
        ds = xr.open_dataset(C.stage_file("standardise", run))
        b = compute_budget(ds, method)
        lev = 850 if 850 in b["level"].values else float(b["level"].values[len(b.level) // 2])
        a = b.sel(level=lev)
        rms = lambda x: float(np.sqrt(np.nanmean(x.values ** 2)))
        vmax = float(np.nanmax(np.abs(b["vr"].values)))
        nan = 100 * float(np.isnan(b["residual"].values).mean())
        report.append(f"| {run.source}/{run.id} | {rms(a['dvr_dt']):.2e} | {rms(a['residual']):.2e} | {vmax:.2e} | {nan:.1f} |")
        if vmax > 5e-3 or nan > 30:
            problems.append(f"{run.source}/{run.id}: |vr| max {vmax:.1e} s-1 or NaN {nan:.0f}% is implausible")
        enc = {v: {"zlib": True, "complevel": 4} for v in b.data_vars}
        b.to_netcdf(C.stage_file("budget", run), encoding=enc)

    errors = _each_run(cfg, srcs, "budget", one, need="standardise")
    problems += [f"{r.source}/{r.id}: {e}" for r, e in errors]
    return write_check("budget", not problems, f"{len(problems)} runs failed", problems + [""] + report)


def do_average(cfg, srcs):
    sa = cfg["storm_average"]
    limit = cfg.get("checks", {}).get("max_residual_ratio", 1.5)
    rows, problems = [], []

    def one(run):
        b = xr.open_dataset(C.stage_file("budget", run))
        tr = pd.read_csv(C.stage_file("track", run, ".csv"), parse_dates=["time"])
        avg = composite.storm_average(b, tr, sa["radii_km"], sa["storm_relative"])
        avg.to_netcdf(C.stage_file("average", run))
        for lev in [l for l in (925, 850, 700, 500) if l in avg["level"].values]:
            for r in sa["radii_km"]:
                row = composite.closure_table(avg, lev, r)
                row["run"] = f"{run.source}/{run.id}"
                rows.append(row)

    errors = _each_run(cfg, srcs, "average", one, need="budget")
    problems += [f"{r.source}/{r.id}: {e}" for r, e in errors]
    table = pd.DataFrame(rows)
    lines = []
    if not table.empty:
        table.to_csv(C.STAGE_DIRS["average"] / "closure.csv", index=False)
        sel = table[(table.level == 850) & (table.radius_km == min(sa["radii_km"]))]
        bad = sel[sel.residual_ratio > limit]
        for r in bad.itertuples():
            problems.append(f"{r.run}: 850 hPa residual is {r.residual_ratio:.1f}x the largest term (limit {limit})")
        lines = ["| run | level | radius | RMS tendency | RMS resolved | RMS largest term | RMS residual | residual ratio |",
                 "|---|---|---|---|---|---|---|---|"] + [
            f"| {r.run} | {r.level:g} | {r.radius_km:g} | {r.rms_tendency:.2e} | {r.rms_resolved:.2e} | "
            f"{r.rms_largest_term:.2e} | {r.rms_residual:.2e} | {r.residual_ratio:.2f} |" for r in table.itertuples()]
    return write_check("average", not problems, "; ".join(problems[:3]), problems + [""] + lines)


def do_plots(cfg, srcs):
    out = C.STAGE_DIRS["plots"]
    sa = cfg["storm_average"]
    avgs = {}
    for src in srcs:
        for run in C.runs(cfg, src):
            p = C.stage_file("average", run)
            if not p.exists():
                continue
            avg = xr.open_dataset(p)
            label = f"{cfg['sources'][src]['label']} {run.id}"
            avgs[label] = avg
            for r in sa["radii_km"]:
                plotting.budget_timeseries(avg, 850, r, out / src / f"{run.id}_ts_850_r{r}.png", label, sa["storm_relative"])
                plotting.budget_profile(avg, r, out / src / f"{run.id}_profile_r{r}.png", label)
    r0 = min(sa["radii_km"])
    if avgs:
        plotting.source_comparison(avgs, 850, r0, out / "compare_vr_850.png", "vr")
        plotting.source_comparison(avgs, 850, r0, out / "compare_stretch_850.png", "vr_stretch")
    n = len(list(out.rglob("*.png")))
    return write_check("plots", n > 0, "no figures made", [f"{n} figures written", "",
                       "Person check: read each source's time series and profile against the closure table in 05."])


STAGE_FUNCS = {"fetch": do_fetch, "standardise": do_standardise, "track": do_track,
               "budget": do_budget, "average": do_average, "plots": do_plots}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=list(STAGE_FUNCS) + ["all"])
    ap.add_argument("--source", nargs="+", default=None, choices=C.MODEL_SOURCES,
                    help="default: the sources with enabled: true in _shared/config.yaml")
    ap.add_argument("--config", default=None, help="alternative config.yaml")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    a.source = a.source or C.enabled_sources(cfg)
    stages = list(STAGE_FUNCS) if a.stage == "all" else [a.stage]
    for st in stages:
        if not STAGE_FUNCS[st](cfg, a.source):
            print(f"Stopped at {st}: read {C.STAGE_DIRS[st].relative_to(C.ROOT)}/check.md")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
