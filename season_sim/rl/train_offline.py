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
from season_sim.rl.build_offline_dataset import build_offline_dataset
from season_sim.rl.env import RaceEnv, RaceEnvConfig
from season_sim.rl.offline_fqi import choose_action, save_policy, train_fqi


def evaluate_policy(events: Sequence[str], q_table: np.ndarray, discretizer, episodes: int, seed: int) -> Dict:
    rows = []
    for event_idx, event in enumerate(events):
        for ep in range(episodes):
            env = RaceEnv(event, config=RaceEnvConfig(seed=seed + event_idx * 100 + ep, noise_std=0.0))
            obs = env.reset()
            done = False
            total_reward = 0.0
            info = {}
            while not done:
                action = choose_action(q_table, discretizer, obs)
                obs, reward, done, info = env.step(action)
                total_reward += reward
            rows.append(
                {
                    "event": event,
                    "episode": ep,
                    "position": int(info.get("position", 99)),
                    "points": float(info.get("points", 0.0)),
                    "total_reward": float(total_reward),
                }
            )

    # Event-level and aggregate summary
    out = {"episodes": rows, "events": {}, "aggregate": {}}
    if not rows:
        return out

    for event in events:
        e_rows = [r for r in rows if r["event"] == event]
        if not e_rows:
            continue
        out["events"][event] = {
            "mean_position": float(np.mean([r["position"] for r in e_rows])),
            "mean_points": float(np.mean([r["points"] for r in e_rows])),
            "mean_reward": float(np.mean([r["total_reward"] for r in e_rows])),
        }

    out["aggregate"] = {
        "mean_position": float(np.mean([r["position"] for r in rows])),
        "mean_points": float(np.mean([r["points"] for r in rows])),
        "mean_reward": float(np.mean([r["total_reward"] for r in rows])),
    }
    return out


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train offline FQI baseline on mini-season dataset")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--episodes-per-event", type=int, default=24)
    parser.add_argument("--fqi-iters", type=int, default=50)
    parser.add_argument("--gamma", type=float, default=0.985)
    parser.add_argument("--bins", type=int, default=7)
    parser.add_argument("--eval-episodes", type=int, default=5)
    parser.add_argument("--out-dir", default="season_sim/rl/out/offline_fqi/mini_season_seed2026")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events: Iterable[str] = requested if requested else MINI_SEASON_EVENTS
    events = list(events)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    dataset_path = build_offline_dataset(
        events=events,
        episodes_per_event=args.episodes_per_event,
        seed=args.seed,
        out_dir=out_dir,
    )

    blob = np.load(dataset_path)
    obs = blob["obs"]
    actions = blob["actions"]
    rewards = blob["rewards"]
    next_obs = blob["next_obs"]
    dones = blob["dones"]

    num_actions = int(np.max(actions) + 1)
    q_table, discretizer, logs = train_fqi(
        obs=obs,
        actions=actions,
        rewards=rewards,
        next_obs=next_obs,
        dones=dones,
        num_actions=num_actions,
        iterations=args.fqi_iters,
        gamma=args.gamma,
        bins=args.bins,
    )

    policy_path = out_dir / "policy_weights.npz"
    save_policy(str(policy_path), q_table, discretizer)

    log_path = out_dir / "train_log.jsonl"
    with log_path.open("w") as f:
        for row in logs:
            f.write(json.dumps(row) + "\n")

    eval_summary = evaluate_policy(events=events, q_table=q_table, discretizer=discretizer, episodes=args.eval_episodes, seed=args.seed)

    results = {
        "seed": int(args.seed),
        "events": events,
        "episodes_per_event": int(args.episodes_per_event),
        "fqi_iters": int(args.fqi_iters),
        "gamma": float(args.gamma),
        "bins": int(args.bins),
        "dataset_transitions": int(len(actions)),
        "train_last": logs[-1] if logs else None,
        "evaluation": eval_summary,
        "artifacts": {
            "dataset": str(dataset_path),
            "train_log": str(log_path),
            "policy": str(policy_path),
        },
    }

    results_path = out_dir / "results.json"
    results_path.write_text(json.dumps(results, indent=2))

    print(f"Wrote {log_path}")
    print(f"Wrote {results_path}")
    print(f"Wrote {policy_path}")


if __name__ == "__main__":
    main()
