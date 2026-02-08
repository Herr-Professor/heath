from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Mapping

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import MINI_SEASON_EVENTS, canonical_event_name, canonical_event_slug
from season_sim.common.paths import RACE_FRAMES_ROOT, REPO_ROOT


def _run(cmd: List[str]) -> None:
    print(f"[demo] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def _load_benchmark_config(path: Path) -> Dict:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict):
        return {}
    return payload


def _resolve_locked_benchmark(config: Mapping) -> Dict:
    events = [canonical_event_name(e) for e in config.get("events", MINI_SEASON_EVENTS)]
    seed = int(config.get("seed", 2026))
    fps = int(config.get("fps", 10))
    offline_rl = dict(config.get("offline_rl", {}))
    return {"events": events, "seed": seed, "fps": fps, "offline_rl": offline_rl}


def run_pipeline(
    events: List[str],
    fps: int,
    seed: int,
    overwrite: bool,
    skip_rl: bool = False,
    rl_config: Mapping | None = None,
) -> None:
    py = sys.executable
    rl_config = dict(rl_config or {})

    event_args = []
    for e in events:
        event_args.extend(["--event", e])

    overwrite_flag = ["--overwrite"] if overwrite else []

    _run([py, "season_sim/demo/build_parquet.py", *event_args, *overwrite_flag])
    _run([py, "season_sim/sim/track_reference.py", *event_args, *overwrite_flag])
    _run([py, "season_sim/sim/progress_model.py", *event_args, *overwrite_flag])
    _run([py, "season_sim/sim/sc_vsc_infer.py", *event_args, *overwrite_flag])
    _run([py, "season_sim/sim/race_reconstruction.py", *event_args, *overwrite_flag])
    _run([py, "season_sim/sim/validate_reconstruction.py", *event_args])

    if not skip_rl:
        out_dir = f"season_sim/rl/out/offline_fqi/mini_season_seed{seed}"
        rl_args: List[str] = []
        if "episodes_per_event" in rl_config:
            rl_args.extend(["--episodes-per-event", str(int(rl_config["episodes_per_event"]))])
        if "fqi_iters" in rl_config:
            rl_args.extend(["--fqi-iters", str(int(rl_config["fqi_iters"]))])
        if "gamma" in rl_config:
            rl_args.extend(["--gamma", str(float(rl_config["gamma"]))])
        if "bins" in rl_config:
            rl_args.extend(["--bins", str(int(rl_config["bins"]))])
        if "eval_episodes" in rl_config:
            rl_args.extend(["--eval-episodes", str(int(rl_config["eval_episodes"]))])
        _run([
            py,
            "-m",
            "season_sim.rl.train_offline",
            *event_args,
            "--seed",
            str(seed),
            "--out-dir",
            out_dir,
            *rl_args,
        ])

    for event in events:
        slug = canonical_event_slug(event)
        frames_path = RACE_FRAMES_ROOT / f"{slug}.jsonl"
        meta_path = RACE_FRAMES_ROOT / f"{slug}.meta.json"
        if frames_path.exists() and meta_path.exists() and not overwrite:
            print(f"[demo] skip frames for {slug} (already exists)")
            continue
        _run(
            [
                py,
                "season_sim/webapp/data/prepare_race_frames.py",
                "--event",
                slug,
                "--fps",
                str(fps),
            ]
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the mini-season end-to-end demo pipeline")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--fps", type=int, default=10)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--no-viewer", action="store_true", help="Run pipeline only; do not launch Flask viewer")
    parser.add_argument("--skip-rl", action="store_true", help="Skip offline RL stage")
    parser.add_argument(
        "--benchmark-config",
        default="season_sim/config/benchmark_v1.json",
        help="Locked benchmark configuration file",
    )
    parser.add_argument(
        "--allow-benchmark-overrides",
        action="store_true",
        help="Allow overriding locked benchmark events/seed/fps from CLI",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    benchmark_cfg = _load_benchmark_config(Path(args.benchmark_config))
    locked = _resolve_locked_benchmark(benchmark_cfg)

    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events: Iterable[str] = requested if requested else locked["events"]
    events = list(events)

    seed = int(args.seed)
    fps = int(args.fps)
    if not args.allow_benchmark_overrides:
        if requested and events != locked["events"]:
            raise SystemExit(
                "Requested events differ from locked benchmark. "
                "Use --allow-benchmark-overrides to run a non-benchmark configuration."
            )
        if seed != locked["seed"]:
            raise SystemExit(
                f"Seed {seed} differs from locked benchmark seed {locked['seed']}. "
                "Use --allow-benchmark-overrides to run a non-benchmark configuration."
            )
        if fps != locked["fps"]:
            raise SystemExit(
                f"FPS {fps} differs from locked benchmark FPS {locked['fps']}. "
                "Use --allow-benchmark-overrides to run a non-benchmark configuration."
            )
        events = list(locked["events"])
        seed = int(locked["seed"])
        fps = int(locked["fps"])

    run_pipeline(
        events=events,
        fps=fps,
        seed=seed,
        overwrite=args.overwrite,
        skip_rl=args.skip_rl,
        rl_config=locked.get("offline_rl", {}),
    )

    if not args.no_viewer:
        py = sys.executable
        _run([py, "-m", "season_sim.webapp.app"])


if __name__ == "__main__":
    main()
