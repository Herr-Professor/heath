import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Flask, jsonify, request, send_from_directory

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import canonical_event_slug, sort_event_slugs_for_viewer
from season_sim.common.paths import RL_OUT_ROOT

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
DATA_DIR = ROOT_DIR / "season_sim" / "data" / "cache"
RECON_DIR = DATA_DIR / "reconstruction"
TRACK_DIR = DATA_DIR / "track_reference"
FRAMES_DIR = DATA_DIR / "race_frames"
FER_AI_DIR = RL_OUT_ROOT / "fer_ai"

app = Flask(__name__, static_folder=str(BASE_DIR / "static"), static_url_path="")


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open() as f:
        payload = json.load(f)
    return payload if isinstance(payload, dict) else {}


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def list_events():
    events = [p.stem for p in FRAMES_DIR.glob("*.jsonl")]
    events = sort_event_slugs_for_viewer(events)
    return events


def _resolve_fer_ai_run_dir(run_id: str) -> Optional[Path]:
    run_id = str(run_id or "").strip()
    if not run_id or Path(run_id).name != run_id:
        return None
    root = FER_AI_DIR.resolve()
    candidate = (root / run_id).resolve()
    if root not in candidate.parents or not candidate.is_dir():
        return None
    return candidate


def _round_dir(run_dir: Path, round_idx: int) -> Path:
    return run_dir / f"training_{int(round_idx):03d}"


def _episode_indices(round_dir: Path, prefix: str) -> List[int]:
    out: List[int] = []
    for path in sorted(round_dir.glob(prefix)):
        stem = path.stem
        try:
            out.append(int(stem.rsplit("_", 1)[-1]))
        except ValueError:
            continue
    return out


def _decode_action(action_idx: int) -> Dict[str, Any]:
    if action_idx < 0:
        return {"index": action_idx}

    compounds = ["SOFT", "MEDIUM", "HARD"]
    pace_deltas = (-0.7, 0.0, 0.7)
    pace_labels = {0: "push", 1: "neutral", 2: "manage"}

    pace_idx = action_idx // 6
    rem = action_idx % 6
    pit_flag = rem // 3
    compound_idx = rem % 3

    return {
        "index": int(action_idx),
        "pace_idx": int(pace_idx),
        "pace_delta_s": float(pace_deltas[pace_idx]) if 0 <= pace_idx < len(pace_deltas) else None,
        "pace_label": pace_labels.get(pace_idx, "unknown"),
        "pit": bool(pit_flag),
        "compound_idx": int(compound_idx),
        "compound_target": compounds[compound_idx] if 0 <= compound_idx < len(compounds) else "UNKNOWN",
    }


def _load_run_manifest(run_dir: Path) -> Dict[str, Any]:
    path = run_dir / "training_manifest.json"
    return _read_json(path) if path.exists() else {}


def _load_run_training_rows(run_dir: Path) -> List[Dict[str, Any]]:
    path = run_dir / "training_log.jsonl"
    return _read_jsonl(path)


def _build_fer_ai_run_summary(run_dir: Path) -> Dict[str, Any]:
    manifest = _load_run_manifest(run_dir)
    rows = _load_run_training_rows(run_dir)
    best_round = manifest.get("best_round")
    best_row = next((row for row in rows if row.get("round") == best_round), None)
    latest_row = rows[-1] if rows else None

    return {
        "id": run_dir.name,
        "event": manifest.get("event"),
        "event_slug": manifest.get("event_slug"),
        "seed": manifest.get("seed"),
        "rounds": int(manifest.get("rounds") or len(rows) or len(list(run_dir.glob("training_*")))),
        "best_round": best_round,
        "best_row": best_row,
        "latest_row": latest_row,
    }


def list_fer_ai_runs() -> List[Dict[str, Any]]:
    if not FER_AI_DIR.exists():
        return []
    runs = [_build_fer_ai_run_summary(run_dir) for run_dir in sorted(FER_AI_DIR.iterdir()) if run_dir.is_dir()]
    runs.sort(key=lambda item: (str(item.get("event") or ""), int(item.get("seed") or 0), item["id"]), reverse=True)
    return runs


def _build_run_payload(run_dir: Path) -> Dict[str, Any]:
    manifest = _load_run_manifest(run_dir)
    rows = _load_run_training_rows(run_dir)
    best_round = manifest.get("best_round")

    rounds: List[Dict[str, Any]] = []
    for row in rows:
        round_idx = int(row.get("round", -1))
        run_round_dir = _round_dir(run_dir, round_idx)
        episode_count = len(_episode_indices(run_round_dir, "lap_trace_episode_*.jsonl"))
        replay_count = len(_episode_indices(run_round_dir, "fer_ai_replay_episode_*.json"))
        rounds.append(
            {
                "round": round_idx,
                "epsilon": row.get("epsilon"),
                "mean_position": row.get("mean_position"),
                "mean_points": row.get("mean_points"),
                "mean_reward": row.get("mean_reward"),
                "mean_total_time_s": row.get("mean_total_time_s"),
                "episode_count": episode_count,
                "replay_count": replay_count,
                "is_best": round_idx == best_round,
            }
        )

    return {
        "summary": _build_fer_ai_run_summary(run_dir),
        "manifest": manifest,
        "rounds": rounds,
    }


def _build_round_payload(run_dir: Path, round_idx: int) -> Optional[Dict[str, Any]]:
    run_round_dir = _round_dir(run_dir, round_idx)
    if not run_round_dir.exists():
        return None

    results = _read_json(run_round_dir / "results.json") if (run_round_dir / "results.json").exists() else {}
    dataset_meta = _read_json(run_round_dir / "dataset_meta.json") if (run_round_dir / "dataset_meta.json").exists() else {}
    train_iterations = _read_jsonl(run_round_dir / "train_log.jsonl")
    evaluation = results.get("evaluation") if isinstance(results.get("evaluation"), dict) else {}
    aggregate = evaluation.get("aggregate") if isinstance(evaluation.get("aggregate"), dict) else {}

    return {
        "run": run_dir.name,
        "round": int(round_idx),
        "summary": {
            "event": results.get("event"),
            "event_slug": results.get("event_slug"),
            "epsilon": results.get("epsilon"),
            "mean_position": aggregate.get("mean_position"),
            "mean_points": aggregate.get("mean_points"),
            "mean_reward": aggregate.get("mean_reward"),
            "mean_total_time_s": aggregate.get("mean_total_time_s"),
            "fqi_iters": results.get("fqi_iters"),
            "gamma": results.get("gamma"),
            "bins": results.get("bins"),
            "transitions": dataset_meta.get("transitions"),
            "episodes_per_round": dataset_meta.get("episodes_per_round"),
        },
        "evaluation_episodes": evaluation.get("episodes", []),
        "train_iterations": train_iterations,
        "available_episodes": _episode_indices(run_round_dir, "lap_trace_episode_*.jsonl"),
        "artifacts": results.get("artifacts", {}),
    }


def _build_episode_payload(run_dir: Path, round_idx: int, episode_idx: int) -> Optional[Dict[str, Any]]:
    run_round_dir = _round_dir(run_dir, round_idx)
    if not run_round_dir.exists():
        return None

    lap_trace_path = run_round_dir / f"lap_trace_episode_{episode_idx:02d}.jsonl"
    if not lap_trace_path.exists():
        return None

    lap_trace = _read_jsonl(lap_trace_path)
    if not lap_trace:
        return None

    augmented_trace: List[Dict[str, Any]] = []
    pit_count = 0
    lap_time_sum = 0.0
    state_counts: Dict[str, int] = {}
    for row in lap_trace:
        action_idx = int(row.get("action_idx", -1))
        state = str(row.get("race_state", "UNKNOWN"))
        pit_flag = bool(row.get("pit_stop", False))
        if pit_flag:
            pit_count += 1
        lap_time_sum += float(row.get("lap_time_s", 0.0) or 0.0)
        state_counts[state] = state_counts.get(state, 0) + 1
        augmented_trace.append({**row, "action": _decode_action(action_idx)})

    results = _read_json(run_round_dir / "results.json") if (run_round_dir / "results.json").exists() else {}
    evaluation = results.get("evaluation") if isinstance(results.get("evaluation"), dict) else {}
    episode_metrics = None
    for item in evaluation.get("episodes", []):
        if int(item.get("episode", -1)) == int(episode_idx):
            episode_metrics = item
            break

    replay_path = run_round_dir / f"fer_ai_replay_episode_{episode_idx:02d}.json"

    return {
        "run": run_dir.name,
        "round": int(round_idx),
        "episode": int(episode_idx),
        "summary": {
            "total_laps": len(augmented_trace),
            "pit_count": pit_count,
            "avg_lap_time_s": (lap_time_sum / len(augmented_trace)) if augmented_trace else None,
            "final_time_s": augmented_trace[-1].get("cumulative_time_s"),
            "final_compound": augmented_trace[-1].get("compound_after_action"),
            "state_counts": state_counts,
            "episode_metrics": episode_metrics,
            "replay_available": replay_path.exists(),
        },
        "lap_trace": augmented_trace,
    }


def _build_replay_payload(run_dir: Path, round_idx: int, episode_idx: int) -> Optional[Dict[str, Any]]:
    run_round_dir = _round_dir(run_dir, round_idx)
    replay_path = run_round_dir / f"fer_ai_replay_episode_{episode_idx:02d}.json"
    if not replay_path.exists():
        return None

    payload = _read_json(replay_path)
    event = str(payload.get("event") or "")
    return {
        **payload,
        "event_slug": canonical_event_slug(event) if event else "",
        "replay_path": str(replay_path),
    }


def _default_driver_palette() -> List[str]:
    return [
        "#e10600",
        "#00d4ff",
        "#ffd100",
        "#27f4d2",
        "#ff8000",
        "#64c4ff",
        "#52e252",
        "#ff87bc",
        "#b6babd",
        "#6692ff",
        "#f58b4c",
        "#8ee3ef",
        "#ffe26f",
        "#c678dd",
        "#90be6d",
        "#f94144",
        "#577590",
        "#f3722c",
        "#43aa8b",
        "#f9c74f",
    ]


def _load_demo_event_scene(event: str) -> Optional[Dict[str, Any]]:
    try:
        import numpy as np
        import pandas as pd
        import pyarrow.dataset as ds
        from season_sim.common.paths import DEMO_LAPTIMES_PATH, DEMO_TELEMETRY_PATH, SOURCE_ROOT
        from season_sim.common.timebase import align_race_time, build_lap_start_times, build_lap_time_offsets
    except ModuleNotFoundError:
        return None

    event = str(event or "").strip()
    if not event:
        return None

    tele_dataset = ds.dataset(str(DEMO_TELEMETRY_PATH), format="parquet")
    lap_dataset = ds.dataset(str(DEMO_LAPTIMES_PATH), format="parquet")

    tele_table = tele_dataset.to_table(
        columns=["event", "session", "driver", "lap", "time", "x", "y", "speed"],
        filter=(ds.field("event") == event) & (ds.field("session") == "Race"),
    )
    lap_table = lap_dataset.to_table(
        columns=["event", "session", "driver", "lap", "time"],
        filter=(ds.field("event") == event) & (ds.field("session") == "Race"),
    )

    telemetry = tele_table.to_pandas()
    laptimes = lap_table.to_pandas()
    if telemetry.empty or laptimes.empty:
        return None

    telemetry = telemetry.dropna(subset=["driver", "lap", "time", "x", "y", "speed"])
    laptimes = laptimes.dropna(subset=["driver", "lap", "time"])
    if telemetry.empty or laptimes.empty:
        return None

    telemetry["lap"] = pd.to_numeric(telemetry["lap"], errors="coerce").astype("Int64")
    telemetry["time"] = pd.to_numeric(telemetry["time"], errors="coerce")
    telemetry["x"] = pd.to_numeric(telemetry["x"], errors="coerce")
    telemetry["y"] = pd.to_numeric(telemetry["y"], errors="coerce")
    telemetry["speed"] = pd.to_numeric(telemetry["speed"], errors="coerce")
    telemetry = telemetry.dropna(subset=["lap", "time", "x", "y", "speed"])
    telemetry["lap"] = telemetry["lap"].astype(int)

    laptimes["lap"] = pd.to_numeric(laptimes["lap"], errors="coerce").astype("Int64")
    laptimes["time"] = pd.to_numeric(laptimes["time"], errors="coerce")
    laptimes = laptimes.dropna(subset=["lap", "time"])
    laptimes["lap"] = laptimes["lap"].astype(int)

    lap_start = build_lap_start_times(laptimes)
    lap_offsets = build_lap_time_offsets(telemetry)
    telemetry["race_time"] = align_race_time(telemetry, lap_start, lap_offsets)
    telemetry = telemetry.dropna(subset=["race_time"]).sort_values(["driver", "race_time"]).reset_index(drop=True)
    if telemetry.empty:
        return None

    lap_duration_map = {
        (str(driver), int(lap)): float(time)
        for driver, lap, time in laptimes[["driver", "lap", "time"]].itertuples(index=False)
    }

    offset_map = lap_offsets
    telemetry["lap_duration"] = [lap_duration_map.get((str(d), int(l)), np.nan) for d, l in zip(telemetry["driver"], telemetry["lap"])]
    telemetry["lap_offset"] = [offset_map.get((str(d), int(l)), 0.0) for d, l in zip(telemetry["driver"], telemetry["lap"])]
    telemetry["lap_local_s"] = (telemetry["time"] - telemetry["lap_offset"]).clip(lower=0.0)

    ref_counts = telemetry.groupby(["driver", "lap"]).size().reset_index(name="rows")
    if ref_counts.empty:
        return None
    ref_row = ref_counts.sort_values(["rows", "lap"], ascending=[False, False]).iloc[0]
    ref_driver = str(ref_row["driver"])
    ref_lap = int(ref_row["lap"])
    ref = telemetry[(telemetry["driver"] == ref_driver) & (telemetry["lap"] == ref_lap)].sort_values("time")
    if len(ref) < 4:
        return None

    x_vals = ref["x"].to_numpy(dtype=float)
    y_vals = ref["y"].to_numpy(dtype=float)
    dx = np.diff(x_vals)
    dy = np.diff(y_vals)
    cum_units = np.concatenate([[0.0], np.cumsum(np.hypot(dx, dy))])
    integrated_m = float(np.trapezoid(ref["speed"].to_numpy(dtype=float) / 3.6, ref["time"].to_numpy(dtype=float)))
    if not np.isfinite(integrated_m) or integrated_m <= 0.0:
        integrated_m = float(cum_units[-1])
    unit_scale = float(integrated_m / max(cum_units[-1], 1e-6))
    track_s = (cum_units * unit_scale).tolist()
    track = {
        "ref_points": [[float(x), float(y)] for x, y in zip(x_vals.tolist(), y_vals.tolist())],
        "s": [float(v) for v in track_s],
        "total_length": float(track_s[-1]) if track_s else 0.0,
        "source": "demo_telemetry",
    }
    track_length = float(track["total_length"])

    telemetry["lap_fraction"] = np.where(
        telemetry["lap_duration"].to_numpy(dtype=float) > 0.0,
        np.clip(telemetry["lap_local_s"].to_numpy(dtype=float) / telemetry["lap_duration"].to_numpy(dtype=float), 0.0, 1.0),
        0.0,
    )
    telemetry["progress"] = ((telemetry["lap"].to_numpy(dtype=float) - 1.0) + telemetry["lap_fraction"].to_numpy(dtype=float)) * track_length
    telemetry["sample_sec"] = telemetry["race_time"].round().astype(int)
    telemetry = telemetry.groupby(["driver", "sample_sec"], as_index=False).tail(1)

    teams_by_driver: Dict[str, str] = {}
    drivers_path = SOURCE_ROOT / event / "Race" / "drivers.json"
    if drivers_path.exists():
        payload = _read_json(drivers_path)
        for item in payload.get("drivers", []):
            abbr = str(item.get("driver", "")).strip()
            team = str(item.get("team", "")).strip()
            if abbr:
                teams_by_driver[abbr] = team or "Unknown"

    palette = _default_driver_palette()
    field_drivers: List[Dict[str, Any]] = []
    driver_meta: List[Dict[str, Any]] = []
    drivers_sorted = sorted(set(str(driver) for driver in telemetry["driver"].tolist()))
    for index, driver in enumerate(drivers_sorted):
        grp = telemetry[telemetry["driver"] == driver].sort_values("race_time")
        if grp.empty:
            continue
        color = palette[index % len(palette)]
        team = teams_by_driver.get(driver, "Field")
        driver_meta.append({"abbr": driver, "team": team, "color": color})
        field_drivers.append(
            {
                "driver": driver,
                "color": color,
                "team": team,
                "t": grp["race_time"].astype(float).tolist(),
                "x": grp["x"].astype(float).tolist(),
                "y": grp["y"].astype(float).tolist(),
                "lap": grp["lap"].astype(int).tolist(),
                "speed": grp["speed"].astype(float).tolist(),
                "progress": grp["progress"].astype(float).tolist(),
            }
        )

    return {
        "event": event,
        "event_slug": canonical_event_slug(event),
        "track": track,
        "field_drivers": field_drivers,
        "driver_meta": driver_meta,
        "track_length_m": track_length,
        "source": "demo_telemetry",
    }


@app.get("/api/events")
def api_events():
    return jsonify({"events": list_events()})


@app.get("/api/fer_ai/runs")
def api_fer_ai_runs():
    return jsonify({"runs": list_fer_ai_runs()})


@app.get("/api/fer_ai/run")
def api_fer_ai_run():
    run_id = request.args.get("run", "")
    run_dir = _resolve_fer_ai_run_dir(run_id)
    if run_dir is None:
        return jsonify({"error": "FER_AI run not found"}), 404
    return jsonify(_build_run_payload(run_dir))


@app.get("/api/fer_ai/round")
def api_fer_ai_round():
    run_id = request.args.get("run", "")
    round_idx = request.args.get("round")
    if round_idx is None:
        return jsonify({"error": "round required"}), 400
    try:
        round_num = int(round_idx)
    except ValueError:
        return jsonify({"error": "invalid round"}), 400
    run_dir = _resolve_fer_ai_run_dir(run_id)
    if run_dir is None:
        return jsonify({"error": "FER_AI run not found"}), 404
    payload = _build_round_payload(run_dir, round_num)
    if payload is None:
        return jsonify({"error": "FER_AI round not found"}), 404
    return jsonify(payload)


@app.get("/api/fer_ai/episode")
def api_fer_ai_episode():
    run_id = request.args.get("run", "")
    round_idx = request.args.get("round")
    episode_idx = request.args.get("episode")
    if round_idx is None or episode_idx is None:
        return jsonify({"error": "round and episode required"}), 400
    try:
        round_num = int(round_idx)
        episode_num = int(episode_idx)
    except ValueError:
        return jsonify({"error": "invalid round or episode"}), 400
    run_dir = _resolve_fer_ai_run_dir(run_id)
    if run_dir is None:
        return jsonify({"error": "FER_AI run not found"}), 404
    payload = _build_episode_payload(run_dir, round_num, episode_num)
    if payload is None:
        return jsonify({"error": "FER_AI episode not found"}), 404
    return jsonify(payload)


@app.get("/api/fer_ai/replay")
def api_fer_ai_replay():
    run_id = request.args.get("run", "")
    round_idx = request.args.get("round")
    episode_idx = request.args.get("episode")
    if round_idx is None or episode_idx is None:
        return jsonify({"error": "round and episode required"}), 400
    try:
        round_num = int(round_idx)
        episode_num = int(episode_idx)
    except ValueError:
        return jsonify({"error": "invalid round or episode"}), 400
    run_dir = _resolve_fer_ai_run_dir(run_id)
    if run_dir is None:
        return jsonify({"error": "FER_AI run not found"}), 404
    payload = _build_replay_payload(run_dir, round_num, episode_num)
    if payload is None:
        return jsonify({"error": "FER_AI replay not found"}), 404
    return jsonify(payload)


@app.get("/api/fer_ai/fallback_scene")
def api_fer_ai_fallback_scene():
    event = request.args.get("event", "")
    if not event:
        return jsonify({"error": "event required"}), 400
    payload = _load_demo_event_scene(event)
    if payload is None:
        return jsonify({"error": "fallback scene not available"}), 404
    return jsonify(payload)


@app.get("/api/race")
def api_race():
    # Deprecated - use /api/race_frames instead
    return jsonify({"error": "Use /api/race_frames instead"}), 404


def _track_candidates(event: str):
    names = []
    for name in (event, event.replace("_", " "), event.replace(" ", "_")):
        if name not in names:
            names.append(name)
    candidates = []
    for name in names:
        path = TRACK_DIR / f"{name}__Race.json"
        if not path.exists():
            continue
        with path.open() as f:
            data = json.load(f)
        s_arr = data.get("s") or []
        total_len = float(data.get("total_length") or (s_arr[-1] if s_arr else 0.0))
        candidates.append((path, data, total_len))
    return candidates


def _resolve_track(event: str):
    candidates = _track_candidates(event)
    if not candidates:
        return None

    meta_path = FRAMES_DIR / f"{event}.meta.json"
    meta = None
    if meta_path.exists():
        with meta_path.open() as f:
            meta = json.load(f)

    if meta:
        track_ref = meta.get("track_ref")
        if track_ref:
            direct = TRACK_DIR / track_ref
            if direct.exists():
                with direct.open() as f:
                    return json.load(f)

        track_len = meta.get("track_length_m")
        if track_len:
            candidates.sort(key=lambda item: abs(item[2] - float(track_len)))
            return candidates[0][1]

    return candidates[0][1]


@app.get("/api/track")
def api_track():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    data = _resolve_track(event)
    if not data:
        return jsonify({"error": "track not found"}), 404
    return jsonify(data)


@app.get("/api/race_detailed")
def api_race_detailed():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    meta_path = FRAMES_DIR / f"{event}.meta.json"
    if not meta_path.exists():
        return jsonify({"error": "frames not found. Run prepare_race_frames.py"}), 404
    with meta_path.open() as f:
        meta = json.load(f)
    return jsonify(meta)


@app.get("/api/race_frames")
def api_race_frames():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    start = int(request.args.get("start", "0"))
    count = int(request.args.get("count", "200"))
    frames_path = FRAMES_DIR / f"{event}.jsonl"
    if not frames_path.exists():
        return jsonify({"error": "frames not found. Run prepare_race_frames.py"}), 404
    records = []
    with frames_path.open() as f:
        for i, line in enumerate(f):
            if i < start:
                continue
            if i >= start + count:
                break
            records.append(json.loads(line))
    return jsonify({"event": event, "start": start, "count": len(records), "frames": records})


@app.get("/api/drivers")
def api_drivers():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    meta_path = FRAMES_DIR / f"{event}.meta.json"
    if not meta_path.exists():
        return jsonify({"error": "frames not found. Run prepare_race_frames.py"}), 404
    with meta_path.open() as f:
        meta = json.load(f)
    return jsonify({"event": event, "drivers": meta.get("drivers", [])})


@app.get("/")
def index():
    return send_from_directory(BASE_DIR / "static", "index.html")


@app.get("/fer-ai")
def fer_ai_lab():
    return send_from_directory(BASE_DIR / "static", "fer_ai_lab.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
