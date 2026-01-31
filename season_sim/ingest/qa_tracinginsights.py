import json
from pathlib import Path
from typing import Dict

import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq


def main() -> None:
    base = Path("season_sim/data/parquet")
    laptimes_path = base / "laptimes"

    report = {
        "laptimes": {},
        "telemetry": {},
    }

    if laptimes_path.exists():
        dataset = ds.dataset(str(laptimes_path), format="parquet", partitioning="hive")
        table = dataset.to_table(columns=["event", "session", "driver", "lap"])
        df = table.to_pandas()
        counts = (
            df.groupby(["event", "session", "driver"])['lap']
            .count()
            .reset_index()
            .rename(columns={"lap": "lap_count"})
        )
        report["laptimes"]["total_rows"] = int(len(df))
        report["laptimes"]["drivers"] = int(counts.shape[0])
        # sample top 5 longest lap counts
        top5 = counts.sort_values("lap_count", ascending=False).head(5)
        report["laptimes"]["top_5"] = top5.to_dict(orient="records")

    # Telemetry summary without full scan
    telemetry_path = base / "telemetry"
    if telemetry_path.exists():
        total_files = 0
        total_rows = 0
        partitions: Dict[str, int] = {}
        for file in telemetry_path.rglob("*.parquet"):
            total_files += 1
            try:
                pf = pq.ParquetFile(file)
                total_rows += pf.metadata.num_rows
            except Exception:
                pass
            # parse partition values from path
            parts = file.parts
            event = next((p.split("=", 1)[1] for p in parts if p.startswith("event=")), None)
            session = next((p.split("=", 1)[1] for p in parts if p.startswith("session=")), None)
            driver = next((p.split("=", 1)[1] for p in parts if p.startswith("driver=")), None)
            key = f"{event}::{session}::{driver}"
            partitions[key] = partitions.get(key, 0) + 1

        report["telemetry"] = {
            "parquet_files": total_files,
            "estimated_rows": total_rows,
            "partitions": len(partitions),
        }

    out = base / "qa_report.json"
    with out.open("w") as f:
        json.dump(report, f, indent=2)

    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
