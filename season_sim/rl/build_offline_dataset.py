from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != SCRIPT_DIR]
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import MINI_SEASON_EVENTS, canonical_event_name
from season_sim.rl.env import RaceEnv, RaceEnvConfig


def collect_transitions_for_event(
    event: str,
    episodes: int,
    seed: int,
    epsilon: float = 0.35,
) -> Dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    env = RaceEnv(event, config=RaceEnvConfig(seed=seed, noise_std=0.0))

    obs_buf: List[np.ndarray] = []
    action_buf: List[int] = []
    reward_buf: List[float] = []
    next_obs_buf: List[np.ndarray] = []
    done_buf: List[int] = []
    episode_buf: List[int] = []
    step_buf: List[int] = []

    for ep in range(episodes):
        obs = env.reset()
        done = False
        step = 0
        while not done:
            if rng.random() < epsilon:
                action = int(rng.integers(0, len(env.action_map)))
            else:
                # Heuristic behavior policy: avoid pit and prefer neutral pace.
                action = 3  # pace=0, pit=0, compound=0

            next_obs, reward, done, _ = env.step(action)

            obs_buf.append(np.asarray(obs, dtype=np.float32))
            action_buf.append(action)
            reward_buf.append(float(reward))
            next_obs_buf.append(np.asarray(next_obs, dtype=np.float32))
            done_buf.append(int(done))
            episode_buf.append(ep)
            step_buf.append(step)

            obs = next_obs
            step += 1

    return {
        "obs": np.asarray(obs_buf, dtype=np.float32),
        "actions": np.asarray(action_buf, dtype=np.int32),
        "rewards": np.asarray(reward_buf, dtype=np.float32),
        "next_obs": np.asarray(next_obs_buf, dtype=np.float32),
        "dones": np.asarray(done_buf, dtype=np.int8),
        "episode": np.asarray(episode_buf, dtype=np.int32),
        "step": np.asarray(step_buf, dtype=np.int32),
    }


def build_offline_dataset(
    events: Sequence[str],
    episodes_per_event: int,
    seed: int,
    out_dir: Path,
    epsilon: float = 0.35,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)

    event_arrays = []
    event_ids = []
    for idx, event in enumerate(events):
        data = collect_transitions_for_event(
            event=event,
            episodes=episodes_per_event,
            seed=seed + idx * 17,
            epsilon=epsilon,
        )
        event_id = np.full((len(data["actions"]),), idx, dtype=np.int32)
        event_arrays.append(data)
        event_ids.append(event_id)

    keys = ["obs", "actions", "rewards", "next_obs", "dones", "episode", "step"]
    merged = {k: np.concatenate([d[k] for d in event_arrays], axis=0) for k in keys}
    merged["event_id"] = np.concatenate(event_ids, axis=0)

    out_path = out_dir / "offline_dataset.npz"
    np.savez_compressed(out_path, **merged)

    meta = {
        "events": list(events),
        "episodes_per_event": int(episodes_per_event),
        "seed": int(seed),
        "epsilon": float(epsilon),
        "transitions": int(len(merged["actions"])),
        "obs_dim": int(merged["obs"].shape[1]),
        "num_actions": int(np.max(merged["actions"]) + 1),
    }
    (out_dir / "dataset_meta.json").write_text(json.dumps(meta, indent=2))
    return out_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build offline transitions from mini-season env rollouts")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--episodes-per-event", type=int, default=24)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--epsilon", type=float, default=0.35)
    parser.add_argument("--out-dir", default="season_sim/rl/out/offline_fqi/mini_season_seed2026")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events: Iterable[str] = requested if requested else MINI_SEASON_EVENTS

    out_path = build_offline_dataset(
        events=list(events),
        episodes_per_event=args.episodes_per_event,
        seed=args.seed,
        out_dir=Path(args.out_dir),
        epsilon=args.epsilon,
    )
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
