import json
from pathlib import Path

from flask import Flask, jsonify, send_from_directory, request
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
DATA_DIR = ROOT_DIR / "season_sim" / "data" / "cache"
RECON_DIR = DATA_DIR / "reconstruction"
TRACK_DIR = DATA_DIR / "track_reference"
FRAMES_DIR = DATA_DIR / "race_frames"

app = Flask(__name__, static_folder=str(BASE_DIR / "static"), static_url_path="")


def list_events():
    events = sorted([p.name.split("__", 1)[0] for p in RECON_DIR.glob("*__Race_order.parquet")])
    return events


@app.get("/api/events")
def api_events():
    return jsonify({"events": list_events()})


@app.get("/api/race")
def api_race():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    path = RECON_DIR / f"{event}__Race_order.parquet"
    if not path.exists():
        return jsonify({"error": "event not found"}), 404

    df = pd.read_parquet(path)
    stride = int(request.args.get("stride", "1"))
    if stride > 1:
        bins = df["time_bin"].sort_values().unique()[::stride]
        df = df[df["time_bin"].isin(bins)]

    records = df.to_dict(orient="records")
    return jsonify({"event": event, "session": "Race", "records": records})


@app.get("/api/track")
def api_track():
    event = request.args.get("event")
    if not event:
        return jsonify({"error": "event required"}), 400
    path = TRACK_DIR / f"{event}__Race.json"
    if not path.exists():
        return jsonify({"error": "track not found"}), 404
    with path.open() as f:
        data = json.load(f)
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
