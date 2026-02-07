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

Offline RL baseline:
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/train_log.jsonl`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/results.json`
- `/Users/m1pro/Downloads/Projects/heath/season_sim/rl/out/offline_fqi/mini_season_seed2026/policy_weights.npz`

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

## Notes

- Existing full-season scripts are still available.
- Demo flow is additive and centered on shipped mini-season data.
- Large raw/full-season data remains ignored via `.gitignore`.
