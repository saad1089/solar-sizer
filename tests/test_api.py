from fastapi.testclient import TestClient

from solar_sizer.api import app

client = TestClient(app)


def test_simulate_endpoint():
    r = client.post("/api/simulate", json={"pv_kw": 6, "battery_kwh": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["annual_production_kwh"] > 0
    assert len(body["sample_day"]["soc_kwh"]) == 24
    assert len(body["summary"]["monthly"]["production_kwh"]) == 12


def test_size_endpoint():
    r = client.post("/api/size", json={"budget": 25000})
    assert r.status_code == 200
    assert r.json()["best"]["capex"] <= 25000


def test_rejects_bad_input():
    assert client.post("/api/simulate", json={"pv_kw": -1}).status_code == 422


def test_pvwatts_without_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("NREL_API_KEY", raising=False)
    r = client.post("/api/simulate", json={"source": "pvwatts", "latitude": 44.0})
    assert r.status_code == 400
    assert "NREL_API_KEY" in r.json()["detail"]
