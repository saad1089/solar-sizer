"""Hour-by-hour energy balance, financial metrics and the sizing sweep."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

import numpy as np

from .load_tariff import tou_period, tou_prices
from .models import Battery, Costs, Scenario

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class HourlyResult:
    pv: np.ndarray
    load: np.ndarray
    direct_use: np.ndarray
    charge_in: np.ndarray       # energy taken from PV into the battery (before losses)
    discharge_out: np.ndarray   # energy delivered to the home (after losses)
    grid_import: np.ndarray
    grid_export: np.ndarray
    soc_kwh: np.ndarray         # state of charge at the end of each hour


def dispatch(pv: np.ndarray, load: np.ndarray, battery: Battery,
             strategy: str = "self_consumption", period: np.ndarray | None = None) -> HourlyResult:
    """Battery is charged only from surplus PV and discharged to cover the home's load.

    strategy="tou" holds the battery during off-peak hours so stored solar offsets
    the more expensive mid- and on-peak energy.
    """
    n = pv.size
    out = {k: np.zeros(n) for k in ("direct_use", "charge_in", "discharge_out",
                                    "grid_import", "grid_export", "soc_kwh")}
    cap = battery.capacity_kwh
    soc_min = cap * battery.min_soc
    soc = cap * max(battery.initial_soc, battery.min_soc)
    p_max = battery.max_power_kw
    ec, ed = battery.charge_efficiency, battery.discharge_efficiency
    if strategy == "tou" and period is None:
        period = tou_period()

    for t in range(n):
        direct = min(pv[t], load[t])
        surplus, deficit = pv[t] - direct, load[t] - direct
        charge = discharge = 0.0
        if cap > 0 and surplus > 0:
            charge = min(surplus, p_max, (cap - soc) / ec)
            soc += charge * ec
        if cap > 0 and deficit > 0 and (strategy != "tou" or period[t] != "off_peak"):
            discharge = min(deficit, p_max, (soc - soc_min) * ed)
            discharge = max(discharge, 0.0)
            soc -= discharge / ed
        out["direct_use"][t] = direct
        out["charge_in"][t] = charge
        out["discharge_out"][t] = discharge
        out["grid_export"][t] = surplus - charge
        out["grid_import"][t] = deficit - discharge
        out["soc_kwh"][t] = soc
    return HourlyResult(pv=pv, load=load, **out)


@dataclass
class Summary:
    pv_kw: float
    battery_kwh: float
    annual_production_kwh: float
    annual_load_kwh: float
    self_sufficiency_pct: float      # share of load met by solar (direct + battery)
    self_consumption_pct: float      # share of solar used on site
    grid_import_kwh: float
    grid_export_kwh: float
    bill_before: float
    bill_after: float
    annual_savings: float
    capex: float
    simple_payback_years: float | None
    npv: float
    monthly: dict = field(default_factory=dict)


def capex(pv_kw: float, battery_kwh: float, costs: Costs) -> float:
    if pv_kw <= 0 and battery_kwh <= 0:
        return 0.0
    return pv_kw * 1000 * costs.pv_cost_per_w + battery_kwh * costs.battery_cost_per_kwh + costs.fixed_cost


def npv(savings_year1: float, capex_value: float, costs: Costs) -> float:
    years = np.arange(1, costs.lifetime_years + 1)
    growth = (1 + costs.electricity_escalation) ** (years - 1) * (1 - costs.pv_degradation) ** (years - 1)
    return float(np.sum(savings_year1 * growth / (1 + costs.discount_rate) ** years) - capex_value)


def summarize(scn: Scenario, hourly: HourlyResult, prices: np.ndarray) -> Summary:
    import_price = prices + scn.delivery_per_kwh       # every imported kWh pays commodity + delivery
    credit = prices * scn.export_credit_factor          # exports are credited at the commodity price only
    bill_before = float(np.sum(hourly.load * import_price))
    bill_after = float(np.sum(hourly.grid_import * import_price) - np.sum(hourly.grid_export * credit))
    savings = bill_before - bill_after
    cost = capex(scn.pv_kw, scn.battery.capacity_kwh, scn.costs)
    prod, load = hourly.pv.sum(), hourly.load.sum()
    solar_used = hourly.direct_use.sum() + hourly.discharge_out.sum()
    months = np.repeat(np.repeat(np.arange(12), [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]), 24)
    monthly = {
        "month": MONTH_NAMES,
        "production_kwh": [round(float(hourly.pv[months == m].sum()), 1) for m in range(12)],
        "load_kwh": [round(float(hourly.load[months == m].sum()), 1) for m in range(12)],
        "grid_import_kwh": [round(float(hourly.grid_import[months == m].sum()), 1) for m in range(12)],
    }
    return Summary(
        pv_kw=scn.pv_kw, battery_kwh=scn.battery.capacity_kwh,
        annual_production_kwh=round(float(prod), 1), annual_load_kwh=round(float(load), 1),
        self_sufficiency_pct=round(100 * float(solar_used / load), 1) if load else 0.0,
        self_consumption_pct=round(100 * float(solar_used / prod), 1) if prod else 0.0,
        grid_import_kwh=round(float(hourly.grid_import.sum()), 1),
        grid_export_kwh=round(float(hourly.grid_export.sum()), 1),
        bill_before=round(bill_before, 2), bill_after=round(bill_after, 2),
        annual_savings=round(savings, 2), capex=round(cost, 2),
        simple_payback_years=round(cost / savings, 1) if savings > 0 and cost > 0 else None,
        npv=round(npv(savings, cost, scn.costs), 2), monthly=monthly,
    )


def simulate(scn: Scenario, pv_per_kw: np.ndarray, load: np.ndarray,
             rates: dict | None = None) -> tuple[Summary, HourlyResult]:
    prices = tou_prices(rates)
    hourly = dispatch(pv_per_kw * scn.pv_kw, load, scn.battery, scn.dispatch)
    return summarize(scn, hourly, prices), hourly


def size_sweep(base: Scenario, pv_per_kw: np.ndarray, load: np.ndarray,
               pv_options=(2, 3, 4, 5, 6, 7, 8, 9, 10, 12),
               battery_options=(0, 5, 10, 13.5, 20),
               budget: float | None = None, objective: str = "npv",
               rates: dict | None = None) -> dict:
    """Simulate every PV/battery combination and rank the ones within budget."""
    rows = []
    for pv_kw in pv_options:
        for b in battery_options:
            scn = replace(base, pv_kw=float(pv_kw), battery=replace(base.battery, capacity_kwh=float(b)))
            s, _ = simulate(scn, pv_per_kw, load, rates)
            if budget is not None and s.capex > budget:
                continue
            row = asdict(s)
            row.pop("monthly")
            rows.append(row)
    if not rows:
        return {"best": None, "options": []}
    if objective == "payback":
        key = lambda r: r["simple_payback_years"] if r["simple_payback_years"] is not None else 1e9
        rows.sort(key=key)
    else:
        rows.sort(key=lambda r: -r["npv"])
    return {"best": rows[0], "options": rows}
