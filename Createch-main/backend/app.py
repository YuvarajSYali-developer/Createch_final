from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .model_service import load_model, predict_strength
from .live_weather import fetch_live_conditions
from .optimizer import (
    CostConfig,
    demould_time_days,
    evaluate_strategy,
    feasibility_snapshot,
    generate_consultation,
    optimize_strategies,
    simulate_curve,
)
from .schemas import LiveOptimizeRequest, OptimizeRequest, PredictRequest, SimulateRequest

app = FastAPI(title="PrecastIQ API", version="0.2.0")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def _to_mix_dict(mix_obj) -> Dict[str, float]:
    return mix_obj.model_dump()


@app.get("/")
def landing() -> FileResponse:
    page = FRONTEND_DIR / "index.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Landing page not found")
    return FileResponse(page)


@app.get("/dashboard")
def dashboard() -> FileResponse:
    page = FRONTEND_DIR / "dashboard.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Dashboard page not found")
    return FileResponse(page)


@app.get("/health")
def health() -> Dict[str, Any]:
    try:
        load_model()
        return {"status": "ok", "model_loaded": True}
    except Exception as exc:
        return {"status": "degraded", "model_loaded": False, "error": str(exc)}


@app.post("/predict_strength")
def predict_strength_endpoint(req: PredictRequest) -> Dict[str, float]:
    mix = _to_mix_dict(req.mix)
    try:
        pred = predict_strength(
            mix=mix,
            age_days=req.age_days,
            curing_temp_c=req.curing_temp_c,
            curing_method=req.curing_method,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"predicted_strength_mpa": float(pred)}


@app.post("/simulate_scenario")
def simulate_endpoint(req: SimulateRequest) -> Dict[str, Any]:
    mix = _to_mix_dict(req.mix)
    points = simulate_curve(
        mix=mix,
        curing_temp_c=req.curing_temp_c,
        curing_method=req.curing_method,
        ages=req.ages_days,
    )
    demould = demould_time_days(
        mix=mix,
        curing_temp_c=req.curing_temp_c,
        curing_method=req.curing_method,
        target_strength_mpa=req.target_strength_mpa,
        ages=req.ages_days,
    )
    return {
        "target_strength_mpa": float(req.target_strength_mpa),
        "demould_time_days": demould,
        "curve": points,
    }


@app.post("/optimize_plan")
def optimize_endpoint(req: OptimizeRequest) -> Dict[str, Any]:
    mix = _to_mix_dict(req.mix)
    cost_cfg = {
        int(method): CostConfig(**cfg.model_dump())
        for method, cfg in req.cost_by_method.items()
    }

    warnings: list[str] = []

    strategies = optimize_strategies(
        mix=mix,
        target_strength_mpa=req.target_strength_mpa,
        num_moulds=req.num_moulds,
        temps_c=req.temps_c,
        curing_methods=req.curing_methods,
        automation_levels=req.automation_levels,
        cost_by_method=cost_cfg,
        element_type=req.element_type,
        project_type=req.project_type,
        region=req.region,
        ambient_temp_c=req.ambient_temp_c,
        relative_humidity_pct=req.relative_humidity_pct,
        rainfall_mm_day=req.rainfall_mm_day,
        max_cycle_time_days=req.max_cycle_time_days,
        top_k=req.top_k,
        weight_cost=req.weight_cost,
        weight_cycle=req.weight_cycle,
    )

    if not strategies:
        relaxed_target = max(1.0, req.target_strength_mpa - 1.5)
        warnings.append(
            f"No feasible strategy with target {req.target_strength_mpa:.1f} MPa under strict constraints. Retrying with relaxed target {relaxed_target:.1f} MPa and wider age horizon."
        )
        strategies = optimize_strategies(
            mix=mix,
            target_strength_mpa=relaxed_target,
            num_moulds=req.num_moulds,
            temps_c=req.temps_c,
            curing_methods=req.curing_methods,
            automation_levels=req.automation_levels,
            cost_by_method=cost_cfg,
            element_type=req.element_type,
            project_type=req.project_type,
            region=req.region,
            ambient_temp_c=req.ambient_temp_c,
            relative_humidity_pct=req.relative_humidity_pct,
            rainfall_mm_day=req.rainfall_mm_day,
            max_cycle_time_days=None,
            top_k=req.top_k,
            weight_cost=req.weight_cost,
            weight_cycle=req.weight_cycle,
        )

    if not strategies:
        warnings.append("No candidate found even after relaxation. Returning diagnostics for manual intervention.")
        rescue_target = max(1.0, req.target_strength_mpa - 2.5)
        rescue = optimize_strategies(
            mix=mix,
            target_strength_mpa=rescue_target,
            num_moulds=req.num_moulds,
            temps_c=sorted(set(req.temps_c + [12, 20, 30, 45, 60])),
            curing_methods=[0, 1, 2, 3],
            automation_levels=req.automation_levels,
            cost_by_method=cost_cfg,
            element_type=req.element_type,
            project_type=req.project_type,
            region=req.region,
            ambient_temp_c=req.ambient_temp_c,
            relative_humidity_pct=req.relative_humidity_pct,
            rainfall_mm_day=req.rainfall_mm_day,
            max_cycle_time_days=None,
            top_k=req.top_k,
            weight_cost=req.weight_cost,
            weight_cycle=req.weight_cycle,
            allow_long_cycle=True,
        )
        if rescue:
            warnings.append(
                f"Showing best attainable strategies with relaxed target {rescue_target:.1f} MPa and long-cycle allowance."
            )
            strategies = rescue
        diagnostic = feasibility_snapshot(
            mix=mix,
            temps_c=sorted(set(req.temps_c + [12, 20, 30, 45, 60])),
            curing_methods=[0, 1, 2, 3],
            target_strength_mpa=req.target_strength_mpa,
        )
        if not strategies:
            return {"recommendations": [], "count": 0, "warnings": warnings, "diagnostic": diagnostic}

    response: Dict[str, Any] = {"recommendations": strategies, "count": len(strategies), "warnings": warnings}

    if req.current_condition:
        current_eval = evaluate_strategy(
            mix=mix,
            target_strength_mpa=req.target_strength_mpa,
            curing_temp_c=req.current_condition.curing_temp_c,
            curing_method=req.current_condition.curing_method,
            num_moulds=req.num_moulds,
            automation_level=req.current_condition.automation_level,
            cost=cost_cfg.get(req.current_condition.curing_method, CostConfig()),
            element_type=req.element_type,
            project_type=req.project_type,
            region=req.region,
            ambient_temp_c=req.ambient_temp_c,
            relative_humidity_pct=req.relative_humidity_pct,
            rainfall_mm_day=req.rainfall_mm_day,
            max_cycle_time_days=req.max_cycle_time_days,
        )
        if (not current_eval) and strategies:
            current_eval = evaluate_strategy(
                mix=mix,
                target_strength_mpa=max(1.0, req.target_strength_mpa - 2.5),
                curing_temp_c=req.current_condition.curing_temp_c,
                curing_method=req.current_condition.curing_method,
                num_moulds=req.num_moulds,
                automation_level=req.current_condition.automation_level,
                cost=cost_cfg.get(req.current_condition.curing_method, CostConfig()),
                element_type=req.element_type,
                project_type=req.project_type,
                region=req.region,
                ambient_temp_c=req.ambient_temp_c,
                relative_humidity_pct=req.relative_humidity_pct,
                rainfall_mm_day=req.rainfall_mm_day,
                max_cycle_time_days=None,
                allow_long_cycle=True,
            )

        if current_eval:
            ideal = strategies[0]
            tips = generate_consultation(
                current=current_eval,
                ideal=ideal,
                element_type=req.element_type,
                project_type=req.project_type,
                region=req.region,
            )
            response["comparison"] = {
                "current": current_eval,
                "ideal": ideal,
                "cycle_time_gain_days": float(current_eval["cycle_time_days"] - ideal["cycle_time_days"]),
                "cost_saving_inr": float(current_eval["total_cost_inr"] - ideal["total_cost_inr"]),
                "personalized_consultation": tips,
            }

    return response


@app.get("/live_conditions")
def live_conditions(place: str) -> Dict[str, Any]:
    try:
        return fetch_live_conditions(place)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/optimize_live_plan")
def optimize_live_endpoint(req: LiveOptimizeRequest) -> Dict[str, Any]:
    try:
        live = fetch_live_conditions(req.place)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    opt = req.optimize.model_copy(deep=True)
    opt.ambient_temp_c = float(live["ambient_temp_c"])
    opt.relative_humidity_pct = float(live["relative_humidity_pct"])
    opt.rainfall_mm_day = float(live["rainfall_mm_day"])
    opt.region = str(live["region_suggested"])

    result = optimize_endpoint(opt)
    result["live_conditions"] = live
    return result


@app.get("/explain")
def explain() -> Dict[str, Any]:
    data_path = BASE_DIR / "dashboard_data.json"
    if not data_path.exists():
        return {"shap_importance": [], "message": "dashboard_data.json not found"}
    data = json.loads(data_path.read_text(encoding="utf-8"))
    return {
        "shap_importance": data.get("shap_importance", []),
        "model_metrics": data.get("model_metrics", {}),
    }
