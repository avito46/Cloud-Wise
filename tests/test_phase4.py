import json
import re

import app as app_module

GOLDEN_RPS = [50] * 8 + [300] * 10 + [100] * 6


def _extract_simulations_json(html: str) -> dict:
    match = re.search(
        r'<script id="simulations-data" type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    assert match, "simulations-data JSON script block not found"
    return json.loads(match.group(1))


def test_golden_cost_table_and_simulator_payload():
    client = app_module.app.test_client()
    resp = client.post(
        "/",
        data={
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "rps": [str(v) for v in GOLDEN_RPS],
            "custom_code": "on",
        },
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    # All 5 options with compute, storage, transfer, and rounded totals
    for expected in ("₹9,000", "₹9,240", "₹8,340", "₹15,000", "₹19,333.33", "₹100", "₹500"):
        assert expected in body

    # All 3 IaaS sizes shown
    for size_label in ("Small", "Medium", "Large"):
        assert size_label in body

    # Precomputed simulator payload for all 3 IaaS sizes + PaaS
    sims = _extract_simulations_json(body)
    assert set(sims.keys()) == {"iaas_small", "iaas_medium", "iaas_large", "paas"}

    assert sims["iaas_small"]["waste_pct"] == "41.7%"
    assert sims["iaas_small"]["money_saved"] == "₹6,000"
    assert sims["iaas_small"]["breach_hours"] == [8]

    assert sims["paas"]["breach_hours"] == [8, 9]
    assert sims["paas"]["overloaded_hours"] == [8]


def test_campus_rule_labels_conflicting_rows_without_hiding_them():
    client = app_module.app.test_client()
    resp = client.post(
        "/",
        data={
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "rps": [str(v) for v in GOLDEN_RPS],
            "campus_data": "on",
            "custom_code": "on",
        },
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    # Every option row stays visible
    for label in ("On-demand IaaS", "Reserved IaaS", "PaaS", "SaaS", "On-premise"):
        assert label in body

    # Conflicting rows carry explicit campus conflict labels
    assert "Conflicts with campus rule" in body
