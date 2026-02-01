"""
Fetch track data from FastF1 including rotation and corner markers.
Saves track data with proper X,Y coordinates from FastF1 telemetry.
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional

import numpy as np

# Optional FastF1 import
try:
    import fastf1
    FASTF1_AVAILABLE = True
except ImportError:
    FASTF1_AVAILABLE = False
    print("Warning: fastf1 not installed. Track fetching will be skipped.")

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


def fetch_track_from_fastf1(year: int, round_num: int, session: str = 'Race') -> Optional[Dict]:
    """Fetch track data from FastF1 including X,Y coordinates and corner markers."""
    if not FASTF1_AVAILABLE:
        return None
    
    try:
        # Enable FastF1 cache
        cache_dir = Path("season_sim/data/cache/.fastf1-cache")
        cache_dir.mkdir(parents=True, exist_ok=True)
        fastf1.Cache.enable_cache(str(cache_dir))
        
        # Load session
        session_obj = fastf1.get_session(year, round_num, session)
        session_obj.load()
        
        # Get circuit info
        circuit_info = session_obj.get_circuit_info()
        
        # Get position data from fastest lap
        lap = session_obj.laps.pick_fastest()
        if lap is None:
            print(f"No lap data available for {year} Round {round_num}")
            return None
            
        pos = lap.get_pos_data()
        if pos is None or pos.empty:
            print(f"No position data available for {year} Round {round_num}")
            return None
        
        # Get track coordinates
        track = pos.loc[:, ('X', 'Y')].to_numpy()
        
        # Convert rotation angle from degrees to radians
        rotation_angle = circuit_info.rotation / 180 * np.pi
        
        # Rotate track to correct orientation
        rotated_track = rotate(track, angle=rotation_angle)
        
        # Process corner data
        corners = []
        if hasattr(circuit_info, 'corners') and circuit_info.corners is not None:
            for _, corner in circuit_info.corners.iterrows():
                corner_data = {
                    'number': int(corner['Number']),
                    'letter': str(corner.get('Letter', '')),
                    'x': float(corner['X']),
                    'y': float(corner['Y']),
                    'angle': float(corner['Angle']),
                }
                corners.append(corner_data)
        
        # Get DRS zones if available
        drs_zones = []
        if hasattr(session_obj, 'track_status') and session_obj.track_status is not None:
            # DRS zones are typically in track status or can be inferred
            pass
        
        # Calculate distance array (s) from X,Y coordinates
        s_arr = [0.0]
        for i in range(1, len(rotated_track)):
            dx = rotated_track[i][0] - rotated_track[i-1][0]
            dy = rotated_track[i][1] - rotated_track[i-1][1]
            dist = np.sqrt(dx*dx + dy*dy)
            s_arr.append(s_arr[-1] + dist)
        
        total_length = s_arr[-1] if s_arr else 5000.0
        
        # Build track data structure
        track_data = {
            'source': 'fastf1',
            'year': year,
            'round': round_num,
            'session': session,
            'rotation': float(circuit_info.rotation),
            'total_length': float(total_length),
            'ref_points': rotated_track.tolist(),
            's': s_arr,
            'corners': corners,
            'drs_zones': drs_zones,
            'raw_points': track.tolist(),  # Original unrotated points
        }
        
        return track_data
        
    except Exception as e:
        print(f"Error fetching track data from FastF1: {e}")
        import traceback
        traceback.print_exc()
        return None


def save_track_data(event: str, track_data: Dict, out_dir: Path) -> None:
    """Save track data to JSON file."""
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"{event}__Race.json"
    
    with open(output_path, 'w') as f:
        json.dump(track_data, f, indent=2)
    
    print(f"Saved track data to {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Fetch track data from FastF1')
    parser.add_argument('--event', help='Event name (e.g., Australian_Grand_Prix)')
    parser.add_argument('--all', action='store_true', help='Fetch all events')
    args = parser.parse_args()
    
    if not FASTF1_AVAILABLE:
        print("Error: fastf1 is not installed. Install it with: pip install fastf1")
        sys.exit(1)
    
    out_dir = Path("season_sim/data/cache/track_reference")
    
    if args.all:
        events = list(EVENT_MAP.keys())
    elif args.event:
        events = [args.event]
    else:
        print("Please specify --event or --all")
        sys.exit(1)
    
    for event in events:
        if event not in EVENT_MAP:
            print(f"Warning: Unknown event '{event}', skipping")
            continue
        
        year, round_num = EVENT_MAP[event]
        print(f"Fetching track data for {event} (Year: {year}, Round: {round_num})...")
        
        track_data = fetch_track_from_fastf1(year, round_num)
        if track_data:
            save_track_data(event, track_data, out_dir)
        else:
            print(f"Failed to fetch track data for {event}")


if __name__ == "__main__":
    main()
