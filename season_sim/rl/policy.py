import numpy as np
from typing import Tuple


class MLPPolicy:
    def __init__(self, obs_dim: int, num_actions: int, hidden_dim: int = 32, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.W1 = rng.normal(0.0, 0.01, size=(hidden_dim, obs_dim))
        self.b1 = np.zeros((hidden_dim,))
        self.W2 = rng.normal(0.0, 0.01, size=(num_actions, hidden_dim))
        self.b2 = np.zeros((num_actions,))

    def _forward(self, obs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        h = np.tanh(self.W1 @ obs + self.b1)
        logits = self.W2 @ h + self.b2
        logits = logits - np.max(logits)
        exp = np.exp(logits)
        probs = exp / np.sum(exp)
        return h, probs

    def action_probs(self, obs: np.ndarray) -> np.ndarray:
        _, probs = self._forward(obs)
        return probs

    def sample_action(self, obs: np.ndarray) -> Tuple[int, float]:
        probs = self.action_probs(obs)
        action = int(np.random.choice(len(probs), p=probs))
        return action, float(np.log(probs[action] + 1e-12))

    def grad_logp(self, obs: np.ndarray, action: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        h, probs = self._forward(obs)
        dlogits = -probs
        dlogits[action] += 1.0
        dW2 = np.outer(dlogits, h)
        db2 = dlogits
        dh = self.W2.T @ dlogits
        dtanh = (1.0 - h ** 2) * dh
        dW1 = np.outer(dtanh, obs)
        db1 = dtanh
        return dW1, db1, dW2, db2

    def update(self, grads: Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray], lr: float = 0.01):
        dW1, db1, dW2, db2 = grads
        self.W1 += lr * dW1
        self.b1 += lr * db1
        self.W2 += lr * dW2
        self.b2 += lr * db2

    def save(self, path: str):
        np.savez(path, W1=self.W1, b1=self.b1, W2=self.W2, b2=self.b2)

    @staticmethod
    def load(path: str) -> "MLPPolicy":
        data = np.load(path)
        obj = MLPPolicy(obs_dim=data['W1'].shape[1], num_actions=data['W2'].shape[0], hidden_dim=data['W1'].shape[0])
        obj.W1 = data['W1']
        obj.b1 = data['b1']
        obj.W2 = data['W2']
        obj.b2 = data['b2']
        return obj
