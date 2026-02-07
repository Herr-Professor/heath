from datetime import datetime, timedelta
import unittest

from season_sim.common.timebase import (
    classification_metrics,
    parse_race_control_messages,
    windows_to_second_labels,
)


class TestTimebase(unittest.TestCase):
    def test_parse_race_control_messages(self):
        session_start = datetime(2025, 1, 1, 12, 0, 0)
        gmt_offset = timedelta(hours=0)
        times = [
            datetime(2025, 1, 1, 12, 1, 0),
            datetime(2025, 1, 1, 12, 2, 0),
            datetime(2025, 1, 1, 12, 3, 0),
            datetime(2025, 1, 1, 12, 4, 0),
        ]
        messages = [
            "SAFETY CAR DEPLOYED",
            "SAFETY CAR IN THIS LAP",
            "VIRTUAL SAFETY CAR DEPLOYED",
            "VIRTUAL SAFETY CAR ENDING",
        ]

        windows = parse_race_control_messages(times, messages, session_start, gmt_offset)
        self.assertEqual(len(windows), 2)
        self.assertEqual(windows[0]["state"], "SC")
        self.assertEqual(windows[1]["state"], "VSC")
        self.assertAlmostEqual(windows[0]["start"], 60.0)
        self.assertAlmostEqual(windows[0]["end"], 120.0)

    def test_classification_metrics(self):
        truth = windows_to_second_labels([{"state": "SC", "start": 2, "end": 4}], horizon_s=6)
        pred = windows_to_second_labels([{"state": "SC", "start": 3, "end": 5}], horizon_s=6)
        metrics = classification_metrics(truth, pred)
        self.assertIn("accuracy", metrics)
        self.assertIn("macro_f1", metrics)
        self.assertGreaterEqual(metrics["accuracy"], 0.0)
        self.assertLessEqual(metrics["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
