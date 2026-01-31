import argparse
import json
from pathlib import Path
from typing import Dict, Tuple, List

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq


def load_track_length(event: str, session: str = "Race") -> float:
    path = Path("season_sim/data/cache/track_reference") / f"{event}__{session}.json"
    with path.open() as f:
        data = json.load(f)
    return float(data.get("total_length", 0.0))


def load_laptimes(event: str, session: str = "Race") -> pd.DataFrame:
    path = Path("season_sim/data/parquet/laptimes")
    dataset = ds.dataset(str(path), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(filter=filt)
    df = table.to_pandas()
    return df


def build_lap_start_times(laptimes: pd.DataFrame) -> Dict[Tuple[str, int], float]:
    # Map (driver, lap) -> lap_start_time
    laptimes = laptimes.copy()
    laptimes["time"] = pd.to_numeric(laptimes.get("time"), errors="coerce")
    laptimes["lap"] = pd.to_numeric(laptimes.get("lap"), errors="coerce")
    laptimes = laptimes.dropna(subset=["driver", "lap", "time"])

    lap_start = {}
    for driver, grp in laptimes.groupby("driver"):
        grp = grp.sort_values("lap")
        cum = grp["time"].cumsum().shift(fill_value=0)
        for lap, start in zip(grp["lap"].astype(int), cum):
            lap_start[(driver, int(lap))] = float(start)
    return lap_start


def iter_progress_batches(event: str, session: str = "Race"):
    path = Path("season_sim/data/cache/progress")
    dataset = ds.dataset(str(path), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["driver", "lap", "time", "s"], filter=filt)
    for batch in scanner.to_batches():
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["driver", "lap", "time", "s"])
        if not df.empty:
            yield df


def compute_lap_time_offsets(event: str, session: str = "Race") -> Dict[Tuple[str, int], float]:
    # Compute per (driver, lap) minimum telemetry time to align lap timebases
    offsets: Dict[Tuple[str, int], float] = {}
    for df in iter_progress_batches(event, session):
        df["lap"] = pd.to_numeric(df["lap"], errors="coerce").astype(int)
        grp = df.groupby(["driver", "lap"])["time"].min().reset_index()
        for drv, lap, tmin in grp.itertuples(index=False):
            key = (drv, int(lap))
            if key not in offsets or tmin < offsets[key]:
                offsets[key] = float(tmin)
    return offsets


def reconstruct_order(event: str, session: str = "Race") -> pd.DataFrame:
    track_len = load_track_length(event, session)
    laptimes = load_laptimes(event, session)
    lap_start = build_lap_start_times(laptimes)
    lap_offsets = compute_lap_time_offsets(event, session)

    # aggregate best (max distance) per time_bin and driver
    best: Dict[Tuple[float, str], Tuple[float, float, int]] = {}

    for df in iter_progress_batches(event, session):
        df["lap"] = pd.to_numeric(df["lap"], errors="coerce").astype(int)
        # compute race_time using lap start + aligned lap time (time - lap_min_time)
        race_time = []
        for drv, lap, t in zip(df["driver"], df["lap"], df["time"]):
            start = lap_start.get((drv, int(lap)))
            offset = lap_offsets.get((drv, int(lap)), 0.0)
            if start is None:
                race_time.append(np.nan)
            else:
                race_time.append(start + max(0.0, float(t) - float(offset)))
        df["race_time"] = race_time
        df = df.dropna(subset=["race_time"])
        if df.empty:
            continue
        # total distance along race
        df["total_distance"] = (df["lap"] - 1) * track_len + df["s"]
        df["time_bin"] = (df["race_time"] * 2).round() / 2.0

        # reduce within batch
        idx = df.groupby(["time_bin", "driver"])["total_distance"].idxmax()
        reduced = df.loc[idx, ["time_bin", "driver", "total_distance", "s", "lap"]]

        for row in reduced.itertuples(index=False):
            key = (row.time_bin, row.driver)
            prev = best.get(key)
            if prev is None or row.total_distance > prev[0]:
                best[key] = (float(row.total_distance), float(row.s), int(row.lap))

    # load inferred SC/VSC windows
    sc_path = Path("season_sim/data/cache/sc_vsc") / f"{event}__{session}.json"
    sc_windows: List[Dict] = []
    if sc_path.exists():
        with sc_path.open() as f:
            sc_windows = json.load(f).get("windows", [])

    def race_state(t: float) -> str:
        for w in sc_windows:
            if w["start"] <= t <= w["end"]:
                return w["state"]
        return "GREEN"

    # build order rows with SC/VSC handling
    rows = []
    bins = sorted({k[0] for k in best.keys()})
    prev_order: List[str] = []
    for t in bins:
        entries = [(drv, *vals) for (tb, drv), vals in best.items() if tb == t]
        if not entries:
            continue
        # default sort by distance
        entries.sort(key=lambda x: x[1], reverse=True)

        state = race_state(t)
        if state in {"SC", "VSC"} and prev_order:
            # preserve order during neutralization; append any new drivers by distance
            ordered = []
            by_driver = {drv: (drv, *vals) for drv, *vals in entries}
            for drv in prev_order:
                if drv in by_driver:
                    ordered.append(by_driver.pop(drv))
            # append remaining drivers by distance
            ordered.extend(sorted(by_driver.values(), key=lambda x: x[1], reverse=True))
            entries = ordered

        leader_dist = entries[0][1]
        curr_order = []
        for pos, (drv, total_dist, s, lap) in enumerate(entries, start=1):
            rows.append({
                "time_bin": t,
                "driver": drv,
                "position": pos,
                "total_distance": total_dist,
                "s": s,
                "lap": lap,
                "gap_to_leader_m": leader_dist - total_dist,
                "race_state": state,
            })
            curr_order.append(drv)
        prev_order = curr_order

    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconstruct race order from telemetry + laptimes")
    parser.add_argument("--event", action="append", default=[], help="Event name filter (repeatable)")
    args = parser.parse_args()

    out_dir = Path("season_sim/data/cache/reconstruction")
    out_dir.mkdir(parents=True, exist_ok=True)

    progress_root = Path("season_sim/data/cache/progress")
    if not progress_root.exists():
        raise SystemExit("Progress cache not found. Run Phase 2 first.")

    events = set()
    for p in progress_root.rglob("event=*"):
        events.add(p.name.split("=", 1)[1])

    report = {"created": [], "errors": [], "missing_race_control": []}
    event_list = sorted(events)
    if args.event:
        event_list = [e for e in event_list if e in args.event]

    for event in event_list:
        session = "Race"
        try:
            out_path = out_dir / f"{event}__{session}_order.parquet"
            if out_path.exists():
                report["created"].append(f"{event}::{session}")
                continue
            order = reconstruct_order(event, session)
            pq.write_table(pa.Table.from_pandas(order, preserve_index=False), out_path)
            # race_control files not present in dataset; mark missing for now
            report["missing_race_control"].append(f"{event}::{session}")
            report["created"].append(f"{event}::{session}")
        except Exception as e:
            report["errors"].append({"event": event, "session": session, "error": str(e)})

    report_path = out_dir / "reconstruction_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
