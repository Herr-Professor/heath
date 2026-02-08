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
from season_sim.rl.offline_fqi import Discretizer, choose_action, save_policy, train_fqi


def evaluate_policy(events: Sequence[str], action_fn, episodes: int, seed: int) -> Dict:
    rows = []
    for event_idx, event in enumerate(events):
        for ep in range(episodes):
            env = RaceEnv(event, config=RaceEnvConfig(seed=seed + event_idx * 100 + ep, noise_std=0.0))
            obs = env.reset()
            done = False
            total_reward = 0.0
            info = {}
            while not done:
                action = int(action_fn(obs))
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


def fit_behavior_cloning(obs: np.ndarray, actions: np.ndarray, bins: int) -> Dict:
    obs = np.asarray(obs, dtype=np.float32)
    actions = np.asarray(actions, dtype=np.int32)
    num_actions = int(np.max(actions) + 1)

    discretizer = Discretizer.fit(obs, bins=bins)
    state_ids = discretizer.transform(obs, create=True)
    num_states = len(discretizer.id_to_state)

    counts = np.zeros((num_states, num_actions), dtype=np.int64)
    for sid, action in zip(state_ids, actions):
        counts[int(sid), int(action)] += 1

    state_best_action = np.argmax(counts, axis=1).astype(np.int32) if num_states else np.zeros((0,), dtype=np.int32)
    global_best_action = int(np.argmax(np.bincount(actions, minlength=num_actions)))
    return {
        "discretizer": discretizer,
        "state_best_action": state_best_action,
        "global_best_action": global_best_action,
    }


def choose_bc_action(model: Dict, obs: np.ndarray) -> int:
    discretizer: Discretizer = model["discretizer"]
    sid = discretizer.transform(np.asarray(obs, dtype=np.float32)[None, :], create=False)[0]
    if sid < 0 or sid >= len(model["state_best_action"]):
        return int(model["global_best_action"])
    return int(model["state_best_action"][sid])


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

    eval_offline_fqi = evaluate_policy(
        events=events,
        action_fn=lambda o: choose_action(q_table, discretizer, o),
        episodes=args.eval_episodes,
        seed=args.seed,
    )

    bc_model = fit_behavior_cloning(obs=obs, actions=actions, bins=args.bins)
    eval_behavior_cloning = evaluate_policy(
        events=events,
        action_fn=lambda o: choose_bc_action(bc_model, o),
        episodes=args.eval_episodes,
        seed=args.seed,
    )

    heuristic_action = 3
    eval_heuristic = evaluate_policy(
        events=events,
        action_fn=lambda o: heuristic_action,
        episodes=args.eval_episodes,
        seed=args.seed,
    )

    rows = []
    for policy_name, summary in (
        ("offline_fqi", eval_offline_fqi),
        ("behavior_cloning", eval_behavior_cloning),
        ("heuristic", eval_heuristic),
    ):
        aggregate = summary.get("aggregate", {})
        rows.append(
            {
                "policy": policy_name,
                "mean_position": aggregate.get("mean_position"),
                "mean_points": aggregate.get("mean_points"),
                "mean_reward": aggregate.get("mean_reward"),
            }
        )

    results = {
        "seed": int(args.seed),
        "events": events,
        "episodes_per_event": int(args.episodes_per_event),
        "fqi_iters": int(args.fqi_iters),
        "gamma": float(args.gamma),
        "bins": int(args.bins),
        "dataset_transitions": int(len(actions)),
        "train_last": logs[-1] if logs else None,
        "evaluation": {
            "rows": rows,
            "offline_fqi": eval_offline_fqi,
            "behavior_cloning": eval_behavior_cloning,
            "heuristic": eval_heuristic,
        },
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
