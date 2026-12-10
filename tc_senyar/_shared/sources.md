# Sources - what each dataset is and how it reaches the pipeline

Settings live in [config.yaml](config.yaml) under `sources:`; this file explains them.

| Source key | Dataset | Time step | Grid | Vertical velocity | How it is fetched |
|---|---|---|---|---|---|
| `aifs` | ECMWF AIFS Single forecasts | 6 h, to 240 h | 0.25 deg | `w`, omega (Pa s-1) | ECMWF open-data archive on AWS, GRIB2 |
| `obs` | ERA5 reanalysis, the reference for AIFS | 6 h, subsampled from hourly | 0.25 deg | `w`, omega (Pa s-1) | read in place on Gadi (`rt52`), or CDS |
| `ibtracs` | IBTrACS best track | 3-6 h | points | none | NCEI CSV, used for the observed centre and the trackers' first guess |

## One run = one file

Each source is split into runs, one file per run in every stage's `output/<source>/`:

- `aifs`: one run per init, id `20251124T00`.
- `obs`: one run, id `era5`.

## Known caveats

- ACCESS-S2 is out of scope (Azra, 10 Dec 2026). The old ACCESS-S2 scripts at the repo root are untouched.
- At 6-hourly sampling a storm moving 5 m s-1 travels about 100 km between steps, close to its core radius, so the local tendency carries time-differencing error. The storm-following tendency (`dvr_dt_storm` in stage 05) suffers much less.
- AIFS is trained on ERA5 and is not a dynamical model, so its fields need not satisfy the budget: a large AIFS residual is a result, not a bug.
- Senyar sat at about 5 N, where f is about 1.3e-5 s-1. The `fD` term is small there, and storm-scale vorticity dominates the stretching.
