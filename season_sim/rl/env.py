from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

try:
    from season_sim.common.paths import CACHE_ROOT as DEFAULT_CACHE_ROOT
    from season_sim.common.paths import PARQUET_ROOT as DEFAULT_PARQUET_ROOT
    from season_sim.sim.ai_driver import CompoundModel, fit_pace_model
    from season_sim.rules.fia_2025 import calculate_race_points, validate_tyre_strategy
except ModuleNotFoundError:
    from sim.ai_driver import CompoundModel, fit_pace_model
    from rules.fia_2025 import calculate_race_points, validate_tyre_strategy
    DEFAULT_CACHE_ROOT = Path("season_sim/data/cache")
    DEFAULT_PARQUET_ROOT = Path("season_sim/data/parquet")


@dataclass
class RaceEnvConfig:
    pit_loss: float = 22.0
    illegal_tyre_penalty: float = 25.0
    illegal_pace_penalty: float = 5.0
    noise_std: float = 0.0
    pace_deltas: Tuple[float, float, float] = (-0.7, 0.0, 0.7)
    seed: int = 42


class RaceEnv:
    """Race-level environment with deterministic step/reset interface."""

    observation_fields = (
        "lap_frac",
        "tire_age_norm",
        "gap_leader_s",
        "gap_ahead_s",
        "position",
        "compound_soft",
        "compound_medium",
        "compound_hard",
        "state_green",
        "state_sc",
        "state_vsc",
        "track_length_m",
        "pit_loss_s",
        "soft_base",
        "soft_deg",
        "medium_base",
        "medium_deg",
        "hard_base",
        "hard_deg",
    )

    def __init__(
        self,
        event: str,
        cache_root: str | Path | None = None,
        parquet_root: str | Path | None = None,
        driver_code: str = "FER_AI",
        config: Optional[RaceEnvConfig] = None,
    ):
        self.event = event
        self.cache_root = Path(cache_root) if cache_root is not None else Path(DEFAULT_CACHE_ROOT)
        self.parquet_root = Path(parquet_root) if parquet_root is not None else Path(DEFAULT_PARQUET_ROOT)
        self.driver_code = driver_code
        self.config = config or RaceEnvConfig()
        self.rng = np.random.default_rng(self.config.seed)

        self.laptimes = self._load_laptimes()
        self.track_length = self._load_track_length()
        self.total_laps = int(self.laptimes["lap"].max()) if not self.laptimes.empty else 0
        if self.total_laps == 0:
            raise ValueError(f"No laptimes for event: {self.event}")

        fit_driver = "LEC" if "LEC" in set(self.laptimes["driver"]) else str(self.laptimes["driver"].iloc[0])
        self.compound_models, self.fuel_effect, self.base_pace = fit_pace_model(self.laptimes, driver=fit_driver)
        self.compounds = ["SOFT", "MEDIUM", "HARD"]

        self.race_states = self._load_race_states()
        self.opponent_times = self._compute_opponent_times()
        self.opponent_lap_times = self._compute_opponent_lap_times()

        self.action_map = self._build_action_map()
        self.action_spec = {
            "num_actions": len(self.action_map),
            "pace_levels": list(self.config.pace_deltas),
            "pit_flag": [0, 1],
            "compounds": list(self.compounds),
        }

        self.reset()

    def _load_track_length(self) -> float:
        path = self.cache_root / "track_reference" / f"{self.event}__Race.json"
        try:
            import json

            data = json.loads(path.read_text())
            return float(data.get("total_length", 0.0))
        except Exception:
            return 0.0

    def _load_laptimes(self) -> pd.DataFrame:
        dataset = ds.dataset(str(self.parquet_root / "laptimes"), format="parquet", partitioning="hive")
        filt = (ds.field("event") == self.event) & (ds.field("session") == "Race")
        table = dataset.to_table(columns=["event", "session", "driver", "lap", "time", "compound", "life", "stint"], filter=filt)
        df = table.to_pandas()
        df = df.dropna(subset=["driver", "lap", "time", "compound", "life"])
        df["lap"] = pd.to_numeric(df["lap"], errors="coerce")
        df["time"] = pd.to_numeric(df["time"], errors="coerce")
        df["life"] = pd.to_numeric(df["life"], errors="coerce")
        df = df.dropna(subset=["lap", "time", "life"])
        return df

    def _load_race_states(self) -> List[Tuple[float, str]]:
        path = self.cache_root / "reconstruction" / f"{self.event}__Race_order.parquet"
        try:
            dataset = ds.dataset(str(path), format="parquet")
            table = dataset.to_table(columns=["time_bin", "race_state"])
            df = table.to_pandas().drop_duplicates().sort_values("time_bin")
            return [(float(t), str(s).upper()) for t, s in zip(df["time_bin"], df["race_state"])]
        except Exception:
            return [(0.0, "GREEN")]

    def _compute_opponent_lap_times(self) -> Dict[str, Dict[int, float]]:
        out: Dict[str, Dict[int, float]] = {}
        for driver, grp in self.laptimes.groupby("driver"):
            g = grp.sort_values("lap")
            cum = g["time"].cumsum()
            out[str(driver)] = {int(l): float(t) for l, t in zip(g["lap"].astype(int), cum)}
        return out

    def _compute_opponent_times(self) -> Dict[str, float]:
        return {str(d): float(g["time"].sum()) for d, g in self.laptimes.groupby("driver")}

    def _state_at_time(self, t: float) -> str:
        state = "GREEN"
        for ts, st in self.race_states:
            if t >= ts:
                state = st
        return state

    def _estimate_gaps(self) -> Tuple[float, float, int]:
        lap = int(min(self.lap, self.total_laps))
        opp_times = []
        for laps in self.opponent_lap_times.values():
            if lap in laps:
                opp_times.append(laps[lap])
        if not opp_times:
            return 0.0, 0.0, 1

        opp_times.sort()
        ai_time = self.time
        position = 1 + sum(t < ai_time for t in opp_times)
        leader_time = opp_times[0]
        gap_leader = max(0.0, ai_time - leader_time)

        gap_ahead = 0.0
        if position > 1 and (position - 2) < len(opp_times):
            gap_ahead = max(0.0, ai_time - opp_times[position - 2])
        return float(gap_leader), float(gap_ahead), int(position)

    def _build_action_map(self) -> List[Tuple[int, int, int]]:
        actions: List[Tuple[int, int, int]] = []
        for pace_idx in range(len(self.config.pace_deltas)):
            for pit in (0, 1):
                for comp_idx in range(len(self.compounds)):
                    actions.append((pace_idx, pit, comp_idx))
        return actions

    def reset(self) -> np.ndarray:
        self.lap = 1
        self.tire_age = 1
        self.compound = self.compounds[0]
        self.compounds_used: Set[str] = {self.compound}
        self.time = 0.0
        self.done = False
        return self._obs()

    def _obs(self) -> np.ndarray:
        lap_frac = self.lap / max(1, self.total_laps)
        tire_norm = self.tire_age / 40.0
        comp_onehot = [1.0 if self.compound == c else 0.0 for c in self.compounds]
        state = self._state_at_time(self.time)
        state_onehot = [1.0 if state == "GREEN" else 0.0, 1.0 if state == "SC" else 0.0, 1.0 if state == "VSC" else 0.0]
        gap_leader, gap_ahead, position = self._estimate_gaps()

        comp_meta = []
        for c in self.compounds:
            model = self.compound_models.get(c, CompoundModel(self.base_pace, 0.05))
            comp_meta.extend([float(model.base), float(model.deg)])

        return np.array(
            [
                lap_frac,
                tire_norm,
                gap_leader,
                gap_ahead,
                float(position),
                *comp_onehot,
                *state_onehot,
                float(self.track_length),
                float(self.config.pit_loss),
                *comp_meta,
            ],
            dtype=float,
        )

    def step(self, action_idx: int):
        if self.done:
            return self._obs(), 0.0, True, {}

        pace_idx, pit, comp_idx = self.action_map[action_idx]
        pace_delta = self.config.pace_deltas[pace_idx]
        state = self._state_at_time(self.time)

        if pit:
            self.compound = self.compounds[comp_idx]
            self.tire_age = 1
            self.compounds_used.add(self.compound)

        model = self.compound_models.get(self.compound, CompoundModel(self.base_pace, 0.05))
        lap_time = model.base + model.deg * max(0, self.tire_age - 1) + (self.lap - 1) * self.fuel_effect
        lap_time += float(pace_delta)
        if self.config.noise_std > 0:
            lap_time += float(self.rng.normal(0.0, self.config.noise_std))

        if state == "SC":
            lap_time *= 1.35
        elif state == "VSC":
            lap_time *= 1.15

        if pit:
            pit_factor = 0.6 if state == "SC" else 0.8 if state == "VSC" else 1.0
            lap_time += self.config.pit_loss * pit_factor

        self.time += max(40.0, float(lap_time))
        self.tire_age += 1
        self.lap += 1

        reward = -float(lap_time) * 0.01

        if self.lap > self.total_laps:
            self.done = True
            position = self._final_position(self.time)
            points = calculate_race_points(position, fastest_lap=False, fl_holder_in_top10=True, race_completion_pct=100.0)
            reward += float(points)
            legal_tyres = validate_tyre_strategy(sorted(self.compounds_used))
            if not legal_tyres:
                reward -= self.config.illegal_tyre_penalty
            info = {
                "position": int(position),
                "points": float(points),
                "total_time": float(self.time),
                "legal_tyres": bool(legal_tyres),
                "compounds_used": sorted(self.compounds_used),
                "action": {"pace_idx": int(pace_idx), "pit": int(pit), "compound_idx": int(comp_idx)},
            }
            return self._obs(), float(reward), True, info

        return self._obs(), float(reward), False, {"action": {"pace_idx": int(pace_idx), "pit": int(pit), "compound_idx": int(comp_idx)}}

    def _final_position(self, ai_time: float) -> int:
        times = list(self.opponent_times.values()) + [float(ai_time)]
        times.sort()
        return int(times.index(float(ai_time)) + 1)
