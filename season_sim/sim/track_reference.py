import json
from pathlib import Path
from typing import Dict, List, Tuple, Optional

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq


def load_session_telemetry(telemetry_root: Path, event: str, session: str, sample_size: int = 200000) -> pd.DataFrame:
    dataset = ds.dataset(
        str(telemetry_root),
        format="parquet",
        partitioning="hive",
    )
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["x", "y"], filter=filt)
    df = table.to_pandas()
    if len(df) > sample_size:
        df = df.sample(sample_size, random_state=42)
    df = df.dropna(subset=["x", "y"])  # remove nulls
    return df


def build_reference_path(points: np.ndarray, n_bins: int = 720) -> Tuple[np.ndarray, np.ndarray]:
    # Compute centroid and convert to polar to estimate ordering around lap
    center = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])

    # Bin by angle and take median point for each bin
    bins = np.linspace(-np.pi, np.pi, n_bins + 1)
    idx = np.digitize(angles, bins) - 1
    ref_points = []
    for b in range(n_bins):
        mask = idx == b
        if not np.any(mask):
            continue
        ref_points.append(np.median(points[mask], axis=0))

    ref = np.array(ref_points)
    # Close loop by repeating first point
    if len(ref) > 1:
        ref = np.vstack([ref, ref[0]])
    # Arc length
    diffs = np.diff(ref, axis=0)
    seg_lens = np.linalg.norm(diffs, axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg_lens)])
    return ref, s




def infer_start_s(progress_root: Path, event: str, session: str = "Race") -> Optional[float]:
    dataset = ds.dataset(str(progress_root), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["driver", "lap", "time", "s"], filter=filt)
    df = table.to_pandas().dropna(subset=["driver", "lap", "time", "s"])
    if df.empty:
        return None
    df["lap"] = pd.to_numeric(df["lap"], errors="coerce")
    df["time"] = pd.to_numeric(df["time"], errors="coerce")
    df["s"] = pd.to_numeric(df["s"], errors="coerce")
    df = df.dropna(subset=["lap", "time", "s"])
    if df.empty:
        return None

    candidates = []
    for _, grp in df.groupby("driver"):
        g = grp[grp["lap"] >= 2].sort_values("time")
        if g.empty:
            g = grp[grp["lap"] >= 1].sort_values("time")
        if g.empty:
            continue
        candidates.append(float(g.iloc[0]["s"]))

    if not candidates:
        return None
    return float(np.median(candidates))


def save_reference(out_dir: Path, event: str, session: str, ref: np.ndarray, s: np.ndarray, start_s: Optional[float]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "event": event,
        "session": session,
        "ref_points": ref.tolist(),
        "s": s.tolist(),
        "total_length": float(s[-1]) if len(s) > 0 else 0.0,
        "start_s": None if start_s is None else float(start_s),
    }
    out_path = out_dir / f"{event}__{session}.json"
    with out_path.open("w") as f:
        json.dump(data, f)


def main() -> None:
    telemetry_root = Path("season_sim/data/parquet/telemetry")
    out_dir = Path("season_sim/data/cache/track_reference")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Build references for all Race sessions
    dataset = ds.dataset(str(telemetry_root), format="parquet", partitioning="hive")
    events = dataset.to_table(columns=["event", "session"]).to_pandas().drop_duplicates()
    races = events[events["session"] == "Race"]

    report = {
        "created": [],
        "errors": [],
    }

    for _, row in races.iterrows():
        event = row["event"]
        session = row["session"]
        try:
            df = load_session_telemetry(telemetry_root, event, session)
            points = df[["x", "y"]].to_numpy()
            if len(points) < 1000:
                raise ValueError("Not enough telemetry points")
            ref, s = build_reference_path(points)
            start_s = infer_start_s(Path("season_sim/data/cache/progress"), event, session)
            save_reference(out_dir, event, session, ref, s, start_s)
            report["created"].append(f"{event}::{session}")
        except Exception as e:
            report["errors"].append({
                "event": event,
                "session": session,
                "error": str(e),
            })

    report_path = Path("season_sim/data/cache/track_reference_report.json")
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)

    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
