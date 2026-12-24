"""CloudWise Flask application (routes only)."""

from decimal import Decimal, ROUND_HALF_UP
from flask import Flask, jsonify, render_template, request

import config
from engine.costs import compare_costs
from engine.recommend import DEPLOYMENT_RULES, SERVICE_RULES, conflict_label, recommend
from validation import validate_workload

app = Flask(__name__)


def format_inr(value: Decimal) -> str:
    """Format a Decimal rupee amount for display (rounded only at display time)."""
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral_value():
        return f"₹{int(rounded):,}"
    return f"₹{rounded:,.2f}"


app.jinja_env.filters["inr"] = format_inr


def _serialize_simulation(sim: dict) -> dict:
    return {
        "mode": sim["mode"],
        "label": sim["label"],
        "capacity_rps": sim["capacity_rps"],
        "price_per_hour": str(sim["price_per_hour"]),
        "hours": [row["hour"] for row in sim["hourly"]],
        "need": sim["need"],
        "serving": sim["serving"],
        "fixed": [sim["peak_instances"]] * len(sim["hourly"]),
        "peak_instances": sim["peak_instances"],
        "waste_pct": f"{sim['waste_pct'].quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%",
        "money_saved": format_inr(sim["money_saved"]),
        "breach_hours": sim["breach_hours"],
        "overloaded_hours": sim["overloaded_hours"],
    }


def _build_cost_view(cleaned: dict, rec: dict) -> tuple[dict, dict, str]:
    costs = compare_costs(
        rps_curve=cleaned["rps"],
        users=cleaned["users"],
        storage_gb=cleaned["storage_gb"],
        transfer_gb=cleaned["transfer_gb"],
    )

    # Attach conflict/campus labels without hiding any option row.
    for key, opt in costs["options"].items():
        opt["conflict"] = conflict_label(key, cleaned, rec)
        opt["is_cheapest"] = key == costs["cheapest_overall"]

    # Precompute all 4 simulator modes server-side so JS never performs formulas.
    simulations = {}
    for size_key, size_data in costs["options"]["iaas_on_demand"]["sizes"].items():
        sim_key = f"iaas_{size_key}"
        simulations[sim_key] = _serialize_simulation(size_data["simulation"])
    simulations["paas"] = _serialize_simulation(costs["options"]["paas"]["simulation"])

    default_sim_key = (
        "paas"
        if rec["service"] == "PaaS"
        else f"iaas_{costs['options']['iaas_on_demand']['size']}"
    )
    return costs, simulations, default_sim_key


def _base_context() -> dict:
    return {
        "problem_number": config.PROBLEM_NUMBER,
        "hours": list(range(config.HOURS_PER_DAY)),
        "templates": config.TRAFFIC_TEMPLATES,
        "target_pct": int(config.TARGET_UTILISATION * 100),
        "min_instances": config.MIN_INSTANCES,
        "scale_up_delay": config.SCALE_UP_DELAY_HOURS,
        "iaas_sizes": config.IAAS_SIZES,
        "paas_price": config.PAAS_PRICE_PER_HOUR,
        "paas_capacity": config.PAAS_CAPACITY_RPS,
        "saas_price": config.SAAS_PRICE_PER_USER_MONTH,
        "on_prem_capex": config.ON_PREM_CAPEX,
        "on_prem_months": config.ON_PREM_AMORT_MONTHS,
        "on_prem_opex": config.ON_PREM_MONTHLY_OPEX,
        "on_prem_capacity": config.ON_PREM_CAPACITY_RPS,
        "storage_price": config.STORAGE_PRICE_PER_GB_MONTH,
        "transfer_price": config.TRANSFER_PRICE_PER_GB,
    }


def _empty_form() -> dict:
    return {
        "users": "",
        "storage_gb": "",
        "transfer_gb": "",
        "rps": [""] * config.HOURS_PER_DAY,
        "template": "",
        "os_control": False,
        "campus_data": False,
        "custom_code": False,
        "shared_community": False,
    }


@app.route("/", methods=["GET", "POST"])
def home():
    ctx = _base_context()
    if request.method == "GET":
        ctx.update(
            form=_empty_form(),
            errors={},
            recommendation=None,
            costs=None,
            simulations=None,
            default_sim_key=None,
        )
        return render_template("index.html", **ctx)

    rps_list = request.form.getlist("rps")
    selected_template = request.form.get("template", "").strip()
    raw_input = {
        "users": request.form.get("users", ""),
        "storage_gb": request.form.get("storage_gb", ""),
        "transfer_gb": request.form.get("transfer_gb", ""),
        "template": selected_template or None,
        "rps": rps_list if any(v.strip() for v in rps_list) else None,
        "os_control": request.form.get("os_control"),
        "campus_data": request.form.get("campus_data"),
        "custom_code": request.form.get("custom_code"),
        "shared_community": request.form.get("shared_community"),
    }

    form_state = {
        "users": raw_input["users"],
        "storage_gb": raw_input["storage_gb"],
        "transfer_gb": raw_input["transfer_gb"],
        "template": selected_template,
        "rps": (rps_list + [""] * config.HOURS_PER_DAY)[: config.HOURS_PER_DAY],
        "os_control": raw_input["os_control"] is not None,
        "campus_data": raw_input["campus_data"] is not None,
        "custom_code": raw_input["custom_code"] is not None,
        "shared_community": raw_input["shared_community"] is not None,
    }

    cleaned, errors = validate_workload(raw_input)
    if errors:
        ctx.update(
            form=form_state,
            errors=errors,
            recommendation=None,
            costs=None,
            simulations=None,
            default_sim_key=None,
        )
        return render_template("index.html", **ctx), 400

    form_state["rps"] = [str(v) for v in cleaned["rps"]]
    rec = recommend(cleaned)
    costs, simulations, default_sim_key = _build_cost_view(cleaned, rec)
    ctx.update(
        form=form_state,
        errors={},
        recommendation=rec,
        costs=costs,
        simulations=simulations,
        default_sim_key=default_sim_key,
    )
    return render_template("index.html", **ctx)


@app.get("/how-we-decide")
def how_we_decide():
    return render_template(
        "how_we_decide.html",
        deployment_rules=DEPLOYMENT_RULES,
        service_rules=SERVICE_RULES,
        assumptions=config.CALCULATION_ASSUMPTIONS,
        target_pct=int(config.TARGET_UTILISATION * 100),
        min_instances=config.MIN_INSTANCES,
        scale_up_delay=config.SCALE_UP_DELAY_HOURS,
    )


@app.get("/health")
def health():
    return jsonify(
        {
            "roll_no": config.get_roll_no(),
            "problem": config.PROBLEM_NUMBER,
            "commit": config.get_commit_sha(),
        }
    )


if __name__ == "__main__":
    app.run(debug=False)
