from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name, normalize_events
from season_sim.common.paths import PROGRESS_ROOT, TELEMETRY_ROOT, TRACK_REFERENCE_ROOT, track_reference_path


def load_session_telemetry(event: str, session: str, sample_size: int = 200_000) -> pd.DataFrame:
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["x", "y"], filter=filt)
    df = table.to_pandas().dropna(subset=["x", "y"])
    if len(df) > sample_size:
        df = df.sample(sample_size, random_state=42)
    return df


def build_reference_path(points: np.ndarray, n_bins: int = 720) -> Tuple[np.ndarray, np.ndarray]:
    center = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])

    bins = np.linspace(-np.pi, np.pi, n_bins + 1)
    idx = np.digitize(angles, bins) - 1
    ref_points = []
    for b in range(n_bins):
        mask = idx == b
        if np.any(mask):
            ref_points.append(np.median(points[mask], axis=0))

    ref = np.array(ref_points)
    if len(ref) > 1:
        ref = np.vstack([ref, ref[0]])

    diffs = np.diff(ref, axis=0)
    seg_lens = np.linalg.norm(diffs, axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg_lens)])
    return ref, s


def infer_start_s(event: str, session: str = "Race") -> Optional[float]:
    if not PROGRESS_ROOT.exists():
        return None

    dataset = ds.dataset(str(PROGRESS_ROOT), format="parquet", partitioning="hive")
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

    candidates: List[float] = []
    for _, grp in df.groupby("driver"):
        g = grp[grp["lap"] >= 2].sort_values("time")
        if g.empty:
            g = grp[grp["lap"] >= 1].sort_values("time")
        if not g.empty:
            candidates.append(float(g.iloc[0]["s"]))

    if not candidates:
        return None
    return float(np.median(candidates))


def list_race_events() -> Sequence[str]:
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    table = dataset.to_table(columns=["event", "session"])
    df = table.to_pandas().drop_duplicates()
    return sorted(df[df["session"] == "Race"]["event"].astype(str).tolist())


def save_reference(event: str, session: str, ref: np.ndarray, s: np.ndarray, start_s: Optional[float]) -> Path:
    TRACK_REFERENCE_ROOT.mkdir(parents=True, exist_ok=True)
    data = {
        "event": event,
        "session": session,
        "ref_points": ref.tolist(),
        "s": s.tolist(),
        "total_length": float(s[-1]) if len(s) > 0 else 0.0,
        "start_s": None if start_s is None else float(start_s),
    }
    out_path = track_reference_path(event, session)
    with out_path.open("w") as f:
        json.dump(data, f)
    return out_path


def run(events: Sequence[str], overwrite: bool = False, session: str = "Race") -> Dict[str, List]:
    report: Dict[str, List] = {"created": [], "skipped": [], "errors": []}

    for event in events:
        out_path = track_reference_path(event, session)
        if out_path.exists() and not overwrite:
            report["skipped"].append(f"{event}::{session}")
            continue

        try:
            df = load_session_telemetry(event, session)
            points = df[["x", "y"]].to_numpy()
            if len(points) < 1_000:
                raise ValueError("Not enough telemetry points")
            ref, s = build_reference_path(points)
            start_s = infer_start_s(event, session)
            save_reference(event, session, ref, s, start_s)
            report["created"].append(f"{event}::{session}")
        except Exception as exc:  # pylint: disable=broad-except
            report["errors"].append({"event": event, "session": session, "error": str(exc)})

    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build track reference for race telemetry")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing references")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events = normalize_events(requested or list_race_events(), default_mini=False)

    report = run(events=events, overwrite=args.overwrite)
    report_path = TRACK_REFERENCE_ROOT.parent / "track_reference_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
