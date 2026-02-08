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
    x["total_distance"] = pd.to_numeric(x.get("total_distance"), errors="coerce")
    x["position"] = pd.to_numeric(x.get("position"), errors="coerce")
    x = x.dropna(subset=["driver", "lap", "time_bin", "total_distance", "position"]).sort_values(["driver", "time_bin"])
    x["lap"] = x["lap"].astype(int)
    return x[["driver", "lap", "time_bin", "total_distance", "position"]]


def compute_gap_samples(laptimes: pd.DataFrame, order: pd.DataFrame) -> pd.DataFrame:
    truth = _lap_boundary_truth(laptimes)
    rec = _lap_boundary_reconstruction(order)

    if truth.empty or rec.empty:
        return pd.DataFrame()

    max_lap = int(min(truth["lap"].max(), rec["lap"].max()))
    rows: List[pd.DataFrame] = []
    for lap in range(1, max_lap + 1):
        truth_lap = truth[truth["lap"] == lap][["driver", "cum_time"]].copy().rename(columns={"cum_time": "truth_time_s"})
        if truth_lap.empty:
            continue
        leader_t = truth_lap["truth_time_s"].min()
        truth_lap["gap_truth_s"] = truth_lap["truth_time_s"] - leader_t

        rec_lap_all = rec[rec["lap"] >= lap]
        if rec_lap_all.empty:
            continue
        idx = rec_lap_all.groupby("driver")["time_bin"].idxmin()
        rec_lap = rec_lap_all.loc[idx, ["driver", "time_bin", "lap", "position", "total_distance"]].copy()
        rec_lap = rec_lap.rename(
            columns={
                "time_bin": "pred_time_s",
                "lap": "pred_lap",
                "position": "pred_position",
                "total_distance": "pred_total_distance",
            }
        )
        if rec_lap.empty:
            continue
        leader_r = rec_lap["pred_time_s"].min()
        rec_lap["gap_pred_s"] = rec_lap["pred_time_s"] - leader_r

        merged = truth_lap.merge(rec_lap, on="driver", how="inner")
        if merged.empty:
            continue
        merged["lap"] = int(lap)
        merged["abs_error_s"] = (merged["gap_pred_s"] - merged["gap_truth_s"]).abs()
        rows.append(merged)

    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def summarize_gap_errors(samples: pd.DataFrame) -> Dict:
    if samples.empty:
        return {
            "median_gap_error_s": None,
            "mean_gap_error_s": None,
            "gap_ade_s": None,
            "gap_fde_s": None,
            "samples": 0,
        }

    final_idx = samples.groupby("driver")["lap"].idxmax()
    fde_vals = samples.loc[final_idx, "abs_error_s"] if len(final_idx) else pd.Series(dtype=float)
    return {
        "median_gap_error_s": float(samples["abs_error_s"].median()),
        "mean_gap_error_s": float(samples["abs_error_s"].mean()),
        "gap_ade_s": float(samples["abs_error_s"].mean()),
        "gap_fde_s": float(fde_vals.mean()) if not fde_vals.empty else None,
        "samples": int(len(samples)),
    }


def detect_pit_laps(laptimes: pd.DataFrame) -> Dict[str, List[int]]:
    x = laptimes.copy()
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x["stint"] = pd.to_numeric(x.get("stint"), errors="coerce")
    x = x.dropna(subset=["driver", "lap", "stint"]).sort_values(["driver", "lap"])
    x["lap"] = x["lap"].astype(int)
    x["stint"] = x["stint"].astype(int)

    out: Dict[str, List[int]] = {}
    for driver, grp in x.groupby("driver"):
        prev = grp["stint"].shift(1)
        pit_rows = grp[prev.notna() & (grp["stint"] != prev)]
        out[str(driver)] = pit_rows["lap"].astype(int).tolist()
    return out


def load_sc_vsc_windows(event: str) -> List[Dict]:
    path = SC_VSC_ROOT / f"{event}__Race.json"
    if not path.exists():
        return []
    payload = json.loads(path.read_text())
    return payload.get("windows", [])


def _gap_ahead_snapshot(order: pd.DataFrame) -> pd.DataFrame:
    x = order.copy()
    x["time_bin"] = pd.to_numeric(x.get("time_bin"), errors="coerce")
    x["total_distance"] = pd.to_numeric(x.get("total_distance"), errors="coerce")
    x = x.dropna(subset=["driver", "time_bin", "total_distance"])
    x = x.sort_values(["time_bin", "total_distance"], ascending=[True, False])

    rows = []
    for t, grp in x.groupby("time_bin"):
        g = grp.sort_values("total_distance", ascending=False).reset_index(drop=True)
        ahead = g["total_distance"].shift(1)
        g["gap_ahead_m"] = ahead - g["total_distance"]
        g["gap_ahead_m"] = g["gap_ahead_m"].clip(lower=0.0)
        g.loc[g.index == 0, "gap_ahead_m"] = np.nan
        g["time_bin"] = float(t)
        rows.append(g[["driver", "time_bin", "gap_ahead_m"]])
    if not rows:
        return pd.DataFrame(columns=["driver", "time_bin", "gap_ahead_m"])
    return pd.concat(rows, ignore_index=True)


def annotate_interaction_bins(samples: pd.DataFrame, laptimes: pd.DataFrame, order: pd.DataFrame, sc_windows: List[Dict]) -> pd.DataFrame:
    if samples.empty:
        return samples.copy()

    x = samples.copy()
    x["pit_window_overlap"] = False
    x["sc_vsc_restart"] = False
    x["close_gap_battle"] = False

    pits_by_driver = detect_pit_laps(laptimes)
    lap_counts: Dict[int, int] = {}
    for pit_laps in pits_by_driver.values():
        for lap in pit_laps:
            lap_counts[lap] = lap_counts.get(lap, 0) + 1
    overlap_laps = {lap for lap, count in lap_counts.items() if count >= 2}
    overlap_window_laps = set()
    for lap in overlap_laps:
        overlap_window_laps.update({lap - 1, lap, lap + 1})
    x["pit_window_overlap"] = x["lap"].isin(overlap_window_laps)

    restart_ends = [float(w.get("end", -1.0)) for w in sc_windows if str(w.get("state", "")).upper() in {"SC", "VSC"}]
    if restart_ends:
        x["sc_vsc_restart"] = x["pred_time_s"].apply(lambda t: any(end <= float(t) <= (end + 30.0) for end in restart_ends))

    close = _gap_ahead_snapshot(order)
    if not close.empty:
        x = x.merge(close, left_on=["driver", "pred_time_s"], right_on=["driver", "time_bin"], how="left")
        x["close_gap_battle"] = pd.to_numeric(x["gap_ahead_m"], errors="coerce").fillna(np.inf) <= 45.0
        x = x.drop(columns=["time_bin"], errors="ignore")
    else:
        x["gap_ahead_m"] = np.nan

    return x


def interaction_bin_metrics(samples: pd.DataFrame) -> Dict:
    bins = {
        "pit_window_overlap": "pit_window_overlap",
        "sc_vsc_restart": "sc_vsc_restart",
        "close_gap_battle": "close_gap_battle",
    }
    out: Dict[str, Dict] = {}
    for name, col in bins.items():
        if col not in samples.columns:
            out[name] = {"samples": 0, "median_gap_error_s": None, "gap_ade_s": None, "gap_fde_s": None}
            continue
        subset = samples[samples[col].fillna(False)]
        summary = summarize_gap_errors(subset)
        out[name] = {
            "samples": summary["samples"],
            "median_gap_error_s": summary["median_gap_error_s"],
            "gap_ade_s": summary["gap_ade_s"],
            "gap_fde_s": summary["gap_fde_s"],
        }
    return out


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
    sc_windows = load_sc_vsc_windows(event)

    lap_order = compute_finish_order_from_laptimes(laptimes)
    rec_order = compute_finish_order_from_reconstruction(rec)
    gap_samples = compute_gap_samples(laptimes, rec)
    gap_samples = annotate_interaction_bins(gap_samples, laptimes, rec, sc_windows)

    out: Dict = {}
    out.update(finish_order_metrics(lap_order, rec_order))
    out.update(summarize_gap_errors(gap_samples))
    out["interaction_bins"] = interaction_bin_metrics(gap_samples)
    out.update(load_sc_vsc_metrics(event))
    return out


def write_markdown_report(path: Path, report: Dict) -> None:
    lines = [
        "# Mini-Season Validation Report",
        "",
        "## Aggregate",
        f"- finish_order_accuracy: {report['aggregate'].get('finish_order_accuracy')}",
        f"- median_gap_error_s: {report['aggregate'].get('median_gap_error_s')}",
        f"- gap_ade_s: {report['aggregate'].get('gap_ade_s')}",
        f"- gap_fde_s: {report['aggregate'].get('gap_fde_s')}",
        f"- sc_vsc_detection_accuracy: {report['aggregate'].get('sc_vsc_detection_accuracy')}",
        f"- sc_vsc_macro_f1: {report['aggregate'].get('sc_vsc_macro_f1')}",
        "",
        "## Events",
    ]

    for event, metrics in report.get("events", {}).items():
        lines.append(f"### {event}")
        lines.append(f"- finish_order_accuracy: {metrics.get('finish_order_accuracy')}")
        lines.append(f"- median_gap_error_s: {metrics.get('median_gap_error_s')}")
        lines.append(f"- gap_ade_s: {metrics.get('gap_ade_s')}")
        lines.append(f"- gap_fde_s: {metrics.get('gap_fde_s')}")
        lines.append(f"- sc_vsc_detection_accuracy: {metrics.get('sc_vsc_detection_accuracy')}")
        lines.append(f"- sc_vsc_macro_f1: {metrics.get('sc_vsc_macro_f1')}")
        bins = metrics.get("interaction_bins", {})
        if bins:
            lines.append("- interaction_bins:")
            for k, v in bins.items():
                lines.append(
                    f"  - {k}: samples={v.get('samples')} median_gap_error_s={v.get('median_gap_error_s')} "
                    f"gap_ade_s={v.get('gap_ade_s')} gap_fde_s={v.get('gap_fde_s')}"
                )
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
        "gap_ade_s": _avg("gap_ade_s"),
        "gap_fde_s": _avg("gap_fde_s"),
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
