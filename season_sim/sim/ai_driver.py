import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class CompoundModel:
    base: float  # base lap time for compound (seconds)
    deg: float   # degradation per lap-life (seconds)


@dataclass
class AIConfig:
    base_pace: float
    fuel_effect: float
    pit_loss: float
    noise_std: float
    compounds: List[str]
    seed: Optional[int] = 42


class AIDriver:
    def __init__(self, name: str, team: str, config: AIConfig, compound_models: Dict[str, CompoundModel]):
        self.name = name
        self.team = team
        self.config = config
        self.compound_models = compound_models

        self.lap = 1
        self.tire_age = 1
        self.compound = config.compounds[0]
        self.in_pit = False
        self.rng = np.random.default_rng(config.seed)

    def lap_time(self, lap: int, compound: str, tire_age: int, race_state: str) -> float:
        model = self.compound_models.get(compound)
        base = model.base if model else self.config.base_pace
        deg = model.deg if model else 0.05

        t = base + deg * max(0, tire_age - 1)
        t += (lap - 1) * self.config.fuel_effect
        t += float(self.rng.normal(0.0, self.config.noise_std))

        if race_state == "SC":
            t *= 1.35
        elif race_state == "VSC":
            t *= 1.15
        return max(40.0, t)


def fit_pace_model(laptimes: pd.DataFrame, driver: str) -> Tuple[Dict[str, CompoundModel], float, float]:
    df = laptimes[laptimes["driver"] == driver].copy()
    df = df.dropna(subset=["time", "lap", "compound", "life"])
    if df.empty:
        return {}, 0.03, 90.0

    df["time"] = pd.to_numeric(df["time"], errors="coerce")
    df["lap"] = pd.to_numeric(df["lap"], errors="coerce")
    df["life"] = pd.to_numeric(df["life"], errors="coerce")
    df = df.dropna(subset=["time", "lap", "life"])

    base_pace = float(df["time"].median()) if not df.empty else 90.0

    compound_models: Dict[str, CompoundModel] = {}
    for compound, grp in df.groupby("compound"):
        if len(grp) >= 3:
            x = grp["life"].to_numpy(dtype=float)
            y = grp["time"].to_numpy(dtype=float)
            m, b = np.polyfit(x, y, 1)
            deg = max(0.0, float(m))
            base = float(b) if math.isfinite(b) else base_pace
        else:
            deg = 0.05
            base = float(grp["time"].median()) if len(grp) else base_pace
        compound_models[str(compound).upper()] = CompoundModel(base=base, deg=deg)

    # Estimate fuel effect from early-lap trend (life <= 3)
    fuel_slope = 0.03
    early = df[df["life"] <= 3]
    if len(early) >= 5:
        x = early["lap"].to_numpy(dtype=float)
        y = early["time"].to_numpy(dtype=float)
        m, _ = np.polyfit(x, y, 1)
        if math.isfinite(m):
            fuel_slope = max(-0.2, min(0.2, float(m)))

    return compound_models, fuel_slope, base_pace


def choose_strategy(total_laps: int, compounds: List[str], models: Dict[str, CompoundModel],
                    base_pace: float, fuel_effect: float, pit_loss: float,
                    race_history: List[Tuple[float, str]]) -> Tuple[List[str], List[int]]:
    # Basic 1-2 stop search using lap-time model
    max_laps = max(1, total_laps)

    def state_at(time: float) -> str:
        state = "GREEN"
        for t, s in race_history:
            if time >= t:
                state = s
        return state

    def sim_total(compound_plan: List[str], pit_laps: List[int]) -> float:
        t = 0.0
        lap = 1
        stint_idx = 0
        life = 1
        while lap <= max_laps:
            compound = compound_plan[min(stint_idx, len(compound_plan) - 1)]
            model = models.get(compound, CompoundModel(base_pace, 0.05))
            lap_time = model.base + model.deg * max(0, life - 1) + (lap - 1) * fuel_effect
            lap_time += 0.0
            state = state_at(t)
            if state == "SC":
                lap_time *= 1.35
            elif state == "VSC":
                lap_time *= 1.15
            if lap in pit_laps:
                pit_factor = 0.6 if state == "SC" else 0.8 if state == "VSC" else 1.0
                lap_time += pit_loss * pit_factor
                stint_idx += 1
                life = 1
            else:
                life += 1
            t += lap_time
            lap += 1
        return t

    best_time = None
    best_plan = None

    # 1-stop
    if total_laps >= 15:
        for pit1 in range(10, total_laps - 5, 2):
            plan = compounds[:2] if len(compounds) >= 2 else [compounds[0], compounds[0]]
            t = sim_total(plan, [pit1])
            if best_time is None or t < best_time:
                best_time = t
                best_plan = (plan, [pit1])

    # 2-stop
    if total_laps >= 30 and len(compounds) >= 3:
        for pit1 in range(10, total_laps - 15, 2):
            for pit2 in range(pit1 + 10, total_laps - 5, 2):
                plan = compounds[:3]
                t = sim_total(plan, [pit1, pit2])
                if best_time is None or t < best_time:
                    best_time = t
                    best_plan = (plan, [pit1, pit2])

    if best_plan is None:
        return [compounds[0]], []
    return best_plan


def simulate_race(track_len: float, total_laps: int, race_history_states: List[Tuple[float, str]],
                  laptimes: pd.DataFrame, driver_code: str = "FER_AI") -> Dict[str, object]:
    compound_models, fuel_effect, base_pace = fit_pace_model(laptimes, driver="LEC")

    compounds = ["MEDIUM", "HARD", "SOFT"]
    compounds = [c for c in compounds if c in compound_models] or ["MEDIUM", "HARD"]

    pit_loss = 22.0
    noise_std = 0.15

    plan, pit_laps = choose_strategy(
        total_laps,
        compounds,
        compound_models,
        base_pace,
        fuel_effect,
        pit_loss,
        race_history_states,
    )

    config = AIConfig(
        base_pace=base_pace,
        fuel_effect=fuel_effect,
        pit_loss=pit_loss,
        noise_std=noise_std,
        compounds=plan,
        seed=42,
    )

    driver = AIDriver(driver_code, "Ferrari", config, compound_models)

    times = [0.0]
    dists = [0.0]
    laps = [1]
    states = ["GREEN"]
    compounds_by_lap: Dict[int, str] = {}
    pit_laps_set = set(pit_laps)

    current_time = 0.0

    for lap in range(1, total_laps + 1):
        state = "GREEN"
        for t_state, s_lbl in race_history_states:
            if current_time >= t_state:
                state = s_lbl

        compound = config.compounds[min(driver.lap - 1, len(config.compounds) - 1)]
        compounds_by_lap[lap] = compound

        lap_time = driver.lap_time(lap, compound, driver.tire_age, state)
        if lap in pit_laps_set:
            pit_factor = 0.6 if state == "SC" else 0.8 if state == "VSC" else 1.0
            lap_time += config.pit_loss * pit_factor
            driver.tire_age = 1
        else:
            driver.tire_age += 1

        # emit at 1s resolution
        n_points = max(1, int(math.ceil(lap_time)))
        dt = lap_time / n_points
        for i in range(1, n_points + 1):
            t_next = current_time + dt
            s_next = (lap - 1) * track_len + (track_len * i / n_points)
            times.append(t_next)
            dists.append(s_next)
            laps.append(lap)
            states.append(state)
        current_time += lap_time
        driver.lap += 1

    return {
        "t": np.array(times),
        "s": np.array(dists),
        "lap": np.array(laps),
        "state": np.array(states),
        "compound_by_lap": compounds_by_lap,
        "pit_laps": sorted(pit_laps_set),
    }
