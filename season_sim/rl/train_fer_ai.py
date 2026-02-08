from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != SCRIPT_DIR]
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name, canonical_event_slug
from season_sim.rl.env import RaceEnv, RaceEnvConfig
from season_sim.rl.offline_fqi import choose_action, save_policy, train_fqi


def _epsilon_for_round(round_idx: int, total_rounds: int, start: float, end: float) -> float:
    if total_rounds <= 1:
        return float(end)
    alpha = float(round_idx) / float(total_rounds - 1)
    return float(start + alpha * (end - start))


def _rollout_dataset(
    env: RaceEnv,
    episodes: int,
    rng: np.random.Generator,
    epsilon: float,
    policy_action_fn: Optional[Callable[[np.ndarray], int]],
) -> Dict[str, np.ndarray]:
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
            if policy_action_fn is None or rng.random() < epsilon:
                action = int(rng.integers(0, len(env.action_map)))
            else:
                action = int(policy_action_fn(obs))
            next_obs, reward, done, _ = env.step(action)

            obs_buf.append(np.asarray(obs, dtype=np.float32))
            action_buf.append(action)
            reward_buf.append(float(reward))
            next_obs_buf.append(np.asarray(next_obs, dtype=np.float32))
            done_buf.append(int(done))
            episode_buf.append(int(ep))
            step_buf.append(int(step))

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


def _lap_records_to_replay(track_len: float, lap_records: List[Dict], fallback_state: str = "GREEN") -> Dict:
    times = [0.0]
    progress = [0.0]
    dists = [0.0]
    laps = [1]
    states = [fallback_state]
    compound_by_lap: Dict[int, str] = {}
    pit_laps = []

    for rec in lap_records:
        lap = int(rec.get("lap", 1))
        lap_time = max(0.1, float(rec.get("lap_time_s", 0.1)))
        state = str(rec.get("race_state", fallback_state))
        compound = rec.get("compound_after_action") or rec.get("compound_before_lap") or "UNKNOWN"
        compound_by_lap[lap] = str(compound)
        if rec.get("pit_stop"):
            pit_laps.append(lap)

        n_points = max(1, int(np.ceil(lap_time)))
        dt = lap_time / n_points
        for i in range(1, n_points + 1):
            t_next = times[-1] + dt
            progress_next = (lap - 1) * track_len + (track_len * i / n_points if track_len > 0 else 0.0)
            s_next = (progress_next % track_len) if track_len > 0 else 0.0
            times.append(float(t_next))
            progress.append(float(progress_next))
            dists.append(float(s_next))
            laps.append(int(lap))
            states.append(state)

    return {
        "t": times,
        "progress": progress,
        "s": dists,
        "lap": laps,
        "state": states,
        "compound_by_lap": {str(k): v for k, v in compound_by_lap.items()},
        "pit_laps": sorted(set(int(x) for x in pit_laps)),
        "track_length_m": float(track_len),
    }


def _evaluate_policy(
    event: str,
    action_fn: Callable[[np.ndarray], int],
    eval_episodes: int,
    seed: int,
) -> Dict:
    episodes = []
    replay_payloads: List[Dict] = []
    for ep in range(eval_episodes):
        env = RaceEnv(
            event,
            driver_code="FER_AI",
            config=RaceEnvConfig(seed=seed + ep, noise_std=0.0, observation_mode="team_wall"),
        )
        obs = env.reset()
        done = False
        total_reward = 0.0
        lap_records: List[Dict] = []
        info: Dict = {}
        while not done:
            action = int(action_fn(obs))
            obs, reward, done, info = env.step(action)
            total_reward += float(reward)
            lap_records.append(
                {
                    "action_idx": int(action),
                    "lap": int(info.get("lap_completed", 0)),
                    "lap_time_s": float(info.get("lap_time_s", 0.0)),
                    "cumulative_time_s": float(info.get("cumulative_time_s", 0.0)),
                    "race_state": str(info.get("race_state", "GREEN")),
                    "compound_before_lap": str(info.get("compound_before_lap", "")),
                    "compound_after_action": str(info.get("compound_after_action", "")),
                    "pit_stop": bool(info.get("pit_stop", False)),
                }
            )

        episodes.append(
            {
                "episode": int(ep),
                "position": int(info.get("position", 99)),
                "points": float(info.get("points", 0.0)),
                "total_reward": float(total_reward),
                "total_time_s": float(info.get("total_time", 0.0)),
                "lap_records": lap_records,
            }
        )

        replay = _lap_records_to_replay(track_len=float(env.track_length), lap_records=lap_records)
        replay_payloads.append(
            {
                "episode": int(ep),
                "event": event,
                "driver": "FER_AI",
                **replay,
            }
        )

    mean_position = float(np.mean([e["position"] for e in episodes])) if episodes else None
    mean_points = float(np.mean([e["points"] for e in episodes])) if episodes else None
    mean_reward = float(np.mean([e["total_reward"] for e in episodes])) if episodes else None
    mean_time = float(np.mean([e["total_time_s"] for e in episodes])) if episodes else None

    return {
        "episodes": episodes,
        "aggregate": {
            "mean_position": mean_position,
            "mean_points": mean_points,
            "mean_reward": mean_reward,
            "mean_total_time_s": mean_time,
        },
        "replays": replay_payloads,
    }


def _write_jsonl(path: Path, rows: List[Dict]) -> None:
    with path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def _round_score(summary: Dict) -> Tuple[float, float, float]:
    agg = summary.get("aggregate", {})
    points = float(agg.get("mean_points") or 0.0)
    pos = float(agg.get("mean_position") or 99.0)
    reward = float(agg.get("mean_reward") or -1e9)
    return (points, -pos, reward)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Round-based FER_AI training with saved per-lap replay artifacts")
    parser.add_argument("--event", default="Saudi Arabian Grand Prix", help="Event name or slug")
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--episodes-per-round", type=int, default=48)
    parser.add_argument("--eval-episodes", type=int, default=3)
    parser.add_argument("--fqi-iters", type=int, default=80)
    parser.add_argument("--gamma", type=float, default=0.988)
    parser.add_argument("--bins", type=int, default=9)
    parser.add_argument("--epsilon-start", type=float, default=0.50)
    parser.add_argument("--epsilon-end", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out-dir", default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    event = canonical_event_name(args.event)
    event_slug = canonical_event_slug(event)
    out_dir = Path(args.out_dir) if args.out_dir else Path(f"season_sim/rl/out/fer_ai/{event_slug}_seed{args.seed}")
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(args.seed)

    best = {"round": None, "score": None}
    round_rows = []
    latest_policy = None
    latest_disc = None

    for r in range(int(args.rounds)):
        round_dir = out_dir / f"training_{r:03d}"
        round_dir.mkdir(parents=True, exist_ok=True)
        epsilon = _epsilon_for_round(r, int(args.rounds), float(args.epsilon_start), float(args.epsilon_end))

        env = RaceEnv(
            event,
            driver_code="FER_AI",
            config=RaceEnvConfig(seed=args.seed + r, noise_std=0.0, observation_mode="team_wall"),
        )

        if latest_policy is None:
            action_fn = None
        else:
            action_fn = lambda obs: choose_action(latest_policy, latest_disc, obs)

        dataset = _rollout_dataset(
            env=env,
            episodes=int(args.episodes_per_round),
            rng=rng,
            epsilon=epsilon,
            policy_action_fn=action_fn,
        )

        np.savez_compressed(round_dir / "offline_dataset.npz", **dataset)
        (round_dir / "dataset_meta.json").write_text(
            json.dumps(
                {
                    "event": event,
                    "round": int(r),
                    "seed": int(args.seed),
                    "epsilon": float(epsilon),
                    "episodes_per_round": int(args.episodes_per_round),
                    "transitions": int(len(dataset["actions"])),
                },
                indent=2,
            )
        )

        num_actions = int(np.max(dataset["actions"]) + 1) if len(dataset["actions"]) else 1
        q_table, discretizer, logs = train_fqi(
            obs=dataset["obs"],
            actions=dataset["actions"],
            rewards=dataset["rewards"],
            next_obs=dataset["next_obs"],
            dones=dataset["dones"],
            num_actions=num_actions,
            iterations=int(args.fqi_iters),
            gamma=float(args.gamma),
            bins=int(args.bins),
        )
        latest_policy, latest_disc = q_table, discretizer

        save_policy(str(round_dir / "policy_weights.npz"), q_table, discretizer)
        _write_jsonl(round_dir / "train_log.jsonl", logs)

        eval_summary = _evaluate_policy(
            event=event,
            action_fn=lambda obs: choose_action(q_table, discretizer, obs),
            eval_episodes=int(args.eval_episodes),
            seed=args.seed + r * 100,
        )

        for episode in eval_summary["episodes"]:
            ep_idx = int(episode["episode"])
            lap_path = round_dir / f"lap_trace_episode_{ep_idx:02d}.jsonl"
            _write_jsonl(lap_path, episode["lap_records"])

        for replay in eval_summary["replays"]:
            ep_idx = int(replay["episode"])
            replay_path = round_dir / f"fer_ai_replay_episode_{ep_idx:02d}.json"
            replay_path.write_text(json.dumps(replay, indent=2))

        summary_path = round_dir / "results.json"
        payload = {
            "event": event,
            "event_slug": event_slug,
            "round": int(r),
            "epsilon": float(epsilon),
            "fqi_iters": int(args.fqi_iters),
            "gamma": float(args.gamma),
            "bins": int(args.bins),
            "evaluation": {
                "aggregate": eval_summary["aggregate"],
                "episodes": [
                    {k: v for k, v in ep.items() if k != "lap_records"} for ep in eval_summary["episodes"]
                ],
            },
            "artifacts": {
                "policy": str(round_dir / "policy_weights.npz"),
                "train_log": str(round_dir / "train_log.jsonl"),
                "dataset": str(round_dir / "offline_dataset.npz"),
            },
        }
        summary_path.write_text(json.dumps(payload, indent=2))

        row = {
            "round": int(r),
            "epsilon": float(epsilon),
            **eval_summary["aggregate"],
            "round_dir": str(round_dir),
        }
        round_rows.append(row)

        score = _round_score(eval_summary)
        if best["score"] is None or score > best["score"]:
            best = {"round": int(r), "score": score}

    _write_jsonl(out_dir / "training_log.jsonl", round_rows)
    best_round = int(best["round"]) if best["round"] is not None else 0
    manifest = {
        "event": event,
        "event_slug": event_slug,
        "seed": int(args.seed),
        "rounds": int(args.rounds),
        "best_round": best_round,
        "goal": "maximize mean_points, then minimize mean_position, then maximize mean_reward",
        "outputs": {
            "training_log": str(out_dir / "training_log.jsonl"),
            "best_round_dir": str(out_dir / f"training_{best_round:03d}"),
        },
    }
    (out_dir / "training_manifest.json").write_text(json.dumps(manifest, indent=2))

    print(f"Wrote {out_dir / 'training_log.jsonl'}")
    print(f"Wrote {out_dir / 'training_manifest.json'}")
    print(f"Best round: training_{best_round:03d}")


if __name__ == "__main__":
    main()
