"""Configuration objects for a simulation run.

Every default is an editable assumption, not a fact about a specific home.
Change them through the API, the CLI or the web page.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Site:
    latitude: float = 43.4643     # Waterloo, ON
    longitude: float = -80.5204
    tilt_deg: float = 30.0        # roof pitch
    azimuth_deg: float = 180.0    # 180 = due south
    timezone_offset_h: float = -5.0  # standard time (EST)


@dataclass
class Battery:
    capacity_kwh: float = 0.0
    max_power_kw: float = 5.0          # charge and discharge limit
    charge_efficiency: float = 0.95    # sqrt of ~90% round trip
    discharge_efficiency: float = 0.95
    min_soc: float = 0.10              # keep 10% reserve
    initial_soc: float = 0.50


@dataclass
class Costs:
    pv_cost_per_w: float = 2.80          # installed CAD/W (assumption)
    battery_cost_per_kwh: float = 1000.0 # installed CAD/kWh (assumption)
    fixed_cost: float = 2000.0           # permits, electrical work
    discount_rate: float = 0.05
    electricity_escalation: float = 0.02
    pv_degradation: float = 0.005
    lifetime_years: int = 25


@dataclass
class Scenario:
    site: Site = field(default_factory=Site)
    pv_kw: float = 6.0
    battery: Battery = field(default_factory=Battery)
    costs: Costs = field(default_factory=Costs)
    annual_load_kwh: float = 9000.0
    dispatch: str = "self_consumption"   # or "tou": only discharge outside off-peak
    export_credit_factor: float = 1.0    # 1.0 = net metering credit at the TOU commodity price
    delivery_per_kwh: float = 0.035      # usage-based delivery + regulatory charges avoided per kWh (assumption)
