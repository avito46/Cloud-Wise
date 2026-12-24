from decimal import Decimal
import json
import re
import pytest

import app as app_module
from engine.costs import break_even_series
from engine.mixed import find_best_mixed_plan

GOLDEN_RPS = [50] * 8 + [300] * 10 + [100] * 6


def test_golden_mixed_plan():
    plan = find_best_mixed_plan(GOLDEN_RPS, storage_gb=50, transfer_gb=100)
    assert plan["size"] == "small"
    assert plan["label"] == "Small"
    assert plan["reserved_instances"] == 2
    assert plan["peak_instances"] == 5
    assert plan["compute_reserved"] == Decimal("3456")
    assert plan["compute_on_demand"] == Decimal("3600")
    assert plan["compute"] == Decimal("7056")
    assert plan["storage"] == Decimal("100")
    assert plan["transfer"] == Decimal("500")
    assert plan["total"] == Decimal("7656")
    assert set(plan["sizes"].keys()) == {"small", "medium", "large"}


def test_mixed_plan_edge_cases():
    # Flat curve: reserving full peak is always cheaper than paying on-demand (40% off).
    flat = find_best_mixed_plan([200] * 24, storage_gb=0, transfer_gb=0)
    assert flat["reserved_instances"] == flat["peak_instances"]

    # Zero traffic: minimum 1 instance reserved all month.
    zero = find_best_mixed_plan([0] * 24, storage_gb=0, transfer_gb=0)
    assert zero["size"] == "small"
    assert zero["reserved_instances"] == 1
    assert zero["total"] == Decimal("1728")  # 1 * 4 * 0.6 * 720

    with pytest.raises(ValueError, match="24"):
        find_best_mixed_plan([10] * 23, storage_gb=0, transfer_gb=0)


def test_break_even_series_golden_and_never():
    # Vs on-demand IaaS alone (₹9,000) -> month 161
    s_iaas = break_even_series(servers=2, cloud_monthly=Decimal("9000"))
    assert s_iaas["break_even_month"] == 161
    assert 161 in s_iaas["months"]
    idx = s_iaas["months"].index(161)
    assert s_iaas["on_prem_cumulative"][idx] < s_iaas["cloud_cumulative"][idx]

    # Vs cheapest public cloud (PaaS ₹8,340) -> month 206
    s_paas = break_even_series(servers=2, cloud_monthly=Decimal("8340"))
    assert s_paas["break_even_month"] == 206
    idx2 = s_paas["months"].index(206)
    assert s_paas["on_prem_cumulative"][idx2] < s_paas["cloud_cumulative"][idx2]

    # Never breaks even
    s_never = break_even_series(servers=2, cloud_monthly=Decimal("5000"))
    assert s_never["break_even_month"] is None
    assert s_never["horizon_months"] == 60
    assert s_never["on_prem_cumulative"][-1] > s_never["cloud_cumulative"][-1]


def test_ui_and_api_include_mixed_plan_breakeven_and_pdf_export():
    client = app_module.app.test_client()

    api_resp = client.post(
        "/api/estimate",
        json={
            "users": 100,
            "rps": GOLDEN_RPS,
            "storage_gb": 50,
            "transfer_gb": 100,
            "custom_code": True,
        },
    )
    assert api_resp.status_code == 200
    data = api_resp.get_json()
    assert data["mixed_plan"]["reserved_instances"] == 2
    assert data["mixed_plan"]["size"] == "small"
    assert data["mixed_plan"]["total"] == 7656
    assert data["break_even"]["break_even_month"] == 206

    page = client.post(
        "/",
        data={
            "users": "100",
            "storage_gb": "50",
            "transfer_gb": "100",
            "rps": [str(v) for v in GOLDEN_RPS],
            "custom_code": "on",
        },
    )
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "₹7,656" in body
    assert "2 reserved Small" in body
    assert "month 206" in body
    assert "Export PDF" in body
    match = re.search(
        r'<script id="breakeven-data" type="application/json">(.*?)</script>',
        body,
        re.S,
    )
    assert match
    be_json = json.loads(match.group(1))
    assert be_json["break_even_month"] == 206
