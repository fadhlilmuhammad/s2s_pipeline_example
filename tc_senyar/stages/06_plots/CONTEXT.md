# 06_plots - figures for the comparison

One job: draw the storm-centred budget so AIFS can be compared with ERA5.

## Inputs
- Working (this run): `../05_storm_average/output/<source>/<run>.nc`
- Working (this run): `../05_storm_average/output/closure.csv`

Do NOT load: gridded budget files.

## Process
1. Run `python _tools/senyar.py plots`.
2. Per run and radius: 850 hPa time series of every term (`<run>_ts_850_r<radius>.png`) and the time-mean vertical profile (`<run>_profile_r<radius>.png`).
3. All runs together: `compare_vr_850.png`, `compare_stretch_850.png`.

## Outputs
- `output/<source>/*.png`, `output/compare_*.png`

## Check
A person reads each AIFS run's time series beside ERA5's and against `closure.csv`, and notes in `output/notes.md` which terms drive the spin-up in each.
