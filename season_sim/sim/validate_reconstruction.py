import json
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import pyarrow.dataset as ds


def load_laptimes(event: str, session: str = "Race") -> pd.DataFrame:
    path = Path("season_sim/data/parquet/laptimes")
    dataset = ds.dataset(str(path), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(filter=filt)
    df = table.to_pandas()
    return df


def load_reconstructed_order(event: str, session: str = "Race") -> pd.DataFrame:
    path = Path("season_sim/data/cache/reconstruction") / f"{event}__{session}_order.parquet"
    return pd.read_parquet(path)


def compute_finish_order_from_laptimes(laptimes: pd.DataFrame) -> pd.DataFrame:
    # Determine finish order by max lap and total time
    # laptimes has one row per lap
    # We compute total_time per driver and final lap
    laptimes = laptimes.copy()
    laptimes["time"] = pd.to_numeric(laptimes.get("time"), errors="coerce")
    laptimes["lap"] = pd.to_numeric(laptimes.get("lap"), errors="coerce")

    agg = laptimes.groupby("driver").agg(
        total_time=("time", "sum"),
        max_lap=("lap", "max"),
        laps=("lap", "count"),
    ).reset_index()

    # order by max_lap desc, then total_time asc
    agg = agg.sort_values(["max_lap", "total_time"], ascending=[False, True])
    agg["position"] = range(1, len(agg) + 1)
    return agg[["driver", "position", "max_lap", "total_time", "laps"]]


def compute_finish_order_from_reconstruction(order: pd.DataFrame) -> pd.DataFrame:
    # Take the latest time_bin for each driver, then rank by lap then s
    last = order.sort_values("time_bin").groupby("driver").tail(1)
    last = last.sort_values(["lap", "s"], ascending=[False, False])
    last["position"] = range(1, len(last) + 1)
    return last[["driver", "position", "s", "time_bin", "lap"]]


def compare_orders(lap_order: pd.DataFrame, rec_order: pd.DataFrame) -> Dict:
    merged = lap_order.merge(rec_order, on="driver", suffixes=("_lap", "_rec"))
    merged["pos_diff"] = merged["position_rec"] - merged["position_lap"]
    mae = float(merged["pos_diff"].abs().mean()) if not merged.empty else None
    top10 = merged.sort_values("position_lap").head(10)
    top10_match = int((top10["position_lap"] == top10["position_rec"]).sum()) if not top10.empty else 0
    return {
        "drivers_compared": int(len(merged)),
        "mae_position": mae,
        "top10_exact_match": top10_match,
        "pos_diff_summary": merged["pos_diff"].describe().to_dict(),
    }


def main() -> None:
    reconstruction_dir = Path("season_sim/data/cache/reconstruction")
    events = [p.name.split("__", 1)[0] for p in reconstruction_dir.glob("*__Race_order.parquet")]

    report = {"events": {}, "errors": []}
    for event in sorted(set(events)):
        try:
            laptimes = load_laptimes(event)
            if laptimes.empty:
                report["errors"].append({"event": event, "error": "missing laptimes"})
                continue
            lap_order = compute_finish_order_from_laptimes(laptimes)
            rec_order = compute_finish_order_from_reconstruction(load_reconstructed_order(event))
            summary = compare_orders(lap_order, rec_order)
            report["events"][event] = summary
        except Exception as e:
            report["errors"].append({"event": event, "error": str(e)})

    out_path = Path("season_sim/data/cache/reconstruction/validation_report.json")
    with out_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
