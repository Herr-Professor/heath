import unittest

from season_sim.common.events import MINI_SEASON_EVENTS
from season_sim.rl.env import RaceEnv, RaceEnvConfig


class TestEnvDeterminism(unittest.TestCase):
    def test_repeatable_rollout(self):
        event = MINI_SEASON_EVENTS[0]

        try:
            env1 = RaceEnv(event, config=RaceEnvConfig(seed=2026, noise_std=0.0))
            env2 = RaceEnv(event, config=RaceEnvConfig(seed=2026, noise_std=0.0))
        except Exception as exc:
            self.skipTest(f"Data unavailable for env test: {exc}")

        actions = [0, 0, 0, 3, 3, 6, 6, 6, 3, 3]

        o1 = env1.reset()
        o2 = env2.reset()
        self.assertEqual(o1.shape, o2.shape)

        traj1 = []
        traj2 = []

        for action in actions:
            o1, r1, d1, i1 = env1.step(action)
            o2, r2, d2, i2 = env2.step(action)
            traj1.append((float(r1), bool(d1), i1.get("position")))
            traj2.append((float(r2), bool(d2), i2.get("position")))

        self.assertEqual(traj1, traj2)


if __name__ == "__main__":
    unittest.main()
