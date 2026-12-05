"""Household load profiles and the Ontario time-of-use (TOU) tariff, hour by hour for 2025."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

import numpy as np

from .production import DAY_OF_YEAR, HOUR_OF_DAY, HOURS, MONTH_OF_HOUR

YEAR = 2025
# Typical weekday shape: morning bump, midday dip, evening peak (relative weights).
_DAILY_SHAPE = np.array([0.55, 0.5, 0.48, 0.47, 0.48, 0.55, 0.8, 1.05, 1.0, 0.85, 0.8, 0.8,
                         0.82, 0.8, 0.82, 0.9, 1.05, 1.35, 1.5, 1.45, 1.3, 1.1, 0.85, 0.65])
# Monthly multipliers: electric heating loads in winter, air conditioning in summer.
_SEASONAL = np.array([1.25, 1.2, 1.05, 0.92, 0.88, 1.0, 1.15, 1.15, 0.95, 0.9, 1.05, 1.22])

# Ontario statutory holidays billed at off-peak in 2025.
HOLIDAYS_2025 = {dt.date(2025, m, d) for m, d in [(1, 1), (2, 17), (4, 18), (5, 19), (7, 1),
                                                   (8, 4), (9, 1), (10, 13), (12, 25), (12, 26)]}

# TOU prices in CAD/kWh. Defaults are the OEB rates in effect from Nov 1, 2024;
# check oeb.ca for current rates and update them here or per request.
TOU_RATES = {"off_peak": 0.076, "mid_peak": 0.122, "on_peak": 0.158}


def _dates() -> list[dt.date]:
    start = dt.date(YEAR, 1, 1)
    return [start + dt.timedelta(days=int(d) - 1) for d in DAY_OF_YEAR]


def synthetic_load(annual_kwh: float) -> np.ndarray:
    """Hourly household load (kWh) scaled to the given annual total."""
    weekend = np.array([d.weekday() >= 5 for d in _dates()])
    daily = _DAILY_SHAPE[HOUR_OF_DAY] * np.where(weekend & (HOUR_OF_DAY >= 9) & (HOUR_OF_DAY <= 16), 1.2, 1.0)
    raw = daily * _SEASONAL[MONTH_OF_HOUR]
    return raw / raw.sum() * annual_kwh


def load_from_csv(path: str | Path) -> np.ndarray:
    """Read 8760 hourly kWh values (first numeric column), e.g. from a Green Button export."""
    values = []
    with open(path, newline="") as f:
        for row in csv.reader(f):
            for cell in row:
                try:
                    values.append(float(cell))
                    break
                except ValueError:
                    continue
    arr = np.asarray(values, dtype=float)
    if arr.size != HOURS:
        raise ValueError(f"Expected {HOURS} hourly values, found {arr.size}")
    return arr


def tou_period() -> np.ndarray:
    """Array of 'off_peak' / 'mid_peak' / 'on_peak' for every hour of 2025."""
    dates = _dates()
    off_day = np.array([d.weekday() >= 5 or d in HOLIDAYS_2025 for d in dates])
    summer = (MONTH_OF_HOUR >= 4) & (MONTH_OF_HOUR <= 9)   # May-Oct
    h = HOUR_OF_DAY
    morning_or_evening = ((h >= 7) & (h < 11)) | ((h >= 17) & (h < 19))
    midday = (h >= 11) & (h < 17)
    period = np.full(HOURS, "off_peak", dtype=object)
    weekday = ~off_day
    period[weekday & summer & midday] = "on_peak"
    period[weekday & summer & morning_or_evening] = "mid_peak"
    period[weekday & ~summer & morning_or_evening] = "on_peak"
    period[weekday & ~summer & midday] = "mid_peak"
    return period


def tou_prices(rates: dict[str, float] | None = None) -> np.ndarray:
    r = {**TOU_RATES, **(rates or {})}
    return np.array([r[p] for p in tou_period()])
