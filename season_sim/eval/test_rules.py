import unittest
from season_sim.rules.fia_2025 import calculate_race_points, calculate_sprint_points, validate_tyre_strategy

class TestFIARules(unittest.TestCase):
    
    def test_race_points_full(self):
        # Top 10
        self.assertEqual(calculate_race_points(1), 25.0)
        self.assertEqual(calculate_race_points(10), 1.0)
        self.assertEqual(calculate_race_points(11), 0.0)
        
        # FL point
        self.assertEqual(calculate_race_points(1, fastest_lap=True), 26.0)
        self.assertEqual(calculate_race_points(10, fastest_lap=True), 2.0)
        self.assertEqual(calculate_race_points(11, fastest_lap=True), 0.0) # No point if outside top 10

    def test_race_points_reduced(self):
        # 50-75% distance
        self.assertEqual(calculate_race_points(1, race_completion_pct=60), 19.0)
        # < 25% but > 2 laps
        self.assertEqual(calculate_race_points(1, race_completion_pct=10), 6.0)
        
    def test_sprint_points(self):
        self.assertEqual(calculate_sprint_points(1), 8.0)
        self.assertEqual(calculate_sprint_points(8), 1.0)
        self.assertEqual(calculate_sprint_points(9), 0.0)

    def test_tyre_strategy_dry(self):
        # Legal
        self.assertTrue(validate_tyre_strategy(["SOFT", "HARD"]))
        self.assertTrue(validate_tyre_strategy(["MEDIUM", "HARD", "SOFT"]))
        
        # Illegal
        self.assertFalse(validate_tyre_strategy(["SOFT", "SOFT"]))
        self.assertFalse(validate_tyre_strategy(["HARD"]))
        
    def test_tyre_strategy_wet(self):
        # Legal because wet/inter used
        self.assertTrue(validate_tyre_strategy(["SOFT", "SOFT", "INTERMEDIATE"]))
        self.assertTrue(validate_tyre_strategy(["WET", "WET"]))
        
        # Legal because declared wet (even if dry tyres used? unlikely but rules say declared wet usually allows freedoms)
        # Our implementation allows it if is_wet_declared=True
        self.assertTrue(validate_tyre_strategy(["SOFT", "SOFT"], is_wet_declared=True))

if __name__ == '__main__':
    unittest.main()
