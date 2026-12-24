"""CloudWise Flask application (routes only)."""

from flask import Flask, jsonify, render_template

import config

app = Flask(__name__)


@app.get("/")
def home():
    return render_template(
        "index.html",
        problem_number=config.PROBLEM_NUMBER,
        target_pct=int(config.TARGET_UTILISATION * 100),
        min_instances=config.MIN_INSTANCES,
        scale_up_delay=config.SCALE_UP_DELAY_HOURS,
        iaas_sizes=config.IAAS_SIZES,
        paas_price=config.PAAS_PRICE_PER_HOUR,
        paas_capacity=config.PAAS_CAPACITY_RPS,
        saas_price=config.SAAS_PRICE_PER_USER_MONTH,
        on_prem_capex=config.ON_PREM_CAPEX,
        on_prem_months=config.ON_PREM_AMORT_MONTHS,
        on_prem_opex=config.ON_PREM_MONTHLY_OPEX,
        on_prem_capacity=config.ON_PREM_CAPACITY_RPS,
        storage_price=config.STORAGE_PRICE_PER_GB_MONTH,
        transfer_price=config.TRANSFER_PRICE_PER_GB,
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
