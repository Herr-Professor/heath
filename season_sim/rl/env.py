from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Set

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

try:
    from season_sim.sim.ai_driver import fit_pace_model, CompoundModel
    from season_sim.rules.fia_2025 import calculate_race_points, validate_tyre_strategy
except ModuleNotFoundError:
    from sim.ai_driver import fit_pace_model, CompoundModel
    from rules.fia_2025 import calculate_race_points, validate_tyre_strategy


@dataclass
class RaceEnvConfig:
    pit_loss: float = 22.0
    sc_pit_penalty: float = 6.0
    vsc_pit_penalty: float = 3.0
    illegal_tyre_penalty: float = 25.0
    illegal_pace_penalty: float = 5.0
    noise_std: float = 0.15
    pace_deltas: Tuple[float, float, float] = (-0.7, 0.0, 0.7)


class RaceEnv:
    def __init__(self, event: str, cache_root: str = 'data/cache',
                 parquet_root: str = 'data/parquet',
                 driver_code: str = 'FER_AI', config: Optional[RaceEnvConfig] = None):
        self.event = event
        self.cache_root = cache_root
        self.parquet_root = parquet_root
        self.driver_code = driver_code
        self.config = config or RaceEnvConfig()

        self.laptimes = self._load_laptimes()
        self.track_length = self._load_track_length()
        self.total_laps = int(self.laptimes['lap'].max()) if not self.laptimes.empty else 0
        if self.total_laps == 0:
            raise ValueError(f"No laptimes for event: {self.event}")

        self.compound_models, self.fuel_effect, self.base_pace = fit_pace_model(self.laptimes, driver='LEC')
        # Force fixed list of compounds to ensure valid observation space dimensions
        self.compounds = ['SOFT', 'MEDIUM', 'HARD']

        self.race_states = self._load_race_states()
        self.opponent_times = self._compute_opponent_times()
        self.opponent_lap_times = self._compute_opponent_lap_times()

        self.action_map = self._build_action_map()
        self.reset()


    def _load_track_length(self) -> float:
        path = f"{self.cache_root}/track_reference/{self.event}__Race.json"
        try:
            import json
            data = json.loads(Path(path).read_text())
            return float(data.get('total_length', 0.0))
        except Exception:
            return 0.0

    def _load_laptimes(self) -> pd.DataFrame:
        path = f"{self.parquet_root}/laptimes"
        dataset = ds.dataset(path, format='parquet', partitioning='hive')
        filt = (ds.field('event') == self.event) & (ds.field('session') == 'Race')
        table = dataset.to_table(filter=filt)
        df = table.to_pandas()
        df = df.dropna(subset=['driver', 'lap', 'time', 'compound', 'life'])
        return df

    def _load_race_states(self) -> List[Tuple[float, str]]:
        path = f"{self.cache_root}/reconstruction/{self.event}__Race_order.parquet"
        try:
            dataset = ds.dataset(path, format='parquet')
            table = dataset.to_table(columns=['time_bin', 'race_state'])
            df = table.to_pandas().drop_duplicates().sort_values('time_bin')
            return list(zip(df['time_bin'], df['race_state']))
        except Exception:
            return [(0.0, 'GREEN')]


    def _compute_opponent_lap_times(self) -> Dict[str, Dict[int, float]]:
        out: Dict[str, Dict[int, float]] = {}
        for driver, grp in self.laptimes.groupby('driver'):
            g = grp.sort_values('lap')
            g['time'] = pd.to_numeric(g['time'], errors='coerce')
            g = g.dropna(subset=['time', 'lap'])
            g['lap'] = g['lap'].astype(int)
            cum = g['time'].cumsum()
            out[str(driver)] = {int(lap): float(t) for lap, t in zip(g['lap'], cum)}
        return out

    def _compute_opponent_times(self) -> Dict[str, float]:
        times = {}
        for driver, grp in self.laptimes.groupby('driver'):
            total = grp['time'].sum()
            times[str(driver)] = float(total)
        return times

    def _state_at_time(self, t: float) -> str:
        state = 'GREEN'
        for ts, s in self.race_states:
            if t >= ts:
                state = s
        return state


    def _estimate_gaps(self) -> Tuple[float, float, int]:
        if not self.opponent_lap_times:
            return 0.0, 0.0, 1
        lap = int(min(self.lap, self.total_laps))
        opp_times = []
        for drv, laps in self.opponent_lap_times.items():
            if lap in laps:
                opp_times.append(laps[lap])
        if not opp_times:
            return 0.0, 0.0, 1
        opp_times.sort()
        ai_time = self.time
        # position by time
        position = 1
        for t in opp_times:
            if t < ai_time:
                position += 1
        leader_time = opp_times[0]
        gap_leader = max(0.0, ai_time - leader_time)
        gap_ahead = 0.0
        if position > 1 and position - 2 < len(opp_times):
            gap_ahead = max(0.0, ai_time - opp_times[position - 2])
        return gap_leader, gap_ahead, position

    def _build_action_map(self) -> List[Tuple[int, int, int]]:
        actions = []
        for pace_idx in range(3):
            for pit in (0, 1):
                for comp_idx in range(len(self.compounds)):
                    actions.append((pace_idx, pit, comp_idx))
        return actions

    def reset(self):
        self.lap = 1
        self.tire_age = 1
        self.compound = self.compounds[0]
        self.compounds_used: Set[str] = set([self.compound])
        self.time = 0.0
        self.done = False
        return self._obs()

    def _obs(self) -> np.ndarray:
        lap_frac = self.lap / max(1, self.total_laps)
        tire_norm = self.tire_age / 40.0
        comp_onehot = [1.0 if self.compound == c else 0.0 for c in self.compounds]
        state = self._state_at_time(self.time)
        state_onehot = [1.0 if state == 'GREEN' else 0.0, 1.0 if state == 'SC' else 0.0, 1.0 if state == 'VSC' else 0.0]

        gap_leader, gap_ahead, position = self._estimate_gaps()

        # track metadata (raw)
        track_meta = [
            float(self.track_length),
            float(self.config.pit_loss),
        ]
        # compound base/deg (raw)
        comp_meta = []
        for c in self.compounds:
            model = self.compound_models.get(c, CompoundModel(self.base_pace, 0.05))
            comp_meta.extend([float(model.base), float(model.deg)])

        return np.array([
            lap_frac,
            tire_norm,
            gap_leader,
            gap_ahead,
            float(position),
            *comp_onehot,
            *state_onehot,
            *track_meta,
            *comp_meta,
        ], dtype=float)

    def step(self, action_idx: int):
        if self.done:
            return self._obs(), 0.0, True, {}

        pace_idx, pit, comp_idx = self.action_map[action_idx]
        pace_delta = self.config.pace_deltas[pace_idx]
        state = self._state_at_time(self.time)

        if pit:
            self.compound = self.compounds[comp_idx]
            self.tire_age = 1

        model: CompoundModel = self.compound_models.get(self.compound, CompoundModel(self.base_pace, 0.05))
        lap_time = model.base + model.deg * max(0, self.tire_age - 1) + (self.lap - 1) * self.fuel_effect
        lap_time += pace_delta
        if state == 'SC':
            lap_time *= 1.35
        elif state == 'VSC':
            lap_time *= 1.15

        if pit:
            pit_factor = 0.6 if state == 'SC' else 0.8 if state == 'VSC' else 1.0
            lap_time += self.config.pit_loss * pit_factor

        self.time += max(40.0, lap_time)
        self.tire_age += 1
        self.lap += 1

        reward = -lap_time * 0.01

        if self.lap > self.total_laps:
            self.done = True
            position = self._final_position(self.time)
            points = calculate_race_points(position, fastest_lap=False, fl_holder_in_top10=True, race_completion_pct=100.0)
            reward += points
            legal_tyres = validate_tyre_strategy(sorted(self.compounds_used))
            if not legal_tyres:
                reward -= self.config.illegal_tyre_penalty
            info = {"position": position, "points": points, "total_time": self.time, "legal_tyres": legal_tyres, "compounds_used": sorted(self.compounds_used)}
            return self._obs(), reward, True, info

        return self._obs(), reward, False, {}

    def _final_position(self, ai_time: float) -> int:
        times = list(self.opponent_times.values()) + [ai_time]
        times.sort()
        return times.index(ai_time) + 1
