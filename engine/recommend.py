"""Pure rule-based recommendation engine (single source for advice and /how-we-decide)."""

from decimal import Decimal

import config


def _yes_no(flag: bool) -> str:
    return "yes" if flag else "no"


def _fmt_rps(value: Decimal) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _stats(workload: dict) -> tuple[Decimal, Decimal]:
    rps = [Decimal(str(v)) for v in workload["rps"]]
    peak = max(rps)
    avg = sum(rps) / Decimal(len(rps))
    return peak, avg


def _is_bursty(workload: dict) -> bool:
    rps = [Decimal(str(v)) for v in workload["rps"]]
    peak = max(rps)
    return Decimal(len(rps)) * peak > config.HYBRID_PEAK_TO_AVG_RATIO * sum(rps)


DEPLOYMENT_RULES = (
    {
        "order": 1,
        "result": "hybrid",
        "label": "Hybrid",
        "condition": f"Campus data is required AND peak RPS > {config.HYBRID_PEAK_TO_AVG_RATIO} × average RPS",
        "match": lambda w: bool(w["campus_data"]) and _is_bursty(w),
        "reason": lambda w, peak, avg: (
            f"Campus data is {_yes_no(w['campus_data'])}, and peak traffic "
            f"({_fmt_rps(peak)} req/s) exceeds {config.HYBRID_PEAK_TO_AVG_RATIO}× your average "
            f"({_fmt_rps(avg)} req/s), so keep sensitive data on campus and burst peaks to public cloud."
        ),
    },
    {
        "order": 2,
        "result": "private",
        "label": "Private",
        "condition": "Campus data is required",
        "match": lambda w: bool(w["campus_data"]),
        "reason": lambda w, peak, avg: (
            f"Campus data is {_yes_no(w['campus_data'])}, and peak traffic "
            f"({_fmt_rps(peak)} req/s) is at most {config.HYBRID_PEAK_TO_AVG_RATIO}× your average "
            f"({_fmt_rps(avg)} req/s), so a dedicated private cloud keeps everything on campus."
        ),
    },
    {
        "order": 3,
        "result": "community",
        "label": "Community",
        "condition": "Shared by several colleges or organisations with common needs",
        "match": lambda w: bool(w["shared_community"]),
        "reason": lambda w, peak, avg: (
            f"Shared community use is {_yes_no(w['shared_community'])} and campus data is "
            f"{_yes_no(w['campus_data'])}, so a community cloud shared across organisations fits best."
        ),
    },
    {
        "order": 4,
        "result": "public",
        "label": "Public",
        "condition": "Otherwise (default)",
        "match": lambda w: True,
        "reason": lambda w, peak, avg: (
            f"Campus data is {_yes_no(w['campus_data'])} and shared community use is "
            f"{_yes_no(w['shared_community'])}, so public cloud gives full elasticity and pay-as-you-go pricing."
        ),
    },
)

SERVICE_RULES = (
    {
        "order": 1,
        "result": "IaaS",
        "label": "IaaS",
        "condition": "OS-level control is needed",
        "match": lambda w: bool(w["os_control"]),
        "reason": lambda w, peak, avg: (
            f"OS control is {_yes_no(w['os_control'])} (custom code: {_yes_no(w['custom_code'])}, "
            f"campus data: {_yes_no(w['campus_data'])}), which requires full VM access provided by IaaS."
        ),
    },
    {
        "order": 2,
        "result": "SaaS",
        "label": "SaaS",
        "condition": "No custom code needed AND data need not stay on campus",
        "match": lambda w: (not bool(w["custom_code"])) and (not bool(w["campus_data"])),
        "reason": lambda w, peak, avg: (
            f"OS control is {_yes_no(w['os_control'])}, custom code is {_yes_no(w['custom_code'])}, "
            f"and campus data is {_yes_no(w['campus_data'])} for {w['users']} user(s), "
            f"so a turnkey SaaS subscription avoids building or managing infrastructure."
        ),
    },
    {
        "order": 3,
        "result": "IaaS",
        "label": "IaaS",
        "condition": "Campus data is required",
        "match": lambda w: bool(w["campus_data"]),
        "reason": lambda w, peak, avg: (
            f"Campus data is {_yes_no(w['campus_data'])} (OS control: {_yes_no(w['os_control'])}, "
            f"custom code: {_yes_no(w['custom_code'])}), so self-managed IaaS runs directly on campus infrastructure."
        ),
    },
    {
        "order": 4,
        "result": "PaaS",
        "label": "PaaS",
        "condition": "Otherwise (default)",
        "match": lambda w: True,
        "reason": lambda w, peak, avg: (
            f"OS control is {_yes_no(w['os_control'])}, custom code is {_yes_no(w['custom_code'])}, "
            f"and campus data is {_yes_no(w['campus_data'])}, so PaaS lets you ship code without managing VMs."
        ),
    },
)


def recommend(workload: dict) -> dict:
    """Evaluate deployment and service rules (first match wins) and quote user inputs."""
    peak, avg = _stats(workload)

    deployment = next(rule for rule in DEPLOYMENT_RULES if rule["match"](workload))
    service = next(rule for rule in SERVICE_RULES if rule["match"](workload))

    return {
        "deployment": deployment["result"],
        "deployment_label": deployment["label"],
        "deployment_rule": deployment["order"],
        "deployment_reason": deployment["reason"](workload, peak, avg),
        "service": service["result"],
        "service_label": service["label"],
        "service_rule": service["order"],
        "service_reason": service["reason"](workload, peak, avg),
        "peak_rps": peak,
        "average_rps": avg,
    }


def conflict_label(option_key: str, workload: dict, recommendation: dict) -> str | None:
    """Return a display label if a cost option conflicts with the campus rule or recommendation."""
    campus = bool(workload["campus_data"])
    deployment = recommendation["deployment"]
    service = recommendation["service"]

    if campus:
        if option_key == "saas":
            return "Conflicts with campus rule (data must stay on campus)"
        if option_key in ("iaas_on_demand", "iaas_reserved", "paas"):
            if deployment == "private":
                return "Conflicts with campus rule (public cloud option)"
            return "Burst overflow only (primary data must stay on campus)"
        return None

    if option_key == "on_prem":
        return f"Conflicts with recommendation ({recommendation['deployment_label']} cloud)"
    if option_key == "saas" and service != "SaaS":
        reason = "OS control needed" if workload["os_control"] else "custom code needed"
        return f"Conflicts with recommendation ({reason})"
    if option_key == "paas" and service == "IaaS":
        return "Conflicts with recommendation (OS control needed)"
    if option_key in ("iaas_on_demand", "iaas_reserved") and service != "IaaS":
        return f"More control than needed (recommended: {service})"
    return None
