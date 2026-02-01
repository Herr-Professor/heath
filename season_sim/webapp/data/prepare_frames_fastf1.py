"""
Generate race frames using ONLY FastF1 telemetry data.
No old reconstruction or laptimes - pure FastF1 data pipeline.
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

try:
    import fastf1
    FASTF1_AVAILABLE = True
except ImportError:
    FASTF1_AVAILABLE = False
    print("Error: fastf1 not installed")
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.webapp.colors import team_color

EVENT_MAP = {
    "Australian_Grand_Prix": (2025, 1),
    "Chinese_Grand_Prix": (2025, 2),
    "Japanese_Grand_Prix": (2025, 3),
    "Bahrain_Grand_Prix": (2025, 4),
    "Saudi_Arabian_Grand_Prix": (2025, 5),
    "Miami_Grand_Prix": (2025, 6),
    "Emilia_Romagna_Grand_Prix": (2025, 7),
    "Monaco_Grand_Prix": (2025, 8),
    "Spanish_Grand_Prix": (2025, 9),
    "Canadian_Grand_Prix": (2025, 10),
    "Austrian_Grand_Prix": (2025, 11),
    "British_Grand_Prix": (2025, 12),
    "Belgian_Grand_Prix": (2025, 13),
    "Hungarian_Grand_Prix": (2025, 14),
    "Dutch_Grand_Prix": (2025, 15),
    "Italian_Grand_Prix": (2025, 16),
    "Azerbaijan_Grand_Prix": (2025, 17),
    "Singapore_Grand_Prix": (2025, 18),
    "United_States_Grand_Prix": (2025, 19),
    "Mexico_City_Grand_Prix": (2025, 20),
    "Brazilian_Grand_Prix": (2025, 21),
    "Las_Vegas_Grand_Prix": (2025, 22),
    "Qatar_Grand_Prix": (2025, 23),
    "Abu_Dhabi_Grand_Prix": (2025, 24),
}


def rotate(xy: np.ndarray, angle: float) -> np.ndarray:
    """Rotate points around origin by angle (radians)."""
    rot_mat = np.array([
        [np.cos(angle), np.sin(angle)],
        [-np.sin(angle), np.cos(angle)]
    ])
    return np.matmul(xy, rot_mat)


def load_fastf1_session(year: int, round_num: int, session: str = 'Race'):
    """Load FastF1 session data."""
    cache_dir = Path("season_sim/data/cache/.fastf1-cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(cache_dir))
    
    session_obj = fastf1.get_session(year, round_num, session)
    session_obj.load()
    return session_obj


def generate_frames_from_fastf1(event: str, year: int, round_num: int, fps: int, out_dir: Path) -> None:
    """Generate frames directly from FastF1 telemetry."""
    print(f"Loading FastF1 session for {event}...")
    
    session = load_fastf1_session(year, round_num)
    circuit_info = session.get_circuit_info()
    rotation_angle = circuit_info.rotation / 180 * np.pi
    
    # Get all laps and drivers
    laps = session.laps
    if laps is None or laps.empty:
        print(f"No lap data for {event}")
        return
    
    drivers = laps['Driver'].unique()
    print(f"Found {len(drivers)} drivers")
    
    # Build driver metadata
    driver_meta = []
    for driver in drivers:
        # Get team from results
        team = "Unknown"
        if session.results is not None:
            result = session.results[session.results['Abbreviation'] == driver]
            if not result.empty:
                team = result.iloc[0].get('TeamName', 'Unknown')
        driver_meta.append({
            "abbr": driver,
            "team": team,
            "color": team_color(team),
        })
    
    # Collect all telemetry data per driver
    driver_telemetry = {}
    for driver in drivers:
        print(f"  Processing {driver}...")
        driver_laps = laps[laps['Driver'] == driver]
        
        all_points = []
        for _, lap in driver_laps.iterrows():
            try:
                pos_data = lap.get_pos_data()
                if pos_data is None or pos_data.empty:
                    continue
                    
                for _, pos in pos_data.iterrows():
                    time = float(pos['Time'].total_seconds())
                    x, y = float(pos['X']), float(pos['Y'])
                    # Rotate coordinates
                    rotated = rotate(np.array([[x, y]]), angle=rotation_angle)[0]
                    
                    all_points.append({
                        'time': time,
                        'x': float(rotated[0]),
                        'y': float(rotated[1]),
                        'lap': int(lap['LapNumber']),
                        'speed': float(pos.get('Speed', 0)),
                    })
            except Exception as e:
                continue
        
        if all_points:
            df = pd.DataFrame(all_points).sort_values('time')
            driver_telemetry[driver] = df
    
    if not driver_telemetry:
        print(f"No telemetry data for {event}")
        return
    
    # Find global time range
    min_time = min(df['time'].min() for df in driver_telemetry.values())
    max_time = max(df['time'].max() for df in driver_telemetry.values())
    
    # Generate frames at target fps
    frame_times = np.arange(min_time, max_time + 1e-6, 1.0 / fps)
    
    # Get track outline from first driver's first lap
    first_driver = list(driver_telemetry.keys())[0]
    first_lap = driver_telemetry[first_driver][driver_telemetry[first_driver]['lap'] == 1]
    ref_points = first_lap[['x', 'y']].values.tolist() if len(first_lap) > 0 else []
    
    # Calculate track length from distance array
    s_arr = [0.0]
    for i in range(1, len(ref_points)):
        dx = ref_points[i][0] - ref_points[i-1][0]
        dy = ref_points[i][1] - ref_points[i-1][1]
        s_arr.append(s_arr[-1] + np.sqrt(dx*dx + dy*dy))
    track_len = s_arr[-1] if s_arr else 5000.0
    
    # Process corners
    corners = []
    if hasattr(circuit_info, 'corners') and circuit_info.corners is not None:
        for _, corner in circuit_info.corners.iterrows():
            cx, cy = float(corner['X']), float(corner['Y'])
            rotated = rotate(np.array([[cx, cy]]), angle=rotation_angle)[0]
            corners.append({
                'number': int(corner['Number']),
                'letter': str(corner.get('Letter', '')),
                'x': float(rotated[0]),
                'y': float(rotated[1]),
                'angle': float(corner['Angle']),
            })
    
    # Save track data
    track_dir = Path("season_sim/data/cache/track_reference")
    track_dir.mkdir(parents=True, exist_ok=True)
    track_data = {
        'source': 'fastf1',
        'rotation': float(circuit_info.rotation),
        'total_length': float(track_len),
        'ref_points': ref_points,
        's': s_arr,
        'corners': corners,
    }
    with open(track_dir / f"{event}__Race.json", 'w') as f:
        json.dump(track_data, f, indent=2)
    
    # Generate frames
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_path = out_dir / f"{event}.jsonl"
    meta_path = out_dir / f"{event}.meta.json"
    
    total_laps = int(laps['LapNumber'].max()) if not laps.empty else 0
    
    with meta_path.open("w") as f:
        json.dump({
            "event": event,
            "session": "Race",
            "fps": fps,
            "total_laps": total_laps,
            "track_length_m": track_len,
            "drivers": driver_meta,
        }, f, indent=2)
    
    print(f"Generating {len(frame_times)} frames at {fps}fps...")
    
    with frames_path.open("w") as f:
        for t in frame_times:
            drivers_list = []
            
            for driver, df in driver_telemetry.items():
                # Interpolate position at time t
                if t < df['time'].min() or t > df['time'].max():
                    continue
                
                # Find surrounding points
                idx = df['time'].searchsorted(t)
                if idx == 0:
                    row = df.iloc[0]
                elif idx >= len(df):
                    row = df.iloc[-1]
                else:
                    # Linear interpolate
                    t0, t1 = df['time'].iloc[idx-1], df['time'].iloc[idx]
                    row0, row1 = df.iloc[idx-1], df.iloc[idx]
                    if t1 - t0 > 0:
                        alpha = (t - t0) / (t1 - t0)
                    else:
                        alpha = 0
                    
                    row = {
                        'x': row0['x'] + alpha * (row1['x'] - row0['x']),
                        'y': row0['y'] + alpha * (row1['y'] - row0['y']),
                        'lap': row0['lap'],
                        'speed': row0['speed'] + alpha * (row1['speed'] - row0['speed']),
                    }
                
                # Calculate distance along track
                s = 0.0
                for i in range(1, len(ref_points)):
                    if i < len(s_arr):
                        s = s_arr[min(i, len(s_arr)-1)]
                        break
                
                drivers_list.append({
                    "driver": driver,
                    "x": float(row['x']),
                    "y": float(row['y']),
                    "lap": int(row['lap']),
                    "s": s,
                    "speed": float(row['speed']),
                    "compound": None,  # TODO: extract from FastF1
                    "stint": 1,
                    "gap_to_leader": 0.0,
                    "in_pit": False,
                })
            
            if not drivers_list:
                continue
            
            # Calculate positions based on track distance
            # Use lap + approximate distance for sorting
            for d in drivers_list:
                d['total_dist'] = d['lap'] * track_len + d['s']
            
            drivers_list.sort(key=lambda x: x['total_dist'], reverse=True)
            
            for i, d in enumerate(drivers_list):
                d['position'] = i + 1
                del d['total_dist']
                if i == 0:
                    d['gap_to_leader'] = 0.0
                    d['gap_ahead'] = None
                else:
                    d['gap_to_leader'] = 0.0  # TODO: calculate from track position
                    d['gap_ahead'] = 0.0
            
            frame = {
                "t": float(t),
                "lap": max(d['lap'] for d in drivers_list),
                "race_state": "GREEN",
                "track_length": track_len,
                "drivers": drivers_list,
            }
            f.write(json.dumps(frame) + "\n")
    
    print(f"Saved {len(frame_times)} frames to {frames_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", required=True)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()
    
    if args.event not in EVENT_MAP:
        print(f"Unknown event: {args.event}")
        sys.exit(1)
    
    year, round_num = EVENT_MAP[args.event]
    out_dir = Path("season_sim/data/cache/race_frames")
    
    generate_frames_from_fastf1(args.event, year, round_num, args.fps, out_dir)


if __name__ == "__main__":
    main()
