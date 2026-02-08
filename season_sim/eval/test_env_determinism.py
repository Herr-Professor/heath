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

    def test_observation_modes_hide_oracle_features(self):
        event = MINI_SEASON_EVENTS[0]
        try:
            env_oracle = RaceEnv(event, config=RaceEnvConfig(seed=2026, noise_std=0.0, observation_mode="oracle"))
            env_team = RaceEnv(event, config=RaceEnvConfig(seed=2026, noise_std=0.0, observation_mode="team_wall"))
            env_delay = RaceEnv(
                event,
                config=RaceEnvConfig(seed=2026, noise_std=0.0, observation_mode="broadcast_delay", telemetry_delay_s=120.0),
            )
        except Exception as exc:
            self.skipTest(f"Data unavailable for env test: {exc}")

        self.assertIn("soft_base", env_oracle.observation_fields)
        self.assertNotIn("soft_base", env_team.observation_fields)
        self.assertEqual(env_team.observation_fields, env_delay.observation_fields)
        self.assertGreater(len(env_oracle._obs()), len(env_team._obs()))

        delayed_start = env_delay.reset()
        delayed_next, _, _, _ = env_delay.step(0)
        self.assertAlmostEqual(float(delayed_start[2]), float(delayed_next[2]), places=6)
        self.assertAlmostEqual(float(delayed_start[3]), float(delayed_next[3]), places=6)
        self.assertAlmostEqual(float(delayed_start[4]), float(delayed_next[4]), places=6)


if __name__ == "__main__":
    unittest.main()
