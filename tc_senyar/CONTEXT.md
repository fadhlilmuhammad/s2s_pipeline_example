# TC Senyar - the pipeline

The flow in one line: get AIFS and ERA5, put them in one form, find the storm, compute the budget, average around the storm, plot.

| Stage | Job | Command |
|---|---|---|
| `01_fetch` | download AIFS, locate ERA5, IBTrACS | `python _tools/senyar.py fetch` |
| `02_standardise` | one grid-native form per run | `python _tools/senyar.py standardise` |
| `03_track` | storm centre per run | `python _tools/senyar.py track` |
| `04_budget` | vorticity budget terms, gridded | `python _tools/senyar.py budget` |
| `05_storm_average` | storm-centred averages, closure | `python _tools/senyar.py average` |
| `06_plots` | time series, profiles, comparison | `python _tools/senyar.py plots` |

`python _tools/senyar.py all` runs them in order and stops at the first failed check. On Gadi: `qsub _tools/pbs/run_senyar.pbs`.
Add `--source aifs` or `--source obs` to run one source.

Each stage's own `CONTEXT.md` holds its inputs, outputs and check.

Factory (stable, every run): `_shared/config.yaml`, `_shared/budget_equations.md`, `_shared/sources.md`
Product (new each run): `stages/*/output/<source>/<run>.{nc,csv,png}`; NetCDF is git-ignored.

A run is one forecast (AIFS, id `20251124T00`) or the reanalysis (ERA5, id `era5`).

Status is whatever exists: a stage is complete when its `output/` holds the run files and `check.md` there says pass.
