import numpy as np
import pytest

from solar_sizer.engine import capex, dispatch, npv, simulate, size_sweep
from solar_sizer.load_tariff import synthetic_load, tou_period
from solar_sizer.models import Battery, Costs, Scenario, Site
from solar_sizer.production import HOURS, estimate_profile


@pytest.fixture(scope="module")
def pv_per_kw():
    return estimate_profile(Site())


@pytest.fixture(scope="module")
def load():
    return synthetic_load(9000)


def test_energy_balance_every_hour(pv_per_kw, load):
    b = Battery(capacity_kwh=10)
    h = dispatch(pv_per_kw * 6, load, b)
    # PV is used directly, stored, or exported.
    assert np.allclose(h.pv, h.direct_use + h.charge_in + h.grid_export)
    # Load is met directly, from the battery, or from the grid.
    assert np.allclose(h.load, h.direct_use + h.discharge_out + h.grid_import)
    # Battery energy changes only by charge (after losses) minus discharge (before losses).
    soc_prev = np.concatenate([[b.capacity_kwh * b.initial_soc], h.soc_kwh[:-1]])
    expected = soc_prev + h.charge_in * b.charge_efficiency - h.discharge_out / b.discharge_efficiency
    assert np.allclose(h.soc_kwh, expected)


def test_battery_stays_within_limits(pv_per_kw, load):
    b = Battery(capacity_kwh=10, max_power_kw=3, min_soc=0.1)
    h = dispatch(pv_per_kw * 8, load, b)
    assert h.soc_kwh.max() <= 10 + 1e-9
    assert h.soc_kwh.min() >= 1 - 1e-9
    assert h.charge_in.max() <= 3 + 1e-9
    assert h.discharge_out.max() <= 3 + 1e-9
    assert (h.grid_import >= -1e-9).all() and (h.grid_export >= -1e-9).all()


def test_no_battery_means_no_storage(pv_per_kw, load):
    h = dispatch(pv_per_kw * 5, load, Battery(capacity_kwh=0))
    assert h.charge_in.sum() == 0 and h.discharge_out.sum() == 0


def test_battery_raises_self_sufficiency(pv_per_kw, load):
    s0, _ = simulate(Scenario(pv_kw=6, battery=Battery(capacity_kwh=0)), pv_per_kw, load)
    s1, _ = simulate(Scenario(pv_kw=6, battery=Battery(capacity_kwh=10)), pv_per_kw, load)
    assert s1.self_sufficiency_pct > s0.self_sufficiency_pct
    assert s1.grid_export_kwh < s0.grid_export_kwh


def test_tou_strategy_never_discharges_off_peak(pv_per_kw, load):
    period = tou_period()
    h = dispatch(pv_per_kw * 6, load, Battery(capacity_kwh=10), strategy="tou", period=period)
    assert h.discharge_out[period == "off_peak"].sum() == 0


def test_tou_calendar():
    p = tou_period()
    assert p.size == HOURS
    jul_2_noon = (31 + 28 + 31 + 30 + 31 + 30 + 1) * 24 + 12   # Wednesday, summer
    jan_2_eight = 1 * 24 + 8                                    # Thursday, winter morning
    jan_4_noon = 3 * 24 + 12                                    # Saturday
    jan_1_eight = 8                                             # New Year's Day
    assert p[jul_2_noon] == "on_peak"
    assert p[jan_2_eight] == "on_peak"
    assert p[jan_4_noon] == "off_peak"
    assert p[jan_1_eight] == "off_peak"


def test_production_is_physical():
    pv = estimate_profile(Site())
    assert pv.size == HOURS and (pv >= 0).all()
    assert pv.max() < 1.0                         # never above nameplate
    assert 1000 < pv.sum() < 1500                 # kWh per kW per year, southern Ontario range
    night = np.tile(np.arange(24), 365) < 4
    assert pv[night].sum() == 0
    assert pv[180 * 24:181 * 24].sum() > pv[0:24].sum()   # summer day beats winter day
    # A south-facing array beats a north-facing one in the northern hemisphere.
    assert pv.sum() > estimate_profile(Site(azimuth_deg=0)).sum()


def test_load_scaling():
    assert synthetic_load(12345).sum() == pytest.approx(12345)


def test_financials():
    c = Costs(pv_cost_per_w=2.5, battery_cost_per_kwh=900, fixed_cost=1000)
    assert capex(4, 10, c) == pytest.approx(4 * 2500 + 9000 + 1000)
    assert capex(0, 0, c) == 0
    flat = Costs(discount_rate=0, electricity_escalation=0, pv_degradation=0, lifetime_years=10)
    assert npv(1000, 5000, flat) == pytest.approx(5000)


def test_sweep_respects_budget_and_ranks(pv_per_kw, load):
    result = size_sweep(Scenario(), pv_per_kw, load, budget=20000)
    assert result["options"]
    assert all(o["capex"] <= 20000 for o in result["options"])
    npvs = [o["npv"] for o in result["options"]]
    assert npvs == sorted(npvs, reverse=True)
    assert result["best"] == result["options"][0]


def test_sweep_with_impossible_budget(pv_per_kw, load):
    assert size_sweep(Scenario(), pv_per_kw, load, budget=100)["best"] is None
