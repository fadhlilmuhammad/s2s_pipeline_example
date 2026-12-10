# Budget equations - the terms, signs and names every stage uses

Relative vorticity budget in pressure coordinates, on the sphere (radius a = 6.371e6 m):

```
d(zeta)/dt = - u d(zeta)/dx - v d(zeta)/dy       horizontal advection   (adv_vr_zonal, adv_vr_meridional)
             - omega d(zeta)/dp                  vertical advection     (adv_vr_vertical)
             - beta v                            planetary advection    (vr_planetary_adv)
             - (zeta + f) D                      stretching             (vr_stretch = vrD + fD)
             + (d(omega)/dy du/dp - d(omega)/dx dv/dp)   tilting        (vr_tilt)
             + R                                 residual               (residual)
```

with `d/dx = 1/(a cos(lat)) d/dlon`, `d/dy = 1/a d/dlat`, `beta = 2 Omega cos(lat) / a`, `f = 2 Omega sin(lat)`.
`zeta = (dv/dlon - d(u cos lat)/dlat) / (a cos lat)`, `D = (du/dlon + d(v cos lat)/dlat) / (a cos lat)`.

`R` holds friction, subgrid mixing, time-sampling error and numerical error. It is defined as
`dvr_dt - (adv_vr + vr_planetary_adv + vr_stretch + vr_tilt)`, so the terms always sum to the tendency.

## Variable names

Kept identical to `../../calc_vorticity_budget/ncl_vorticity_budget_s2s.ncl` so the old composite scripts can read the new files:
`vr, div, dvr_dt, adv_vr_zonal, adv_vr_meridional, adv_vr_vertical, adv_vr, vr_planetary_adv, vrD, fD, vr_stretch, vr_tilt, vr_total_source, residual`. All terms are s-2.

## Differences from the old NCL script (on purpose)

1. **Vertical velocity is omega (Pa s-1) for every source.** AIFS and ERA5 `w` already are. A source in m s-1 is converted with `omega = -rho g w`, `rho = p / (Rd T)` (set `w_units: m s-1`). The old ACCESS-S2 script fed `wa` straight into `d/dp`; if that `wa` is m s-1, its vertical advection and tilting are about 10 times too small with the wrong sign.
2. **Centred time difference** by default (`budget.time_derivative` in [config.yaml](config.yaml)); the old script used a backward difference, which shifts the tendency half a step late.
3. **Vorticity and divergence use the spherical form** with the `cos(lat)` metric term (like `uv2vr_cfd`).
4. **Terms are computed on each source's native grid** and never regridded before the budget, so the nonlinear terms are not smoothed differently per source. Storm-centred averages need no common grid.
