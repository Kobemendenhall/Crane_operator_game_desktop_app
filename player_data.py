"""Local profile storage and CSV reports, using only the standard library."""
import csv
import json
import math
from pathlib import Path


SAVE_PATH = Path(__file__).resolve().parent / "player_profiles.json"
FIELDS = ("player", "site", "load", "weight_lb", "result", "delivery_time_s",
          "site_elapsed_s", "peak_utilization_percent", "score")
STATE_FIELDS = ("level_index", "task_index", "radius", "height", "time_left",
                "score", "carrying", "delivered", "warning", "mode", "message",
                "other_phase", "swing_offset", "swing_velocity", "records",
                "peak_utilization", "task_elapsed", "failure_recorded")


def read_profiles(path=SAVE_PATH):
    path = Path(path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("profiles"), dict):
        raise ValueError("Unrecognized player profile file")
    for name, profile in data["profiles"].items():
        if not isinstance(profile, dict) or not isinstance(name, str):
            raise ValueError("Invalid player profile")
        if not isinstance(profile.get("best_score"), int) or not isinstance(profile.get("completed_sites"), list):
            raise ValueError("Invalid profile statistics")
        saved = profile.get("saved_game")
        if saved is not None:
            if not isinstance(saved, dict) or not all(key in saved for key in STATE_FIELDS):
                raise ValueError("Incomplete saved game")
            if saved["mode"] not in ("playing", "paused", "won", "lost"):
                raise ValueError("Invalid saved game state")
            for key in STATE_FIELDS:
                if key in ("mode", "message", "records"):
                    continue
                if not isinstance(saved[key], (int, float)) or not math.isfinite(saved[key]):
                    raise ValueError("Invalid saved numeric value")
            if (saved["level_index"] not in range(5) or saved["task_index"] not in range(3)
                    or not 50 <= saved["radius"] <= 150 or not 0 <= saved["height"] <= 50
                    or not 0 <= saved["time_left"] <= 90 or not isinstance(saved["records"], list)):
                raise ValueError("Saved game is outside game limits")
    return data["profiles"]


def write_profiles(profiles, path=SAVE_PATH):
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": 1, "profiles": profiles}, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def export_records(path, records):
    with open(path, "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)
