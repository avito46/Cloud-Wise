"""Pure 30-day monthly cost comparison across IaaS, Reserved IaaS, PaaS, SaaS, and On-premise."""

from decimal import Decimal
from typing import Sequence

import config
from engine.scaling import instances_needed, simulate_iaas, simulate_paas


def _to_decimal(value: int | float | str | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _extras(option_key: str, storage_gb: Decimal, transfer_gb: Decimal) -> tuple[Decimal, Decimal]:
    storage = (
        storage_gb * config.STORAGE_PRICE_PER_GB_MONTH
        if option_key in config.STORAGE_APPLIES_TO
        else Decimal("0")
    )
    transfer = (
        transfer_gb * config.TRANSFER_PRICE_PER_GB
        if option_key in config.TRANSFER_APPLIES_TO
        else Decimal("0")
    )
    return storage, transfer


def break_even_month(servers: int, cloud_monthly: Decimal) -> int | None:
    """First month m >= 1 where capex*n + opex*n*m < cloud_monthly*m, else None."""
    capex = config.ON_PREM_CAPEX * Decimal(servers)
    opex = config.ON_PREM_MONTHLY_OPEX * Decimal(servers)
    savings_per_month = cloud_monthly - opex
    if savings_per_month <= 0:
        return None
    return int(capex // savings_per_month) + 1


def break_even_series(servers: int, cloud_monthly: Decimal) -> dict:
    """Precompute cumulative on-prem vs. cloud costs over months for charting."""
    cross = break_even_month(servers, cloud_monthly)
    capex = config.ON_PREM_CAPEX * Decimal(servers)
    opex = config.ON_PREM_MONTHLY_OPEX * Decimal(servers)

    if cross is None:
        horizon = config.BREAK_EVEN_DEFAULT_MONTHS
    else:
        horizon = max(
            config.BREAK_EVEN_DEFAULT_MONTHS,
            cross + config.BREAK_EVEN_EXTRA_MONTHS_AFTER,
        )

    step = max(1, horizon // config.BREAK_EVEN_CHART_STEPS)
    months = sorted(set(list(range(0, horizon + 1, step)) + [horizon] + ([cross] if cross else [])))

    return {
        "break_even_month": cross,
        "horizon_months": horizon,
        "months": months,
        "on_prem_cumulative": [capex + opex * Decimal(m) for m in months],
        "cloud_cumulative": [cloud_monthly * Decimal(m) for m in months],
    }


def compare_costs(
    rps_curve: Sequence[int | float | str | Decimal],
    users: int,
    storage_gb: int | float | str | Decimal,
    transfer_gb: int | float | str | Decimal,
) -> dict:
    """Return full monthly cost breakdown (Decimal values, unrounded) for all five options."""
    if len(rps_curve) != config.HOURS_PER_DAY:
        raise ValueError(f"Expected {config.HOURS_PER_DAY} hourly RPS values, got {len(rps_curve)}.")

    storage_dec = _to_decimal(storage_gb)
    transfer_dec = _to_decimal(transfer_gb)

    # 1. On-demand IaaS across Small, Medium, Large
    od_storage, od_transfer = _extras("iaas_on_demand", storage_dec, transfer_dec)
    iaas_on_demand_sizes = {}
    for size_key, size in config.IAAS_SIZES.items():
        sim = simulate_iaas(rps_curve, size_key)
        compute = (
            Decimal(sim["billed_instance_hours"])
            * size["price_per_hour"]
            * Decimal(config.DAYS_PER_MONTH)
        )
        iaas_on_demand_sizes[size_key] = {
            "key": size_key,
            "label": size["label"],
            "compute": compute,
            "storage": od_storage,
            "transfer": od_transfer,
            "total": compute + od_storage + od_transfer,
            "simulation": sim,
        }
    best_od = min(iaas_on_demand_sizes.values(), key=lambda item: item["total"])

    # 2. Reserved IaaS across Small, Medium, Large
    res_storage, res_transfer = _extras("iaas_reserved", storage_dec, transfer_dec)
    iaas_reserved_sizes = {}
    for size_key, size in config.IAAS_SIZES.items():
        sim = iaas_on_demand_sizes[size_key]["simulation"]
        peak = sim["peak_instances"]
        compute = (
            Decimal(peak)
            * size["price_per_hour"]
            * config.RESERVED_DISCOUNT_MULTIPLIER
            * Decimal(config.HOURS_PER_MONTH)
        )
        iaas_reserved_sizes[size_key] = {
            "key": size_key,
            "label": size["label"],
            "peak_instances": peak,
            "compute": compute,
            "storage": res_storage,
            "transfer": res_transfer,
            "total": compute + res_storage + res_transfer,
        }
    best_res = min(iaas_reserved_sizes.values(), key=lambda item: item["total"])

    # 3. PaaS
    paas_sim = simulate_paas(rps_curve)
    paas_storage, paas_transfer = _extras("paas", storage_dec, transfer_dec)
    paas_compute = (
        Decimal(paas_sim["billed_instance_hours"])
        * config.PAAS_PRICE_PER_HOUR
        * Decimal(config.DAYS_PER_MONTH)
    )
    paas = {
        "option": "paas",
        "label": "PaaS",
        "compute": paas_compute,
        "storage": paas_storage,
        "transfer": paas_transfer,
        "total": paas_compute + paas_storage + paas_transfer,
        "simulation": paas_sim,
    }

    # 4. SaaS
    saas_storage, saas_transfer = _extras("saas", storage_dec, transfer_dec)
    saas_compute = Decimal(users) * config.SAAS_PRICE_PER_USER_MONTH
    saas = {
        "option": "saas",
        "label": "SaaS",
        "compute": saas_compute,
        "storage": saas_storage,
        "transfer": saas_transfer,
        "total": saas_compute + saas_storage + saas_transfer,
    }

    # 5. On-premise
    on_prem_storage, on_prem_transfer = _extras("on_prem", storage_dec, transfer_dec)
    servers = max(instances_needed(r, config.ON_PREM_CAPACITY_RPS) for r in rps_curve)
    on_prem_compute = (
        (Decimal(servers) * config.ON_PREM_CAPEX) / Decimal(config.ON_PREM_AMORT_MONTHS)
        + Decimal(servers) * config.ON_PREM_MONTHLY_OPEX
    )
    on_prem = {
        "option": "on_prem",
        "label": "On-premise",
        "servers": servers,
        "compute": on_prem_compute,
        "storage": on_prem_storage,
        "transfer": on_prem_transfer,
        "total": on_prem_compute + on_prem_storage + on_prem_transfer,
    }

    options = {
        "iaas_on_demand": {
            "option": "iaas_on_demand",
            "label": f"On-demand IaaS ({best_od['label']})",
            "size": best_od["key"],
            "compute": best_od["compute"],
            "storage": best_od["storage"],
            "transfer": best_od["transfer"],
            "total": best_od["total"],
            "sizes": iaas_on_demand_sizes,
            "simulation": best_od["simulation"],
        },
        "iaas_reserved": {
            "option": "iaas_reserved",
            "label": f"Reserved IaaS ({best_res['label']})",
            "size": best_res["key"],
            "compute": best_res["compute"],
            "storage": best_res["storage"],
            "transfer": best_res["transfer"],
            "total": best_res["total"],
            "sizes": iaas_reserved_sizes,
        },
        "paas": paas,
        "saas": saas,
        "on_prem": on_prem,
    }

    public_cloud_keys = ("iaas_on_demand", "iaas_reserved", "paas", "saas")
    cheapest_public = min((options[k] for k in public_cloud_keys), key=lambda item: item["total"])
    cheapest_overall = min(options.values(), key=lambda item: item["total"])

    return {
        "options": options,
        "cheapest_public": cheapest_public["option"],
        "cheapest_overall": cheapest_overall["option"],
        "break_even_month": break_even_month(servers, cheapest_public["total"]),
    }
