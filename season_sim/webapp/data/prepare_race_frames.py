import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.webapp.colors import team_color


def load_track(event: str) -> Dict:
    path = Path("season_sim/data/cache/track_reference") / f"{event}__Race.json"
    with path.open() as f:
        return json.load(f)


def load_reconstruction(event: str) -> pd.DataFrame:
    path = Path("season_sim/data/cache/reconstruction") / f"{event}__Race_order.parquet"
    return pd.read_parquet(path)


def load_laptimes(event: str) -> pd.DataFrame:
    path = Path("season_sim/data/parquet/laptimes")
    dataset = ds.dataset(str(path), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == "Race")
    table = dataset.to_table(filter=filt)
    return table.to_pandas()


def load_drivers(event: str) -> List[Dict]:
    # Try to load drivers.json from event Race
    drivers_path = Path("season_sim/data/source/tracinginsights-2025") / event / "Race" / "drivers.json"
    if drivers_path.exists():
        with drivers_path.open() as f:
            data = json.load(f)
        return data.get("drivers", [])
    return []


def s_to_xy(s_val: float, s_arr: List[float], ref_points: List[List[float]]) -> Tuple[float, float]:
    # nearest neighbor on s
    idx = np.searchsorted(s_arr, s_val)
    idx = max(0, min(idx, len(ref_points) - 1))
    return ref_points[idx][0], ref_points[idx][1]


def build_driver_maps(laptimes: pd.DataFrame) -> Tuple[Dict[Tuple[str, int], str], Dict[Tuple[str, int], int], Dict[str, float], Dict[Tuple[str, int], bool]]:
    laptimes = laptimes.copy()
    laptimes["lap"] = pd.to_numeric(laptimes.get("lap"), errors="coerce")
    laptimes["time"] = pd.to_numeric(laptimes.get("time"), errors="coerce")
    laptimes = laptimes.dropna(subset=["driver", "lap"])

    compound_map = {}
    stint_map = {}
    mean_lap = {}
    pit_lap_map = {}

    for driver, grp in laptimes.groupby("driver"):
        grp = grp.sort_values("lap")
        times = grp["time"].dropna()
        mean = float(times.mean()) if not times.empty else 0.0
        std = float(times.std()) if len(times) > 1 else 0.0
        spike_thresh = mean + 3.0 * std if std > 0 else mean + 20.0

        prev_stint = None
        for _, row in grp.iterrows():
            lap = int(row["lap"])
            comp = row.get("compound")
            stint = row.get("stint")
            lap_time = row.get("time")

            compound_map[(driver, lap)] = comp
            if pd.notna(stint):
                stint_map[(driver, lap)] = int(stint)

            # pit detection: stint change or lap time spike
            pit = False
            if pd.notna(stint):
                if prev_stint is not None and int(stint) != int(prev_stint):
                    pit = True
                prev_stint = int(stint)
            if pd.notna(lap_time) and lap_time > spike_thresh:
                pit = True
            if pit:
                pit_lap_map[(driver, lap)] = True

        mean_lap[driver] = mean

    return compound_map, stint_map, mean_lap, pit_lap_map


def generate_frames(event: str, fps: int, out_dir: Path) -> None:
    track = load_track(event)
    recon = load_reconstruction(event)
    laptimes = load_laptimes(event)
    drivers_meta = load_drivers(event)

    s_arr = track["s"]
    ref_points = track["ref_points"]
    track_len = track.get("total_length", 0.0)

    compound_map, stint_map, mean_lap, pit_lap_map = build_driver_maps(laptimes)

    # build metadata
    driver_team = {d["driver"]: d.get("team") for d in drivers_meta}
    drivers = sorted(recon["driver"].unique())
    driver_meta = []
    for d in drivers:
        team = driver_team.get(d, "Unknown")
        driver_meta.append({
            "abbr": d,
            "team": team,
            "color": team_color(team),
        })

    max_lap = int(laptimes["lap"].max()) if not laptimes.empty else int(recon["lap"].max())
    max_time = float(recon["time_bin"].max()) if not recon.empty else 0.0
    frame_times = np.arange(0.0, max_time + 1e-6, 1.0 / fps)

    # precompute per driver series
    series = {}
    
    # 1. Existing Drivers
    for d in drivers:
        df = recon[recon["driver"] == d].sort_values("time_bin")
        series[d] = {
            "t": df["time_bin"].to_numpy(),
            "s": df["s"].to_numpy(),
            "pos": df["position"].to_numpy(),
            "lap": df["lap"].to_numpy(),
            "gap": df["gap_to_leader_m"].to_numpy(),
            "state": df["race_state"].to_numpy(),
        }

    # 2. AI Driver Injection
    try:
        from season_sim.sim.ai_driver import simulate_race

        # Extract Race History (Time, State) for AI awareness
        states_df = recon[["time_bin", "race_state"]].drop_duplicates().sort_values("time_bin")
        race_history = list(zip(states_df["time_bin"], states_df["race_state"]))

        ai_data = simulate_race(track_len, max_lap, race_history, laptimes, driver_code="FER_AI")

        # Placeholder gap (will be recomputed by distance later when AI is present)
        ai_gap_m = np.zeros_like(ai_data["t"], dtype=float)
        ai_pos = np.full_like(ai_data["t"], 21)

        series["FER_AI"] = {
            "t": ai_data["t"],
            "s": ai_data["s"],
            "pos": ai_pos,
            "lap": ai_data["lap"],
            "gap": ai_gap_m,
            "state": ai_data["state"],
        }

        driver_meta.append({
            "abbr": "FER_AI",
            "team": "Ferrari",
            "color": "#e8002d",
        })

        drivers.append("FER_AI")

        for l, comp in ai_data["compound_by_lap"].items():
            compound_map[("FER_AI", int(l))] = comp

        for l in range(1, max_lap + 1):
            stint = 1
            for pit_lap in ai_data["pit_laps"]:
                if l >= pit_lap:
                    stint += 1
            stint_map[("FER_AI", int(l))] = stint

        for pit_lap in ai_data["pit_laps"]:
            pit_lap_map[("FER_AI", int(pit_lap))] = True
            
    except ImportError:
        print("Could not import AIDriver, skipping.")
        pass

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_path = out_dir / f"{event}.jsonl"
    meta_path = out_dir / f"{event}.meta.json"

    with meta_path.open("w") as f:
        json.dump({
            "event": event,
            "session": "Race",
            "fps": fps,
            "total_laps": max_lap,
            "track_length_m": track_len,
            "drivers": driver_meta,
        }, f, indent=2)

    with frames_path.open("w") as f:
        for t in frame_times:
            drivers_list = []
            race_state = "GREEN"
            for d in drivers:
                sdata = series[d]
                times = sdata["t"]
                if len(times) == 0:
                    continue
                # interpolate s and gap
                s_val = float(np.interp(t, times, sdata["s"]))
                gap_val = float(np.interp(t, times, sdata["gap"]))
                # nearest index for discrete fields
                idx = np.searchsorted(times, t, side="right") - 1
                idx = max(0, min(idx, len(times) - 1))
                pos = int(sdata["pos"][idx])
                lap = int(sdata["lap"][idx])
                state = str(sdata["state"][idx])
                if state != "GREEN":
                    race_state = state

                comp = compound_map.get((d, lap))
                stint = stint_map.get((d, lap))

                x, y = s_to_xy(s_val, s_arr, ref_points)
                drivers_list.append({
                    "driver": d,
                    "position": pos,
                    "s": s_val,
                    "x": x,
                    "y": y,
                    "lap": lap,
                    "compound": comp,
                    "stint": stint,
                    "gap_to_leader": gap_val,
                    "in_pit": bool(pit_lap_map.get((d, lap), False)),
                })

            # compute gap to car ahead by position
            # SORT BY DISTANCE (s) to allow AI to take correct rank
            drivers_list.sort(key=lambda x: x["s"], reverse=True)
            recompute_gap_by_distance = any(d["driver"] == "FER_AI" for d in drivers_list)
            
            for i, d in enumerate(drivers_list):
                # Update position based on actual distance rank
                leader_s = drivers_list[0]["s"] if drivers_list else None
                if recompute_gap_by_distance and leader_s is not None:
                    d["gap_to_leader"] = max(0.0, leader_s - d["s"])
                d["position"] = i + 1
                
                if i == 0:
                    d["gap_ahead"] = None
                else:
                    d["gap_ahead"] = max(0.0, d["gap_to_leader"] - drivers_list[i-1]["gap_to_leader"])
            frame = {
                "t": float(t),
                "lap": int(max(d["lap"] for d in drivers_list)) if drivers_list else 0,
                "race_state": race_state,
                "drivers": drivers_list,
            }
            f.write(json.dumps(frame) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", required=True)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    out_dir = Path("season_sim/data/cache/race_frames")
    generate_frames(args.event, args.fps, out_dir)


if __name__ == "__main__":
    main()
