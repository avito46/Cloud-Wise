"""CloudWise Flask application (routes only)."""

from decimal import Decimal, ROUND_HALF_UP
from flask import Flask, jsonify, redirect, render_template, request, url_for
import psycopg

import config
import db
from ai_parser import parse_workload_description
from engine.costs import break_even_series, compare_costs
from engine.mixed import find_best_mixed_plan
from engine.recommend import DEPLOYMENT_RULES, SERVICE_RULES, conflict_label, recommend
from validation import validate_workload

app = Flask(__name__)

_OPTION_KEYS = ("iaas_on_demand", "iaas_reserved", "paas", "saas", "on_prem")


def format_inr(value: Decimal) -> str:
    """Format a Decimal rupee amount for display (rounded only at display time)."""
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral_value():
        return f"₹{int(rounded):,}"
    return f"₹{rounded:,.2f}"


def _money_num(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _pct_num(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


app.jinja_env.filters["inr"] = format_inr


def _payload_for_storage(cleaned: dict) -> dict:
    """Convert validated Decimal fields to JSON-safe strings for Postgres storage."""
    return {
        "users": cleaned["users"],
        "rps": [str(v) for v in cleaned["rps"]],
        "storage_gb": str(cleaned["storage_gb"]),
        "transfer_gb": str(cleaned["transfer_gb"]),
        "os_control": cleaned["os_control"],
        "campus_data": cleaned["campus_data"],
        "custom_code": cleaned["custom_code"],
        "shared_community": cleaned["shared_community"],
    }


def _serialize_simulation(sim: dict) -> dict:
    return {
        "mode": sim["mode"],
        "label": sim["label"],
        "capacity_rps": sim["capacity_rps"],
        "price_per_hour": str(sim["price_per_hour"]),
        "hours": [row["hour"] for row in sim["hourly"]],
        "need": sim["need"],
        "serving": sim["serving"],
        "billed": sim["billed"],
        "fixed": [sim["peak_instances"]] * len(sim["hourly"]),
        "peak_instances": sim["peak_instances"],
        "waste_pct": f"{_pct_num(sim['waste_pct']):.1f}%",
        "waste_pct_value": _pct_num(sim["waste_pct"]),
        "money_saved": format_inr(sim["money_saved"]),
        "money_saved_value": _money_num(sim["money_saved"]),
        "breach_hours": sim["breach_hours"],
        "overloaded_hours": sim["overloaded_hours"],
    }


def _serialize_break_even(series: dict, cloud_label: str, cloud_monthly: Decimal) -> dict:
    return {
        "break_even_month": series["break_even_month"],
        "horizon_months": series["horizon_months"],
        "cloud_label": cloud_label,
        "cloud_monthly": _money_num(cloud_monthly),
        "cloud_monthly_display": format_inr(cloud_monthly),
        "months": series["months"],
        "on_prem_cumulative": [_money_num(v) for v in series["on_prem_cumulative"]],
        "cloud_cumulative": [_money_num(v) for v in series["cloud_cumulative"]],
    }


def _compute_estimate(cleaned: dict) -> tuple[dict, dict, dict, str]:
    rec = recommend(cleaned)
    costs = compare_costs(
        rps_curve=cleaned["rps"],
        users=cleaned["users"],
        storage_gb=cleaned["storage_gb"],
        transfer_gb=cleaned["transfer_gb"],
    )

    for key, opt in costs["options"].items():
        opt["conflict"] = conflict_label(key, cleaned, rec)
        opt["is_cheapest"] = key == costs["cheapest_overall"]

    costs["mixed_plan"] = find_best_mixed_plan(
        rps_curve=cleaned["rps"],
        storage_gb=cleaned["storage_gb"],
        transfer_gb=cleaned["transfer_gb"],
    )
    cheapest_pub_opt = costs["options"][costs["cheapest_public"]]
    series = break_even_series(costs["options"]["on_prem"]["servers"], cheapest_pub_opt["total"])
    costs["break_even"] = _serialize_break_even(
        series, cheapest_pub_opt["label"], cheapest_pub_opt["total"]
    )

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
    return rec, costs, simulations, default_sim_key


def _estimate_to_json(cleaned: dict, rec: dict, costs: dict, simulations: dict) -> dict:
    options_json = {}
    for key in _OPTION_KEYS:
        opt = costs["options"][key]
        entry = {
            "label": opt["label"],
            "compute": _money_num(opt["compute"]),
            "storage": _money_num(opt["storage"]),
            "transfer": _money_num(opt["transfer"]),
            "total": _money_num(opt["total"]),
            "is_cheapest": opt["is_cheapest"],
            "conflict": opt["conflict"],
        }
        if "size" in opt:
            entry["size"] = opt["size"]
            entry["sizes"] = {
                s_key: {
                    "label": s_val["label"],
                    "compute": _money_num(s_val["compute"]),
                    "storage": _money_num(s_val["storage"]),
                    "transfer": _money_num(s_val["transfer"]),
                    "total": _money_num(s_val["total"]),
                }
                for s_key, s_val in opt["sizes"].items()
            }
        if key == "on_prem":
            entry["servers"] = opt["servers"]
        options_json[key] = entry

    return {
        "inputs": _payload_for_storage(cleaned),
        "recommendation": {
            "deployment": rec["deployment"],
            "deployment_label": rec["deployment_label"],
            "deployment_rule": rec["deployment_rule"],
            "deployment_reason": rec["deployment_reason"],
            "service": rec["service"],
            "service_label": rec["service_label"],
            "service_rule": rec["service_rule"],
            "service_reason": rec["service_reason"],
            "peak_rps": float(rec["peak_rps"]),
            "average_rps": float(rec["average_rps"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        },
        "options": options_json,
        "cheapest_public": costs["cheapest_public"],
        "cheapest_overall": costs["cheapest_overall"],
        "break_even_month": costs["break_even_month"],
        "break_even": {
            "break_even_month": costs["break_even"]["break_even_month"],
            "cloud_label": costs["break_even"]["cloud_label"],
            "cloud_monthly": costs["break_even"]["cloud_monthly"],
            "months": costs["break_even"]["months"],
            "on_prem_cumulative": costs["break_even"]["on_prem_cumulative"],
            "cloud_cumulative": costs["break_even"]["cloud_cumulative"],
        },
        "mixed_plan": {
            "size": costs["mixed_plan"]["size"],
            "label": costs["mixed_plan"]["label"],
            "reserved_instances": costs["mixed_plan"]["reserved_instances"],
            "peak_instances": costs["mixed_plan"]["peak_instances"],
            "compute_reserved": _money_num(costs["mixed_plan"]["compute_reserved"]),
            "compute_on_demand": _money_num(costs["mixed_plan"]["compute_on_demand"]),
            "compute": _money_num(costs["mixed_plan"]["compute"]),
            "storage": _money_num(costs["mixed_plan"]["storage"]),
            "transfer": _money_num(costs["mixed_plan"]["transfer"]),
            "total": _money_num(costs["mixed_plan"]["total"]),
        },
        "simulations": {
            k: {
                "label": v["label"],
                "capacity_rps": v["capacity_rps"],
                "price_per_hour": float(v["price_per_hour"]),
                "need": v["need"],
                "serving": v["serving"],
                "billed": v["billed"],
                "fixed": v["fixed"],
                "waste_pct": v["waste_pct_value"],
                "money_saved": v["money_saved_value"],
                "breach_hours": v["breach_hours"],
                "overloaded_hours": v["overloaded_hours"],
            }
            for k, v in simulations.items()
        },
    }


def _extract_form_input(form) -> tuple[dict, dict]:
    rps_list = form.getlist("rps")
    selected_template = form.get("template", "").strip()
    raw_input = {
        "users": form.get("users", ""),
        "storage_gb": form.get("storage_gb", ""),
        "transfer_gb": form.get("transfer_gb", ""),
        "template": selected_template or None,
        "rps": rps_list if any(v.strip() for v in rps_list) else None,
        "os_control": form.get("os_control"),
        "campus_data": form.get("campus_data"),
        "custom_code": form.get("custom_code"),
        "shared_community": form.get("shared_community"),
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
    return raw_input, form_state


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
        "max_description_len": config.MAX_DESCRIPTION_LEN,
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


def _form_from_cleaned(cleaned: dict) -> dict:
    return {
        "users": str(cleaned["users"]),
        "storage_gb": str(cleaned["storage_gb"]),
        "transfer_gb": str(cleaned["transfer_gb"]),
        "rps": [str(v) for v in cleaned["rps"]],
        "template": "",
        "os_control": cleaned["os_control"],
        "campus_data": cleaned["campus_data"],
        "custom_code": cleaned["custom_code"],
        "shared_community": cleaned["shared_community"],
    }


def _render_error(code: int, title: str, message: str):
    return render_template("error.html", code=code, title=title, message=message), code


@app.route("/", methods=["GET", "POST"])
def home():
    ctx = _base_context()
    ctx.update(
        ai_description="",
        ai_error=None,
        ai_notice=None,
    )
    if request.method == "GET":
        ctx.update(
            form=_empty_form(),
            errors={},
            recommendation=None,
            costs=None,
            simulations=None,
            default_sim_key=None,
            saved_payload=None,
        )
        return render_template("index.html", **ctx)

    raw_input, form_state = _extract_form_input(request.form)
    cleaned, errors = validate_workload(raw_input)
    if errors:
        ctx.update(
            form=form_state,
            errors=errors,
            recommendation=None,
            costs=None,
            simulations=None,
            default_sim_key=None,
            saved_payload=None,
        )
        return render_template("index.html", **ctx), 400

    form_state["rps"] = [str(v) for v in cleaned["rps"]]
    rec, costs, simulations, default_sim_key = _compute_estimate(cleaned)
    ctx.update(
        form=form_state,
        errors={},
        recommendation=rec,
        costs=costs,
        simulations=simulations,
        default_sim_key=default_sim_key,
        saved_payload=cleaned,
    )
    return render_template("index.html", **ctx)


@app.post("/scenario")
def create_scenario():
    raw_input, _ = _extract_form_input(request.form)
    cleaned, errors = validate_workload(raw_input)
    if errors:
        return _render_error(400, "Invalid scenario", "Please fix the workload inputs before saving.")

    rec = recommend(cleaned)
    default_name = f"{rec['service_label']} · {rec['deployment_label']} ({cleaned['users']} users)"
    name = request.form.get("name", "").strip() or default_name

    try:
        scenario_id = db.save_scenario(name, _payload_for_storage(cleaned))
    except (psycopg.Error, RuntimeError):
        return _render_error(
            503,
            "Database unavailable",
            "Could not save this scenario right now. Please try again shortly.",
        )
    return redirect(url_for("view_scenario", scenario_id=scenario_id))


@app.get("/scenario/<scenario_id>")
def view_scenario(scenario_id: str):
    try:
        record = db.get_scenario(scenario_id)
    except (psycopg.Error, RuntimeError):
        return _render_error(
            503,
            "Database unavailable",
            "Could not load this scenario right now. Please try again shortly.",
        )
    if not record:
        return _render_error(
            404,
            "Scenario not found",
            "No saved scenario exists for that link. Check the URL or create a new one.",
        )

    cleaned, errors = validate_workload(record["payload"])
    if errors:
        return _render_error(500, "Invalid saved data", "The stored scenario payload could not be read.")

    rec, costs, simulations, default_sim_key = _compute_estimate(cleaned)
    ctx = _base_context()
    ctx.update(
        scenario=record,
        workload=cleaned,
        recommendation=rec,
        costs=costs,
        simulations=simulations,
        default_sim_key=default_sim_key,
        share_url=request.url,
    )
    return render_template("scenario.html", **ctx)


@app.get("/compare")
def compare_scenarios():
    try:
        scenarios = db.list_scenarios()
    except (psycopg.Error, RuntimeError):
        return _render_error(
            503,
            "Database unavailable",
            "Could not load saved scenarios right now. Please try again shortly.",
        )

    id_a = request.args.get("a", "").strip()
    id_b = request.args.get("b", "").strip()
    compared = None
    compare_error = None

    if id_a and id_b:
        try:
            rec_a = db.get_scenario(id_a)
            rec_b = db.get_scenario(id_b)
        except (psycopg.Error, RuntimeError):
            return _render_error(
                503,
                "Database unavailable",
                "Could not load the selected scenarios right now. Please try again shortly.",
            )
        if not rec_a or not rec_b:
            compare_error = "One or both selected scenarios could not be found."
        else:
            clean_a, err_a = validate_workload(rec_a["payload"])
            clean_b, err_b = validate_workload(rec_b["payload"])
            if err_a or err_b:
                compare_error = "One of the selected scenarios has invalid stored data."
            else:
                ra, ca, sa, ka = _compute_estimate(clean_a)
                rb, cb, sb, kb = _compute_estimate(clean_b)
                compared = {
                    "a": {"record": rec_a, "workload": clean_a, "rec": ra, "costs": ca, "sim": sa[ka]},
                    "b": {"record": rec_b, "workload": clean_b, "rec": rb, "costs": cb, "sim": sb[kb]},
                    "option_keys": _OPTION_KEYS,
                }

    status = 404 if compare_error == "One or both selected scenarios could not be found." else 200
    return (
        render_template(
            "compare.html",
            scenarios=scenarios,
            id_a=id_a,
            id_b=id_b,
            compared=compared,
            compare_error=compare_error,
        ),
        status,
    )


@app.post("/describe")
def describe_workload():
    """Fill the manual workload form from plain English for user review (no auto-calculation)."""
    description = request.form.get("description", "")
    cleaned, error, status = parse_workload_description(description)

    ctx = _base_context()
    ctx.update(
        errors={},
        recommendation=None,
        costs=None,
        simulations=None,
        default_sim_key=None,
        saved_payload=None,
        ai_description=description,
    )
    if error:
        ctx.update(form=_empty_form(), ai_error=error, ai_notice=None)
        return render_template("index.html", **ctx), status

    ctx.update(
        form=_form_from_cleaned(cleaned),
        ai_error=None,
        ai_notice="Draft filled from your description. Review every field below, then click Get recommendation.",
    )
    return render_template("index.html", **ctx), 200


@app.post("/api/describe")
def api_describe():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("description"), str):
        return jsonify({"error": "Provide a JSON object with a string 'description' field."}), 400

    cleaned, error, status = parse_workload_description(payload["description"])
    if error:
        return jsonify({"error": error}), status
    return jsonify({"workload": _payload_for_storage(cleaned)}), 200


@app.post("/api/estimate")
def api_estimate():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid JSON body."}), 400

    cleaned, errors = validate_workload(payload)
    if errors:
        return jsonify({"error": "Validation failed.", "fields": errors}), 400

    rec, costs, simulations, _ = _compute_estimate(cleaned)
    return jsonify(_estimate_to_json(cleaned, rec, costs, simulations)), 200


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


@app.errorhandler(404)
def handle_404(_err):
    return _render_error(404, "Page not found", "The page you requested does not exist.")


@app.errorhandler(500)
def handle_500(_err):
    return _render_error(500, "Something went wrong", "An unexpected server error occurred.")


if __name__ == "__main__":
    app.run(debug=False)
