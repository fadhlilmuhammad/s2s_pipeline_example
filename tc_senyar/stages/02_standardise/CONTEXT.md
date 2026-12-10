# 02_standardise - one form for every run

One job: turn each run's raw files into the standard form the budget reads.

## Inputs
- Working (this run): `../01_fetch/output/` (AIFS GRIB2, IBTrACS) and the Gadi ERA5 paths in `inventory.md`
- Reference (every run): `../../_shared/config.yaml` (`domain`, `levels_hpa`, `case` start and end, `sources.*.varnames`, `w_units`)

Do NOT load: `../../_shared/budget_equations.md` (not needed until 04).

## Process
1. Run `python _tools/senyar.py standardise`.
2. Rename to `u, v, omega, t` on dims `(time, level[hPa], lat ascending, lon)`.
3. Subset to `domain`, `levels_hpa` and the case window. AIFS keeps valid times inside the window, with `init_time` and `lead_time` coordinates. ERA5 keeps hours 00/06/12/18.
4. Convert vertical velocity to omega (Pa s-1) if a source gives m s-1. No regridding: each source stays on its own grid.

## Outputs
- `output/<source>/<run>.nc` (one per AIFS init, plus `obs/era5.nc`)

## Check
Script: `check.md` fails if a run is missing, has under two levels, `|u| > 150 m s-1`, `|omega| > 20 Pa s-1`, or more than 20% NaN. Its table lists times, levels and grid size per run: confirm the AIFS lead times cover genesis.
