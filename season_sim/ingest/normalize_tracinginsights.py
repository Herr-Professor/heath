import argparse
import json
import os
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def is_event_dir(path: Path) -> bool:
    return path.is_dir() and "Grand Prix" in path.name


def list_event_dirs(root: Path) -> List[Path]:
    return sorted([p for p in root.iterdir() if is_event_dir(p)])


def list_session_dirs(event_dir: Path) -> List[Path]:
    return sorted([p for p in event_dir.iterdir() if p.is_dir()])


def list_driver_dirs(session_dir: Path) -> List[Path]:
    return sorted([p for p in session_dir.iterdir() if p.is_dir()])


def write_dataset(df: pd.DataFrame, out_dir: Path, partition_cols: List[str]) -> None:
    if df.empty:
        return
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_to_dataset(table, root_path=str(out_dir), partition_cols=partition_cols)


def normalize_laptimes(laptimes_path: Path, event: str, session: str, driver: str) -> pd.DataFrame:
    with laptimes_path.open() as f:
        data = json.load(f)
    # data is dict of lists
    length = len(next(iter(data.values()))) if data else 0
    rows = {}
    for key, vals in data.items():
        if len(vals) != length:
            # pad or truncate to length
            vals = vals[:length]
        rows[key] = vals
    df = pd.DataFrame(rows)
    df.insert(0, "event", event)
    df.insert(1, "session", session)
    df.insert(2, "driver", driver)
    # Coerce common columns to stable types
    numeric_cols = ["time", "lap", "stint", "s1", "s2", "s3", "life"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ["compound", "pos", "status", "qs"]:
        if col in df.columns:
            df[col] = df[col].astype("string")
    if "pb" in df.columns:
        df["pb"] = df["pb"].astype("boolean")
    return df


def normalize_telemetry(tel_path: Path, event: str, session: str, driver: str, lap: int) -> pd.DataFrame:
    with tel_path.open() as f:
        data = json.load(f)
    tel = data.get("tel", {})
    length = len(next(iter(tel.values()))) if tel else 0
    rows = {}
    for key, vals in tel.items():
        if len(vals) != length:
            vals = vals[:length]
        rows[key] = vals
    df = pd.DataFrame(rows)
    df.insert(0, "event", event)
    df.insert(1, "session", session)
    df.insert(2, "driver", driver)
    df.insert(3, "lap", lap)
    # Coerce numeric telemetry columns
    for col in df.columns:
        if col in {"event", "session", "driver"}:
            continue
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def parse_lap_from_filename(name: str) -> Optional[int]:
    if not name.endswith("_tel.json"):
        return None
    try:
        return int(name.replace("_tel.json", ""))
    except ValueError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize TracingInsights 2025 dataset")
    parser.add_argument("--source", default="season_sim/data/source/tracinginsights-2025")
    parser.add_argument("--out", default="season_sim/data/parquet")
    parser.add_argument("--session", action="append", default=[], help="Session name filter (repeatable)")
    parser.add_argument("--event", action="append", default=[], help="Event name filter (repeatable)")
    parser.add_argument("--telemetry", action="store_true", help="Process telemetry files")
    parser.add_argument("--laptimes", action="store_true", help="Process laptimes files")
    parser.add_argument("--max-events", type=int, default=None)
    args = parser.parse_args()

    source_root = Path(args.source)
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)

    do_laptimes = args.laptimes or not args.telemetry
    do_telemetry = args.telemetry or not args.laptimes

    events = list_event_dirs(source_root)
    if args.event:
        events = [e for e in events if e.name in args.event]
    if args.max_events:
        events = events[: args.max_events]

    report = {
        "events": {},
        "errors": [],
    }

    laptimes_out = out_root / "laptimes"
    telemetry_out = out_root / "telemetry"
    laptimes_out.mkdir(parents=True, exist_ok=True)
    telemetry_out.mkdir(parents=True, exist_ok=True)

    for event_dir in events:
        event_name = event_dir.name
        report["events"][event_name] = {}
        for session_dir in list_session_dirs(event_dir):
            session_name = session_dir.name
            if args.session and session_name not in args.session:
                continue
            session_key = f"{event_name}::{session_name}"
            report["events"][event_name][session_name] = {
                "drivers": 0,
                "laps_files": 0,
                "telemetry_files": 0,
                "laptimes_files": 0,
            }

            for driver_dir in list_driver_dirs(session_dir):
                driver = driver_dir.name
                report["events"][event_name][session_name]["drivers"] += 1

                # laptimes
                if do_laptimes:
                    lt_path = driver_dir / "laptimes.json"
                    if lt_path.exists():
                        try:
                            df = normalize_laptimes(lt_path, event_name, session_name, driver)
                            write_dataset(df, laptimes_out, ["event", "session", "driver"])
                            report["events"][event_name][session_name]["laptimes_files"] += 1
                        except Exception as e:
                            report["errors"].append({
                                "type": "laptimes",
                                "path": str(lt_path),
                                "error": str(e),
                            })

                # telemetry
                if do_telemetry:
                    for tel_file in sorted(driver_dir.glob("*_tel.json")):
                        lap = parse_lap_from_filename(tel_file.name)
                        if lap is None:
                            continue
                        try:
                            df = normalize_telemetry(tel_file, event_name, session_name, driver, lap)
                            write_dataset(df, telemetry_out, ["event", "session", "driver"])
                            report["events"][event_name][session_name]["telemetry_files"] += 1
                        except Exception as e:
                            report["errors"].append({
                                "type": "telemetry",
                                "path": str(tel_file),
                                "error": str(e),
                            })

    report_path = out_root / "normalize_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)

    print(f"Wrote normalization report to {report_path}")


if __name__ == "__main__":
    main()
