# 05_storm_average - average around the storm

One job: average each budget term inside circles around the storm centre and test closure.

## Inputs
- Working (this run): `../04_budget/output/<source>/<run>.nc`
- Working (this run): `../03_track/output/<source>/<run>.csv`
- Reference (every run): `../../_shared/config.yaml` (`storm_average.radii_km`, `storm_average.storm_relative`, `checks`)

Do NOT load: `02_standardise` output.

## Process
1. Run `python _tools/senyar.py average`.
2. For each time, level and radius: cos(lat)-weighted mean of each term within the great-circle radius of the centre.
3. With `storm_relative: true`, add `storm_motion_adv = c . grad(zeta)` and `dvr_dt_storm = dvr_dt + storm_motion_adv`, the tendency seen moving with the storm.

## Outputs
- `output/<source>/<run>.nc`: dims `(time, level, radius_km)`, plus `centre_lat`, `centre_lon`
- `output/closure.csv`: RMS tendency, resolved sum and residual per run, level and radius

## Check
Script: `check.md` fails if any run's 850 hPa residual within the inner radius has an RMS above `checks.max_residual_ratio` (default 1.5) times the largest of the RMS tendency and the RMS of each resolved term. A failure is a finding to look at, not always a bug: AIFS is not a dynamical model, so its budget need not close.
