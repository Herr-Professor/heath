from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence
from urllib.parse import unquote

import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import MINI_SEASON_EVENTS, canonical_event_name
from season_sim.common.paths import (
    CACHE_ROOT,
    DEMO_LAPTIMES_PATH,
    DEMO_TELEMETRY_PATH,
    DEMO_DATA_ROOT,
    LAPTIMES_ROOT,
    TELEMETRY_ROOT,
    ensure_runtime_dirs,
)


def _partition_matches_event(part_dir: Path, event: str) -> bool:
    if not part_dir.name.startswith("event="):
        return False
    return unquote(part_dir.name.split("=", 1)[1]) == event


def _remove_event_partitions(root: Path, events: Sequence[str]) -> None:
    if not root.exists():
        return
    for child in root.iterdir():
        if child.is_dir() and any(_partition_matches_event(child, e) for e in events):
            shutil.rmtree(child)


def _existing_events(root: Path) -> List[str]:
    if not root.exists():
        return []
    out = []
    for p in root.iterdir():
        if p.is_dir() and p.name.startswith("event="):
            out.append(unquote(p.name.split("=", 1)[1]))
    return sorted(set(out))


def build_parquet(events: Sequence[str], overwrite: bool = False) -> Dict:
    ensure_runtime_dirs()

    if not DEMO_LAPTIMES_PATH.exists() or not DEMO_TELEMETRY_PATH.exists():
        raise FileNotFoundError(
            f"Missing demo parquet source files in {DEMO_DATA_ROOT}. "
            "Expected laptimes.parquet and telemetry_2hz.parquet."
        )

    selected = [canonical_event_name(e) for e in events]

    if overwrite:
        _remove_event_partitions(LAPTIMES_ROOT, selected)
        _remove_event_partitions(TELEMETRY_ROOT, selected)

    existing_lt = set(_existing_events(LAPTIMES_ROOT))
    existing_tel = set(_existing_events(TELEMETRY_ROOT))

    write_events = []
    skipped_events = []
    for event in selected:
        if not overwrite and event in existing_lt and event in existing_tel:
            skipped_events.append(event)
        else:
            write_events.append(event)

    report = {
        "requested_events": selected,
        "created_events": [],
        "skipped_events": skipped_events,
        "errors": [],
    }

    if not write_events:
        return report

    lt_table = pq.read_table(DEMO_LAPTIMES_PATH)
    tel_table = pq.read_table(DEMO_TELEMETRY_PATH)

    lt_mask = pc.is_in(lt_table["event"], value_set=pa.array(write_events, type=pa.string()))
    tel_mask = pc.is_in(tel_table["event"], value_set=pa.array(write_events, type=pa.string()))

    lt_sel = lt_table.filter(lt_mask)
    tel_sel = tel_table.filter(tel_mask)

    if lt_sel.num_rows > 0:
        pq.write_to_dataset(lt_sel, root_path=str(LAPTIMES_ROOT), partition_cols=["event", "session"])
    if tel_sel.num_rows > 0:
        pq.write_to_dataset(tel_sel, root_path=str(TELEMETRY_ROOT), partition_cols=["event", "session", "driver"])

    report["created_events"] = write_events
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build runtime parquet partitions from shipped mini-season source data")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing runtime partitions")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]
    events: Iterable[str] = requested if requested else MINI_SEASON_EVENTS

    report = build_parquet(events=list(events), overwrite=args.overwrite)
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    report_path = CACHE_ROOT / "demo_build_report.json"
    report_path.write_text(json.dumps(report, indent=2))
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
