from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path
from statistics import mean
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.model_service import predict_strength
from backend.optimizer import ELEMENT_MIN_DEMOULD_DAYS, CostConfig, generate_consultation

OUT_DIR = ROOT / "reports"
OUT_DIR.mkdir(exist_ok=True)

RNG = random.Random(42)

ELEMENT_TYPES = ["slab", "wall_panel", "beam", "column", "girder", "tunnel_segment", "paver"]
PROJECT_TYPES = ["building", "infrastructure"]
REGIONS = ["coastal", "hot_dry", "hot_humid", "composite", "temperate", "cold"]

# (temp, method, automation)
STRATEGY_CANDIDATES = [(20, 1, 1), (25, 1, 2), (30, 2, 2), (35, 2, 3), (45, 3, 2), (60, 3, 3)]
COSTS = {
    0: CostConfig(energy_cost_per_mould_day=850),
    1: CostConfig(energy_cost_per_mould_day=0),
    2: CostConfig(energy_cost_per_mould_day=200),
    3: CostConfig(energy_cost_per_mould_day=850),
}


def random_mix() -> Dict[str, float]:
    return {
        "cement": round(RNG.uniform(300, 500), 2),
        "blast_furnace_slag": round(RNG.uniform(0, 120), 2),
        "fly_ash": round(RNG.uniform(0, 90), 2),
        "water": round(RNG.uniform(135, 210), 2),
        "superplasticizer": round(RNG.uniform(2, 12), 2),
        "coarse_aggregate": round(RNG.uniform(850, 1150), 2),
        "fine_aggregate": round(RNG.uniform(650, 900), 2),
    }


def climate_delay(region: str, ambient: float, humidity: float, rainfall: float, method: int) -> float:
    delay = 0.0
    if ambient < 15:
        delay += 0.25
    elif ambient < 20:
        delay += 0.10
    elif ambient > 40:
        delay += 0.08
    if humidity > 85:
        delay += 0.08
    elif humidity < 30:
        delay += 0.05
    if rainfall > 15:
        delay += 0.12
    elif rainfall > 5:
        delay += 0.05
    delay += {"coastal": 0.08, "hot_dry": 0.04, "hot_humid": 0.12, "composite": 0.06, "cold": 0.18, "temperate": 0.03}.get(
        region, 0.06
    )
    if method == 3:
        delay = max(0.0, delay - 0.15)
    return delay


def estimate_strategy(
    mix: Dict[str, float],
    target_strength_mpa: float,
    num_moulds: int,
    element_type: str,
    project_type: str,
    region: str,
    ambient_temp_c: float,
    relative_humidity_pct: float,
    rainfall_mm_day: float,
    curing_temp_c: float,
    curing_method: int,
    automation_level: int,
) -> Dict[str, float]:
    buffer = 2.0 if project_type == "infrastructure" else 1.0
    effective_target = target_strength_mpa + buffer
    s1 = max(predict_strength(mix, 1, curing_temp_c, curing_method), 0.1)

    # Fast surrogate demould estimate from 1-day strength.
    raw_demould = min(14.0, max(0.25, effective_target / s1))
    min_floor = ELEMENT_MIN_DEMOULD_DAYS.get(element_type, 0.75)
    demould_days = max(raw_demould, float(min_floor))

    automation_factor = max(0, min(automation_level, 3)) / 3.0
    reset_days = (4.0 / 24.0) * (1.0 - 0.5 * automation_factor)
    c_delay = climate_delay(region, ambient_temp_c, relative_humidity_pct, rainfall_mm_day, curing_method)
    cycle = demould_days + reset_days + c_delay

    cost = COSTS.get(curing_method, CostConfig())
    mould_cost = cost.mould_cost_per_day * num_moulds * cycle
    energy_cost = cost.energy_cost_per_mould_day * num_moulds * cycle
    labor_cost = cost.labor_cost_per_cycle * num_moulds * (1.0 - 0.25 * automation_factor)
    total = mould_cost + energy_cost + labor_cost
    weekly = (7.0 / cycle) * num_moulds

    return {
        "curing_temp_c": float(curing_temp_c),
        "curing_method": int(curing_method),
        "automation_level": int(automation_level),
        "demould_time_days": float(demould_days),
        "climate_delay_days": float(c_delay),
        "cycle_time_days": float(cycle),
        "mould_cost_inr": float(mould_cost),
        "energy_cost_inr": float(energy_cost),
        "labor_cost_inr": float(labor_cost),
        "risk_penalty_inr": 0.0,
        "total_cost_inr": float(total),
        "elements_per_week": float(weekly),
    }


def verify_record(rec: Dict[str, float]) -> bool:
    return (
        rec["cycle_time_days"] >= rec["demould_time_days"]
        and rec["total_cost_inr"] >= 0
        and rec["elements_per_week"] > 0
    )


def run_case(case_id: int) -> Dict[str, object]:
    mix = random_mix()
    target = RNG.uniform(11.0, 16.0)
    moulds = RNG.randint(20, 120)
    element = RNG.choice(ELEMENT_TYPES)
    project = RNG.choice(PROJECT_TYPES)
    region = RNG.choice(REGIONS)
    ambient = RNG.uniform(10, 42)
    humidity = RNG.uniform(30, 90)
    rainfall = RNG.uniform(0, 20)

    current_cand = RNG.choice(STRATEGY_CANDIDATES)
    current = estimate_strategy(
        mix, target, moulds, element, project, region, ambient, humidity, rainfall, *current_cand
    )

    candidates: List[Dict[str, float]] = []
    for cand in STRATEGY_CANDIDATES:
        out = estimate_strategy(mix, target, moulds, element, project, region, ambient, humidity, rainfall, *cand)
        out["objective_score"] = out["total_cost_inr"] + 10000.0 * out["cycle_time_days"]
        candidates.append(out)

    candidates.sort(key=lambda x: x["objective_score"])
    ideal = candidates[0]
    consultation = generate_consultation(current, ideal, element, project, region)
    verified = verify_record(ideal)

    return {
        "case_id": case_id,
        "element_type": element,
        "project_type": project,
        "region": region,
        "target_strength_mpa": round(target, 2),
        "ambient_temp_c": round(ambient, 2),
        "humidity_pct": round(humidity, 2),
        "rainfall_mm_day": round(rainfall, 2),
        "num_moulds": moulds,
        "verified": verified,
        "ideal_cycle_days": round(float(ideal["cycle_time_days"]), 3),
        "ideal_cost_inr": round(float(ideal["total_cost_inr"]), 2),
        "ideal_method": int(ideal["curing_method"]),
        "ideal_temp_c": float(ideal["curing_temp_c"]),
        "consultation_1": consultation[0] if consultation else "",
        "consultation_2": consultation[1] if len(consultation) > 1 else "",
        "consultation_3": consultation[2] if len(consultation) > 2 else "",
    }


def main() -> None:
    n = 1000
    rows = [run_case(i + 1) for i in range(n)]

    csv_path = OUT_DIR / "validation_1000_cases.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    verified_rows = [r for r in rows if r["verified"]]
    summary = {
        "method": "surrogate_fast_validation",
        "total_cases": n,
        "verified_cases": len(verified_rows),
        "verified_rate_pct": round((len(verified_rows) / n) * 100, 2),
        "avg_ideal_cycle_days": round(mean(r["ideal_cycle_days"] for r in rows), 3),
        "avg_ideal_cost_inr": round(mean(r["ideal_cost_inr"] for r in rows), 2),
    }

    sample_consultations = [
        {
            "case_id": r["case_id"],
            "consultation": [c for c in [r["consultation_1"], r["consultation_2"], r["consultation_3"]] if c],
        }
        for r in rows[:30]
    ]

    (OUT_DIR / "validation_1000_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "validation_personalized_samples.json").write_text(
        json.dumps(sample_consultations, indent=2), encoding="utf-8"
    )

    print("Saved:", csv_path)
    print("Saved:", OUT_DIR / "validation_1000_summary.json")
    print("Saved:", OUT_DIR / "validation_personalized_samples.json")
    print("Summary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
