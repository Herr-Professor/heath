from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Tuple

import numpy as np
import pandas as pd


def build_lap_start_times(laptimes: pd.DataFrame) -> Dict[Tuple[str, int], float]:
    """Map (driver, lap) -> race-relative lap start time in seconds."""
    df = laptimes.copy()
    df["time"] = pd.to_numeric(df.get("time"), errors="coerce")
    df["lap"] = pd.to_numeric(df.get("lap"), errors="coerce")
    df = df.dropna(subset=["driver", "lap", "time"])

    lap_start: Dict[Tuple[str, int], float] = {}
    for driver, grp in df.groupby("driver"):
        grp = grp.sort_values("lap")
        starts = grp["time"].cumsum().shift(fill_value=0.0)
        for lap, start in zip(grp["lap"].astype(int), starts):
            lap_start[(str(driver), int(lap))] = float(start)
    return lap_start


def build_lap_time_offsets(df: pd.DataFrame) -> Dict[Tuple[str, int], float]:
    """Map (driver, lap) -> minimum observed lap-local telemetry time."""
    x = df.copy()
    x["lap"] = pd.to_numeric(x.get("lap"), errors="coerce")
    x["time"] = pd.to_numeric(x.get("time"), errors="coerce")
    x = x.dropna(subset=["driver", "lap", "time"])
    if x.empty:
        return {}

    offsets: Dict[Tuple[str, int], float] = {}
    grouped = x.groupby(["driver", "lap"]) ["time"].min().reset_index()
    for drv, lap, tmin in grouped.itertuples(index=False):
        offsets[(str(drv), int(lap))] = float(tmin)
    return offsets


def align_race_time(
    df: pd.DataFrame,
    lap_start: Dict[Tuple[str, int], float],
    lap_offsets: Dict[Tuple[str, int], float],
) -> pd.Series:
    """Convert lap-local telemetry time into race-relative seconds."""
    out: List[float] = []
    laps = pd.to_numeric(df.get("lap"), errors="coerce")
    times = pd.to_numeric(df.get("time"), errors="coerce")

    for drv, lap, t in zip(df.get("driver"), laps, times):
        if pd.isna(lap) or pd.isna(t):
            out.append(np.nan)
            continue
        key = (str(drv), int(lap))
        start = lap_start.get(key)
        if start is None:
            out.append(np.nan)
            continue
        offset = lap_offsets.get(key, 0.0)
        out.append(float(start + max(0.0, float(t) - float(offset))))
    return pd.Series(out, index=df.index, dtype="float64")


def session_time_to_race_seconds(
    message_time: datetime,
    session_start: datetime,
    gmt_offset: timedelta,
) -> float:
    """Convert FastF1 race control absolute UTC timestamps to race-relative seconds."""
    local_time = message_time + gmt_offset
    return float((local_time - session_start).total_seconds())


def parse_race_control_messages(
    times: Iterable[datetime],
    messages: Iterable[str],
    session_start: datetime,
    gmt_offset: timedelta,
) -> List[dict]:
    """Parse FastF1 race-control messages into SC/VSC windows in race seconds."""
    windows: List[dict] = []
    sc_start = None
    vsc_start = None

    for t, msg in zip(times, messages):
        txt = (msg or "").upper()
        rel_s = session_time_to_race_seconds(t, session_start=session_start, gmt_offset=gmt_offset)

        if "VIRTUAL SAFETY CAR DEPLOYED" in txt:
            vsc_start = rel_s
        elif "VIRTUAL SAFETY CAR ENDING" in txt:
            if vsc_start is not None:
                windows.append({"state": "VSC", "start": float(vsc_start), "end": float(rel_s)})
            vsc_start = None
        elif "SAFETY CAR DEPLOYED" in txt and "VIRTUAL" not in txt:
            sc_start = rel_s
        elif "SAFETY CAR IN THIS LAP" in txt:
            if sc_start is not None:
                windows.append({"state": "SC", "start": float(sc_start), "end": float(rel_s)})
            sc_start = None

    return windows


def windows_to_second_labels(windows: Iterable[dict], horizon_s: int) -> List[str]:
    labels = ["GREEN"] * (horizon_s + 1)
    for window in windows:
        state = str(window.get("state", "GREEN")).upper()
        start = int(max(0, np.floor(float(window.get("start", 0.0)))))
        end = int(max(start, np.ceil(float(window.get("end", start)))))
        end = min(end, horizon_s)
        for t in range(start, end + 1):
            labels[t] = state
    return labels


def classification_metrics(truth: List[str], pred: List[str], classes: Tuple[str, ...] = ("GREEN", "SC", "VSC")) -> dict:
    if len(truth) != len(pred):
        raise ValueError("truth and pred lengths must match")
    n = len(truth)
    accuracy = float(sum(t == p for t, p in zip(truth, pred)) / n) if n else 0.0

    per_class = {}
    f1_values = []
    for c in classes:
        tp = sum(1 for t, p in zip(truth, pred) if t == c and p == c)
        fp = sum(1 for t, p in zip(truth, pred) if t != c and p == c)
        fn = sum(1 for t, p in zip(truth, pred) if t == c and p != c)
        precision = float(tp / (tp + fp)) if (tp + fp) else 0.0
        recall = float(tp / (tp + fn)) if (tp + fn) else 0.0
        f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        per_class[c] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "tp": int(tp),
            "fp": int(fp),
            "fn": int(fn),
        }
        f1_values.append(f1)

    macro_f1 = float(np.mean(f1_values)) if f1_values else 0.0
    return {
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "samples": n,
    }
