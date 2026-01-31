# Season Simulator Plan (2025, TracingInsights Data, AI 21st Driver)

This plan sets up a telemetry-level race simulator to reconstruct the **2025 F1 season**, inject a **21st AI driver** calibrated to **Leclerc/Ferrari pace**, and optimize strategies to win the championship under **FIA 2025 Sporting Regulations**.

## 0) Scope and Decisions Locked
- Season: 2025
- Fidelity: Telemetry-level (TracingInsights 2025 dataset)
- AI driver: 21st driver, **Ferrari/Leclerc envelope**, synthetic qualifying based on Ferrari pace
- Competitors: historical telemetry replay (no behavior modeling)
- Incidents: stochastic risk for all drivers, including AI
- Rules: FIA 2025 Sporting Regulations (strategy-relevant sections only)
- Points: standard championship points including sprint formats

---

## 1) Local Environment Setup
### 1.1 Create a new Python env (recommended)
This repo is currently for F1TENTH RL. For the season simulator, isolate dependencies.

```bash
# from repo root
conda create -n f1-season-sim python=3.11 -y
conda activate f1-season-sim
pip install -U pip
```

### 1.2 Install required libs for data + sim
```bash
pip install pandas numpy pyarrow duckdb requests tqdm pydantic scipy
pip install matplotlib seaborn plotly
```

### 1.3 Optional (if you want speedups later)
```bash
pip install polars numba
```

---

## 2) Repository Layout (new module, no changes to f1rl)
Create a new top-level module so we keep the original F1TENTH project intact.

```
season_sim/
  README.md
  config/
    season_2025.yml
  data/
    source/          # TracingInsights 2025 repo (raw)
    parquet/         # normalized tables
    cache/           # intermediate computations
  ingest/
    source_sync.py
    schema.py
  rules/
    fia_2025.py
  sim/
    track_reference.py
    progress_model.py
    race_engine.py
    incidents.py
    ai_driver.py
    strategy_space.py
  eval/
    validate.py
    reports.py
  notebooks/
    00_coverage.ipynb
    01_track_ref.ipynb
```

---

## 3) Phase 0: Coverage + Rules Verification
### 3.1 TracingInsights 2025 coverage
- Sync the TracingInsights 2025 dataset (repo) into `data/source/`
- Enumerate race and sprint sessions
- Verify telemetry files exist per event and per driver
- Output: `data/cache/tracinginsights_2025_coverage.json`

### 3.2 FIA 2025 rules extraction
- Download FIA 2025 Sporting Regulations
- Extract:
  - points allocation (race + sprint)
  - tire compound usage rules
  - SC/VSC rules that impact strategy
  - penalties affecting position/time
- Output: `rules/fia_2025.py` with explicit constraints + helpers

---

## 4) Phase 1: Data Snapshot + Normalization
### 4.1 Snapshot raw TracingInsights data
- Mirror repository data into `data/source/tracinginsights-2025`
- Preserve original file structure for traceability
- Expected structure: `event/Session/DRIVER/{lap}_tel.json` + `laptimes.json`

### 4.2 Normalize to columnar storage
- Convert source files into Parquet tables:
  - `sessions`, `drivers`, `laps`, `stints`, `pit`, `race_control`, `results`, `telemetry`
- Output: `data/parquet/*.parquet`
- Enforce schema validation

### 4.3 QA checks
- Lap counts per driver vs results
- Pit/stint consistency
- Telemetry coverage gaps
- Output: `data/cache/qa_report.json`

---

## 5) Phase 2: Track Reference + Progress Model
### 5.1 Track reference path
- Build a canonical track path per session from telemetry location samples
- Generate a smooth polyline and arc-length `s`

### 5.2 Telemetry projection
- Project each telemetry sample onto the reference path
- Produce `s(t)` and lap progress for each driver
- Output: `data/cache/progress/{session_key}.parquet`

---

## 6) Phase 3: Race Reconstruction Engine
### 6.1 Historical replay
- Use `s(t)` and lap timing to reconstruct race order & gaps
- Apply SC/VSC/flags from `race_control`
- No deviations from real competitor telemetry

### 6.2 Validation
- Compare reconstructed classification vs `session_result`
- Compare lap time distributions
- Output: validation report per session

---

## 7) Phase 4: FIA Rules Engine
- Implement legality checks:
  - compound usage across dry race
  - pit rules under SC/VSC
  - sprint/race point allocations
  - penalties that affect time/position
- Ensure AI strategy proposals are rejected if illegal

---

## 8) Phase 5: AI Driver Integration
### 8.1 Ferrari (Leclerc) performance envelope
- Calibrate pace and degradation from Leclerc telemetry
- Build baseline pace model per track
- Define pit loss distribution from Ferrari data

### 8.2 Synthetic qualifying
- Generate AI grid position based on Ferrari-like pace distribution

### 8.3 Incident model
- Stochastic incidents calibrated from 2025 race_control + DNF patterns
- Applied to all drivers including AI

---

## 9) Phase 6: Strategy Search
### 9.1 Strategy space definition
- Actions:
  - pit timing (lap window)
  - compound choice per stint
  - pace target per stint (aggressive/normal/conserve or continuous)

### 9.2 Search / optimization
- Enumerate feasible strategies under FIA rules
- Monte Carlo evaluate with stochastic incidents
- Optimize for championship points

---

## 10) Phase 7: Full Season Simulation
- Run all races + sprints
- Output:
  - race-level reports
  - season standings
  - AI driver points/position

---

## 11) Deliverables Checklist
- [ ] Coverage report for 2025 TracingInsights data
- [ ] FIA rules summary + code module
- [ ] Normalized dataset with QA report
- [ ] Track reference paths and progress model
- [ ] Baseline reconstruction matches results
- [ ] AI driver integration with Ferrari envelope
- [ ] Strategy optimizer
- [ ] Full 2025 season simulation + final standings

---

## 12) Minimal First Milestone
If we want to minimize risk, start with a **single race**:
1) Snapshot + normalize for one GP
2) Track reference + telemetry projection
3) Baseline reconstruction and validation
4) Insert AI driver + run a few strategy evaluations

Once that is stable, scale to the full season.
