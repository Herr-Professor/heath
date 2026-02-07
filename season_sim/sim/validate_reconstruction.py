from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import MINI_SEASON_EVENTS, canonical_event_name
from season_sim.common.paths import LAPTIMES_ROOT, RECONSTRUCTION_ROOT, SC_VSC_ROOT, reconstruction_path


def load_laptimes(event: str, session: str = "Race") -> pd.DataFrame:
    dataset = ds.dataset(str(LAPTIMES_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == session)
    table = dataset.to_table(columns=["event", "session", "driver", "lap", "time", "compound", "stint"], filter=filt)
    return table.to_pandas()


def load_reconstructed_order(event: str, session: str = "Race") -> pd.DataFrame:
    path = reconstruction_path(event, session)
    return pd.read_parquet(path)


def compute_finish_order_from_laptimes(laptimes: pd.DataFrame) -> pd.DataFrame:
    x = laptimes.copy()
    x["time"] = pd.to_numeric(x.get("time"), errors="coerce")
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x = x.dropna(subset=["driver", "time", "lap"])

    agg = x.groupby("driver").agg(total_time=("time", "sum"), max_lap=("lap", "max")).reset_index()
    agg = agg.sort_values(["max_lap", "total_time"], ascending=[False, True]).reset_index(drop=True)
    agg["position"] = np.arange(1, len(agg) + 1)
    return agg[["driver", "position", "max_lap", "total_time"]]


def compute_finish_order_from_reconstruction(order: pd.DataFrame) -> pd.DataFrame:
    x = order.copy()
    x["time_bin"] = pd.to_numeric(x.get("time_bin"), errors="coerce")
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x["s"] = pd.to_numeric(x.get("s"), errors="coerce")
    x = x.dropna(subset=["driver", "time_bin", "lap", "s"])

    last = x.sort_values("time_bin").groupby("driver").tail(1)
    last = last.sort_values(["lap", "s"], ascending=[False, False]).reset_index(drop=True)
    last["position"] = np.arange(1, len(last) + 1)
    return last[["driver", "position", "lap", "s", "time_bin"]]


def finish_order_metrics(lap_order: pd.DataFrame, rec_order: pd.DataFrame) -> Dict:
    merged = lap_order.merge(rec_order, on="driver", suffixes=("_lap", "_rec"))
    if merged.empty:
        return {"drivers_compared": 0, "finish_order_accuracy": None, "mae_position": None}

    pos_diff = (merged["position_rec"] - merged["position_lap"]).abs()
    return {
        "drivers_compared": int(len(merged)),
        "finish_order_accuracy": float((merged["position_rec"] == merged["position_lap"]).mean()),
        "mae_position": float(pos_diff.mean()),
    }


def _lap_boundary_truth(laptimes: pd.DataFrame) -> pd.DataFrame:
    x = laptimes.copy()
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x["time"] = pd.to_numeric(x.get("time"), errors="coerce")
    x = x.dropna(subset=["driver", "lap", "time"]).sort_values(["driver", "lap"]) 
    x["lap"] = x["lap"].astype(int)
    x["cum_time"] = x.groupby("driver")["time"].cumsum()
    return x[["driver", "lap", "cum_time"]]


def _lap_boundary_reconstruction(order: pd.DataFrame) -> pd.DataFrame:
    x = order.copy()
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x["time_bin"] = pd.to_numeric(x.get("time_bin"), errors="coerce")
    x = x.dropna(subset=["driver", "lap", "time_bin"]).sort_values(["driver", "time_bin"])
    x["lap"] = x["lap"].astype(int)
    return x[["driver", "lap", "time_bin"]]


def compute_gap_error_seconds(laptimes: pd.DataFrame, order: pd.DataFrame) -> Dict:
    truth = _lap_boundary_truth(laptimes)
    rec = _lap_boundary_reconstruction(order)

    errors: List[float] = []
    if truth.empty or rec.empty:
        return {"median_gap_error_s": None, "mean_gap_error_s": None, "samples": 0}

    max_lap = int(min(truth["lap"].max(), rec["lap"].max()))
    for lap in range(1, max_lap + 1):
        truth_lap = truth[truth["lap"] == lap][["driver", "cum_time"]].copy()
        if truth_lap.empty:
            continue
        leader_t = truth_lap["cum_time"].min()
        truth_lap["gap_truth"] = truth_lap["cum_time"] - leader_t

        rec_lap = rec[rec["lap"] >= lap].groupby("driver", as_index=False)["time_bin"].min()
        if rec_lap.empty:
            continue
        leader_r = rec_lap["time_bin"].min()
        rec_lap["gap_pred"] = rec_lap["time_bin"] - leader_r

        merged = truth_lap.merge(rec_lap, on="driver", how="inner")
        if merged.empty:
            continue
        errors.extend((merged["gap_pred"] - merged["gap_truth"]).abs().tolist())

    if not errors:
        return {"median_gap_error_s": None, "mean_gap_error_s": None, "samples": 0}
    return {
        "median_gap_error_s": float(np.median(errors)),
        "mean_gap_error_s": float(np.mean(errors)),
        "samples": int(len(errors)),
    }


def load_sc_vsc_metrics(event: str) -> Dict:
    path = SC_VSC_ROOT / f"{event}__Race.json"
    if not path.exists():
        return {"sc_vsc_detection_accuracy": None, "sc_vsc_macro_f1": None}
    payload = json.loads(path.read_text())
    eval_data = payload.get("truth_evaluation", {})
    if not eval_data.get("available"):
        return {"sc_vsc_detection_accuracy": None, "sc_vsc_macro_f1": None}
    metrics = eval_data.get("metrics", {})
    return {
        "sc_vsc_detection_accuracy": metrics.get("accuracy"),
        "sc_vsc_macro_f1": metrics.get("macro_f1"),
    }


def validate_event(event: str) -> Dict:
    laptimes = load_laptimes(event)
    rec = load_reconstructed_order(event)

    lap_order = compute_finish_order_from_laptimes(laptimes)
    rec_order = compute_finish_order_from_reconstruction(rec)

    out: Dict = {}
    out.update(finish_order_metrics(lap_order, rec_order))
    out.update(compute_gap_error_seconds(laptimes, rec))
    out.update(load_sc_vsc_metrics(event))
    return out


def write_markdown_report(path: Path, report: Dict) -> None:
    lines = [
        "# Mini-Season Validation Report",
        "",
        "## Aggregate",
        f"- finish_order_accuracy: {report['aggregate'].get('finish_order_accuracy')}",
        f"- median_gap_error_s: {report['aggregate'].get('median_gap_error_s')}",
        f"- sc_vsc_detection_accuracy: {report['aggregate'].get('sc_vsc_detection_accuracy')}",
        f"- sc_vsc_macro_f1: {report['aggregate'].get('sc_vsc_macro_f1')}",
        "",
        "## Events",
    ]

    for event, metrics in report.get("events", {}).items():
        lines.append(f"### {event}")
        lines.append(f"- finish_order_accuracy: {metrics.get('finish_order_accuracy')}")
        lines.append(f"- median_gap_error_s: {metrics.get('median_gap_error_s')}")
        lines.append(f"- sc_vsc_detection_accuracy: {metrics.get('sc_vsc_detection_accuracy')}")
        lines.append(f"- sc_vsc_macro_f1: {metrics.get('sc_vsc_macro_f1')}")
        lines.append("")

    path.write_text("\n".join(lines))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate reconstructed race outputs")
    parser.add_argument("--event", action="append", default=[], help="Event name (repeatable)")
    parser.add_argument("--events", nargs="*", default=[], help="Event names")
    parser.add_argument("--mini-season", action="store_true", help="Validate the 3-race mini-season")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    requested = [canonical_event_name(e) for e in [*args.event, *args.events] if e]

    if args.mini_season and not requested:
        events: Sequence[str] = MINI_SEASON_EVENTS
    elif requested:
        events = requested
    else:
        events = sorted(set(p.name.split("__", 1)[0] for p in RECONSTRUCTION_ROOT.glob("*__Race_order.parquet")))

    report: Dict = {"events": {}, "errors": []}
    for event in events:
        try:
            report["events"][event] = validate_event(event)
        except Exception as exc:  # pylint: disable=broad-except
            report["errors"].append({"event": event, "error": str(exc)})

    # Aggregate headline metrics
    def _avg(key: str):
        vals = [m.get(key) for m in report["events"].values() if m.get(key) is not None]
        return float(np.mean(vals)) if vals else None

    def _median(key: str):
        vals = [m.get(key) for m in report["events"].values() if m.get(key) is not None]
        return float(np.median(vals)) if vals else None

    report["aggregate"] = {
        "finish_order_accuracy": _avg("finish_order_accuracy"),
        "median_gap_error_s": _median("median_gap_error_s"),
        "sc_vsc_detection_accuracy": _avg("sc_vsc_detection_accuracy"),
        "sc_vsc_macro_f1": _avg("sc_vsc_macro_f1"),
    }

    RECONSTRUCTION_ROOT.mkdir(parents=True, exist_ok=True)
    json_path = RECONSTRUCTION_ROOT / "mini_season_validation.json"
    md_path = RECONSTRUCTION_ROOT / "mini_season_validation.md"
    json_path.write_text(json.dumps(report, indent=2))
    write_markdown_report(md_path, report)

    # Keep compatibility with older report location/name.
    legacy_path = RECONSTRUCTION_ROOT / "validation_report.json"
    legacy_path.write_text(json.dumps(report, indent=2))

    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
