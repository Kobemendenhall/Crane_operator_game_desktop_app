"""Regression checks for profile isolation, saved state, and report contents."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import CraneApp
from player_data import export_records, read_profiles, write_profiles


def game():
    app = CraneApp.__new__(CraneApp)
    app.keys = set()
    app.profile_name = "Alex"
    app.profiles = {"Alex": app.empty_profile(), "Sam": app.empty_profile()}
    app.storage_ok = True
    app.records = []
    app.score = 0
    app.setup(0)
    return app


class PlayerFeatureTests(unittest.TestCase):
    def test_save_reload_continue_preserves_wind_and_timer(self):
        app = game()
        app.setup(3)
        app.radius, app.height, app.time_left = 110, 26, 42
        app.carrying = True
        app.swing_offset, app.swing_velocity = 12, -3
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profiles.json"
            with patch("app.write_profiles", side_effect=lambda data: write_profiles(data, path)):
                app.save_progress()
            restored = game()
            restored.profiles = read_profiles(path)
            restored.draw = lambda: None
            restored.continue_game()
            self.assertEqual((restored.level_index, restored.radius, restored.height, restored.time_left), (3, 110, 26, 42))
            self.assertEqual((restored.swing_offset, restored.swing_velocity), (12, -3))
            self.assertTrue(restored.carrying)
            self.assertEqual(restored.mode, "paused")

    def test_best_score_completed_sites_and_profile_isolation(self):
        app = game()
        app.score, app.mode = 200, "won"
        with patch("app.write_profiles"):
            app.save_progress()
            app.score = 0
            app.save_progress()
        self.assertEqual(app.profiles["Alex"]["best_score"], 200)
        self.assertEqual(app.profiles["Alex"]["completed_sites"], [1])
        self.assertIsNone(app.profiles["Sam"]["saved_game"])

    def test_csv_values_and_failure_row(self):
        app = game()
        app.task_elapsed, app.time_left, app.peak_utilization = 12.5, 77.5, 95
        app.record_result("delivered", score=100)
        app.record_result("collision")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.csv"
            export_records(path, app.records)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]["weight_lb"], "6000")
        self.assertEqual(rows[0]["delivery_time_s"], "12.5")
        self.assertEqual(rows[0]["peak_utilization_percent"], "95")
        self.assertEqual(rows[0]["score"], "100")
        self.assertEqual(rows[1]["result"], "collision")
        self.assertEqual(rows[1]["delivery_time_s"], "")

    def test_missing_and_corrupt_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profiles.json"
            self.assertEqual(read_profiles(path), {})
            # Invalid structure must be reported, rather than silently replaced.
            with patch.object(Path, "read_text", return_value='{"version": 1, "profiles": {"Alex": {}}}'):
                path.touch()
                with self.assertRaises(ValueError):
                    read_profiles(path)


if __name__ == "__main__":
    unittest.main()
