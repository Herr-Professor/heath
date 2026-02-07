
import fastf1
import pandas as pd

# Use cached dir to speed up if possible, though we might not have cache hits 
# if the previous run failed or differs.
# We'll just pick a recent race that likely works. Brazil 2024?
# The user code was using year=2025? 2025 doesn't exist yet in real life (probably). 
# But the user code says: "Australian_Grand_Prix": (2025, 1).
# If the user is simulating 2025, maybe they are using 2024 data as placeholder or they have custom data?
# FastF1 defaults to fetching from API. 2025 API data doesn't exist.
# Maybe they are using 2024 data but labeled as 2025?
# If I try to fetch 2025, it might fail if it hits the real API.

# However, the code in `fetch_fastf1_data.py` imports `fastf1`.
# Let's try to load a session from 2024 to verify the behavior of get_pos_data().

def verify_fastf1_time():
    try:
        # Enable cache
        fastf1.Cache.enable_cache('season_sim/data/cache/.fastf1-cache')
        
        # Load a session (e.g. Brazil 2023 or 2024)
        # Using 2023 as it definitely exists
        session = fastf1.get_session(2023, 'Sao Paulo', 'R')
        session.load(telemetry=True, laps=True, weather=False)
        
        laps = session.laps
        driver = laps['Driver'].iloc[0]
        lap = laps[laps['Driver'] == driver].iloc[1] # Take 2nd lap
        
        print(f"Driver: {driver}, Lap: {lap['LapNumber']}")
        
        pos_data = lap.get_pos_data()
        if pos_data is not None and not pos_data.empty:
            print("Columns:", pos_data.columns)
            print("First row Time:", pos_data.iloc[0]['Time'])
            print("Last row Time:", pos_data.iloc[-1]['Time'])
            
            # Check if Time is close to LapStartTime or 0
            # Lap start time
            print("Lap Start Time:", lap['LapStartTime'])
            
            # Check specific content of 'Time'
            t0 = pos_data.iloc[0]['Time']
            if isinstance(t0, pd.Timedelta):
                print(f"First Time total_seconds: {t0.total_seconds()}")
            else:
                print(f"First Time value: {t0}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    verify_fastf1_time()
