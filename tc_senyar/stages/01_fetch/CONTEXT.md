# 01_fetch - get AIFS, ERA5 and best track

One job: make every raw input this case needs exist and be readable, and list it.

## Inputs
- Reference (every run): `../../_shared/config.yaml` (sections `case`, `levels_hpa`, `sources`)
- Reference (every run): `../../_shared/sources.md`

Do NOT load: anything under other stages' `output/`.

## Process
1. Run `python _tools/senyar.py fetch`.
2. AIFS: each init in `sources.aifs.inits` is downloaded from the ECMWF open-data archive on AWS (`ecmwf-opendata` package) as GRIB2: u, v, w, t on `levels_hpa`, steps 0-240 h every 6 h.
3. ERA5 (`fetch: gadi_inplace`): nothing is copied; the Gadi `rt52` monthly files are checked for existence. With `fetch: cds` the window is downloaded through `cdsapi` instead.
4. IBTrACS: the `last3years` CSV is downloaded from NCEI.

## Outputs
- `output/aifs/aifs_<YYYYMMDDHH>.grib2`
- `output/obs/era5_<start>_<end>.nc` (only with `fetch: cds`)
- `output/ibtracs/ibtracs_last3years.csv`
- `output/inventory.md`: every file, found / downloaded / MISSING / FAILED

## Check
Script: `check.md` passes when no AIFS or ERA5 file is missing. A missing IBTrACS file fails it only when `tracker.first_guess` is `ibtracs`.
