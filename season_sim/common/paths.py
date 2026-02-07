from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SEASON_SIM_ROOT = REPO_ROOT / "season_sim"
DATA_ROOT = SEASON_SIM_ROOT / "data"

SOURCE_ROOT = DATA_ROOT / "source" / "tracinginsights-2025"
PARQUET_ROOT = DATA_ROOT / "parquet"
LAPTIMES_ROOT = PARQUET_ROOT / "laptimes"
TELEMETRY_ROOT = PARQUET_ROOT / "telemetry"

CACHE_ROOT = DATA_ROOT / "cache"
TRACK_REFERENCE_ROOT = CACHE_ROOT / "track_reference"
PROGRESS_ROOT = CACHE_ROOT / "progress"
SC_VSC_ROOT = CACHE_ROOT / "sc_vsc"
RECONSTRUCTION_ROOT = CACHE_ROOT / "reconstruction"
RACE_FRAMES_ROOT = CACHE_ROOT / "race_frames"
FASTF1_CACHE_ROOT = CACHE_ROOT / ".fastf1-cache"

DEMO_DATA_ROOT = SEASON_SIM_ROOT / "demo_data" / "mini_season"
DEMO_LAPTIMES_PATH = DEMO_DATA_ROOT / "laptimes.parquet"
DEMO_TELEMETRY_PATH = DEMO_DATA_ROOT / "telemetry_2hz.parquet"
DEMO_RACE_CONTROL_TRUTH_PATH = DEMO_DATA_ROOT / "race_control_truth.parquet"

RL_OUT_ROOT = SEASON_SIM_ROOT / "rl" / "out"


def ensure_runtime_dirs() -> None:
    for path in (
        PARQUET_ROOT,
        LAPTIMES_ROOT,
        TELEMETRY_ROOT,
        CACHE_ROOT,
        TRACK_REFERENCE_ROOT,
        PROGRESS_ROOT,
        SC_VSC_ROOT,
        RECONSTRUCTION_ROOT,
        RACE_FRAMES_ROOT,
        RL_OUT_ROOT,
    ):
        path.mkdir(parents=True, exist_ok=True)


def reconstruction_path(event_name: str, session: str = "Race") -> Path:
    return RECONSTRUCTION_ROOT / f"{event_name}__{session}_order.parquet"


def sc_vsc_windows_path(event_name: str, session: str = "Race") -> Path:
    return SC_VSC_ROOT / f"{event_name}__{session}.json"


def track_reference_path(event_name: str, session: str = "Race") -> Path:
    return TRACK_REFERENCE_ROOT / f"{event_name}__{session}.json"
