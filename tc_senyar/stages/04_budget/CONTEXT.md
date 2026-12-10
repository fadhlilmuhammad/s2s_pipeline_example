# 04_budget - compute the budget terms

One job: compute every vorticity budget term on each run's native grid.

## Inputs
- Working (this run): `../02_standardise/output/<source>/<run>.nc`
- Reference (every run): `../../_shared/budget_equations.md` (terms, signs, names)
- Reference (every run): `../../_shared/config.yaml` (`budget.time_derivative`)

Do NOT load: track files (the budget is computed everywhere, then averaged in 05).

## Process
1. Run `python _tools/senyar.py budget`.
2. Code: `_tools/vortbudget/budget.py`. Spherical centred differences in lon/lat, `np.gradient` in pressure and time. The first and last times have no centred time difference, so their tendency and residual are NaN.
3. `residual` is defined so the terms always sum to `dvr_dt`.

## Outputs
- `output/<source>/<run>.nc`: `vr, div, dvr_dt, adv_vr_zonal, adv_vr_meridional, adv_vr_vertical, adv_vr, vr_planetary_adv, vrD, fD, vr_stretch, vr_tilt, vr_total_source, residual`, same names as the old NCL outputs

## Check
Script: `check.md` fails if `|vr|` exceeds 5e-3 s-1 or the residual is more than 30% NaN (the first and last times are always NaN, so give each run at least 8 times). Its table gives the 850 hPa RMS tendency and residual per run. The maths is covered by `python -m pytest tests -q` (solid-body rotation, translating vortex).
