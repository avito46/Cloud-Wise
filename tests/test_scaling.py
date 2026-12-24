from decimal import Decimal
import pytest

from engine.scaling import instances_needed, simulate_iaas, simulate_paas

GOLDEN_RPS = [50] * 8 + [300] * 10 + [100] * 6


def test_golden_iaas_small_scaling():
    sim = simulate_iaas(GOLDEN_RPS, "small")
    assert sim["need"] == [1] * 8 + [5] * 10 + [2] * 6
    assert sim["provisioned"] == sim["need"]
    assert sim["breach_hours"] == [8]
    assert sim["overloaded_hours"] == [8]  # 300 > 1 * 100
    assert sim["billed_instance_hours"] == 70
    assert sim["fixed_instance_hours"] == 120
    assert round(sim["waste_pct"], 1) == Decimal("41.7")
    assert sim["money_saved"] == Decimal("6000")


def test_golden_paas_scaling():
    sim = simulate_paas(GOLDEN_RPS)
    assert sim["need"] == [1] * 8 + [3] * 10 + [1] * 6
    assert sim["provisioned"] == [1] * 8 + [2, 3] + [3] * 8 + [1] * 6
    assert sim["serving"] == [1] * 8 + [1, 2] + [3] * 8 + [1] * 6
    assert sim["breach_hours"] == [8, 9]
    assert sim["overloaded_hours"] == [8]  # h=8: 300 > 1*150; h=9: 300 <= 2*150
    assert sim["billed_instance_hours"] == 43


def test_zero_traffic_uses_minimum_instance():
    rps = [0] * 24
    iaas = simulate_iaas(rps, "small")
    paas = simulate_paas(rps)

    for sim in (iaas, paas):
        assert sim["need"] == [1] * 24
        assert sim["provisioned"] == [1] * 24
        assert sim["serving"] == [1] * 24
        assert sim["breach_hours"] == []
        assert sim["overloaded_hours"] == []
        assert sim["waste_pct"] == Decimal("0")
        assert sim["money_saved"] == Decimal("0")


def test_exact_capacity_boundaries():
    # Small capacity 100 * 0.70 = 70 req/s exact
    assert instances_needed(0, 100) == 1
    assert instances_needed(70, 100) == 1
    assert instances_needed(Decimal("70.01"), 100) == 2
    assert instances_needed(140, 100) == 2
    assert instances_needed(210, 100) == 3

    # PaaS capacity 150 * 0.70 = 105 req/s exact
    assert instances_needed(105, 150) == 1
    assert instances_needed(106, 150) == 2

    # Medium 200 * 0.70 = 140; Large 400 * 0.70 = 280
    assert instances_needed(140, 200) == 1
    assert instances_needed(141, 200) == 2
    assert instances_needed(280, 400) == 1
    assert instances_needed(281, 400) == 2


def test_flat_curve_has_no_waste_or_breaches():
    rps = [200] * 24
    iaas = simulate_iaas(rps, "small")
    paas = simulate_paas(rps)

    assert iaas["need"] == [3] * 24
    assert iaas["breach_hours"] == []
    assert iaas["waste_pct"] == Decimal("0")
    assert iaas["money_saved"] == Decimal("0")

    assert paas["need"] == [2] * 24
    assert paas["provisioned"] == [2] * 24
    assert paas["serving"] == [2] * 24
    assert paas["breach_hours"] == []
    assert paas["waste_pct"] == Decimal("0")


def test_spike_at_hour_0_wraps_from_hour_23():
    rps = [300] + [50] * 23

    iaas = simulate_iaas(rps, "small")
    assert iaas["need"][0] == 5
    assert iaas["need"][23] == 1
    assert iaas["serving"][0] == 1
    assert iaas["breach_hours"] == [0]
    assert iaas["overloaded_hours"] == [0]

    paas = simulate_paas(rps)
    assert paas["need"][0] == 3
    assert paas["need"][23] == 1
    # PaaS can scale from 1 (hour 23) to at most 2 at hour 0; serving is min(2, 1) = 1.
    assert paas["provisioned"][0] == 2
    assert paas["serving"][0] == 1
    assert paas["breach_hours"] == [0]
    assert paas["overloaded_hours"] == [0]


def test_rejects_wrong_curve_length():
    with pytest.raises(ValueError, match="24"):
        simulate_iaas([100] * 23, "small")
    with pytest.raises(ValueError, match="24"):
        simulate_paas([100] * 25)
