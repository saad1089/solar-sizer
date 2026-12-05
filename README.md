# Solar + battery sizing for Ontario homes

Should a home in Ontario add rooftop solar, a battery, or both? This tool simulates every hour
of a year (8,760 steps) and answers with numbers: how much the system produces, how much of
the home's electricity it covers, what it saves at Ontario time-of-use (TOU) prices, and
whether it ever pays for itself.

![App screenshot](docs/screenshot.png)

## What it does

- **Solar production** per kW installed, from NREL PVWatts v8 (typical-year weather) or a
  built-in offline estimate (sun position, clear-sky irradiance, monthly cloud factors,
  temperature and system losses).
- **Household load**: a synthetic hourly profile scaled to your yearly use, or your own
  8,760 hourly values from a CSV (e.g. a Green Button export from your utility).
- **Battery dispatch**, hour by hour: charges only from surplus solar, discharges to cover the
  home, respects capacity, power limits, a minimum reserve and charge/discharge losses.
  A TOU mode holds stored solar for mid- and on-peak hours.
- **Ontario TOU billing**: 2025 weekday/weekend and statutory-holiday calendar, summer and
  winter peak windows, usage-based delivery charges, net-metering credit for exports.
- **Financials**: up-front cost, annual savings, simple payback and 25-year net present value
  with panel degradation and electricity price escalation.
- **Sizing sweep**: tries every combination of array and battery size, filters by budget and
  ranks by 25-year value (or payback).

## Run it

```bash
pip install -r requirements-dev.txt
uvicorn solar_sizer.api:app --reload        # open http://localhost:8000
pytest -q                                   # 15 tests
python -m solar_sizer.cli --pv 7 --battery 10
python -m solar_sizer.cli --size --budget 30000
```

For real solar data, get a free key at https://developer.nrel.gov/signup/ and set
`NREL_API_KEY`, then choose "NREL PVWatts" in the app or pass `--source pvwatts`.

## How it is checked

`tests/` covers the physics and the bookkeeping, not just that code runs:

- energy balance holds every hour (solar = direct use + battery charge + export;
  load = direct use + battery discharge + import; battery energy changes only by charge
  and discharge after losses);
- the battery never exceeds its capacity, power limit or reserve;
- the TOU calendar puts known dates and hours in the right price period;
- production is zero at night, higher in summer, never above nameplate, and higher for a
  south-facing than a north-facing roof;
- the sweep respects the budget and ranks correctly; the API rejects invalid input and
  explains a missing API key.

`scripts/validate_vs_pvwatts.py` compares the offline estimate against PVWatts for Waterloo,
Toronto and Ottawa, month by month, and plots the result.

## Assumptions to check

Prices and costs are inputs, not facts. Defaults: OEB TOU rates from Nov 1, 2024
(7.6 / 12.2 / 15.8 ¢/kWh), $0.035/kWh usage-based delivery, $2.80/W installed solar,
$1,000/kWh installed battery, $2,000 fixed install cost, 5% discount rate, 2%/yr electricity
price growth, 0.5%/yr panel degradation. Check current rates at oeb.ca before relying on
results.

## Layout

```
solar_sizer/
  production.py    solar position, offline estimate, PVWatts client
  load_tariff.py   household load profiles, Ontario TOU calendar and prices
  engine.py        hourly dispatch, bill and financial metrics, sizing sweep
  models.py        scenario configuration
  api.py           FastAPI backend (serves the web page)
  cli.py           command line
web/index.html     front end (Chart.js)
tests/             pytest suite
scripts/           validation against PVWatts
```
