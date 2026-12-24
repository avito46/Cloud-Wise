"""CloudWise Flask application (routes only)."""

from flask import Flask, jsonify, render_template, request

import config
from engine.recommend import DEPLOYMENT_RULES, SERVICE_RULES, recommend
from validation import validate_workload

app = Flask(__name__)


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
        ctx.update(form=_empty_form(), errors={}, recommendation=None)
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
        ctx.update(form=form_state, errors=errors, recommendation=None)
        return render_template("index.html", **ctx), 400

    # Keep resolved template curve visible in the 24-hour grid after submit.
    form_state["rps"] = [str(v) for v in cleaned["rps"]]
    rec = recommend(cleaned)
    ctx.update(form=form_state, errors={}, recommendation=rec)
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
