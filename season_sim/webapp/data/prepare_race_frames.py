import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_name, canonical_event_slug
from season_sim.common.paths import LAPTIMES_ROOT, RACE_FRAMES_ROOT, RECONSTRUCTION_ROOT, SOURCE_ROOT, TRACK_REFERENCE_ROOT
from season_sim.webapp.colors import team_color


def _track_candidates(event: str) -> List[Tuple[Path, Dict, float]]:
    base = TRACK_REFERENCE_ROOT
    names = []
    for name in (event, event.replace("_", " "), event.replace(" ", "_")):
        if name not in names:
            names.append(name)
    candidates: List[Tuple[Path, Dict, float]] = []
    for name in names:
        path = base / f"{name}__Race.json"
        if not path.exists():
            continue
        with path.open() as f:
            data = json.load(f)
        s_arr = data.get("s") or []
        total_len = float(data.get("total_length") or (s_arr[-1] if s_arr else 0.0))
        candidates.append((path, data, total_len))
    return candidates


def load_track(event: str, recon: pd.DataFrame) -> Tuple[Dict, Path]:
    """Pick the track reference that best matches reconstruction scale."""
    candidates = _track_candidates(event)
    if not candidates:
        raise FileNotFoundError(f"No track reference found for {event}")

    recon_s = pd.to_numeric(recon.get("s"), errors="coerce") if "s" in recon else None
    recon_s_max = float(recon_s.max()) if recon_s is not None and not recon_s.empty else None

    if recon_s_max:
        candidates.sort(key=lambda item: abs(item[2] - recon_s_max))

    path, track, _ = candidates[0]
    return track, path


def load_reconstruction(event: str) -> pd.DataFrame:
    path = RECONSTRUCTION_ROOT / f"{event}__Race_order.parquet"
    return pd.read_parquet(path)


def load_laptimes(event: str) -> pd.DataFrame:
    dataset = ds.dataset(str(LAPTIMES_ROOT), format="parquet", partitioning="hive")
    filt = (ds.field("event") == event) & (ds.field("session") == "Race")
    table = dataset.to_table(columns=["event", "session", "driver", "lap", "time", "compound", "stint", "life", "status"], filter=filt)
    return table.to_pandas()


def load_drivers(event: str) -> List[Dict]:
    drivers_path = SOURCE_ROOT / event / "Race" / "drivers.json"
    if drivers_path.exists():
        with drivers_path.open() as f:
            data = json.load(f)
        return data.get("drivers", [])
    return []


def s_to_xy(s_val: float, s_arr: List[float], ref_points: List[List[float]]) -> Tuple[float, float]:
    """Linear interpolation between track reference points for smooth car movement"""
    s_arr = np.asarray(s_arr)
    ref_points = np.asarray(ref_points)
    
    # Handle wrap-around for circular track
    track_len = s_arr[-1] if len(s_arr) > 0 else 5000
    s_val = s_val % track_len
    
    # Find the two surrounding points for interpolation
    idx = np.searchsorted(s_arr, s_val)
    
    # Handle edge cases
    if idx == 0:
        return float(ref_points[0][0]), float(ref_points[0][1])
    if idx >= len(ref_points):
        return float(ref_points[-1][0]), float(ref_points[-1][1])
    
    # Get the two surrounding points
    s0, s1 = s_arr[idx - 1], s_arr[idx]
    p0, p1 = ref_points[idx - 1], ref_points[idx]
    
    # Linear interpolation factor
    if s1 - s0 > 0:
        t = (s_val - s0) / (s1 - s0)
    else:
        t = 0
    
    # Interpolate X and Y
    x = p0[0] + t * (p1[0] - p0[0])
    y = p0[1] + t * (p1[1] - p0[1])
    
    return float(x), float(y)


def infer_series_direction(times: np.ndarray, s_vals: np.ndarray, laps: np.ndarray) -> int:
    """Infer whether s increases (+1) or decreases (-1) with time for a driver."""
    if len(times) < 5:
        return 1
    for lap in np.unique(laps):
        mask = laps == lap
        if mask.sum() < 5:
            continue
        t = times[mask]
        s = s_vals[mask]
        if len(t) < 5:
            continue
        slope = np.polyfit(t, s, 1)[0]
        if np.isfinite(slope) and abs(slope) > 1e-6:
            return 1 if slope > 0 else -1
    return 1


def infer_event_direction(recon: pd.DataFrame) -> int:
    """Infer global track direction from reconstruction data."""
    directions = []
    for _, grp in recon.groupby("driver"):
        grp = grp.sort_values("time_bin")
        t = pd.to_numeric(grp.get("time_bin"), errors="coerce").to_numpy()
        s = pd.to_numeric(grp.get("s"), errors="coerce").to_numpy()
        laps = pd.to_numeric(grp.get("lap"), errors="coerce").to_numpy()
        if len(t) < 5:
            continue
        dir_sign = infer_series_direction(t, s, laps)
        directions.append(dir_sign)
    if not directions:
        return 1
    return -1 if sum(directions) < 0 else 1


def progress_to_s(progress_val: float, track_len: float, direction: int) -> float:
    s_val = progress_val % track_len if track_len > 0 else 0.0
    if direction < 0:
        s_val = (track_len - s_val) % track_len
    return s_val


def build_progress_series(times: np.ndarray, s_vals: np.ndarray, laps: np.ndarray, track_len: float, direction: int) -> np.ndarray:
    """Build a monotonic progress series, preferring time-based lap interpolation."""
    times = np.asarray(times, dtype=float)
    s_vals = np.asarray(s_vals, dtype=float)
    laps = np.asarray(laps, dtype=float)

    # Normalize s into track range
    if track_len:
        s_vals = np.mod(s_vals, track_len)

    # Align series direction to event direction
    series_dir = infer_series_direction(times, s_vals, laps)
    if series_dir != direction and track_len:
        s_vals = (track_len - s_vals) % track_len

    # Base progress from s
    if direction > 0:
        progress_s = (laps - 1) * track_len + s_vals
    else:
        progress_s = (laps - 1) * track_len + (track_len - s_vals)

    if track_len <= 0 or len(times) == 0:
        return np.maximum.accumulate(progress_s)

    # Time-based per-lap interpolation to avoid flattening from noisy s
    progress = progress_s.copy()
    for lap_val in np.unique(laps):
        mask = laps == lap_val
        if mask.sum() < 2:
            continue
        t_lap = times[mask]
        t0 = float(np.min(t_lap))
        t1 = float(np.max(t_lap))
        dur = t1 - t0
        if dur <= 1e-6:
            continue
        frac = (t_lap - t0) / dur
        frac = np.clip(frac, 0.0, 1.0)
        progress[mask] = (lap_val - 1) * track_len + frac * track_len

    return np.maximum.accumulate(progress)


def build_driver_maps(
    laptimes: pd.DataFrame,
) -> Tuple[Dict[Tuple[str, int], str], Dict[Tuple[str, int], int], Dict[str, float], Dict[Tuple[str, int], bool], Dict[str, int]]:
    laptimes = laptimes.copy()
    laptimes["lap"] = pd.to_numeric(laptimes.get("lap"), errors="coerce")
    laptimes["time"] = pd.to_numeric(laptimes.get("time"), errors="coerce")
    laptimes = laptimes.dropna(subset=["driver", "lap"])

    compound_map = {}
    stint_map = {}
    mean_lap = {}
    pit_lap_map = {}
    dnf_by_driver: Dict[str, int] = {}
    race_max_lap = int(laptimes["lap"].max()) if not laptimes.empty else 0

    for driver, grp in laptimes.groupby("driver"):
        grp = grp.sort_values("lap")
        times = grp["time"].dropna()
        mean = float(times.mean()) if not times.empty else 0.0
        std = float(times.std()) if len(times) > 1 else 0.0
        spike_thresh = mean + 3.0 * std if std > 0 else mean + 20.0
        driver_max_lap = int(pd.to_numeric(grp["lap"], errors="coerce").dropna().max()) if not grp.empty else 0

        prev_stint = None
        for _, row in grp.iterrows():
            lap = int(row["lap"])
            comp = row.get("compound")
            stint = row.get("stint")
            lap_time = row.get("time")

            compound_map[(driver, lap)] = comp
            if pd.notna(stint):
                stint_map[(driver, lap)] = int(stint)

            # pit detection: stint change or lap time spike
            pit = False
            if pd.notna(stint):
                if prev_stint is not None and int(stint) != int(prev_stint):
                    pit = True
                prev_stint = int(stint)
            if pd.notna(lap_time) and lap_time > spike_thresh:
                pit = True
            if pit:
                pit_lap_map[(driver, lap)] = True

        mean_lap[driver] = mean
        # Heuristic DNF detection: substantially short of winner lap count.
        if race_max_lap > 0 and driver_max_lap < (race_max_lap - 1):
            dnf_by_driver[str(driver)] = int(driver_max_lap)

    return compound_map, stint_map, mean_lap, pit_lap_map, dnf_by_driver


def load_fer_ai_replay(path: Path) -> Dict[str, object]:
    payload = json.loads(path.read_text())
    t = np.asarray(payload.get("t", []), dtype=float)
    s = np.asarray(payload.get("s", []), dtype=float)
    progress = np.asarray(payload.get("progress", []), dtype=float) if payload.get("progress") is not None else np.asarray([], dtype=float)
    lap = np.asarray(payload.get("lap", []), dtype=float)
    state = np.asarray(payload.get("state", []), dtype=object)
    if len(t) == 0 or len(s) == 0 or len(lap) == 0:
        raise ValueError(f"Invalid FER_AI replay file: {path}")

    comp_raw = payload.get("compound_by_lap", {})
    compound_by_lap = {}
    if isinstance(comp_raw, dict):
        for k, v in comp_raw.items():
            try:
                compound_by_lap[int(k)] = str(v)
            except Exception:
                continue

    pit_laps = [int(x) for x in payload.get("pit_laps", [])]
    return {
        "t": t,
        "s": s,
        "progress": progress,
        "lap": lap,
        "state": state,
        "compound_by_lap": compound_by_lap,
        "pit_laps": pit_laps,
        "track_length_m": float(payload.get("track_length_m", 0.0)) if payload.get("track_length_m") is not None else 0.0,
    }


def generate_frames(
    event: str,
    fps: int,
    out_dir: Path,
    fer_ai_replay_path: Optional[Path] = None,
    output_slug: Optional[str] = None,
) -> None:
    event_name = canonical_event_name(event)
    event_slug = canonical_event_slug(event_name)
    if output_slug:
        event_slug = str(output_slug).strip()

    recon = load_reconstruction(event_name)
    track, track_path = load_track(event_name, recon)
    laptimes = load_laptimes(event_name)
    drivers_meta = load_drivers(event_name)

    s_arr = track["s"]
    ref_points = track["ref_points"]
    track_len = float(track.get("total_length", 0.0))

    compound_map, stint_map, mean_lap, pit_lap_map, dnf_by_driver = build_driver_maps(laptimes)

    direction = infer_event_direction(recon)

    # build metadata
    driver_team = {d["driver"]: d.get("team") for d in drivers_meta}
    drivers = sorted(str(d) for d in recon["driver"].unique())
    driver_meta = []
    for d in drivers:
        team = driver_team.get(d, "Unknown")
        driver_meta.append({
            "abbr": d,
            "team": team,
            "color": team_color(team),
        })

    max_lap = int(laptimes["lap"].max()) if not laptimes.empty else int(recon["lap"].max())
    max_time = float(recon["time_bin"].max()) if not recon.empty else 0.0
    frame_times = np.arange(0.0, max_time + 1e-6, 1.0 / fps)

    # precompute per driver series
    series = {}
    
    driver_end_time: Dict[str, float] = {}

    # 1. Existing Drivers
    for d in drivers:
        df = recon[recon["driver"] == d].sort_values("time_bin")
        df = df.dropna(subset=["time_bin", "s", "lap"])
        df = df.drop_duplicates(subset=["time_bin"], keep="last")
        if df.empty:
            continue
        t = pd.to_numeric(df["time_bin"], errors="coerce").to_numpy()
        s = pd.to_numeric(df["s"], errors="coerce").to_numpy()
        lap = pd.to_numeric(df["lap"], errors="coerce").to_numpy()
        state = df["race_state"].to_numpy()

        progress = build_progress_series(t, s, lap, track_len, direction)

        series[d] = {
            "t": t,
            "progress": progress,
            "lap": lap,
            "state": state,
        }
        driver_end_time[d] = float(np.max(t)) if len(t) else 0.0

    # 2. AI Driver Injection
    try:
        if fer_ai_replay_path is not None:
            ai_data = load_fer_ai_replay(fer_ai_replay_path)
        else:
            from season_sim.sim.ai_driver import simulate_race

            # Extract Race History (Time, State) for AI awareness
            states_df = recon[["time_bin", "race_state"]].drop_duplicates().sort_values("time_bin")
            race_history = list(zip(states_df["time_bin"], states_df["race_state"]))
            ai_data = simulate_race(track_len, max_lap, race_history, laptimes, driver_code="FER_AI")

        ai_t = np.asarray(ai_data["t"], dtype=float)
        ai_s = np.asarray(ai_data["s"], dtype=float)
        ai_lap = np.asarray(ai_data["lap"], dtype=float)

        replay_progress = np.asarray(ai_data.get("progress", []), dtype=float)
        replay_track_len = float(ai_data.get("track_length_m", 0.0) or 0.0)
        if replay_progress.size == ai_t.size:
            ai_progress = replay_progress.copy()
            if replay_track_len > 1e-6 and track_len > 1e-6:
                ai_progress = ai_progress * (track_len / replay_track_len)
            ai_progress = np.maximum.accumulate(ai_progress)
        elif fer_ai_replay_path is not None:
            # Legacy replay fallback: build monotonic progress directly from lap/time.
            ai_progress = np.zeros_like(ai_t, dtype=float)
            for lap_val in np.unique(ai_lap):
                mask = ai_lap == lap_val
                if not np.any(mask):
                    continue
                t_lap = ai_t[mask]
                t0 = float(np.min(t_lap))
                t1 = float(np.max(t_lap))
                if t1 <= t0:
                    frac = np.zeros_like(t_lap, dtype=float)
                else:
                    frac = (t_lap - t0) / (t1 - t0)
                    frac = np.clip(frac, 0.0, 1.0)
                ai_progress[mask] = (float(lap_val) - 1.0) * track_len + frac * track_len
            ai_progress = np.maximum.accumulate(ai_progress)
        else:
            ai_progress = build_progress_series(ai_t, ai_s, ai_lap, track_len, direction)

        series["FER_AI"] = {
            "t": ai_t,
            "progress": ai_progress,
            "lap": ai_lap,
            "state": ai_data["state"],
        }
        driver_end_time["FER_AI"] = float(np.max(ai_t)) if len(ai_t) else 0.0

        driver_meta.append({
            "abbr": "FER_AI",
            "team": "Ferrari",
            "color": "#e8002d",
        })

        drivers.append("FER_AI")

        for l, comp in ai_data.get("compound_by_lap", {}).items():
            compound_map[("FER_AI", int(l))] = comp

        for l in range(1, max_lap + 1):
            stint = 1
            for pit_lap in ai_data.get("pit_laps", []):
                if l >= pit_lap:
                    stint += 1
            stint_map[("FER_AI", int(l))] = stint

        for pit_lap in ai_data.get("pit_laps", []):
            pit_lap_map[("FER_AI", int(pit_lap))] = True
            
    except ImportError:
        print("Could not import AIDriver, skipping.")
        pass

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_path = out_dir / f"{event_slug}.jsonl"
    meta_path = out_dir / f"{event_slug}.meta.json"

    with meta_path.open("w") as f:
        json.dump({
            "event": event_slug,
            "session": "Race",
            "fps": fps,
            "total_laps": max_lap,
            "track_length_m": track_len,
            "track_ref": track_path.name,
            "track_direction": direction,
            "drivers": driver_meta,
        }, f, indent=2)

    with frames_path.open("w") as f:
        for t in frame_times:
            drivers_list = []
            race_state = "GREEN"
            for d in drivers:
                sdata = series.get(d)
                if not sdata:
                    continue
                times = sdata["t"]
                if len(times) == 0:
                    continue

                # Interpolate progress distance (monotonic)
                total_dist_val = float(np.interp(t, times, sdata["progress"]))
                s_val = progress_to_s(total_dist_val, track_len, direction)

                # nearest index for discrete fields
                idx = np.searchsorted(times, t, side="right") - 1
                idx = max(0, min(idx, len(times) - 1))
                state = str(sdata["state"][idx])

                # derive lap from progress to stay consistent at high FPS
                if track_len > 0:
                    lap_from_progress = int(total_dist_val // track_len) + 1
                    if lap_from_progress < 1:
                        lap_from_progress = 1
                    if max_lap > 0:
                        lap_from_progress = min(lap_from_progress, max_lap)
                    lap = lap_from_progress
                else:
                    lap = int(sdata["lap"][idx])
                if state != "GREEN":
                    race_state = state

                comp = compound_map.get((d, lap))
                stint = stint_map.get((d, lap))
                in_pit = bool(pit_lap_map.get((d, lap), False))
                out_of_race = False
                if d in dnf_by_driver:
                    end_t = float(driver_end_time.get(d, 0.0))
                    if t > (end_t + 5.0):
                        out_of_race = True

                x, y = s_to_xy(s_val, s_arr, ref_points)
                drivers_list.append({
                    "driver": d,
                    "position": 0,
                    "s": s_val,
                    "x": x,
                    "y": y,
                    "lap": lap,
                    "compound": comp,
                    "stint": stint,
                    "gap_to_leader": 0.0,
                    "gap_ahead": None,
                    "total_distance": total_dist_val,
                    "in_pit": in_pit,
                    "out_of_race": out_of_race,
                })

            # Compute ordering and gaps by total distance
            drivers_list.sort(key=lambda x: x["total_distance"], reverse=True)
            leader_dist = drivers_list[0]["total_distance"] if drivers_list else 0.0

            for i, d in enumerate(drivers_list):
                d["position"] = i + 1
                d["gap_to_leader"] = max(0.0, leader_dist - d["total_distance"])
                if i == 0:
                    d["gap_ahead"] = None
                else:
                    d["gap_ahead"] = max(0.0, drivers_list[i - 1]["total_distance"] - d["total_distance"])
            frame = {
                "t": float(t),
                "lap": int(max(d["lap"] for d in drivers_list)) if drivers_list else 0,
                "race_state": race_state,
                "track_length": track_len,
                "drivers": drivers_list,
            }
            f.write(json.dumps(frame) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", required=True)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--out-dir", default=str(RACE_FRAMES_ROOT))
    parser.add_argument("--fer-ai-replay", default="", help="Optional FER_AI replay JSON from train_fer_ai.py")
    parser.add_argument("--output-slug", default="", help="Optional output event slug; defaults to canonical event slug")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    replay_path = Path(args.fer_ai_replay) if args.fer_ai_replay else None
    generate_frames(
        args.event,
        args.fps,
        out_dir,
        fer_ai_replay_path=replay_path,
        output_slug=args.output_slug or None,
    )


if __name__ == "__main__":
    main()
