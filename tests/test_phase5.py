from datetime import datetime, timezone
import psycopg

import app as app_module
import db

GOLDEN_RPS = [50] * 8 + [300] * 10 + [100] * 6


def _install_fake_db(monkeypatch):
    store = {}

    def fake_save(name, payload):
        sid = f"tok_{len(store) + 1}_abcdefghijkl"
        store[sid] = {
            "id": sid,
            "name": name,
            "payload": payload,
            "created_at": datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc),
        }
        return sid

    def fake_get(sid):
        return store.get(sid)

    def fake_list(limit=50):
        return [
            {"id": v["id"], "name": v["name"], "created_at": v["created_at"]}
            for v in reversed(list(store.values()))
        ][:limit]

    monkeypatch.setattr(db, "save_scenario", fake_save)
    monkeypatch.setattr(db, "get_scenario", fake_get)
    monkeypatch.setattr(db, "list_scenarios", fake_list)
    return store


def test_api_estimate_golden_case():
    client = app_module.app.test_client()
    resp = client.post(
        "/api/estimate",
        json={
            "users": 100,
            "rps": GOLDEN_RPS,
            "storage_gb": 50,
            "transfer_gb": 100,
            "os_control": False,
            "campus_data": False,
            "custom_code": True,
            "shared_community": False,
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()

    assert data["recommendation"]["service"] == "PaaS"
    assert data["recommendation"]["deployment"] == "public"
    assert data["options"]["iaas_on_demand"]["total"] == 9000
    assert data["options"]["iaas_reserved"]["total"] == 9240
    assert data["options"]["paas"]["total"] == 8340
    assert data["options"]["saas"]["total"] == 15000
    assert data["options"]["on_prem"]["total"] == 19333.33
    assert data["options"]["on_prem"]["servers"] == 2
    assert data["cheapest_public"] == "paas"
    assert data["break_even_month"] == 206
    assert data["simulations"]["iaas_small"]["breach_hours"] == [8]
    assert data["simulations"]["paas"]["breach_hours"] == [8, 9]


def test_api_estimate_template_and_400_errors():
    client = app_module.app.test_client()

    ok = client.post(
        "/api/estimate",
        json={"users": 50, "template": "college_erp", "storage_gb": 10, "transfer_gb": 20},
    )
    assert ok.status_code == 200

    bad_json = client.post("/api/estimate", data="not json", content_type="application/json")
    assert bad_json.status_code == 400
    assert "error" in bad_json.get_json()

    bad_fields = client.post(
        "/api/estimate",
        json={"users": -3, "rps": [10] * 10, "storage_gb": "NaN", "transfer_gb": "inf"},
    )
    assert bad_fields.status_code == 400
    body = bad_fields.get_json()
    assert set(body["fields"].keys()) >= {"users", "rps", "storage_gb", "transfer_gb"}


def test_save_view_and_compare_scenarios(monkeypatch):
    store = _install_fake_db(monkeypatch)
    client = app_module.app.test_client()

    r1 = client.post(
        "/scenario",
        data={
            "name": "Golden Case",
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "rps": [str(v) for v in GOLDEN_RPS],
            "custom_code": "on",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 302
    assert len(store) == 1
    loc1 = r1.headers["Location"]
    sid1 = loc1.rsplit("/", 1)[-1]

    page1 = client.get(loc1)
    assert page1.status_code == 200
    assert "Golden Case" in page1.get_data(as_text=True)
    assert "₹8,340" in page1.get_data(as_text=True)

    r2 = client.post(
        "/scenario",
        data={
            "name": "Campus ERP",
            "users": "200",
            "storage_gb": "80",
            "transfer_gb": "150",
            "template": "college_erp",
            "campus_data": "on",
            "custom_code": "on",
        },
        follow_redirects=False,
    )
    sid2 = r2.headers["Location"].rsplit("/", 1)[-1]

    cmp_resp = client.get(f"/compare?a={sid1}&b={sid2}")
    assert cmp_resp.status_code == 200
    cmp_body = cmp_resp.get_data(as_text=True)
    assert "Golden Case" in cmp_body
    assert "Campus ERP" in cmp_body
    assert "Difference (B − A)" in cmp_body

    missing_cmp = client.get(f"/compare?a={sid1}&b=does_not_exist")
    assert missing_cmp.status_code == 404
    assert "could not be found" in missing_cmp.get_data(as_text=True)


def test_unknown_scenario_and_db_failure_return_clean_errors(monkeypatch):
    _install_fake_db(monkeypatch)
    client = app_module.app.test_client()

    not_found = client.get("/scenario/unknown-id-123")
    assert not_found.status_code == 404
    assert "Scenario not found" in not_found.get_data(as_text=True)

    def fail_db(*_args, **_kwargs):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(db, "save_scenario", fail_db)
    monkeypatch.setattr(db, "get_scenario", fail_db)
    monkeypatch.setattr(db, "list_scenarios", fail_db)

    save_fail = client.post(
        "/scenario",
        data={
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "rps": [str(v) for v in GOLDEN_RPS],
        },
    )
    assert save_fail.status_code == 503
    assert "Database unavailable" in save_fail.get_data(as_text=True)
    assert "connection refused" not in save_fail.get_data(as_text=True)

    get_fail = client.get("/scenario/any-id")
    assert get_fail.status_code == 503

    cmp_fail = client.get("/compare")
    assert cmp_fail.status_code == 503


def test_unknown_route_renders_clean_404():
    client = app_module.app.test_client()
    resp = client.get("/definitely-not-a-page")
    assert resp.status_code == 404
    assert "Page not found" in resp.get_data(as_text=True)
