"""Hourly PV production per kW of installed DC capacity (8760 values, kWh).

Two sources:
- `pvwatts_profile`: NREL PVWatts v8 with typical-year weather. Use this for real results.
- `estimate_profile`: offline clear-sky model with monthly cloud derates. Good for demos and
  tests, not for decisions. Its cloud factors are rough assumptions for southern Ontario.
"""
from __future__ import annotations

import os

import numpy as np
import requests

from .models import Site

HOURS = 8760
PVWATTS_URL = "https://developer.nrel.gov/api/pvwatts/v8.json"

# Fraction of clear-sky energy that reaches the panels each month (rough, southern Ontario).
MONTHLY_CLOUD_FACTOR = np.array([0.47, 0.56, 0.61, 0.65, 0.69, 0.73, 0.76, 0.74, 0.69, 0.58, 0.45, 0.40])
SYSTEM_LOSSES = 0.14        # wiring, soiling, mismatch (PVWatts default)
INVERTER_EFFICIENCY = 0.96
TEMP_COEFF = -0.004         # per degree C above 25 C cell temperature

_DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MONTH_OF_HOUR = np.repeat(np.repeat(np.arange(12), _DAYS_IN_MONTH), 24)
DAY_OF_YEAR = np.repeat(np.arange(1, 366), 24)
HOUR_OF_DAY = np.tile(np.arange(24), 365)


def _sun_position(site: Site):
    """Solar zenith and azimuth (radians) at mid-hour, standard local time."""
    t = HOUR_OF_DAY + 0.5
    gamma = 2 * np.pi / 365 * (DAY_OF_YEAR - 1 + (t - 12) / 24)
    decl = (0.006918 - 0.399912 * np.cos(gamma) + 0.070257 * np.sin(gamma)
            - 0.006758 * np.cos(2 * gamma) + 0.000907 * np.sin(2 * gamma)
            - 0.002697 * np.cos(3 * gamma) + 0.00148 * np.sin(3 * gamma))
    eqtime = 229.18 * (0.000075 + 0.001868 * np.cos(gamma) - 0.032077 * np.sin(gamma)
                       - 0.014615 * np.cos(2 * gamma) - 0.040849 * np.sin(2 * gamma))
    solar_time_min = t * 60 + eqtime + 4 * site.longitude - 60 * site.timezone_offset_h
    hour_angle = np.radians(solar_time_min / 4 - 180)
    lat = np.radians(site.latitude)
    cos_z = np.sin(lat) * np.sin(decl) + np.cos(lat) * np.cos(decl) * np.cos(hour_angle)
    zenith = np.arccos(np.clip(cos_z, -1, 1))
    az = np.arctan2(np.sin(hour_angle),
                    np.cos(hour_angle) * np.sin(lat) - np.tan(decl) * np.cos(lat)) + np.pi
    return zenith, az


def estimate_profile(site: Site) -> np.ndarray:
    """Offline estimate of hourly AC kWh per kW DC."""
    zenith, sun_az = _sun_position(site)
    cos_z = np.cos(zenith)
    up = cos_z > 0.01
    # Haurwitz clear-sky GHI (W/m2), split into beam and diffuse with a fixed ratio.
    ghi = np.where(up, 1098 * cos_z * np.exp(-0.057 / np.maximum(cos_z, 0.01)), 0.0)
    ghi *= MONTHLY_CLOUD_FACTOR[MONTH_OF_HOUR]
    dhi = ghi * 0.35
    dni = np.where(up, (ghi - dhi) / np.maximum(cos_z, 0.01), 0.0)
    tilt, panel_az = np.radians(site.tilt_deg), np.radians(site.azimuth_deg)
    cos_aoi = np.cos(zenith) * np.cos(tilt) + np.sin(zenith) * np.sin(tilt) * np.cos(sun_az - panel_az)
    # Isotropic-sky transposition onto the panel plane.
    poa = (dni * np.clip(cos_aoi, 0, None) + dhi * (1 + np.cos(tilt)) / 2
           + ghi * 0.2 * (1 - np.cos(tilt)) / 2)
    ambient = 8 + 14 * np.sin(2 * np.pi * (DAY_OF_YEAR - 110) / 365)   # rough seasonal air temp
    cell_temp = ambient + poa / 800 * 20
    dc = poa / 1000 * (1 + TEMP_COEFF * (cell_temp - 25))
    ac = np.clip(dc * (1 - SYSTEM_LOSSES) * INVERTER_EFFICIENCY, 0, None)
    return ac  # kW per kW DC over one hour = kWh per kW DC


def pvwatts_profile(site: Site, api_key: str | None = None, timeout: float = 30) -> np.ndarray:
    """Hourly AC kWh per kW DC from NREL PVWatts v8 (needs a free key from developer.nrel.gov)."""
    key = api_key or os.environ.get("NREL_API_KEY")
    if not key:
        raise RuntimeError("Set NREL_API_KEY to use PVWatts data.")
    params = {
        "api_key": key, "lat": site.latitude, "lon": site.longitude,
        "system_capacity": 1, "azimuth": site.azimuth_deg, "tilt": site.tilt_deg,
        "array_type": 1, "module_type": 0, "losses": SYSTEM_LOSSES * 100, "timeframe": "hourly",
    }
    resp = requests.get(PVWATTS_URL, params=params, timeout=timeout)
    resp.raise_for_status()
    body = resp.json()
    if body.get("errors"):
        raise RuntimeError("; ".join(body["errors"]))
    ac_w = np.asarray(body["outputs"]["ac"], dtype=float)
    if ac_w.size != HOURS:
        raise RuntimeError(f"Expected {HOURS} hourly values, got {ac_w.size}")
    return ac_w / 1000.0


def production_profile(site: Site, source: str = "estimate") -> np.ndarray:
    if source == "pvwatts":
        return pvwatts_profile(site)
    if source == "estimate":
        return estimate_profile(site)
    raise ValueError(f"Unknown production source: {source}")
