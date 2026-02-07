from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np


@dataclass
class Discretizer:
    bin_edges: List[np.ndarray]
    state_to_id: Dict[Tuple[int, ...], int]
    id_to_state: List[Tuple[int, ...]]

    @staticmethod
    def fit(obs: np.ndarray, bins: int = 7) -> "Discretizer":
        edges: List[np.ndarray] = []
        for i in range(obs.shape[1]):
            q = np.linspace(0.0, 1.0, bins + 1)[1:-1]
            e = np.quantile(obs[:, i], q)
            e = np.unique(np.asarray(e, dtype=np.float32))
            edges.append(e)
        return Discretizer(bin_edges=edges, state_to_id={}, id_to_state=[])

    def _bucket_tuple(self, x: np.ndarray) -> Tuple[int, ...]:
        buckets = []
        for i, edge in enumerate(self.bin_edges):
            buckets.append(int(np.digitize(x[i], edge, right=False)))
        return tuple(buckets)

    def transform(self, obs: np.ndarray, create: bool = False) -> np.ndarray:
        ids = np.zeros((obs.shape[0],), dtype=np.int32)
        for i in range(obs.shape[0]):
            key = self._bucket_tuple(obs[i])
            if key not in self.state_to_id:
                if create:
                    self.state_to_id[key] = len(self.id_to_state)
                    self.id_to_state.append(key)
                else:
                    ids[i] = -1
                    continue
            ids[i] = self.state_to_id[key]
        return ids


def train_fqi(
    obs: np.ndarray,
    actions: np.ndarray,
    rewards: np.ndarray,
    next_obs: np.ndarray,
    dones: np.ndarray,
    num_actions: int,
    iterations: int = 40,
    gamma: float = 0.985,
    bins: int = 7,
) -> Tuple[np.ndarray, Discretizer, List[dict]]:
    obs = np.asarray(obs, dtype=np.float32)
    actions = np.asarray(actions, dtype=np.int32)
    rewards = np.asarray(rewards, dtype=np.float32)
    next_obs = np.asarray(next_obs, dtype=np.float32)
    dones = np.asarray(dones, dtype=np.float32)

    discretizer = Discretizer.fit(np.vstack([obs, next_obs]), bins=bins)
    state_ids = discretizer.transform(obs, create=True)
    next_state_ids = discretizer.transform(next_obs, create=True)

    num_states = len(discretizer.id_to_state)
    q = np.zeros((num_states, num_actions), dtype=np.float32)
    logs: List[dict] = []

    for it in range(iterations):
        q_prev = q.copy()
        next_max = np.max(q_prev[next_state_ids], axis=1)
        targets = rewards + (1.0 - dones) * gamma * next_max

        sums = np.zeros_like(q)
        counts = np.zeros_like(q)
        for sid, a, y in zip(state_ids, actions, targets):
            sums[sid, a] += y
            counts[sid, a] += 1.0

        mask = counts > 0
        q[mask] = sums[mask] / counts[mask]

        td = q_prev[state_ids, actions] - targets
        bellman_mse = float(np.mean(td**2))
        logs.append({
            "iter": int(it + 1),
            "bellman_mse": bellman_mse,
            "q_abs_mean": float(np.mean(np.abs(q))),
        })

    return q, discretizer, logs


def choose_action(q_table: np.ndarray, discretizer: Discretizer, obs: np.ndarray) -> int:
    sid = discretizer.transform(np.asarray(obs, dtype=np.float32)[None, :], create=False)[0]
    if sid < 0:
        return int(np.argmax(np.mean(q_table, axis=0)))
    return int(np.argmax(q_table[sid]))


def save_policy(path: str, q_table: np.ndarray, discretizer: Discretizer) -> None:
    np.savez_compressed(
        path,
        q_table=q_table,
        bin_edges=np.asarray(discretizer.bin_edges, dtype=object),
        state_keys=np.asarray(discretizer.id_to_state, dtype=object),
    )


def load_policy(path: str) -> Tuple[np.ndarray, Discretizer]:
    blob = np.load(path, allow_pickle=True)
    q_table = blob["q_table"]
    bin_edges = [np.asarray(x, dtype=np.float32) for x in blob["bin_edges"]]
    state_keys = [tuple(int(v) for v in row) for row in blob["state_keys"]]
    state_to_id = {k: i for i, k in enumerate(state_keys)}
    discretizer = Discretizer(bin_edges=bin_edges, state_to_id=state_to_id, id_to_state=state_keys)
    return q_table, discretizer
