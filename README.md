# Heath — 2025 F1 Season RL + Telemetry Reconstruction

This repo builds a **reinforcement learning (RL) environment** to train an AI driver to win the 2025 F1 championship. The telemetry‑driven reconstruction provides the simulation backbone, validation, and race‑replay viewer. The end goal is **championship‑winning strategy**, not just visualization.

Telemetry and reconstruction are used to:
- Calibrate realistic pace, tire degradation, and opponent behavior
- Validate the simulator against real results
- Provide an interactive race viewer for debugging strategy decisions

## What’s implemented
- **TracingInsights ingestion** via sparse/full sync
- **Normalization** to Parquet (laptimes + telemetry)
- **Track reference** generation from telemetry points
- **Progress model** (`s(t)`) and race order reconstruction with gaps
- **SC/VSC inference** from median speed drops
- **Validation** against laptimes‑based finish order
- **Web app**: race playback + track‑map view
- **AI driver (offline)** injected into race frames for replay/analysis

## RL Goal
Train a **strategy‑optimized AI driver** that maximizes **season championship points**.  
Action space focuses on **pit timing, tire choice, and target pace** under real race conditions (SC/VSC, incidents, traffic).

Planned RL stack:
- **Environment**: season‑level simulator (race state + season points)
- **Policy**: offline RL / Bayesian optimization over strategy parameters
- **Reward**: race points and championship points, penalties for DNFs/illegal actions

## Requirements
- Python 3.9+
- pip

Install dependencies:
```
python3 -m pip install pandas pyarrow flask
```

## Data source
This repo expects the TracingInsights 2025 dataset in:
```
season_sim/data/source/tracinginsights-2025
```

Sync full season:
```
python3 season_sim/ingest/source_sync.py --full
```

## Pipeline
### 1) Normalize laptimes + telemetry
```
python3 season_sim/ingest/normalize_tracinginsights.py --laptimes
python3 season_sim/ingest/normalize_tracinginsights.py --telemetry
```

### 2) QA
```
python3 season_sim/ingest/qa_tracinginsights.py
```

### 3) Track reference + progress model
```
python3 season_sim/sim/track_reference.py
python3 season_sim/sim/progress_model.py
```

### 4) SC/VSC inference
```
python3 season_sim/sim/sc_vsc_infer.py
```

### 5) Race reconstruction (all races)
```
python3 season_sim/sim/race_reconstruction.py
```

### 6) Validation
```
python3 season_sim/sim/validate_reconstruction.py
```

## Web app (race playback + track map)
Run:
```
python3 season_sim/webapp/app.py
```
Open:
```
http://127.0.0.1:5000
```

Controls:
- **Event**: select race
- **Stride**: downsample time bins for faster loads
- **Speed**: playback speed
- **Play / Pause**: animation controls

## Notes
- Large data is excluded via `.gitignore` (`season_sim/data/source`, `parquet`, `cache`).
- SC/VSC is inferred from telemetry speed drops (no explicit race_control files in dataset).

