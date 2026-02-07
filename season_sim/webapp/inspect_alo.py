
import pandas as pd
from pathlib import Path
import sys

path = Path("/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/reconstruction/Brazilian_Grand_Prix__Race_order.parquet")

if path.exists():
    df = pd.read_parquet(path)
    alo_df = df[df["driver"] == "ALO"].sort_values("time_bin")
    
    print("ALO rows:", len(alo_df))
    print("ALO time_bin range:", alo_df["time_bin"].min(), "-", alo_df["time_bin"].max())
    print("ALO lap range:", alo_df["lap"].min(), "-", alo_df["lap"].max())
    
    # Check first few rows
    print("\nHead:")
    print(alo_df[["time_bin", "lap", "s"]].head())
    
    # Check last few rows
    print("\nTail:")
    print(alo_df[["time_bin", "lap", "s"]].tail())
    
    # Check if time_bin is monotonic
    times = pd.to_numeric(alo_df["time_bin"])
    is_monotonic = times.is_monotonic_increasing
    print(f"\nIs time_bin monotonic? {is_monotonic}")
    
else:
    print("File not found")
