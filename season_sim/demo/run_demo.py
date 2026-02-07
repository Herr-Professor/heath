from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import MINI_SEASON_EVENTS, canonical_event_name, canonical_event_slug
from season_sim.common.paths import RACE_FRAMES_ROOT, REPO_ROOT


def _run(cmd: List[str]) -> None:
    print(f"[demo] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def run_pipeline(events: List[str], fps: int, seed: int, overwrite: bool, skip_rl: bool = False) -> None:
    py = sys.executable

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
        _run([
            py,
            "-m",
            "season_sim.rl.train_offline",
            *event_args,
            "--seed",
            str(seed),
            "--out-dir",
            out_dir,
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
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events: Iterable[str] = requested if requested else MINI_SEASON_EVENTS
    events = list(events)

    run_pipeline(events=events, fps=args.fps, seed=args.seed, overwrite=args.overwrite, skip_rl=args.skip_rl)

    if not args.no_viewer:
        py = sys.executable
        _run([py, "-m", "season_sim.webapp.app"])


if __name__ == "__main__":
    main()
