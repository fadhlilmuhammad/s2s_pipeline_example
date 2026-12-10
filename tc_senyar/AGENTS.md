# TC Senyar vorticity budget - AIFS vs ERA5

Relative vorticity budget of Tropical Cyclone Senyar (Strait of Malacca, 25-30 Nov 2025) in ECMWF AIFS forecasts, with ERA5 as the observed reference. What leaves: storm-centred budget time series, profiles and closure tables.

## Where things live

| Folder | What it holds |
|---|---|
| [CONTEXT.md](CONTEXT.md) | the pipeline in one screen |
| `stages/` | the six stages, in execution order; each has a `CONTEXT.md` and an `output/` |
| `_shared/` | factory: [config.yaml](_shared/config.yaml) (dates, domain, levels, radii, paths), [budget_equations.md](_shared/budget_equations.md), [sources.md](_shared/sources.md) |
| `_tools/` | `senyar.py` (one command per stage), `vortbudget/` (the maths), `pbs/` (Gadi job), `links.py` |
| `tests/` | synthetic checks of the maths: `python -m pytest tests -q` |

## Route by what just happened

| If | Go to | Then stop at |
|---|---|---|
| starting a new run | [01_fetch](stages/01_fetch/CONTEXT.md) | its `check.md` |
| a stage's `check.md` says pass | the next numbered stage | its `check.md` |
| a `check.md` says fail | that stage's `CONTEXT.md`, section Check | fix, rerun that stage |
| changing dates, levels, radii, init times | [config.yaml](_shared/config.yaml) | rerun from 02 |
| asked for status | `stages/*/output/check.md` | report what exists |

## The one rule

Nothing moves to the next stage until the last one's `check.md` says pass. `python _tools/senyar.py all` enforces this.

Run every command from this folder (`tc_senyar/`). The older ACCESS-S2 climatology scripts at the repository root are a separate workflow and are not used here.
