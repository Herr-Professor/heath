import json
from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq


def load_reference(event: str, session: str) -> Tuple[np.ndarray, np.ndarray]:
    path = Path("season_sim/data/cache/track_reference") / f"{event}__{session}.json"
    with path.open() as f:
        data = json.load(f)
    ref = np.array(data["ref_points"], dtype=float)
    s = np.array(data["s"], dtype=float)
    return ref, s


def project_points(points: np.ndarray, ref: np.ndarray, s: np.ndarray) -> np.ndarray:
    # For each point, find nearest reference segment point
    # Using nearest reference point for speed (can be refined later)
    # Returns s-position along track
    # ref includes a closing point
    ref_points = ref[:-1]
    # compute nearest reference index
    dists = np.linalg.norm(points[:, None, :] - ref_points[None, :, :], axis=2)
    idx = np.argmin(dists, axis=1)
    return s[idx]


def build_progress_for_session(telemetry_root: Path, event: str, session: str, out_dir: Path, overwrite: bool = False) -> None:
    ref, s = load_reference(event, session)

    dataset = ds.dataset(str(telemetry_root), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["event", "session", "driver", "lap", "time", "x", "y"], filter=filt)

    for i, batch in enumerate(scanner.to_batches()):
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["x", "y"])
        if df.empty:
            continue
        pts = df[["x", "y"]].to_numpy()
        df["s"] = project_points(pts, ref, s)

        # write batch to partitioned folder
        event_val = df["event"].iloc[0]
        session_val = df["session"].iloc[0]
        driver_val = df["driver"].iloc[0]
        part_dir = out_dir / f"event={event_val}" / f"session={session_val}" / f"driver={driver_val}"
        part_dir.mkdir(parents=True, exist_ok=True)
        out_file = part_dir / f"progress_{i:06d}.parquet"
        if out_file.exists() and not overwrite:
            continue
        table = pa.Table.from_pandas(df, preserve_index=False)
        pq.write_table(table, out_file)


def main() -> None:
    telemetry_root = Path("season_sim/data/parquet/telemetry")
    out_dir = Path("season_sim/data/cache/progress")
    out_dir.mkdir(parents=True, exist_ok=True)

    dataset = ds.dataset(str(telemetry_root), format="parquet", partitioning="hive")
    events = dataset.to_table(columns=["event", "session"]).to_pandas().drop_duplicates()
    races = events[events["session"] == "Race"]

    report = {"created": [], "errors": []}
    for _, row in races.iterrows():
        event = row["event"]
        session = row["session"]
        try:
            build_progress_for_session(telemetry_root, event, session, out_dir, overwrite=False)
            report["created"].append(f"{event}::{session}")
        except Exception as e:
            report["errors"].append({"event": event, "session": session, "error": str(e)})

    report_path = Path("season_sim/data/cache/progress_report.json")
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
