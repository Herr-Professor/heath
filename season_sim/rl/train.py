import argparse
import json
import sys
from pathlib import Path
from typing import Dict

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != SCRIPT_DIR]

try:
    from season_sim.common.paths import CACHE_ROOT as DEFAULT_CACHE_ROOT, RL_OUT_ROOT
    from season_sim.rl.calendar import get_season_event_order
    from season_sim.rl.env import RaceEnv
    from season_sim.rl.policy import MLPPolicy
except ModuleNotFoundError:
    DEFAULT_CACHE_ROOT = Path('season_sim/data/cache')
    RL_OUT_ROOT = Path('season_sim/rl/out')
    from rl.calendar import get_season_event_order
    from rl.env import RaceEnv
    from rl.policy import MLPPolicy


def train_race(env: RaceEnv, policy: MLPPolicy, episodes: int = 200, lr: float = 0.01) -> Dict[str, float]:
    baseline = 0.0
    last_info = {}

    for _ in range(episodes):
        obs = env.reset()
        done = False
        traj = []
        total_reward = 0.0
        info = {}

        while not done:
            action, logp = policy.sample_action(obs)
            next_obs, reward, done, info = env.step(action)
            traj.append((obs, action, logp, reward))
            obs = next_obs
            total_reward += reward

        baseline = 0.9 * baseline + 0.1 * total_reward
        adv = total_reward - baseline

        dW1 = np.zeros_like(policy.W1)
        db1 = np.zeros_like(policy.b1)
        dW2 = np.zeros_like(policy.W2)
        db2 = np.zeros_like(policy.b2)
        for obs, action, logp, reward in traj:
            gW1, gb1, gW2, gb2 = policy.grad_logp(obs, action)
            dW1 += gW1 * adv
            db1 += gb1 * adv
            dW2 += gW2 * adv
            db2 += gb2 * adv

        policy.update((dW1, db1, dW2, db2), lr=lr)
        last_info = info

    return {"last_points": last_info.get("points", 0.0), "last_position": last_info.get("position", 0)}




def train_single(event: str, output_dir: str = str(RL_OUT_ROOT), episodes: int = 200, lr: float = 0.01):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    env = RaceEnv(event)
    policy = MLPPolicy(obs_dim=len(env._obs()), num_actions=len(env.action_map))
    result = train_race(env, policy, episodes=episodes, lr=lr)
    (output / f'{event}_result.json').write_text(json.dumps(result, indent=2))
    policy.save(str(output / f'{event}_policy.npz'))
    print(f"{event}: P{result.get('last_position')} +{result.get('last_points')} pts")


def train_season(cache_root: str = str(DEFAULT_CACHE_ROOT), output_dir: str = str(RL_OUT_ROOT), episodes: int = 200, lr: float = 0.01, pretrain_epochs: int = 3, finetune_episodes: int = 60):
    events = get_season_event_order(Path(cache_root))
    if not events:
        print(f"ERROR: No events found in {cache_root}.")
        return

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    # Initialize policy with a dummy env to get dimensions
    dummy_env = None
    for event in events:
        try:
            dummy_env = RaceEnv(event)
            break
        except ValueError:
            continue
    
    if dummy_env is None:
        print("ERROR: Could not load ANY event environment. Check data.")
        return

    policy = MLPPolicy(obs_dim=len(dummy_env._obs()), num_actions=len(dummy_env.action_map))
    
    season_points = 0.0
    report = []

    # General pretrain (randomized order)
    print(f"Pretraining for {pretrain_epochs} epochs on {len(events)} events...")
    rng = np.random.default_rng(42)
    for epoch in range(pretrain_epochs):
        shuffled = list(events)
        rng.shuffle(shuffled)
        for i, event in enumerate(shuffled):
            try:
                env = RaceEnv(event)
            except ValueError:
                continue
            train_race(env, policy, episodes=max(1, episodes // 4), lr=lr)
        print(f"Pretrain epoch {epoch+1}/{pretrain_epochs} done")

    print(f"Starting Season Simulation ({finetune_episodes} episodes/race)...")
    for event in events:
        try:
            env = RaceEnv(event)
        except ValueError as e:
            print(f"Skipping {event}: {e}")
            continue
            
        # Note: We keep the same policy (transfer learning)
        
        result = train_race(env, policy, episodes=finetune_episodes, lr=lr)
        season_points += result.get('last_points', 0.0)
        report.append({"event": event, **result, "season_points": season_points})
        print(f"{event}: P{result.get('last_position')} +{result.get('last_points')} pts (season {season_points})")

    (output / 'season_report.json').write_text(json.dumps(report, indent=2))
    if policy:
        policy.save(str(output / 'policy_weights.npz'))



if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--event', default='', help='Train a single event (exact name)')
    parser.add_argument('--episodes', type=int, default=200)
    parser.add_argument('--pretrain-epochs', type=int, default=3)
    parser.add_argument('--finetune-episodes', type=int, default=60)
    parser.add_argument('--lr', type=float, default=0.01)
    args = parser.parse_args()

    if args.event:
        train_single(args.event, episodes=args.episodes, lr=args.lr)
    else:
        train_season(episodes=args.episodes, lr=args.lr, pretrain_epochs=args.pretrain_epochs, finetune_episodes=args.finetune_episodes)
