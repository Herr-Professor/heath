import importlib
import sys
import types
import unittest


def load_webapp_module():
    try:
        return importlib.import_module("season_sim.webapp.app")
    except ModuleNotFoundError as exc:
        if exc.name != "flask":
            raise

    flask = types.ModuleType("flask")

    class Flask:
        def __init__(self, *args, **kwargs):
            pass

        def get(self, _route):
            def decorator(fn):
                return fn

            return decorator

    flask.Flask = Flask
    flask.jsonify = lambda payload: payload
    flask.send_from_directory = lambda *args, **kwargs: {"args": args, "kwargs": kwargs}
    flask.request = types.SimpleNamespace(args={})

    sys.modules["flask"] = flask
    sys.modules.pop("season_sim.webapp.app", None)
    return importlib.import_module("season_sim.webapp.app")


class TestFerAiLabData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.webapp = load_webapp_module()

    def test_lists_saved_runs(self):
        runs = self.webapp.list_fer_ai_runs()
        self.assertGreaterEqual(len(runs), 1)
        self.assertIn("id", runs[0])
        self.assertIn("rounds", runs[0])

    def test_round_and_episode_payloads(self):
        runs = self.webapp.list_fer_ai_runs()
        run = max(runs, key=lambda item: int(item.get("rounds") or 0))
        run_dir = self.webapp._resolve_fer_ai_run_dir(run["id"])
        self.assertIsNotNone(run_dir)

        run_payload = self.webapp._build_run_payload(run_dir)
        self.assertTrue(run_payload["rounds"])

        best_round = run_payload["summary"].get("best_round")
        if best_round is None:
            best_round = run_payload["rounds"][0]["round"]

        round_payload = self.webapp._build_round_payload(run_dir, int(best_round))
        self.assertIsNotNone(round_payload)
        self.assertTrue(round_payload["available_episodes"])
        self.assertTrue(round_payload["train_iterations"])

        episode_idx = round_payload["available_episodes"][0]
        episode_payload = self.webapp._build_episode_payload(run_dir, int(best_round), int(episode_idx))
        self.assertIsNotNone(episode_payload)
        self.assertTrue(episode_payload["lap_trace"])
        self.assertIn("action", episode_payload["lap_trace"][0])

        replay_payload = self.webapp._build_replay_payload(run_dir, int(best_round), int(episode_idx))
        self.assertIsNotNone(replay_payload)
        self.assertTrue(replay_payload["t"])
        self.assertIn("event_slug", replay_payload)


if __name__ == "__main__":
    unittest.main()
