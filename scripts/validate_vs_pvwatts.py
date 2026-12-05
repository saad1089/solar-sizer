"""Compare the offline production estimate against NREL PVWatts for one or more sites.

Usage:
    export NREL_API_KEY=your_key            # free at https://developer.nrel.gov/signup/
    python scripts/validate_vs_pvwatts.py   # Waterloo, Toronto, Ottawa by default

Prints annual and monthly error and writes validation.png. Use the annual error as the
headline accuracy figure, and the monthly errors to tune MONTHLY_CLOUD_FACTOR.
"""
from __future__ import annotations

import sys

import numpy as np

sys.path.insert(0, ".")
from solar_sizer.models import Site  # noqa: E402
from solar_sizer.production import MONTH_OF_HOUR, estimate_profile, pvwatts_profile  # noqa: E402

SITES = {
    "Waterloo": Site(latitude=43.4643, longitude=-80.5204),
    "Toronto": Site(latitude=43.6532, longitude=-79.3832),
    "Ottawa": Site(latitude=45.4215, longitude=-75.6972),
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def monthly(x):
    return np.array([x[MONTH_OF_HOUR == m].sum() for m in range(12)])


def main():
    results = {}
    for name, site in SITES.items():
        ref, est = pvwatts_profile(site), estimate_profile(site)
        r_m, e_m = monthly(ref), monthly(est)
        annual_err = 100 * (est.sum() - ref.sum()) / ref.sum()
        results[name] = (r_m, e_m)
        print(f"\n{name}: PVWatts {ref.sum():.0f} kWh/kW, estimate {est.sum():.0f} kWh/kW, "
              f"annual error {annual_err:+.1f}%")
        for m in range(12):
            print(f"  {MONTHS[m]}  ref {r_m[m]:6.1f}  est {e_m[m]:6.1f}  err {100*(e_m[m]-r_m[m])/r_m[m]:+6.1f}%")
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, axes = plt.subplots(1, len(results), figsize=(5 * len(results), 3.6), sharey=True)
    for ax, (name, (r_m, e_m)) in zip(np.atleast_1d(axes), results.items()):
        x = np.arange(12)
        ax.bar(x - 0.2, r_m, 0.4, label="NREL PVWatts", color="#7C8A86")
        ax.bar(x + 0.2, e_m, 0.4, label="This model", color="#C98A06")
        ax.set_xticks(x, MONTHS, rotation=45)
        ax.set_title(name)
    np.atleast_1d(axes)[0].set_ylabel("kWh per kW")
    np.atleast_1d(axes)[0].legend()
    fig.tight_layout()
    fig.savefig("validation.png", dpi=200)
    print("\nWrote validation.png")


if __name__ == "__main__":
    main()
