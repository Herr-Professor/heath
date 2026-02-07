import unittest
import numpy as np

from season_sim.rl.offline_fqi import train_fqi


class TestOfflineFQI(unittest.TestCase):
    def test_reproducible_training(self):
        obs = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]], dtype=np.float32)
        actions = np.array([0, 1, 0, 1], dtype=np.int32)
        rewards = np.array([0.0, 1.0, 0.2, 1.2], dtype=np.float32)
        next_obs = obs.copy()
        dones = np.array([0, 0, 1, 1], dtype=np.int8)

        q1, d1, logs1 = train_fqi(obs, actions, rewards, next_obs, dones, num_actions=2, iterations=8)
        q2, d2, logs2 = train_fqi(obs, actions, rewards, next_obs, dones, num_actions=2, iterations=8)

        self.assertTrue(np.allclose(q1, q2))
        self.assertEqual(logs1, logs2)
        self.assertEqual(len(d1.id_to_state), len(d2.id_to_state))


if __name__ == "__main__":
    unittest.main()
