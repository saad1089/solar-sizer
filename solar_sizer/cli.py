"""Command line: python -m solar_sizer.cli --pv 6 --battery 10 [--size --budget 30000]"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from .engine import simulate, size_sweep
from .load_tariff import load_from_csv, synthetic_load
from .models import Battery, Scenario, Site
from .production import production_profile


def main(argv=None):
    p = argparse.ArgumentParser(description="Solar + battery sizing for Ontario homes")
    p.add_argument("--lat", type=float, default=43.4643)
    p.add_argument("--lon", type=float, default=-80.5204)
    p.add_argument("--tilt", type=float, default=30)
    p.add_argument("--azimuth", type=float, default=180)
    p.add_argument("--pv", type=float, default=6, help="array size, kW DC")
    p.add_argument("--battery", type=float, default=0, help="battery capacity, kWh")
    p.add_argument("--load", type=float, default=9000, help="annual household use, kWh")
    p.add_argument("--load-csv", help="8760 hourly kWh values instead of the synthetic profile")
    p.add_argument("--dispatch", choices=["self_consumption", "tou"], default="self_consumption")
    p.add_argument("--source", choices=["estimate", "pvwatts"], default="estimate")
    p.add_argument("--size", action="store_true", help="sweep sizes and recommend one")
    p.add_argument("--budget", type=float)
    a = p.parse_args(argv)

    site = Site(latitude=a.lat, longitude=a.lon, tilt_deg=a.tilt, azimuth_deg=a.azimuth)
    pv = production_profile(site, a.source)
    load = load_from_csv(a.load_csv) if a.load_csv else synthetic_load(a.load)
    scn = Scenario(site=site, pv_kw=a.pv, battery=Battery(capacity_kwh=a.battery),
                   annual_load_kwh=float(load.sum()), dispatch=a.dispatch)
    if a.size:
        result = size_sweep(scn, pv, load, budget=a.budget)
        print(json.dumps(result["best"], indent=2))
    else:
        summary, _ = simulate(scn, pv, load)
        d = asdict(summary)
        d.pop("monthly")
        print(json.dumps(d, indent=2))


if __name__ == "__main__":
    main()
