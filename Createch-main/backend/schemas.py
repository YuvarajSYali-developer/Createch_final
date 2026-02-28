from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class MixDesign(BaseModel):
    cement: float = Field(..., gt=0)
    blast_furnace_slag: float = Field(0, ge=0)
    fly_ash: float = Field(0, ge=0)
    water: float = Field(..., gt=0)
    superplasticizer: float = Field(0, ge=0)
    coarse_aggregate: float = Field(..., gt=0)
    fine_aggregate: float = Field(..., gt=0)


class PredictRequest(BaseModel):
    mix: MixDesign
    age_days: float = Field(..., gt=0)
    curing_temp_c: float
    curing_method: int = Field(..., ge=0, le=3)


class SimulateRequest(BaseModel):
    mix: MixDesign
    curing_temp_c: float
    curing_method: int = Field(..., ge=0, le=3)
    ages_days: Optional[List[float]] = None
    target_strength_mpa: float = Field(15.0, gt=0)


class CostConfigRequest(BaseModel):
    mould_cost_per_day: float = Field(3500, ge=0)
    energy_cost_per_mould_day: float = Field(0, ge=0)
    labor_cost_per_cycle: float = Field(500, ge=0)
    reset_time_hours: float = Field(4, ge=0)


class CurrentCondition(BaseModel):
    curing_temp_c: float
    curing_method: int = Field(..., ge=0, le=3)
    automation_level: int = Field(..., ge=0, le=3)


class OptimizeRequest(BaseModel):
    mix: MixDesign
    target_strength_mpa: float = Field(15.0, gt=0)
    num_moulds: int = Field(50, gt=0)
    temps_c: List[float] = Field(default_factory=lambda: [15, 25, 35, 60])
    curing_methods: List[int] = Field(default_factory=lambda: [0, 1, 2, 3])
    automation_levels: List[int] = Field(default_factory=lambda: [0, 1, 2, 3])
    max_cycle_time_days: Optional[float] = Field(default=None, gt=0)
    top_k: int = Field(3, ge=1, le=20)
    weight_cost: float = Field(1.0, ge=0)
    weight_cycle: float = Field(10000.0, ge=0)

    element_type: str = Field("slab")
    project_type: str = Field("building")
    region: str = Field("composite")
    ambient_temp_c: float = Field(30)
    relative_humidity_pct: float = Field(60, ge=0, le=100)
    rainfall_mm_day: float = Field(0, ge=0)
    current_condition: Optional[CurrentCondition] = None

    cost_by_method: Dict[int, CostConfigRequest] = Field(
        default_factory=lambda: {
            0: CostConfigRequest(energy_cost_per_mould_day=850),
            1: CostConfigRequest(energy_cost_per_mould_day=0),
            2: CostConfigRequest(energy_cost_per_mould_day=200),
            3: CostConfigRequest(energy_cost_per_mould_day=850),
        }
    )


class LiveOptimizeRequest(BaseModel):
    place: str = Field(..., min_length=2)
    optimize: OptimizeRequest
