import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow as pa


def infer_windows(event: str, session: str = "Race") -> List[Dict]:
    telemetry_root = Path("season_sim/data/parquet/telemetry")
    dataset = ds.dataset(str(telemetry_root), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["time", "speed"], filter=filt)

    # Build median speed per time_bin (0.5s)
    bins = {}
    for batch in scanner.to_batches():
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["time", "speed"])
        if df.empty:
            continue
        df["time_bin"] = (df["time"] * 2).round() / 2.0
        for t, grp in df.groupby("time_bin"):
            if t not in bins:
                bins[t] = []
            bins[t].extend(grp["speed"].tolist())

    if not bins:
        return []

    # Compute global median speed
    all_speeds = [s for speeds in bins.values() for s in speeds]
    global_median = float(np.median(all_speeds))

    # Identify low-speed bins
    records = []
    for t in sorted(bins.keys()):
        med = float(np.median(bins[t]))
        ratio = med / global_median if global_median > 0 else 1.0
        state = "GREEN"
        if ratio < 0.45:
            state = "SC"
        elif ratio < 0.65:
            state = "VSC"
        records.append((t, med, ratio, state))

    # Merge consecutive SC/VSC bins into windows
    windows = []
    current = None
    for t, med, ratio, state in records:
        if state == "GREEN":
            if current is not None:
                windows.append(current)
                current = None
            continue
        if current is None:
            current = {"state": state, "start": t, "end": t}
        else:
            # if state changes, close previous window
            if current["state"] != state:
                windows.append(current)
                current = {"state": state, "start": t, "end": t}
            else:
                current["end"] = t
    if current is not None:
        windows.append(current)

    # Filter very short windows (< 10s)
    filtered = []
    for w in windows:
        if w["end"] - w["start"] >= 10:
            filtered.append(w)
    return filtered


def main() -> None:
    out_dir = Path("season_sim/data/cache/sc_vsc")
    out_dir.mkdir(parents=True, exist_ok=True)

    progress_root = Path("season_sim/data/cache/progress")
    events = set()
    for p in progress_root.rglob("event=*"):
        events.add(p.name.split("=", 1)[1])

    report = {"created": [], "errors": []}
    for event in sorted(events):
        try:
            windows = infer_windows(event, "Race")
            out_path = out_dir / f"{event}__Race.json"
            with out_path.open("w") as f:
                json.dump({"event": event, "session": "Race", "windows": windows}, f, indent=2)
            report["created"].append(event)
        except Exception as e:
            report["errors"].append({"event": event, "error": str(e)})

    report_path = out_dir / "sc_vsc_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
