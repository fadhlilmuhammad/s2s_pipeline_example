# 03_track - find the storm centre

One job: give each run a centre position and motion at every time.

## Inputs
- Working (this run): `../02_standardise/output/<source>/<run>.nc`
- Working (this run): `../01_fetch/output/ibtracs/` (the IBTrACS CSV)
- Reference (every run): `../../_shared/config.yaml` (`track_level_hpa`, `tracker`, `case.ibtracs_name`)

Do NOT load: budget files; the tracker needs only u and v at one level.

## Process
1. Run `python _tools/senyar.py track`.
2. Compute vorticity at `track_level_hpa` (850 hPa), smooth it over `tracker.smooth_km`, and take the maximum within `tracker.search_radius_km` of the guess. The first guess is IBTrACS at the run's first time (or `first_guess_point`); after that, the previous centre. A parabola through the maximum gives a sub-grid position.
3. Storm motion `c_u, c_v` (m s-1) comes from centred differences of the track.

## Outputs
- `output/<source>/<run>.csv`: time, lat, lon, vr_smoothed, c_u, c_v
- `output/ibtracs_senyar.csv`, `output/track_map.png`

## Check
Script, then a person. The script fails if the ERA5 centre is on average more than 250 km from IBTrACS. A person then opens `track_map.png` and confirms each AIFS run follows Senyar, not a monsoon vortex or a neighbouring low. A run that loses the storm gets a later init or a tighter `search_radius_km`.
