import app as app_module
from engine.recommend import DEPLOYMENT_RULES, SERVICE_RULES, recommend


def _workload(**overrides):
    data = {
        "users": 100,
        "rps": [100] * 24,
        "storage_gb": 50,
        "transfer_gb": 100,
        "os_control": False,
        "campus_data": False,
        "custom_code": True,
        "shared_community": False,
    }
    data.update(overrides)
    return data


def test_deployment_rules_first_match_wins():
    # Rule 1: campus + peak > 2 * avg -> hybrid (beats private and community)
    # 18 hours at 50, 6 hours at 300 -> avg = 112.5, peak = 300 > 225
    bursty = [50] * 18 + [300] * 6
    rec = recommend(_workload(campus_data=True, shared_community=True, rps=bursty))
    assert rec["deployment"] == "hybrid"
    assert rec["deployment_rule"] == 1
    assert "300" in rec["deployment_reason"]

    # Rule 2 boundary: peak == 2 * avg -> private (strictly > required for hybrid)
    # 12 hours at 0, 12 hours at 200 -> avg = 100, peak = 200 == 2 * avg
    boundary = [0] * 12 + [200] * 12
    rec = recommend(_workload(campus_data=True, shared_community=True, rps=boundary))
    assert rec["deployment"] == "private"
    assert rec["deployment_rule"] == 2
    assert "yes" in rec["deployment_reason"]

    # Rule 3: community when not campus
    rec = recommend(_workload(campus_data=False, shared_community=True))
    assert rec["deployment"] == "community"
    assert rec["deployment_rule"] == 3

    # Rule 4: public default
    rec = recommend(_workload(campus_data=False, shared_community=False))
    assert rec["deployment"] == "public"
    assert rec["deployment_rule"] == 4


def test_service_rules_first_match_wins():
    # Rule 1: OS control beats SaaS
    rec = recommend(_workload(os_control=True, custom_code=False, campus_data=False))
    assert rec["service"] == "IaaS"
    assert rec["service_rule"] == 1
    assert "OS control is yes" in rec["service_reason"]

    # Rule 2: no custom code and not campus -> SaaS
    rec = recommend(_workload(os_control=False, custom_code=False, campus_data=False, users=250))
    assert rec["service"] == "SaaS"
    assert rec["service_rule"] == 2
    assert "250" in rec["service_reason"]

    # Rule 3: campus data -> IaaS even without OS control or custom code
    rec = recommend(_workload(os_control=False, custom_code=False, campus_data=True))
    assert rec["service"] == "IaaS"
    assert rec["service_rule"] == 3
    assert "Campus data is yes" in rec["service_reason"]

    # Rule 4: otherwise -> PaaS
    rec = recommend(_workload(os_control=False, custom_code=True, campus_data=False))
    assert rec["service"] == "PaaS"
    assert rec["service_rule"] == 4
    assert "custom code is yes" in rec["service_reason"]


def test_how_we_decide_renders_live_rules_and_assumptions():
    client = app_module.app.test_client()
    resp = client.get("/how-we-decide")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    for rule in DEPLOYMENT_RULES:
        assert rule["label"] in body
    for rule in SERVICE_RULES:
        assert rule["label"] in body
    assert "one instance at a time" in body
    assert "SLA breach definition" in body
    assert "Storage and data-transfer charges" in body


def test_form_post_valid_and_invalid():
    client = app_module.app.test_client()

    # Valid submit using template without explicit 24 inputs
    resp = client.post(
        "/",
        data={
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "template": "college_erp",
            "campus_data": "on",
            "custom_code": "on",
        },
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Hybrid" in body
    assert "IaaS" in body

    # Invalid submit returns 400 with field errors
    bad_resp = client.post(
        "/",
        data={
            "users": "-5",
            "storage_gb": "NaN",
            "transfer_gb": "inf",
            "rps": ["10"] * 24,
        },
    )
    assert bad_resp.status_code == 400
    bad_body = bad_resp.get_data(as_text=True)
    assert "Users cannot be negative." in bad_body
    assert "cannot be NaN or infinity." in bad_body
