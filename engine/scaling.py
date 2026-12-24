"""Pure 24-hour elastic scaling simulator for IaaS and PaaS."""

from decimal import Decimal, ROUND_CEILING
from typing import Sequence

import config


def _to_decimal(value: int | float | str | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def instances_needed(rps: int | float | str | Decimal, capacity_rps: int) -> int:
    """Return ceil(rps / (capacity * target_utilisation)), at least MIN_INSTANCES."""
    rps_dec = _to_decimal(rps)
    effective_capacity = Decimal(capacity_rps) * config.TARGET_UTILISATION
    raw = int((rps_dec / effective_capacity).to_integral_value(rounding=ROUND_CEILING))
    return max(config.MIN_INSTANCES, raw)


def _build_result(
    rps_curve: Sequence[int | float | str | Decimal],
    need: list[int],
    provisioned: list[int],
    capacity_rps: int,
    price_per_hour: Decimal,
    mode: str,
    label: str,
) -> dict:
    hours = len(need)
    peak_need = max(need)
    fixed_instance_hours = peak_need * hours
    needed_instance_hours = sum(need)
    billed_instance_hours = sum(provisioned)

    hourly = []
    breach_hours = []
    overloaded_hours = []

    for h in range(hours):
        prev_prov = provisioned[(h - config.SCALE_UP_DELAY_HOURS) % hours]
        serving_h = min(provisioned[h], prev_prov)
        rps_h = _to_decimal(rps_curve[h])
        sla_breach = serving_h < need[h]
        overloaded = rps_h > Decimal(serving_h * capacity_rps)

        if sla_breach:
            breach_hours.append(h)
        if overloaded:
            overloaded_hours.append(h)

        hourly.append(
            {
                "hour": h,
                "rps": rps_h,
                "need": need[h],
                "provisioned": provisioned[h],
                "serving": serving_h,
                "billed": provisioned[h],
                "fixed": peak_need,
                "sla_breach": sla_breach,
                "overloaded": overloaded,
            }
        )

    waste_pct = (
        Decimal(fixed_instance_hours - needed_instance_hours)
        / Decimal(fixed_instance_hours)
        * Decimal("100")
    )
    money_saved = (
        Decimal(fixed_instance_hours - billed_instance_hours)
        * price_per_hour
        * Decimal(config.DAYS_PER_MONTH)
    )

    return {
        "mode": mode,
        "label": label,
        "capacity_rps": capacity_rps,
        "price_per_hour": price_per_hour,
        "peak_instances": peak_need,
        "fixed_instance_hours": fixed_instance_hours,
        "needed_instance_hours": needed_instance_hours,
        "billed_instance_hours": billed_instance_hours,
        "waste_pct": waste_pct,
        "money_saved": money_saved,
        "breach_hours": breach_hours,
        "overloaded_hours": overloaded_hours,
        "need": need,
        "provisioned": provisioned,
        "serving": [row["serving"] for row in hourly],
        "billed": [row["billed"] for row in hourly],
        "hourly": hourly,
    }


def simulate_iaas(
    rps_curve: Sequence[int | float | str | Decimal],
    size_key: str,
) -> dict:
    """Simulate elastic scaling for an IaaS VM size (instant target provisioning, 1h serving lag)."""
    if len(rps_curve) != config.HOURS_PER_DAY:
        raise ValueError(f"Expected {config.HOURS_PER_DAY} hourly RPS values, got {len(rps_curve)}.")
    size = config.IAAS_SIZES[size_key]
    capacity = size["capacity_rps"]
    need = [instances_needed(r, capacity) for r in rps_curve]
    provisioned = list(need)
    return _build_result(
        rps_curve=rps_curve,
        need=need,
        provisioned=provisioned,
        capacity_rps=capacity,
        price_per_hour=size["price_per_hour"],
        mode=f"iaas_{size_key}",
        label=f"IaaS {size['label']}",
    )


def simulate_paas(rps_curve: Sequence[int | float | str | Decimal]) -> dict:
    """Simulate PaaS scaling (+1 instance/hour cap, immediate scale-down) across repeating 24h cycle."""
    hours = config.HOURS_PER_DAY
    if len(rps_curve) != hours:
        raise ValueError(f"Expected {hours} hourly RPS values, got {len(rps_curve)}.")
    capacity = config.PAAS_CAPACITY_RPS
    need = [instances_needed(r, capacity) for r in rps_curve]

    # Starting from the upper bound (need) converges monotonically to the steady-state cycle.
    provisioned = list(need)
    for _ in range(hours + 1):
        changed = False
        for h in range(hours):
            prev_prov = provisioned[(h - config.SCALE_UP_DELAY_HOURS) % hours]
            updated = min(need[h], prev_prov + 1)
            if updated != provisioned[h]:
                provisioned[h] = updated
                changed = True
        if not changed:
            break

    return _build_result(
        rps_curve=rps_curve,
        need=need,
        provisioned=provisioned,
        capacity_rps=capacity,
        price_per_hour=config.PAAS_PRICE_PER_HOUR,
        mode="paas",
        label="PaaS",
    )
