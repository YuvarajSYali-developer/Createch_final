from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import joblib
import numpy as np
import pandas as pd

FEATURE_NAMES: List[str] = [
    "cement",
    "blast_furnace_slag",
    "fly_ash",
    "water",
    "superplasticizer",
    "coarse_aggregate",
    "fine_aggregate",
    "age",
    "wc_ratio",
    "binder_content",
    "agg_binder_ratio",
    "scm_ratio",
    "curing_temp",
    "maturity_index",
    "curing_method",
    "paste_volume",
    "log_age",
    "sp_effectiveness",
]

CURING_METHOD_MAP: Dict[str, int] = {
    "cold": 0,
    "ambient": 1,
    "hot": 2,
    "steam": 3,
}


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def load_model(model_path: str | None = None):
    path = Path(model_path) if model_path else _project_root() / "precastiq_model.pkl"
    if not path.exists():
        raise FileNotFoundError(f"Model not found: {path}")
    return joblib.load(path)


def build_feature_row(
    mix: Dict[str, float],
    age_days: float,
    curing_temp_c: float,
    curing_method: int,
) -> pd.DataFrame:
    r = dict(mix)
    cement = max(float(r["cement"]), 1e-6)
    water = max(float(r["water"]), 1e-6)
    binder = float(r["cement"]) + float(r["blast_furnace_slag"]) + float(r["fly_ash"])
    binder = max(binder, 1e-6)

    r["age"] = float(age_days)
    r["curing_temp"] = float(curing_temp_c)
    r["maturity_index"] = float(curing_temp_c) * float(age_days)
    r["curing_method"] = int(curing_method)
    r["wc_ratio"] = water / cement
    r["binder_content"] = binder
    r["agg_binder_ratio"] = (float(r["coarse_aggregate"]) + float(r["fine_aggregate"])) / binder
    r["scm_ratio"] = (float(r["blast_furnace_slag"]) + float(r["fly_ash"])) / binder
    r["paste_volume"] = (float(r["cement"]) + water + float(r["superplasticizer"])) / 1000.0
    r["log_age"] = float(np.log1p(max(age_days, 0.0)))
    r["sp_effectiveness"] = float(r["superplasticizer"]) / water

    frame = pd.DataFrame([r])
    return frame[FEATURE_NAMES]


def predict_strength(
    mix: Dict[str, float],
    age_days: float,
    curing_temp_c: float,
    curing_method: int,
    model_path: str | None = None,
) -> float:
    model = load_model(model_path)
    X = build_feature_row(mix, age_days, curing_temp_c, curing_method)
    y = float(model.predict(X)[0])
    return max(y, 0.0)
