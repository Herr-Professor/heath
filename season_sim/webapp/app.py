import json
import sys
from pathlib import Path

from flask import Flask, jsonify, send_from_directory, request
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from season_sim.common.events import sort_event_slugs_for_viewer

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
DATA_DIR = ROOT_DIR / "season_sim" / "data" / "cache"
RECON_DIR = DATA_DIR / "reconstruction"
TRACK_DIR = DATA_DIR / "track_reference"
FRAMES_DIR = DATA_DIR / "race_frames"

app = Flask(__name__, static_folder=str(BASE_DIR / "static"), static_url_path="")


def list_events():
    events = [p.stem for p in FRAMES_DIR.glob("*.jsonl")]
    events = sort_event_slugs_for_viewer(events)
    return events


@app.get("/api/events")
def api_events():
    return jsonify({"events": list_events()})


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


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
