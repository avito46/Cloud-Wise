from decimal import Decimal

from engine.costs import break_even_month, compare_costs

GOLDEN_RPS = [50] * 8 + [300] * 10 + [100] * 6


def test_golden_case_monthly_costs():
    result = compare_costs(GOLDEN_RPS, users=100, storage_gb=50, transfer_gb=100)
    opts = result["options"]

    assert opts["iaas_on_demand"]["size"] == "small"
    assert opts["iaas_on_demand"]["compute"] == Decimal("8400")
    assert opts["iaas_on_demand"]["storage"] == Decimal("100")
    assert opts["iaas_on_demand"]["transfer"] == Decimal("500")
    assert opts["iaas_on_demand"]["total"] == Decimal("9000")

    assert opts["iaas_reserved"]["size"] == "small"
    assert opts["iaas_reserved"]["compute"] == Decimal("8640")
    assert opts["iaas_reserved"]["storage"] == Decimal("100")
    assert opts["iaas_reserved"]["transfer"] == Decimal("500")
    assert opts["iaas_reserved"]["total"] == Decimal("9240")

    assert opts["paas"]["compute"] == Decimal("7740")
    assert opts["paas"]["storage"] == Decimal("100")
    assert opts["paas"]["transfer"] == Decimal("500")
    assert opts["paas"]["total"] == Decimal("8340")

    assert opts["saas"]["compute"] == Decimal("15000")
    assert opts["saas"]["storage"] == Decimal("0")
    assert opts["saas"]["transfer"] == Decimal("0")
    assert opts["saas"]["total"] == Decimal("15000")

    assert opts["on_prem"]["servers"] == 2
    assert opts["on_prem"]["storage"] == Decimal("0")
    assert opts["on_prem"]["transfer"] == Decimal("0")
    assert round(opts["on_prem"]["total"], 2) == Decimal("19333.33")

    assert result["cheapest_public"] == "paas"
    assert result["cheapest_overall"] == "paas"


def test_golden_iaas_sizes_are_all_evaluated():
    result = compare_costs(GOLDEN_RPS, users=100, storage_gb=50, transfer_gb=100)
    od_sizes = result["options"]["iaas_on_demand"]["sizes"]
    assert set(od_sizes.keys()) == {"small", "medium", "large"}
    assert od_sizes["small"]["total"] == Decimal("9000")
    assert od_sizes["medium"]["total"] == Decimal("11160")
    assert od_sizes["large"]["total"] == Decimal("16920")


def test_break_even_golden_both_inputs():
    # Golden doc: vs on-demand IaaS alone (₹9,000) -> month 161
    assert break_even_month(servers=2, cloud_monthly=Decimal("9000")) == 161

    # App default: vs cheapest public cloud option (PaaS ₹8,340) -> later month (206)
    result = compare_costs(GOLDEN_RPS, users=100, storage_gb=50, transfer_gb=100)
    assert result["break_even_month"] == 206
    assert result["break_even_month"] > 161


def test_break_even_never_when_cloud_not_above_opex():
    assert break_even_month(servers=2, cloud_monthly=Decimal("6000")) is None
    assert break_even_month(servers=2, cloud_monthly=Decimal("4000")) is None


def test_zero_traffic_costs():
    result = compare_costs([0] * 24, users=0, storage_gb=0, transfer_gb=0)
    opts = result["options"]
    assert opts["iaas_on_demand"]["total"] == Decimal("2880")  # 24 * 4 * 30
    assert opts["iaas_reserved"]["total"] == Decimal("1728")  # 1 * 4 * 0.6 * 720
    assert opts["paas"]["total"] == Decimal("4320")  # 24 * 6 * 30
    assert opts["saas"]["total"] == Decimal("0")
    assert result["cheapest_public"] == "saas"
    assert result["break_even_month"] is None
