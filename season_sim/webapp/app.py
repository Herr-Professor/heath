import json
from pathlib import Path

from flask import Flask, jsonify, send_from_directory, request
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RECON_DIR = Path("season_sim/data/cache/reconstruction")
TRACK_DIR = Path("season_sim/data/cache/track_reference")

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


@app.get("/")
def index():
    return send_from_directory(BASE_DIR / "static", "index.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
