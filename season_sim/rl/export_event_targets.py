from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow.dataset as ds

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != SCRIPT_DIR]
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name, canonical_event_slug
from season_sim.common.paths import LAPTIMES_ROOT


def load_event_laptimes(event: str) -> pd.DataFrame:
    dataset = ds.dataset(str(LAPTIMES_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == "Race")
    table = dataset.to_table(
        columns=["event", "session", "driver", "lap", "time", "compound", "stint", "life"],
        filter=filt,
    )
    df = table.to_pandas()
    df["lap"] = pd.to_numeric(df.get("lap"), errors="coerce")
    df["time"] = pd.to_numeric(df.get("time"), errors="coerce")
    df["stint"] = pd.to_numeric(df.get("stint"), errors="coerce")
    df["life"] = pd.to_numeric(df.get("life"), errors="coerce")
    df = df.dropna(subset=["driver", "lap", "time"]).sort_values(["driver", "lap"])
    df["lap"] = df["lap"].astype(int)
    return df


def summarize_driver_targets(df: pd.DataFrame) -> pd.DataFrame:
    out = (
        df.groupby("driver")
        .agg(
            laps=("lap", "max"),
            total_time_s=("time", "sum"),
            mean_lap_s=("time", "mean"),
            best_lap_s=("time", "min"),
            worst_lap_s=("time", "max"),
        )
        .reset_index()
        .sort_values(["laps", "total_time_s"], ascending=[False, True])
    )
    out["target_finish_position"] = range(1, len(out) + 1)
    return out


def write_markdown(md_path: Path, event: str, summary: pd.DataFrame, laps_path: Path, summary_path: Path) -> None:
    lines = [
        f"# Target Report: {event}",
        "",
        f"- detailed laps csv: `{laps_path}`",
        f"- driver summary csv: `{summary_path}`",
        "",
        "## Target Finish Order",
        "",
        "| pos | driver | laps | total_time_s | mean_lap_s | best_lap_s | worst_lap_s |",
        "|---:|:---|---:|---:|---:|---:|---:|",
    ]
    for row in summary.itertuples(index=False):
        lines.append(
            f"| {int(row.target_finish_position)} | {row.driver} | {int(row.laps)} | "
            f"{float(row.total_time_s):.3f} | {float(row.mean_lap_s):.3f} | "
            f"{float(row.best_lap_s):.3f} | {float(row.worst_lap_s):.3f} |"
        )
    md_path.write_text("\n".join(lines))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export lap-by-lap target data for one race event")
    parser.add_argument("--event", required=True, help="Event name or slug")
    parser.add_argument("--out-dir", default="season_sim/rl/out/targets")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    event = canonical_event_name(args.event)
    slug = canonical_event_slug(event)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    laptimes = load_event_laptimes(event)
    if laptimes.empty:
        raise SystemExit(f"No laptimes found for event: {event}")

    summary = summarize_driver_targets(laptimes)

    laps_path = out_dir / f"{slug}_laptimes.csv"
    summary_path = out_dir / f"{slug}_driver_summary.csv"
    md_path = out_dir / f"{slug}_target_report.md"
    meta_path = out_dir / f"{slug}_target_report.json"

    laptimes.to_csv(laps_path, index=False)
    summary.to_csv(summary_path, index=False)
    write_markdown(md_path, event, summary, laps_path, summary_path)
    meta = {
        "event": event,
        "event_slug": slug,
        "drivers": int(summary.shape[0]),
        "laps_rows": int(laptimes.shape[0]),
        "outputs": {
            "laptimes_csv": str(laps_path),
            "driver_summary_csv": str(summary_path),
            "report_md": str(md_path),
        },
    }
    meta_path.write_text(json.dumps(meta, indent=2))

    print(f"Wrote {laps_path}")
    print(f"Wrote {summary_path}")
    print(f"Wrote {md_path}")
    print(f"Wrote {meta_path}")


if __name__ == "__main__":
    main()

