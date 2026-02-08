# Heath - Mini-Season Telemetry Simulator + Validated Replay + Offline RL Baseline

This repository now ships a deterministic **mini-season** demo (3 races) with:
- telemetry-driven reconstruction
- validation metrics against reality
- offline RL baseline (FQI)
- replay viewer

Mini-season events:
- `Saudi Arabian Grand Prix`
- `Monaco Grand Prix`
- `United States Grand Prix`

## Quickstart

Install dependencies:

```bash
python3 -m pip install pandas pyarrow flask numpy
```

Run everything:

```bash
make demo
```

`make demo` executes:
1. build runtime parquet from shipped mini-season source data
2. track reference generation
3. telemetry progress projection
4. SC/VSC inference
5. race reconstruction
6. validation report generation
7. offline RL baseline training (FQI)
8. race-frame generation for viewer
9. launch viewer at [http://127.0.0.1:5000](http://127.0.0.1:5000)

Benchmark defaults are locked via:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/config/benchmark_v1.json`

`make demo` enforces this locked config (events, seed, fps, offline-RL hyperparameters).  
To run a custom non-benchmark config, pass:

```bash
python3 season_sim/demo/run_demo.py --allow-benchmark-overrides --event "Monaco Grand Prix" --seed 1337 --fps 6 --no-viewer
```

For pipeline only (no web server):

```bash
make demo-pipeline
```

Validation only:

```bash
make demo-validate
```

RL only:

```bash
make demo-rl
```

## Shipped Demo Dataset

Tracked source data lives in:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/demo_data/mini_season/laptimes.parquet`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/demo_data/mini_season/telemetry_2hz.parquet`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/demo_data/mini_season/race_control_truth.parquet`

These are transformed into runtime partitions under ignored paths:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/parquet/laptimes`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/parquet/telemetry`

## Headline Outputs

Validation:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/reconstruction/mini_season_validation.json`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/reconstruction/mini_season_validation.md`

Validation now includes:
- `finish_order_accuracy`
- `median_gap_error_s`
- `gap_ade_s`
- `gap_fde_s`
- `interaction_bins` (`pit_window_overlap`, `sc_vsc_restart`, `close_gap_battle`)

Offline RL baseline:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/train_log.jsonl`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/results.json`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/policy_weights.npz`

RL results include side-by-side policy rows for:
- `offline_fqi`
- `behavior_cloning`
- `heuristic`

Viewer frames:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/race_frames/*.jsonl`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/race_frames/*.meta.json`

## Core Interfaces

- `make demo`
- `python3 season_sim/demo/run_demo.py --events ... --fps 10 --seed 2026 --no-viewer --overwrite`
- `python3 season_sim/sim/track_reference.py --events ... --overwrite`
- `python3 season_sim/sim/progress_model.py --events ... --overwrite`
- `python3 season_sim/sim/sc_vsc_infer.py --events ... --overwrite`
- `python3 season_sim/sim/race_reconstruction.py --events ... --overwrite`
- `python3 season_sim/sim/validate_reconstruction.py --events ...`
- `python3 -m season_sim.rl.train_offline --events ... --seed 2026`

## FER_AI Training Workflow

### 1) Inspect the target first (all drivers, every lap, Saudi GP)

```bash
python3 -m season_sim.rl.export_event_targets --event "Saudi Arabian Grand Prix"
# or:
make fer-ai-targets FER_EVENT="Saudi Arabian Grand Prix"
```

This writes:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_laptimes.csv`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_driver_summary.csv`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_target_report.md`

### 2) Train FER_AI in rounds (training_000, training_001, ...)

Use this to push for strongest results (more rounds + more data):

```bash
python3 -m season_sim.rl.train_fer_ai \
  --event "Saudi Arabian Grand Prix" \
  --rounds 24 \
  --episodes-per-round 96 \
  --fqi-iters 120 \
  --eval-episodes 5 \
  --seed 2026
# or:
make fer-ai-train \
  FER_EVENT="Saudi Arabian Grand Prix" \
  SEED=2026 \
  FER_ROUNDS=24 \
  FER_EPISODES_PER_ROUND=96 \
  FER_FQI_ITERS=120 \
  FER_EVAL_EPISODES=5
```

Artifacts are saved under:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/`

Per round you get:
- `training_000/results.json`
- `training_000/train_log.jsonl`
- `training_000/lap_trace_episode_00.jsonl` (lap-by-lap FER_AI behavior)
- `training_000/fer_ai_replay_episode_00.json` (viewer-replay ready)

Global:
- `training_log.jsonl` (round-by-round summary)
- `training_manifest.json` (best round index)

### 3) Replay any trained round in the web app

Example (render `training_007`, episode 0 into a separate viewer event slug):

```bash
python3 season_sim/webapp/data/prepare_race_frames.py \
  --event "Saudi Arabian Grand Prix" \
  --fps 10 \
  --fer-ai-replay season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/training_007/fer_ai_replay_episode_00.json \
  --output-slug Saudi_Arabian_Grand_Prix__training_007
# or:
make fer-ai-replay \
  FER_EVENT="Saudi Arabian Grand Prix" \
  FPS=10 \
  REPLAY="season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/training_007/fer_ai_replay_episode_00.json" \
  OUTPUT_SLUG="Saudi_Arabian_Grand_Prix__training_007"
```

Then launch viewer:

```bash
python3 -m season_sim.webapp.app
```

Pick `Saudi_Arabian_Grand_Prix__training_007` in the events dropdown.

## Notes

- Existing full-season scripts are still available.
- Demo flow is additive and centered on shipped mini-season data.
- Large raw/full-season data remains ignored via `.gitignore`.
