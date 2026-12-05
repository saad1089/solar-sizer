"""FastAPI backend: /api/simulate, /api/size, and the web page at /."""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .engine import simulate, size_sweep
from .load_tariff import synthetic_load
from .models import Battery, Costs, Scenario, Site
from .production import production_profile

app = FastAPI(title="Solar + Battery Sizing Tool", version="0.1.0")
WEB = Path(__file__).resolve().parent.parent / "web" / "index.html"


class Request(BaseModel):
    latitude: float = Field(43.4643, ge=-90, le=90)
    longitude: float = Field(-80.5204, ge=-180, le=180)
    tilt_deg: float = Field(30, ge=0, le=90)
    azimuth_deg: float = Field(180, ge=0, le=360)
    annual_load_kwh: float = Field(9000, gt=0, le=100000)
    pv_kw: float = Field(6, ge=0, le=50)
    battery_kwh: float = Field(0, ge=0, le=100)
    battery_power_kw: float = Field(5, gt=0, le=50)
    dispatch: Literal["self_consumption", "tou"] = "self_consumption"
    pv_cost_per_w: float = Field(2.8, gt=0)
    battery_cost_per_kwh: float = Field(1000, ge=0)
    budget: float | None = Field(None, gt=0)
    objective: Literal["npv", "payback"] = "npv"
    source: Literal["estimate", "pvwatts"] = "estimate"


@lru_cache(maxsize=64)
def _production(lat, lon, tilt, az, source) -> tuple:
    site = Site(latitude=lat, longitude=lon, tilt_deg=tilt, azimuth_deg=az)
    return tuple(production_profile(site, source))


def _scenario(r: Request) -> tuple[Scenario, np.ndarray, np.ndarray]:
    try:
        pv = np.array(_production(r.latitude, r.longitude, r.tilt_deg, r.azimuth_deg, r.source))
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    scn = Scenario(
        site=Site(latitude=r.latitude, longitude=r.longitude, tilt_deg=r.tilt_deg, azimuth_deg=r.azimuth_deg),
        pv_kw=r.pv_kw,
        battery=Battery(capacity_kwh=r.battery_kwh, max_power_kw=r.battery_power_kw),
        costs=Costs(pv_cost_per_w=r.pv_cost_per_w, battery_cost_per_kwh=r.battery_cost_per_kwh),
        annual_load_kwh=r.annual_load_kwh, dispatch=r.dispatch,
    )
    return scn, pv, synthetic_load(r.annual_load_kwh)


@app.post("/api/simulate")
def api_simulate(r: Request):
    scn, pv, load = _scenario(r)
    summary, hourly = simulate(scn, pv, load)
    # A typical summer day (July 15) for the battery chart.
    day = slice(195 * 24, 196 * 24)
    return {
        "summary": asdict(summary),
        "sample_day": {
            "pv": hourly.pv[day].round(3).tolist(), "load": hourly.load[day].round(3).tolist(),
            "soc_kwh": hourly.soc_kwh[day].round(3).tolist(),
        },
        "source": r.source,
    }


@app.post("/api/size")
def api_size(r: Request):
    scn, pv, load = _scenario(r)
    result = size_sweep(scn, pv, load, budget=r.budget, objective=r.objective)
    return {**result, "source": r.source}


@app.get("/")
def index():
    return FileResponse(WEB)
