from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name
from season_sim.common.paths import DEMO_RACE_CONTROL_TRUTH_PATH, LAPTIMES_ROOT, SC_VSC_ROOT, TELEMETRY_ROOT
from season_sim.common.timebase import (
    align_race_time,
    build_lap_start_times,
    build_lap_time_offsets,
    classification_metrics,
    windows_to_second_labels,
)


def load_laptimes(event: str, session: str = "Race") -> pd.DataFrame:
    dataset = ds.dataset(str(LAPTIMES_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["event", "session", "driver", "lap", "time"], filter=filt)
    return table.to_pandas()


def iter_telemetry_batches(event: str, session: str = "Race"):
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["driver", "lap", "time", "speed"], filter=filt)
    for batch in scanner.to_batches():
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["driver", "lap", "time", "speed"])
        if not df.empty:
            yield df


def compute_lap_offsets(event: str, session: str = "Race") -> Dict:
    offsets = {}
    for df in iter_telemetry_batches(event, session):
        part = build_lap_time_offsets(df)
        for key, val in part.items():
            if key not in offsets or val < offsets[key]:
                offsets[key] = val
    return offsets


def infer_windows(event: str, session: str = "Race") -> Dict:
    laptimes = load_laptimes(event, session)
    lap_start = build_lap_start_times(laptimes)
    lap_offsets = compute_lap_offsets(event, session)

    bins: Dict[float, List[float]] = {}
    for df in iter_telemetry_batches(event, session):
        df = df.copy()
        df["race_time"] = align_race_time(df, lap_start, lap_offsets)
        df = df.dropna(subset=["race_time", "speed"])
        if df.empty:
            continue
        df["time_bin"] = (df["race_time"] * 2.0).round() / 2.0
        for t, grp in df.groupby("time_bin"):
            bins.setdefault(float(t), []).extend(pd.to_numeric(grp["speed"], errors="coerce").dropna().tolist())

    if not bins:
        return {"windows": [], "speed_bins": 0}

    all_speeds = [s for speeds in bins.values() for s in speeds]
    global_median = float(np.median(all_speeds)) if all_speeds else 0.0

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

    windows = []
    current = None
    for t, _, _, state in records:
        if state == "GREEN":
            if current is not None:
                windows.append(current)
                current = None
            continue
        if current is None:
            current = {"state": state, "start": float(t), "end": float(t)}
        elif current["state"] == state:
            current["end"] = float(t)
        else:
            windows.append(current)
            current = {"state": state, "start": float(t), "end": float(t)}
    if current is not None:
        windows.append(current)

    windows = [w for w in windows if (w["end"] - w["start"]) >= 10.0]
    return {"windows": windows, "speed_bins": len(records)}


def load_truth_windows(event: str, session: str = "Race") -> List[dict]:
    if not DEMO_RACE_CONTROL_TRUTH_PATH.exists():
        return []
    table = pq.read_table(DEMO_RACE_CONTROL_TRUTH_PATH)
    df = table.to_pandas()
    filt = (df["event"] == event) & (df["session"] == session)
    rows = df[filt].copy()
    if rows.empty:
        return []
    out = []
    for row in rows.itertuples(index=False):
        out.append({"state": str(row.state).upper(), "start": float(row.start_s), "end": float(row.end_s)})
    return out


def race_duration_seconds(laptimes: pd.DataFrame) -> int:
    df = laptimes.copy()
    df["time"] = pd.to_numeric(df.get("time"), errors="coerce")
    agg = df.groupby("driver")["time"].sum().dropna()
    agg = agg[agg > 1.0]
    if agg.empty:
        return 0
    return int(np.ceil(float(agg.min())))


def evaluate_windows(event: str, inferred_windows: List[dict], session: str = "Race") -> dict:
    truth_windows = load_truth_windows(event, session)
    if not truth_windows:
        return {"available": False}

    laptimes = load_laptimes(event, session)
    horizon = race_duration_seconds(laptimes)
    if horizon <= 0:
        return {"available": False}

    truth_labels = windows_to_second_labels(truth_windows, horizon)
    pred_labels = windows_to_second_labels(inferred_windows, horizon)
    metrics = classification_metrics(truth_labels, pred_labels)
    return {
        "available": True,
        "truth_windows": truth_windows,
        "metrics": metrics,
    }


def list_race_events() -> Sequence[str]:
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    table = dataset.to_table(columns=["event", "session"])
    df = table.to_pandas().drop_duplicates()
    return sorted(df[df["session"] == "Race"]["event"].astype(str).tolist())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infer SC/VSC windows from race telemetry")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing windows outputs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events = requested or list_race_events()

    SC_VSC_ROOT.mkdir(parents=True, exist_ok=True)
    report: Dict[str, List] = {"created": [], "skipped": [], "errors": [], "metrics": {}}

    for event in events:
        out_path = SC_VSC_ROOT / f"{event}__Race.json"
        if out_path.exists() and not args.overwrite:
            report["skipped"].append(event)
            continue

        try:
            inferred = infer_windows(event, "Race")
            evaluation = evaluate_windows(event, inferred_windows=inferred["windows"], session="Race")
            payload = {
                "event": event,
                "session": "Race",
                "windows": inferred["windows"],
                "speed_bins": inferred["speed_bins"],
                "truth_evaluation": evaluation,
            }
            with out_path.open("w") as f:
                json.dump(payload, f, indent=2)
            report["created"].append(event)
            if evaluation.get("available"):
                report["metrics"][event] = evaluation["metrics"]
        except Exception as exc:  # pylint: disable=broad-except
            report["errors"].append({"event": event, "error": str(exc)})

    if report["metrics"]:
        accuracies = [m["accuracy"] for m in report["metrics"].values()]
        macro_f1s = [m["macro_f1"] for m in report["metrics"].values()]
        report["aggregate"] = {
            "mean_accuracy": float(np.mean(accuracies)),
            "mean_macro_f1": float(np.mean(macro_f1s)),
        }

    report_path = SC_VSC_ROOT / "sc_vsc_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
