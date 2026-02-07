import os
import subprocess
import sys
import unittest
from pathlib import Path

from season_sim.common.events import MINI_SEASON_EVENTS


REPO_ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("RUN_INTEGRATION") == "1", "Integration tests are disabled")
class TestDemoIntegration(unittest.TestCase):
    def test_smoke_single_event_pipeline(self):
        cmd = [
            sys.executable,
            "season_sim/demo/run_demo.py",
            "--event",
            MINI_SEASON_EVENTS[0],
            "--no-viewer",
            "--skip-rl",
            "--overwrite",
            "--fps",
            "6",
        ]
        subprocess.run(cmd, cwd=REPO_ROOT, check=True)

    def test_smoke_three_event_pipeline(self):
        cmd = [
            sys.executable,
            "season_sim/demo/run_demo.py",
            "--no-viewer",
            "--skip-rl",
            "--overwrite",
            "--fps",
            "6",
        ]
        subprocess.run(cmd, cwd=REPO_ROOT, check=True)


if __name__ == "__main__":
    unittest.main()
