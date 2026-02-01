#!/usr/bin/env python3
"""
Regenerate all race frames for all events.
This script coordinates fetching FastF1 data and regenerating frames.
"""
import subprocess
import sys
from pathlib import Path

# List of 2025 F1 events
EVENTS = [
    "Australian_Grand_Prix",
    "Chinese_Grand_Prix", 
    "Japanese_Grand_Prix",
    "Bahrain_Grand_Prix",
    "Saudi_Arabian_Grand_Prix",
    "Miami_Grand_Prix",
    "Emilia_Romagna_Grand_Prix",
    "Monaco_Grand_Prix",
    "Spanish_Grand_Prix",
    "Canadian_Grand_Prix",
    "Austrian_Grand_Prix",
    "British_Grand_Prix",
    "Belgian_Grand_Prix",
    "Hungarian_Grand_Prix",
    "Dutch_Grand_Prix",
    "Italian_Grand_Prix",
    "Azerbaijan_Grand_Prix",
    "Singapore_Grand_Prix",
    "United_States_Grand_Prix",
    "Mexico_City_Grand_Prix",
    "Brazilian_Grand_Prix",
    "Las_Vegas_Grand_Prix",
    "Qatar_Grand_Prix",
    "Abu_Dhabi_Grand_Prix",
]

def run_command(cmd, cwd=None):
    """Run a command and print output."""
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode == 0

def main():
    data_dir = Path(__file__).parent
    # season_sim/webapp/data/regenerate_all_frames.py -> data -> webapp -> season_sim -> heath
    project_root = data_dir.parents[2] 
    python_exe = sys.executable
    
    # Step 1: Fetch all race data from FastF1
    print("=" * 60)
    print("Step 1: Fetching race data from FastF1... (SKIPPED)")
    print("=" * 60)
    
    # fetch_script = "season_sim/webapp/data/fetch_fastf1_data.py"
    # if (project_root / fetch_script).exists():
    #     print(f"\nFetching data for all events...")
    #     run_command([
    #         python_exe, fetch_script, "--all"
    #     ], cwd=project_root)
    # else:
    #     print(f"Warning: {fetch_script} not found")
    #     # sys.exit(1)
    
    # Step 2: Regenerate all race frames
    print("\n" + "=" * 60)
    print("Step 2: Regenerating all race frames...")
    print("=" * 60)
    
    frame_script = "season_sim/webapp/data/prepare_race_frames.py"
    for event in EVENTS:
        print(f"\nGenerating frames for {event}...")
        success = run_command([
            python_exe, frame_script,
            "--event", event,
            "--fps", "30"
        ], cwd=project_root)
        
        if not success:
            print(f"Warning: Failed to generate frames for {event}")
    
    print("\n" + "=" * 60)
    print("Done! All race frames regenerated.")
    print("=" * 60)

if __name__ == "__main__":
    main()
