from __future__ import annotations

import argparse
import json
import shutil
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
from season_sim.common.paths import PROGRESS_ROOT, TELEMETRY_ROOT, track_reference_path


def load_reference(event: str, session: str) -> Tuple[np.ndarray, np.ndarray]:
    path = track_reference_path(event, session)
    with path.open() as f:
        data = json.load(f)
    ref = np.array(data["ref_points"], dtype=float)
    s = np.array(data["s"], dtype=float)
    return ref, s


def project_points(points: np.ndarray, ref: np.ndarray, s: np.ndarray) -> np.ndarray:
    ref_points = ref[:-1]
    dists = np.linalg.norm(points[:, None, :] - ref_points[None, :, :], axis=2)
    idx = np.argmin(dists, axis=1)
    return s[idx]


def _event_progress_dir(event: str, session: str = "Race") -> Path:
    return PROGRESS_ROOT / f"event={event}" / f"session={session}"


def iter_telemetry_batches(event: str, session: str = "Race"):
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    scanner = dataset.scanner(columns=["event", "session", "driver", "lap", "time", "x", "y", "speed"], filter=filt)
    for batch in scanner.to_batches():
        df = pa.Table.from_batches([batch]).to_pandas()
        df = df.dropna(subset=["driver", "lap", "time", "x", "y"])
        if not df.empty:
            yield df


def build_progress_for_event(event: str, session: str = "Race", overwrite: bool = False) -> Dict[str, int]:
    ref, s = load_reference(event, session)
    event_dir = _event_progress_dir(event, session)

    if overwrite and event_dir.exists():
        shutil.rmtree(event_dir)

    file_count = 0
    row_count = 0
    counters: Dict[str, int] = {}

    for batch in iter_telemetry_batches(event, session):
        pts = batch[["x", "y"]].to_numpy()
        batch["s"] = project_points(pts, ref, s)

        for driver, grp in batch.groupby("driver"):
            part_dir = event_dir / f"driver={driver}"
            part_dir.mkdir(parents=True, exist_ok=True)
            idx = counters.get(str(driver), 0)
            out_file = part_dir / f"progress_{idx:06d}.parquet"
            counters[str(driver)] = idx + 1

            out_df = grp[["event", "session", "driver", "lap", "time", "s", "speed"]].copy()
            table = pa.Table.from_pandas(out_df, preserve_index=False)
            pq.write_table(table, out_file)
            file_count += 1
            row_count += len(out_df)

    return {"files": file_count, "rows": row_count}


def list_events_from_telemetry() -> Sequence[str]:
    dataset = ds.dataset(str(TELEMETRY_ROOT), format="parquet", partitioning="hive")
    table = dataset.to_table(columns=["event", "session"])
    df = table.to_pandas().drop_duplicates()
    return sorted(df[df["session"] == "Race"]["event"].astype(str).tolist())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Project telemetry positions to track progress (s)")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing event progress outputs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events = requested or list_events_from_telemetry()

    PROGRESS_ROOT.mkdir(parents=True, exist_ok=True)
    report = {"created": [], "skipped": [], "errors": []}

    for event in events:
        try:
            event_dir = _event_progress_dir(event)
            if event_dir.exists() and not args.overwrite:
                report["skipped"].append(event)
                continue
            stats = build_progress_for_event(event=event, overwrite=args.overwrite)
            report["created"].append({"event": event, **stats})
        except Exception as exc:  # pylint: disable=broad-except
            report["errors"].append({"event": event, "error": str(exc)})

    report_path = PROGRESS_ROOT.parent / "progress_report.json"
    with report_path.open("w") as f:
        json.dump(report, f, indent=2)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
