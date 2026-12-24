"""Automatic mixed IaaS plan optimizer: reserved base load + on-demand peaks."""

from decimal import Decimal
from typing import Sequence

import config
from engine.scaling import instances_needed


def _to_decimal(value: int | float | str | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _extras(storage_gb: Decimal, transfer_gb: Decimal) -> tuple[Decimal, Decimal]:
    storage = (
        storage_gb * config.STORAGE_PRICE_PER_GB_MONTH
        if "iaas_mixed" in config.STORAGE_APPLIES_TO
        else Decimal("0")
    )
    transfer = (
        transfer_gb * config.TRANSFER_PRICE_PER_GB
        if "iaas_mixed" in config.TRANSFER_APPLIES_TO
        else Decimal("0")
    )
    return storage, transfer


def find_best_mixed_plan(
    rps_curve: Sequence[int | float | str | Decimal],
    storage_gb: int | float | str | Decimal,
    transfer_gb: int | float | str | Decimal,
) -> dict:
    """For each IaaS size, try R = 0..peak reserved instances and return the cheapest mix."""
    if len(rps_curve) != config.HOURS_PER_DAY:
        raise ValueError(f"Expected {config.HOURS_PER_DAY} hourly RPS values, got {len(rps_curve)}.")

    storage, transfer = _extras(_to_decimal(storage_gb), _to_decimal(transfer_gb))
    days = Decimal(config.DAYS_PER_MONTH)
    hours_month = Decimal(config.HOURS_PER_MONTH)
    discount = config.RESERVED_DISCOUNT_MULTIPLIER

    per_size = {}
    for size_key, size in config.IAAS_SIZES.items():
        capacity = size["capacity_rps"]
        price = size["price_per_hour"]
        need = [instances_needed(r, capacity) for r in rps_curve]
        peak = max(need)

        best_for_size = None
        for reserved_count in range(peak + 1):
            compute_reserved = Decimal(reserved_count) * price * discount * hours_month
            excess_hours = sum(max(0, n - reserved_count) for n in need)
            compute_on_demand = Decimal(excess_hours) * price * days
            compute = compute_reserved + compute_on_demand
            candidate = {
                "size": size_key,
                "label": size["label"],
                "reserved_instances": reserved_count,
                "peak_instances": peak,
                "on_demand_instance_hours_per_day": excess_hours,
                "compute_reserved": compute_reserved,
                "compute_on_demand": compute_on_demand,
                "compute": compute,
                "storage": storage,
                "transfer": transfer,
                "total": compute + storage + transfer,
            }
            if best_for_size is None or candidate["total"] < best_for_size["total"]:
                best_for_size = candidate
        per_size[size_key] = best_for_size

    cheapest = min(per_size.values(), key=lambda item: item["total"])
    return {**cheapest, "sizes": per_size}
