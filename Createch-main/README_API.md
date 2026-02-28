# PrecastIQ Backend + Dashboard (MVP)

## Run

```bash
pip install -r requirements.txt
uvicorn backend.app:app --reload
```

Open:
- Landing: `http://127.0.0.1:8000/`
- Dashboard: `http://127.0.0.1:8000/dashboard`
- API Docs: `http://127.0.0.1:8000/docs`

## What is implemented

- Stricter engineering constraints:
  - Element-wise minimum de-mould floor
  - Project-type strength buffer (building vs infrastructure)
  - Climate delay penalties (temp/humidity/rainfall/region)
  - Risk penalty in cost objective
- Optimization endpoint with current-vs-ideal comparison
- Personalized consultation recommendations
- Frontend landing page + decision dashboard
- PDF-exportable report using browser print (`Export PDF Report`)
- Live location weather integration (Open-Meteo free API) for location-based optimization
- 1000-case bulk validation script with exported verified and personalized outputs

## Key API Endpoint

`POST /optimize_plan`

Payload supports mix design + project context + current condition:

```json
{
  "mix": {
    "cement": 380,
    "blast_furnace_slag": 50,
    "fly_ash": 20,
    "water": 165,
    "superplasticizer": 6.5,
    "coarse_aggregate": 950,
    "fine_aggregate": 780
  },
  "target_strength_mpa": 15,
  "num_moulds": 50,
  "element_type": "beam",
  "project_type": "infrastructure",
  "region": "coastal",
  "ambient_temp_c": 32,
  "relative_humidity_pct": 70,
  "rainfall_mm_day": 2,
  "current_condition": {
    "curing_temp_c": 25,
    "curing_method": 1,
    "automation_level": 1
  }
}
```

## Live Conditions API

- `GET /live_conditions?place=Chennai`
- `POST /optimize_live_plan` with:

```json
{
  "place": "Chennai",
  "optimize": {
    "...": "same payload as /optimize_plan"
  }
}
```

## 1000-Case Validation

Run:

```bash
python backend/bulk_validate.py
```

Outputs:
- `reports/validation_1000_cases.csv`
- `reports/validation_1000_summary.json`
- `reports/validation_personalized_samples.json`
