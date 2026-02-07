import argparse
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _resolve_recon_path(event: str) -> Optional[Path]:
    base = Path("season_sim/data/cache/reconstruction")
    candidates = [
        base / f"{event.replace('_', ' ')}__Race_order.parquet",
        base / f"{event.replace(' ', '_')}__Race_order.parquet",
        base / f"{event}__Race_order.parquet",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _infer_year_from_cache(event: str, cache_dir: Path) -> Optional[int]:
    if not cache_dir.exists():
        return None
    target = event.replace(" ", "_")
    for year_dir in sorted(cache_dir.iterdir(), reverse=True):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for sub in year_dir.iterdir():
            if not sub.is_dir():
                continue
            if target in sub.name:
                return int(year_dir.name)
    return None


def _find_cache_session_dir(event: str, year: int, cache_root: Path, session_code: str) -> Optional[Path]:
    year_dir = cache_root / str(year)
    if not year_dir.exists():
        return None
    target = event.replace(" ", "_")
    for event_dir in year_dir.iterdir():
        if not event_dir.is_dir():
            continue
        if target not in event_dir.name:
            continue
        # Prefer session directory matching session code (e.g., Race)
        for session_dir in event_dir.iterdir():
            if not session_dir.is_dir():
                continue
            if session_code.lower() in session_dir.name.lower():
                return session_dir
        # Fallback to first session directory
        for session_dir in event_dir.iterdir():
            if session_dir.is_dir():
                return session_dir
    return None


def _load_cache_pickle(path: Path) -> Dict:
    with path.open("rb") as f:
        return pickle.load(f)


def _build_track_reference(pos_data: pd.DataFrame, max_points: int = 700) -> Tuple[np.ndarray, np.ndarray]:
    if not {"X", "Y"}.issubset(pos_data.columns):
        raise RuntimeError(f"Position data missing X/Y columns: {pos_data.columns}")

    xy = pos_data[["X", "Y"]].dropna()
    if xy.empty:
        raise RuntimeError("Position data has no valid X/Y rows")

    # Drop duplicate points to stabilize distance calculation
    xy = xy.drop_duplicates()
    pts = xy.to_numpy(dtype=float)

    if len(pts) > max_points:
        idx = np.linspace(0, len(pts) - 1, max_points).astype(int)
        pts = pts[idx]

    dx = np.diff(pts[:, 0])
    dy = np.diff(pts[:, 1])
    ds = np.hypot(dx, dy)
    s = np.concatenate([[0.0], np.cumsum(ds)])

    return pts, s


def _align_recon_to_positions(recon: pd.DataFrame, pos_data: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    recon = recon.dropna(subset=["time_bin", "s"]).copy()
    if recon.empty:
        raise RuntimeError("Reconstruction data has no time_bin/s rows")

    t_recon = pd.to_numeric(recon["time_bin"], errors="coerce").to_numpy(dtype=float)
    s_recon = pd.to_numeric(recon["s"], errors="coerce").to_numpy(dtype=float)

    pos = pos_data.dropna(subset=["Time", "X", "Y"]).copy()
    if pos.empty:
        raise RuntimeError("Position data has no valid Time/X/Y rows")

    t_pos = pos["Time"]
    if hasattr(t_pos.iloc[0], "total_seconds"):
        t_pos = t_pos.dt.total_seconds()
    t_pos = pd.to_numeric(t_pos, errors="coerce").to_numpy(dtype=float)

    # Normalize both timelines to start at zero
    t_pos = t_pos - np.nanmin(t_pos)
    t_recon = t_recon - np.nanmin(t_recon)

    x_pos = pd.to_numeric(pos["X"], errors="coerce").to_numpy(dtype=float)
    y_pos = pd.to_numeric(pos["Y"], errors="coerce").to_numpy(dtype=float)

    # Drop rows with missing time or coordinates
    valid = np.isfinite(t_pos) & np.isfinite(x_pos) & np.isfinite(y_pos)
    t_pos = t_pos[valid]
    x_pos = x_pos[valid]
    y_pos = y_pos[valid]

    if t_pos.size < 2:
        raise RuntimeError("Position data does not have enough valid rows")

    # Interpolate XY at reconstruction times within range
    t_min, t_max = np.min(t_pos), np.max(t_pos)
    mask = (t_recon >= t_min) & (t_recon <= t_max) & np.isfinite(s_recon)
    t_recon = t_recon[mask]
    s_recon = s_recon[mask]
    if t_recon.size < 2:
        raise RuntimeError("No overlapping time range between recon and position data")

    x_interp = np.interp(t_recon, t_pos, x_pos)
    y_interp = np.interp(t_recon, t_pos, y_pos)

    return s_recon, x_interp, y_interp


def build_track_reference(event: str, year: Optional[int], session_code: str, out_dir: Path) -> Path:
    cache_dir = Path("season_sim/data/cache/.fastf1-cache")

    if year is None:
        year = _infer_year_from_cache(event, cache_dir)
    if year is None:
        raise RuntimeError("Year not provided and could not infer from cache")

    session_dir = _find_cache_session_dir(event, year, cache_dir, session_code)
    if session_dir is None:
        raise RuntimeError("Could not locate cached FastF1 session data")

    pos_path = session_dir / "position_data.ff1pkl"
    driver_path = session_dir / "driver_info.ff1pkl"
    if not pos_path.exists() or not driver_path.exists():
        raise RuntimeError("Cached position/driver data not found for session")

    pos_cache = _load_cache_pickle(pos_path)
    driver_cache = _load_cache_pickle(driver_path)
    pos_data_by_num = pos_cache.get("data") or {}
    driver_info = driver_cache.get("data") or {}

    # Map TLA -> driver number key
    tla_to_num = {}
    for num, info in driver_info.items():
        tla = info.get("Tla")
        if tla:
            tla_to_num[str(tla).upper()] = str(num)

    recon_path = _resolve_recon_path(event)
    if recon_path is None:
        raise RuntimeError("Reconstruction file not found for event")

    recon = pd.read_parquet(recon_path, columns=["driver", "time_bin", "s"])
    if recon.empty:
        raise RuntimeError("Reconstruction data is empty")

    # Pick recon driver with most rows that exists in cached position data
    counts = recon["driver"].value_counts()
    chosen_driver = None
    chosen_num = None
    for drv, _ in counts.items():
        num = tla_to_num.get(str(drv).upper())
        if num and num in pos_data_by_num:
            chosen_driver = str(drv).upper()
            chosen_num = num
            break

    if chosen_driver is None:
        raise RuntimeError("No recon driver could be matched to cached position data")

    pos_df = pos_data_by_num.get(chosen_num)
    if pos_df is None or pos_df.empty:
        raise RuntimeError("Position data for chosen driver is empty")

    recon_driver = recon[recon["driver"] == chosen_driver]
    s_recon, x_interp, y_interp = _align_recon_to_positions(recon_driver, pos_df)

    # Aggregate by s to stabilize the reference line
    df = pd.DataFrame({"s": s_recon, "x": x_interp, "y": y_interp})
    df["s"] = pd.to_numeric(df["s"], errors="coerce").round(3)
    df = df.dropna()
    df = df.groupby("s", as_index=False).median()
    df = df.sort_values("s")

    pts = df[["x", "y"]].to_numpy(dtype=float)
    s = df["s"].to_numpy(dtype=float)

    # Ensure increasing s
    if len(s) > 1 and s[0] > s[-1]:
        s = s[::-1]
        pts = pts[::-1]

    total_len = float(s[-1]) if len(s) else 0.0

    out_dir.mkdir(parents=True, exist_ok=True)
    event_name = event.replace("_", " ")
    out_path = out_dir / f"{event_name}__Race.json"
    payload = {
        "event": event,
        "session": "Race",
        "ref_points": pts.tolist(),
        "s": s.tolist(),
        "total_length": total_len,
        "start_s": 0.0,
        "source": {
            "provider": "fastf1-cache",
            "year": year,
            "session": session_code,
            "driver": chosen_driver,
        },
    }
    with out_path.open("w") as f:
        json.dump(payload, f)

    return out_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", required=True)
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--session", default="R")
    parser.add_argument("--out-dir", default="season_sim/data/cache/track_reference")
    args = parser.parse_args()

    out_path = build_track_reference(args.event, args.year, args.session, Path(args.out_dir))
    print(f"Wrote track reference: {out_path}")


if __name__ == "__main__":
    main()
