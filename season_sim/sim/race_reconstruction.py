from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name
from season_sim.common.paths import LAPTIMES_ROOT, PROGRESS_ROOT, RECONSTRUCTION_ROOT, sc_vsc_windows_path, track_reference_path
from season_sim.common.timebase import align_race_time, build_lap_start_times, build_lap_time_offsets


def load_track_length(event: str, session: str = "Race") -> float:
    path = track_reference_path(event, session)
    with path.open() as f:
        data = json.load(f)
    return float(data.get("total_length", 0.0))


def load_laptimes(event: str, session: str = "Race") -> pd.DataFrame:
    dataset = ds.dataset(str(LAPTIMES_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["event", "session", "driver", "lap", "time"], filter=filt)
    return table.to_pandas()


def iter_progress_batches(event: str, session: str = "Race"):
    dataset = ds.dataset(str(PROGRESS_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["driver", "lap", "time", "s"], filter=filt)
    for batch in scanner.to_batches():
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["driver", "lap", "time", "s"])
        if not df.empty:
            yield df


def compute_lap_time_offsets(event: str, session: str = "Race") -> Dict[Tuple[str, int], float]:
    offsets: Dict[Tuple[str, int], float] = {}
    for df in iter_progress_batches(event, session):
        part = build_lap_time_offsets(df)
        for key, val in part.items():
            if key not in offsets or val < offsets[key]:
                offsets[key] = val
    return offsets


def load_sc_windows(event: str, session: str = "Race") -> List[Dict]:
    path = sc_vsc_windows_path(event, session)
    if not path.exists():
        return []
    with path.open() as f:
        payload = json.load(f)
    return payload.get("windows", [])


def reconstruct_order(event: str, session: str = "Race") -> pd.DataFrame:
    track_len = load_track_length(event, session)
    laptimes = load_laptimes(event, session)
    lap_start = build_lap_start_times(laptimes)
    lap_offsets = compute_lap_time_offsets(event, session)

    best: Dict[Tuple[float, str], Tuple[float, float, int]] = {}

    for df in iter_progress_batches(event, session):
        df = df.copy()
        df["lap"] = pd.to_numeric(df["lap"], errors="coerce")
        df = df.dropna(subset=["lap"]) 
        if df.empty:
            continue
        df["lap"] = df["lap"].astype(int)
        df["race_time"] = align_race_time(df, lap_start, lap_offsets)
        df = df.dropna(subset=["race_time"])
        if df.empty:
            continue

        df["total_distance"] = (df["lap"] - 1) * track_len + pd.to_numeric(df["s"], errors="coerce")
        df["time_bin"] = (df["race_time"] * 2.0).round() / 2.0

        idx = df.groupby(["time_bin", "driver"]) ["total_distance"].idxmax()
        reduced = df.loc[idx, ["time_bin", "driver", "total_distance", "s", "lap"]]

        for row in reduced.itertuples(index=False):
            key = (float(row.time_bin), str(row.driver))
            prev = best.get(key)
            if prev is None or float(row.total_distance) > prev[0]:
                best[key] = (float(row.total_distance), float(row.s), int(row.lap))

    sc_windows = load_sc_windows(event, session)

    def race_state(t: float) -> str:
        for w in sc_windows:
            if float(w["start"]) <= t <= float(w["end"]):
                return str(w["state"]).upper()
        return "GREEN"

    rows = []
    bins = sorted({k[0] for k in best.keys()})
    prev_order: List[str] = []

    for t in bins:
        entries = [(drv, *vals) for (tb, drv), vals in best.items() if tb == t]
        if not entries:
            continue
        entries.sort(key=lambda x: x[1], reverse=True)

        state = race_state(t)
        if state in {"SC", "VSC"} and prev_order:
            ordered = []
            by_driver = {drv: (drv, *vals) for drv, *vals in entries}
            for drv in prev_order:
                if drv in by_driver:
                    ordered.append(by_driver.pop(drv))
            ordered.extend(sorted(by_driver.values(), key=lambda x: x[1], reverse=True))
            entries = ordered

        leader_dist = entries[0][1]
        curr_order = []
        for pos, (drv, total_dist, s_val, lap) in enumerate(entries, start=1):
            rows.append(
                {
                    "time_bin": float(t),
                    "driver": str(drv),
                    "position": int(pos),
                    "total_distance": float(total_dist),
                    "s": float(s_val),
                    "lap": int(lap),
                    "gap_to_leader_m": float(leader_dist - total_dist),
                    "race_state": state,
                }
            )
            curr_order.append(str(drv))
        prev_order = curr_order

    return pd.DataFrame(rows)


def list_events_from_progress() -> Sequence[str]:
    if not PROGRESS_ROOT.exists():
        return []
    events = []
    for p in PROGRESS_ROOT.glob("event=*"):
        events.append(p.name.split("=", 1)[1])
    return sorted(events)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reconstruct race order from telemetry + laptimes")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing reconstruction outputs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events = requested or list_events_from_progress()

    RECONSTRUCTION_ROOT.mkdir(parents=True, exist_ok=True)
    report = {"created": [], "skipped": [], "errors": []}

    for event in events:
        out_path = RECONSTRUCTION_ROOT / f"{event}__Race_order.parquet"
        try:
            if out_path.exists() and not args.overwrite:
                report["skipped"].append(event)
                continue
            order = reconstruct_order(event, "Race")
            pq.write_table(pa.Table.from_pandas(order, preserve_index=False), out_path)
            report["created"].append(event)
        except Exception as exc:  # pylint: disable=broad-except
            report["errors"].append({"event": event, "error": str(exc)})

    report_path = RECONSTRUCTION_ROOT / "reconstruction_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
