"""Shared workload input validator used by both the HTML form and the JSON API."""

from decimal import Decimal, InvalidOperation
import re

import config

_SPLIT_RE = re.compile(r"[\s,;]+")
_TRUE_STRINGS = {"true", "on", "1", "yes"}
_FALSE_STRINGS = {"false", "off", "0", "no", ""}


def _parse_decimal(raw, label: str, max_value: Decimal) -> tuple[Decimal | None, str | None]:
    if isinstance(raw, bool) or raw is None:
        return None, f"{label} must be a number."
    text = str(raw).strip()
    if not text:
        return None, f"{label} is required."
    if len(text) > config.MAX_NUMBER_STR_LEN:
        return None, f"{label} is absurdly large."
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None, f"{label} must be a valid number."
    if not value.is_finite():
        return None, f"{label} cannot be NaN or infinity."
    if value < 0:
        return None, f"{label} cannot be negative."
    if value > max_value:
        return None, f"{label} cannot exceed {max_value:,}."
    return value, None


def _parse_users(raw) -> tuple[int | None, str | None]:
    value, err = _parse_decimal(raw, "Users", Decimal(config.MAX_USERS))
    if err:
        return None, err
    if value != value.to_integral_value():
        return None, "Users must be a whole number."
    return int(value), None


def _parse_bool(raw, label: str) -> tuple[bool | None, str | None]:
    if raw is None:
        return False, None
    if isinstance(raw, bool):
        return raw, None
    if isinstance(raw, str):
        lowered = raw.strip().lower()
        if lowered in _TRUE_STRINGS:
            return True, None
        if lowered in _FALSE_STRINGS:
            return False, None
    return None, f"{label} must be true or false."


def _parse_rps(raw_rps, template_key: str | None) -> tuple[list[Decimal] | None, str | None]:
    # Allow selecting a named template when no explicit curve values are supplied.
    if raw_rps is None or (isinstance(raw_rps, str) and not raw_rps.strip()):
        if template_key and template_key in config.TRAFFIC_TEMPLATES:
            return [Decimal(v) for v in config.TRAFFIC_TEMPLATES[template_key]["rps"]], None
        return None, f"Provide exactly {config.HOURS_PER_DAY} hourly traffic values."

    if isinstance(raw_rps, str):
        items = [part for part in _SPLIT_RE.split(raw_rps.strip()) if part]
    elif isinstance(raw_rps, (list, tuple)):
        items = list(raw_rps)
    else:
        return None, f"Traffic curve must be a list of {config.HOURS_PER_DAY} numbers."

    if len(items) != config.HOURS_PER_DAY:
        return None, (
            f"Traffic curve must have exactly {config.HOURS_PER_DAY} hourly values "
            f"(got {len(items)})."
        )

    parsed: list[Decimal] = []
    for hour, item in enumerate(items):
        val, err = _parse_decimal(item, f"Hour {hour}", config.MAX_RPS)
        if err:
            return None, err
        parsed.append(val)
    return parsed, None


def validate_workload(raw: dict) -> tuple[dict | None, dict[str, str]]:
    """Validate workload input from form or API; returns (cleaned_data, field_errors)."""
    if not isinstance(raw, dict):
        return None, {"form": "Request body must be a JSON object."}

    errors: dict[str, str] = {}

    users, err = _parse_users(raw.get("users"))
    if err:
        errors["users"] = err

    template_key = raw.get("template")
    if isinstance(template_key, str):
        template_key = template_key.strip() or None
    elif template_key is not None:
        errors["template"] = "Template must be a string."
        template_key = None

    if template_key and template_key not in config.TRAFFIC_TEMPLATES:
        errors["template"] = f"Unknown template '{template_key}'."

    rps, err = _parse_rps(raw.get("rps"), template_key)
    if err:
        errors["rps"] = err

    storage_gb, err = _parse_decimal(raw.get("storage_gb"), "Storage (GB)", config.MAX_STORAGE_GB)
    if err:
        errors["storage_gb"] = err

    transfer_gb, err = _parse_decimal(raw.get("transfer_gb"), "Data out (GB)", config.MAX_TRANSFER_GB)
    if err:
        errors["transfer_gb"] = err

    os_control, err = _parse_bool(raw.get("os_control"), "OS control")
    if err:
        errors["os_control"] = err

    campus_data, err = _parse_bool(raw.get("campus_data"), "Campus data")
    if err:
        errors["campus_data"] = err

    custom_code, err = _parse_bool(raw.get("custom_code"), "Custom code")
    if err:
        errors["custom_code"] = err

    shared_community, err = _parse_bool(raw.get("shared_community"), "Shared community")
    if err:
        errors["shared_community"] = err

    if errors:
        return None, errors

    return (
        {
            "users": users,
            "rps": rps,
            "storage_gb": storage_gb,
            "transfer_gb": transfer_gb,
            "os_control": os_control,
            "campus_data": campus_data,
            "custom_code": custom_code,
            "shared_community": shared_community,
        },
        {},
    )
