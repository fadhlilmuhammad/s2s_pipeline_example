"""Read _shared/config.yaml and enumerate the runs of each source."""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]          # tc_senyar/
CONFIG = ROOT / "_shared" / "config.yaml"
STAGES = ROOT / "stages"
STAGE_DIRS = {
    "fetch": STAGES / "01_fetch" / "output",
    "standardise": STAGES / "02_standardise" / "output",
    "track": STAGES / "03_track" / "output",
    "budget": STAGES / "04_budget" / "output",
    "average": STAGES / "05_storm_average" / "output",
    "plots": STAGES / "06_plots" / "output",
}
MODEL_SOURCES = ("aifs", "obs")


def load(path=None):
    with open(path or CONFIG) as fh:
        return yaml.safe_load(fh)


def enabled_sources(cfg):
    return [k for k in MODEL_SOURCES if cfg["sources"][k].get("enabled", False)]


def resolve(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


@dataclass(frozen=True)
class Run:
    source: str
    init: pd.Timestamp | None
    member: str | None

    @property
    def id(self):
        if self.init is None:
            return {"obs": "era5"}.get(self.source, self.source)
        stamp = self.init.strftime("%Y%m%dT%H")
        return f"{stamp}_{self.member}" if self.member else stamp


def runs(cfg, source):
    s = cfg["sources"][source]
    out = []
    for init in s.get("inits", [None]):
        for member in s.get("members", [None]):
            out.append(Run(source, None if init is None else pd.Timestamp(init), member))
    return out


def stage_file(stage, run, suffix=".nc"):
    d = STAGE_DIRS[stage] / run.source
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{run.id}{suffix}"


def case_times(cfg):
    return pd.Timestamp(cfg["case"]["start"]), pd.Timestamp(cfg["case"]["end"])
