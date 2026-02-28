from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .model_service import predict_strength

DEFAULT_AGES: List[float] = [0.25, 0.5, 1, 2, 3, 5, 7, 10, 14, 21, 28, 35, 42, 56]

ELEMENT_MIN_DEMOULD_DAYS: Dict[str, float] = {
    "paver": 0.25,
    "wall_panel": 0.5,
    "slab": 0.75,
    "beam": 1.0,
    "column": 1.0,
    "tunnel_segment": 1.0,
    "girder": 1.5,
}

PROJECT_STRENGTH_BUFFER_MPA: Dict[str, float] = {
    "building": 1.0,
    "infrastructure": 2.0,
}

REGION_CLIMATE_BIAS: Dict[str, float] = {
    "coastal": 0.08,
    "hot_dry": 0.04,
    "hot_humid": 0.12,
    "composite": 0.06,
    "cold": 0.18,
    "temperate": 0.03,
}
PRACTICAL_MAX_DEMOULD_DAYS = 14.0


@dataclass
class CostConfig:
    mould_cost_per_day: float = 3500.0
    energy_cost_per_mould_day: float = 0.0
    labor_cost_per_cycle: float = 500.0
    reset_time_hours: float = 4.0


def demould_time_days(
    mix: Dict[str, float],
    curing_temp_c: float,
    curing_method: int,
    target_strength_mpa: float,
    ages: Optional[List[float]] = None,
) -> Optional[float]:
    ages_eval = ages or DEFAULT_AGES
    for age in ages_eval:
        s = predict_strength(mix, age, curing_temp_c, curing_method)
        if s >= target_strength_mpa:
            return float(age)
    return None


def simulate_curve(
    mix: Dict[str, float],
    curing_temp_c: float,
    curing_method: int,
    ages: Optional[List[float]] = None,
) -> List[Dict[str, float]]:
    ages_eval = ages or DEFAULT_AGES
    points = []
    for age in ages_eval:
        strength = predict_strength(mix, age, curing_temp_c, curing_method)
        points.append({"age_days": float(age), "strength_mpa": float(strength)})
    return points


def _climate_delay_days(
    ambient_temp_c: float,
    relative_humidity_pct: float,
    rainfall_mm_day: float,
    region: str,
    curing_method: int,
) -> float:
    delay = 0.0

    if ambient_temp_c < 15:
        delay += 0.25
    elif ambient_temp_c < 20:
        delay += 0.10
    elif ambient_temp_c > 40:
        delay += 0.08

    if relative_humidity_pct > 85:
        delay += 0.08
    elif relative_humidity_pct < 30:
        delay += 0.05

    if rainfall_mm_day > 15:
        delay += 0.12
    elif rainfall_mm_day > 5:
        delay += 0.05

    delay += REGION_CLIMATE_BIAS.get(region, 0.06)

    # Steam curing offsets adverse climate effects.
    if curing_method == 3:
        delay = max(0.0, delay - 0.15)

    return max(delay, 0.0)


def _risk_penalty_inr(
    ambient_temp_c: float,
    relative_humidity_pct: float,
    curing_method: int,
    project_type: str,
) -> float:
    risk = 0.0

    if ambient_temp_c < 18 and curing_method in (0, 1):
        risk += 12000
    if relative_humidity_pct > 85 and curing_method == 0:
        risk += 9000
    if project_type == "infrastructure" and curing_method == 0:
        risk += 7000

    return risk


def evaluate_strategy(
    mix: Dict[str, float],
    target_strength_mpa: float,
    curing_temp_c: float,
    curing_method: int,
    num_moulds: int,
    automation_level: int,
    cost: CostConfig,
    element_type: str,
    project_type: str,
    region: str,
    ambient_temp_c: float,
    relative_humidity_pct: float,
    rainfall_mm_day: float,
    max_cycle_time_days: Optional[float] = None,
    allow_long_cycle: bool = False,
) -> Optional[Dict[str, float]]:
    project_buffer = PROJECT_STRENGTH_BUFFER_MPA.get(project_type, 1.0)
    effective_target = target_strength_mpa + project_buffer

    demould_raw = demould_time_days(
        mix=mix,
        curing_temp_c=curing_temp_c,
        curing_method=curing_method,
        target_strength_mpa=effective_target,
    )
    if demould_raw is None:
        return None
    if (not allow_long_cycle) and float(demould_raw) > PRACTICAL_MAX_DEMOULD_DAYS:
        return None

    min_floor = ELEMENT_MIN_DEMOULD_DAYS.get(element_type, 0.75)
    demould_days = max(float(demould_raw), float(min_floor))

    automation_factor = max(0, min(automation_level, 3)) / 3.0
    reset_days = (cost.reset_time_hours / 24.0) * (1.0 - 0.5 * automation_factor)
    climate_delay_days = _climate_delay_days(
        ambient_temp_c=ambient_temp_c,
        relative_humidity_pct=relative_humidity_pct,
        rainfall_mm_day=rainfall_mm_day,
        region=region,
        curing_method=curing_method,
    )

    cycle_time_days = demould_days + reset_days + climate_delay_days

    if max_cycle_time_days is not None and cycle_time_days > max_cycle_time_days:
        return None

    mould_cost = cost.mould_cost_per_day * num_moulds * cycle_time_days
    energy_cost = cost.energy_cost_per_mould_day * num_moulds * cycle_time_days
    labor_cost = cost.labor_cost_per_cycle * num_moulds * (1.0 - 0.25 * automation_factor)
    risk_penalty_inr = _risk_penalty_inr(
        ambient_temp_c=ambient_temp_c,
        relative_humidity_pct=relative_humidity_pct,
        curing_method=curing_method,
        project_type=project_type,
    )
    total_cost = mould_cost + energy_cost + labor_cost + risk_penalty_inr
    elements_per_week = (7.0 / cycle_time_days) * num_moulds if cycle_time_days > 0 else 0.0

    return {
        "curing_temp_c": float(curing_temp_c),
        "curing_method": int(curing_method),
        "automation_level": int(automation_level),
        "effective_target_strength_mpa": float(effective_target),
        "demould_raw_days": float(demould_raw),
        "demould_min_floor_days": float(min_floor),
        "demould_time_days": float(demould_days),
        "climate_delay_days": float(climate_delay_days),
        "cycle_time_days": float(cycle_time_days),
        "mould_cost_inr": float(mould_cost),
        "energy_cost_inr": float(energy_cost),
        "labor_cost_inr": float(labor_cost),
        "risk_penalty_inr": float(risk_penalty_inr),
        "total_cost_inr": float(total_cost),
        "elements_per_week": float(elements_per_week),
    }


def optimize_strategies(
    mix: Dict[str, float],
    target_strength_mpa: float,
    num_moulds: int,
    temps_c: List[float],
    curing_methods: List[int],
    automation_levels: List[int],
    cost_by_method: Dict[int, CostConfig],
    element_type: str,
    project_type: str,
    region: str,
    ambient_temp_c: float,
    relative_humidity_pct: float,
    rainfall_mm_day: float,
    max_cycle_time_days: Optional[float] = None,
    top_k: int = 3,
    weight_cost: float = 1.0,
    weight_cycle: float = 10000.0,
    allow_long_cycle: bool = False,
) -> List[Dict[str, float]]:
    candidates: List[Dict[str, float]] = []

    for t in temps_c:
        for cm in curing_methods:
            for auto in automation_levels:
                strategy = evaluate_strategy(
                    mix=mix,
                    target_strength_mpa=target_strength_mpa,
                    curing_temp_c=t,
                    curing_method=cm,
                    num_moulds=num_moulds,
                    automation_level=auto,
                    cost=cost_by_method.get(cm, CostConfig()),
                    element_type=element_type,
                    project_type=project_type,
                    region=region,
                    ambient_temp_c=ambient_temp_c,
                    relative_humidity_pct=relative_humidity_pct,
                    rainfall_mm_day=rainfall_mm_day,
                    max_cycle_time_days=max_cycle_time_days,
                    allow_long_cycle=allow_long_cycle,
                )
                if strategy is None:
                    continue
                strategy["objective_score"] = (
                    weight_cost * strategy["total_cost_inr"]
                    + weight_cycle * strategy["cycle_time_days"]
                )
                candidates.append(strategy)

    candidates.sort(key=lambda x: x["objective_score"])
    return candidates[: max(top_k, 1)]


def generate_consultation(
    current: Dict[str, float],
    ideal: Dict[str, float],
    element_type: str,
    project_type: str,
    region: str,
) -> List[str]:
    tips: List[str] = []

    cycle_gap = current["cycle_time_days"] - ideal["cycle_time_days"]
    cost_gap = current["total_cost_inr"] - ideal["total_cost_inr"]

    if cycle_gap > 0.2:
        tips.append(
            f"Cycle time can be reduced by {cycle_gap:.2f} days by moving to curing method {int(ideal['curing_method'])} and automation level {int(ideal['automation_level'])}."
        )
    if cost_gap > 10000:
        tips.append(
            f"Estimated savings: INR {cost_gap:,.0f} per cycle at current mould count if ideal strategy is adopted."
        )
    if current["climate_delay_days"] > 0.12:
        tips.append(
            "Climate impact is high. Use enclosed curing bays, moisture control, or steam-assisted curing during adverse weather windows."
        )
    if element_type in ("girder", "beam") and current["demould_time_days"] < 1.0:
        tips.append(
            "For heavy structural members, keep demoulding not earlier than 1 day to reduce crack and edge damage risk."
        )
    if project_type == "infrastructure":
        tips.append(
            "Infrastructure mode enabled: keep stricter early-strength QA and monitor 1-day test cubes for every batch shift."
        )
    if region in ("coastal", "hot_humid"):
        tips.append(
            "Regional advisory: prioritize humidity-controlled curing and corrosion-resistant admixture strategy validation."
        )
    if not tips:
        tips.append("Current setup is close to ideal. Keep the same strategy and monitor strength variation by shift.")

    return tips


def feasibility_snapshot(
    mix: Dict[str, float],
    temps_c: List[float],
    curing_methods: List[int],
    target_strength_mpa: float,
) -> Dict[str, float]:
    max_strength = 0.0
    best_temp = 0.0
    best_method = 0
    age_probe = [1, 3, 7, 14, 28, 42, 56]

    for t in temps_c:
        for cm in curing_methods:
            for age in age_probe:
                s = predict_strength(mix, age, t, cm)
                if s > max_strength:
                    max_strength = float(s)
                    best_temp = float(t)
                    best_method = int(cm)

    return {
        "target_strength_mpa": float(target_strength_mpa),
        "max_predicted_strength_mpa": float(max_strength),
        "best_temp_c": float(best_temp),
        "best_curing_method": int(best_method),
    }
