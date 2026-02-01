"""
Fetch complete race data from FastF1 including timing and position data.
Generates reconstruction parquet files needed for the race simulation.
"""
import argparse
import sys
from pathlib import Path
from typing import Optional, Dict, List
import json

try:
    import fastf1
    import pandas as pd
    import numpy as np
    FASTF1_AVAILABLE = True
except ImportError:
    FASTF1_AVAILABLE = False
    print("Error: Install fastf1, pandas, numpy: pip install fastf1 pandas numpy")
    sys.exit(1)

# Event mapping from our names to FastF1 format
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


def fetch_race_data_from_fastf1(year: int, round_num: int, session: str = 'Race') -> Optional[Dict]:
    """Fetch race timing and position data from FastF1."""
    try:
        # Enable FastF1 cache
        cache_dir = Path("season_sim/data/cache/.fastf1-cache")
        cache_dir.mkdir(parents=True, exist_ok=True)
        fastf1.Cache.enable_cache(str(cache_dir))
        
        # Load session
        print(f"  Loading FastF1 session {year} Round {round_num}...")
        session_obj = fastf1.get_session(year, round_num, session)
        session_obj.load()
        
        # Get circuit info for rotation
        circuit_info = session_obj.get_circuit_info()
        rotation_angle = circuit_info.rotation / 180 * np.pi
        
        # Get all laps
        laps = session_obj.laps
        if laps is None or laps.empty:
            print(f"  No lap data available")
            return None
        
        # Get results for driver info
        results = session_obj.results
        
        # Build driver list
        drivers = laps['Driver'].unique()
        print(f"  Found {len(drivers)} drivers")
        
        # Create reconstruction data
        # FastF1 provides position data per lap via get_pos_data()
        # We need to create time-binned position records
        
        all_records = []
        
        for driver in drivers:
            driver_laps = laps[laps['Driver'] == driver].copy()
            
            for _, lap in driver_laps.iterrows():
                lap_number = int(lap['LapNumber'])
                
                # Get position data for this lap
                try:
                    pos_data = lap.get_pos_data()
                    if pos_data is None or pos_data.empty:
                        continue
                except Exception:
                    continue
                
                # Process position data
                for _, pos in pos_data.iterrows():
                    # Get time in seconds from session start
                    time = float(pos['Time'].total_seconds()) if hasattr(pos['Time'], 'total_seconds') else float(pos['Time'])
                    
                    # Get X, Y coordinates and rotate them
                    x, y = float(pos['X']), float(pos['Y'])
                    rotated = rotate(np.array([[x, y]]), angle=rotation_angle)[0]
                    
                    # Calculate distance along track (s) - use cumulative distance
                    # This is approximate; FastF1 doesn't directly provide 's'
                    # We'll estimate from position relative to track
                    
                    record = {
                        'driver': driver,
                        'lap': lap_number,
                        'time_bin': time,
                        'x': float(rotated[0]),
                        'y': float(rotated[1]),
                        's': float(pos.get('Distance', 0)),  # FastF1 may have this
                        'speed': float(pos.get('Speed', 0)),
                    }
                    all_records.append(record)
        
        if not all_records:
            print(f"  No position records generated")
            return None
        
        # Create DataFrame
        df = pd.DataFrame(all_records)
        
        # Sort and add computed fields
        df = df.sort_values(['driver', 'time_bin'])
        
        # Calculate position (rank by lap + distance)
        df['position'] = 1  # Placeholder, will be calculated per-frame
        
        # Calculate gap to leader (placeholder)
        df['gap_to_leader_m'] = 0.0
        
        # Race state (default to GREEN)
        df['race_state'] = 'GREEN'
        
        return {
            'reconstruction': df,
            'circuit_info': circuit_info,
            'rotation': float(circuit_info.rotation),
        }
        
    except Exception as e:
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return None


def save_reconstruction(event: str, data: Dict, out_dir: Path) -> None:
    """Save reconstruction data to parquet."""
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"{event}__Race_order.parquet"
    
    df = data['reconstruction']
    df.to_parquet(output_path, index=False)
    print(f"  Saved {len(df)} records to {output_path}")


def save_track_data(event: str, data: Dict, out_dir: Path) -> None:
    """Save track reference data."""
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"{event}__Race.json"
    
    # Get track data from a fastest lap
    circuit_info = data['circuit_info']
    rotation_angle = data['rotation'] / 180 * np.pi
    
    # Get sample position data for track outline
    # Use the first driver's first lap with position data
    df = data['reconstruction']
    if len(df) == 0:
        return
    
    # Get unique positions to form track outline
    # Group by approximate position on track
    sample_driver = df['driver'].iloc[0]
    driver_data = df[df['driver'] == sample_driver].sort_values('time_bin')
    
    if len(driver_data) == 0:
        return
    
    # Take first lap as track reference
    first_lap = driver_data['lap'].iloc[0]
    first_lap_data = driver_data[driver_data['lap'] == first_lap].sort_values('time_bin')
    
    ref_points = first_lap_data[['x', 'y']].values.tolist()
    
    # Calculate distance array (s)
    s_arr = [0.0]
    for i in range(1, len(ref_points)):
        dx = ref_points[i][0] - ref_points[i-1][0]
        dy = ref_points[i][1] - ref_points[i-1][1]
        dist = np.sqrt(dx*dx + dy*dy)
        s_arr.append(s_arr[-1] + dist)
    
    total_length = s_arr[-1] if s_arr else 5000.0
    
    # Process corners
    corners = []
    if hasattr(circuit_info, 'corners') and circuit_info.corners is not None:
        for _, corner in circuit_info.corners.iterrows():
            # Rotate corner coordinates
            cx, cy = float(corner['X']), float(corner['Y'])
            rotated = rotate(np.array([[cx, cy]]), angle=rotation_angle)[0]
            corners.append({
                'number': int(corner['Number']),
                'letter': str(corner.get('Letter', '')),
                'x': float(rotated[0]),
                'y': float(rotated[1]),
                'angle': float(corner['Angle']),
            })
    
    track_data = {
        'source': 'fastf1',
        'year': 2025,
        'rotation': float(data['rotation']),
        'total_length': float(total_length),
        'ref_points': ref_points,
        's': s_arr,
        'corners': corners,
    }
    
    with open(output_path, 'w') as f:
        json.dump(track_data, f, indent=2)
    
    print(f"  Saved track data to {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Fetch race data from FastF1')
    parser.add_argument('--event', help='Event name (e.g., Australian_Grand_Prix)')
    parser.add_argument('--all', action='store_true', help='Fetch all events')
    args = parser.parse_args()
    
    if args.all:
        events = list(EVENT_MAP.keys())
    elif args.event:
        events = [args.event]
    else:
        print("Please specify --event or --all")
        sys.exit(1)
    
    recon_dir = Path("season_sim/data/cache/reconstruction")
    track_dir = Path("season_sim/data/cache/track_reference")
    
    for event in events:
        if event not in EVENT_MAP:
            print(f"Skipping unknown event: {event}")
            continue
        
        year, round_num = EVENT_MAP[event]
        print(f"\nFetching {event} (Year: {year}, Round: {round_num})...")
        
        data = fetch_race_data_from_fastf1(year, round_num)
        if data:
            save_reconstruction(event, data, recon_dir)
            save_track_data(event, data, track_dir)
        else:
            print(f"  Failed to fetch data for {event}")


if __name__ == "__main__":
    main()
