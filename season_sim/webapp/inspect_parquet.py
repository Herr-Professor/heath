
import pandas as pd
from pathlib import Path
import sys

# Adjust path to absolute for the file to read
path = Path("/Users/m1pro/Downloads/Projects/heath/season_sim/data/cache/reconstruction/Brazilian_Grand_Prix__Race_order.parquet")

if path.exists():
    df = pd.read_parquet(path)
    print("Columns:", df.columns)
    print("time_bin dtype:", df["time_bin"].dtype)
    print("time_bin head:", df["time_bin"].head())
    print("time_bin tail:", df["time_bin"].tail())
    print("Max time_bin:", df["time_bin"].max())
    
    # Check if we can convert to numeric
    try:
        vals = pd.to_numeric(df["time_bin"])
        print("Converted numeric head:", vals.head())
        print("Converted numeric max:", vals.max())
    except Exception as e:
        print("Conversion failed:", e)
else:
    print("File not found at", path)
