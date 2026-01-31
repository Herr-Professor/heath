import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
import time
from typing import Dict, List, Optional

import requests

BASE_URL = "https://api.openf1.org/v1"
ENDPOINTS = [
    "drivers",
    "starting_grid",
    "laps",
    "stints",
    "pit",
    "race_control",
    "session_result",
    "location",
    "car_data",
]


def get_json(session: requests.Session, endpoint: str, params: Dict[str, str]) -> List[dict]:
    url = f"{BASE_URL}/{endpoint}"
    backoff = 1.0
    for attempt in range(6):
        resp = session.get(url, params=params, timeout=20)
        if resp.status_code == 429:
            time.sleep(backoff)
            backoff = min(backoff * 2, 30)
            continue
        resp.raise_for_status()
        return resp.json()
    resp.raise_for_status()
    return resp.json()


def get_sessions_2025():
    # OpenF1 supports a year filter for sessions.
    http = requests.Session()
    return get_json(http, "sessions", {"year": "2025"})


def is_race_or_sprint(s: dict) -> bool:
    name = (s.get("session_name") or "").lower()
    typ = (s.get("session_type") or "").lower()
    return name in {"race", "sprint"} or typ in {"race", "sprint"}


def main():
    sessions = get_sessions_2025()
    race_sessions = [s for s in sessions if is_race_or_sprint(s)]

    coverage = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "season": 2025,
        "base_url": BASE_URL,
        "session_count": len(race_sessions),
        "sessions": [],
        "endpoint_summary": {ep: {"sessions_with_data": 0} for ep in ENDPOINTS},
    }

    http = requests.Session()

    for s in sorted(race_sessions, key=lambda x: x.get("date_start", "")):
        session_key = s["session_key"]
        session_entry = {
            "session_key": session_key,
            "meeting_key": s.get("meeting_key"),
            "meeting_name": s.get("meeting_name"),
            "location": s.get("location"),
            "country_name": s.get("country_name"),
            "session_name": s.get("session_name"),
            "session_type": s.get("session_type"),
            "date_start": s.get("date_start"),
            "date_end": s.get("date_end"),
            "endpoints": {},
        }

        # Get driver data for the session (needed for driver-specific probes).
        driver_rows = get_json(http, "drivers", {"session_key": session_key})
        driver_numbers = [d.get("driver_number") for d in driver_rows if d.get("driver_number") is not None]
        sample_driver = driver_numbers[0] if driver_numbers else None
        session_entry["driver_count"] = len(driver_numbers)

        # Use a lap timestamp to probe telemetry availability more reliably.
        probe_time_start = None
        probe_time_end = None
        if sample_driver is not None:
            try:
                lap_rows = get_json(http, "laps", {"session_key": session_key, "driver_number": sample_driver, "lap_number": 1})
                if lap_rows:
                    lap_dt = datetime.fromisoformat(lap_rows[0]["date_start"].replace("Z", "+00:00"))
                    probe_time_start = (lap_dt - timedelta(minutes=1)).isoformat()
                    probe_time_end = (lap_dt + timedelta(minutes=1)).isoformat()
            except Exception:
                pass

        for ep in ENDPOINTS:
            try:
                params = {"session_key": session_key}
                if ep == "laps" and sample_driver is not None:
                    params["driver_number"] = sample_driver
                    params["lap_number"] = 1
                elif ep in {"location", "car_data"} and sample_driver is not None and probe_time_start and probe_time_end:
                    params["driver_number"] = sample_driver
                    params["date>="] = probe_time_start
                    params["date<="] = probe_time_end
                rows = get_json(http, ep, params)
                count = len(rows)
                session_entry["endpoints"][ep] = {
                    "rows": count,
                    "has_data": count > 0,
                    "error": None,
                }
                if count > 0:
                    coverage["endpoint_summary"][ep]["sessions_with_data"] += 1
            except requests.HTTPError as e:
                session_entry["endpoints"][ep] = {
                    "rows": 0,
                    "has_data": False,
                    "error": str(e),
                }

        time.sleep(0.2)

        coverage["sessions"].append(session_entry)

    out_path = "season_sim/data/cache/openf1_2025_coverage.json"
    with open(out_path, "w") as f:
        json.dump(coverage, f, indent=2)

    print(f"Wrote coverage report to {out_path}")
    print(f"Race/Sprint sessions: {coverage['session_count']}")


if __name__ == "__main__":
    try:
        main()
    except requests.HTTPError as e:
        print(f"HTTP error: {e}", file=sys.stderr)
        raise
