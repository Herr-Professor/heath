# Heath

Heath is a local Formula 1 telemetry and strategy lab. It combines:

- a shipped 3-race mini-season demo dataset
- telemetry-driven race reconstruction and validation
- an offline RL baseline for race strategy
- round-based `FER_AI` training artifacts
- a Flask viewer for race playback and a dedicated FER_AI training lab

Mini-season events:

- `Saudi Arabian Grand Prix`
- `Monaco Grand Prix`
- `United States Grand Prix`

## What You Can Do

- Run the full mini-season pipeline end to end.
- Validate reconstructed race order and gap accuracy against the shipped lap-time truth.
- Train the offline FQI baseline on the mini-season benchmark.
- Train `FER_AI` round by round on a target event and inspect saved episodes.
- Visualize replay output in the browser, including a FER_AI lab with:
  - round curves
  - lap-by-lap traces
  - circuit playback
  - `Full Circuit` and `Follow Car` zoom modes
  - speed, race distance, track distance, and nearby-car context

## Quickstart

Create a local environment and install the runtime dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install pandas pyarrow flask numpy
```

Run the full demo:

```bash
make demo
```

This runs:

1. runtime parquet build from the shipped demo source
2. track reference generation
3. telemetry progress projection
4. SC/VSC inference
5. race reconstruction
6. validation report generation
7. offline RL baseline training
8. race-frame generation
9. the Flask viewer

Viewer routes:

- main race viewer: [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
- FER_AI training lab: [http://127.0.0.1:5000/fer-ai](http://127.0.0.1:5000/fer-ai)

## Main Commands

Run everything:

```bash
make demo
```

Force a rebuild:

```bash
make demo OVERWRITE=1
```

Pipeline only, no web server:

```bash
make demo-pipeline
```

Validation only:

```bash
make demo-validate
```

Offline RL baseline only:

```bash
make demo-rl
```

Run a custom non-benchmark config:

```bash
python3 season_sim/demo/run_demo.py \
  --allow-benchmark-overrides \
  --event "Monaco Grand Prix" \
  --seed 1337 \
  --fps 6 \
  --no-viewer
```

The default benchmark lock lives in `season_sim/config/benchmark_v1.json`.

## FER_AI Workflow

### 1. Export the event target

```bash
make fer-ai-targets FER_EVENT="Saudi Arabian Grand Prix"
```

Equivalent direct command:

```bash
python3 -m season_sim.rl.export_event_targets --event "Saudi Arabian Grand Prix"
```

Outputs:

- `season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_laptimes.csv`
- `season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_driver_summary.csv`
- `season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_target_report.md`
- `season_sim/rl/out/targets/Saudi_Arabian_Grand_Prix_target_report.json`

### 2. Train FER_AI in rounds

```bash
make fer-ai-train \
  FER_EVENT="Saudi Arabian Grand Prix" \
  SEED=2026 \
  FER_ROUNDS=24 \
  FER_EPISODES_PER_ROUND=96 \
  FER_FQI_ITERS=120 \
  FER_EVAL_EPISODES=5
```

Equivalent direct command:

```bash
python3 -m season_sim.rl.train_fer_ai \
  --event "Saudi Arabian Grand Prix" \
  --rounds 24 \
  --episodes-per-round 96 \
  --fqi-iters 120 \
  --eval-episodes 5 \
  --seed 2026
```

Round artifacts are written under:

- `season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/`

Per round you get files such as:

- `training_000/results.json`
- `training_000/train_log.jsonl`
- `training_000/lap_trace_episode_00.jsonl`
- `training_000/fer_ai_replay_episode_00.json`

Run-level summaries include:

- `training_log.jsonl`
- `training_manifest.json`

### 3. Inspect training in the web app

Launch the app:

```bash
python3 -m season_sim.webapp.app
```

Open [http://127.0.0.1:5000/fer-ai](http://127.0.0.1:5000/fer-ai) to inspect:

- saved runs
- round metrics
- FQI diagnostics
- episode traces
- circuit playback for FER_AI only or with the field

### 4. Export a FER_AI replay into the main race viewer

```bash
make fer-ai-replay \
  FER_EVENT="Saudi Arabian Grand Prix" \
  FPS=10 \
  REPLAY="season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/training_007/fer_ai_replay_episode_00.json" \
  OUTPUT_SLUG="Saudi_Arabian_Grand_Prix__training_007"
```

Equivalent direct command:

```bash
python3 season_sim/webapp/data/prepare_race_frames.py \
  --event "Saudi Arabian Grand Prix" \
  --fps 10 \
  --fer-ai-replay "season_sim/rl/out/fer_ai/Saudi_Arabian_Grand_Prix_seed2026/training_007/fer_ai_replay_episode_00.json" \
  --output-slug "Saudi_Arabian_Grand_Prix__training_007"
```

Then launch the viewer and select the generated event slug.

## Important Paths

Shipped demo data:

- `season_sim/demo_data/mini_season/laptimes.parquet`
- `season_sim/demo_data/mini_season/telemetry_2hz.parquet`
- `season_sim/demo_data/mini_season/race_control_truth.parquet`

Runtime parquet outputs:

- `season_sim/data/parquet/laptimes/`
- `season_sim/data/parquet/telemetry/`

Validation outputs:

- `season_sim/data/cache/reconstruction/mini_season_validation.json`
- `season_sim/data/cache/reconstruction/mini_season_validation.md`

Offline RL outputs:

- `season_sim/rl/out/offline_fqi/mini_season_seed2026/train_log.jsonl`
- `season_sim/rl/out/offline_fqi/mini_season_seed2026/results.json`
- `season_sim/rl/out/offline_fqi/mini_season_seed2026/policy_weights.npz`

Viewer frame cache:

- `season_sim/data/cache/race_frames/*.jsonl`
- `season_sim/data/cache/race_frames/*.meta.json`

## Repository Map

- `season_sim/demo/`: end-to-end demo orchestration
- `season_sim/sim/`: reconstruction, validation, track, and race-state modeling
- `season_sim/rl/`: offline RL baseline, FER_AI training, and exported artifacts
- `season_sim/webapp/`: Flask API plus static viewer assets
- `season_sim/eval/`: regression and integration tests
- `season_sim/config/`: locked benchmark configuration

## Notes

- The repo is local-first and ships a small benchmark dataset rather than a full raw season dump.
- Cached race frames are generated outputs and may not exist for every FER_AI replay until you export them.
- The FER_AI lab can still visualize supported runs directly from saved replay artifacts, even when a dedicated race-frame export has not been generated yet.
