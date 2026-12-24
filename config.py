"""Single source of truth for CloudWise system parameters and ABES Cloud rate card."""

from decimal import Decimal
import os

PROBLEM_NUMBER = 2

# System parameters (Problem PDF, page 1)
TARGET_UTILISATION = Decimal("0.70")
MIN_INSTANCES = 1
SCALE_UP_DELAY_HOURS = 1
HOURS_PER_DAY = 24
DAYS_PER_MONTH = 30
HOURS_PER_MONTH = DAYS_PER_MONTH * HOURS_PER_DAY

# ABES Cloud rate card (fictional, Problem PDF page 1)
IAAS_SIZES = {
    "small": {
        "label": "Small",
        "specs": "2 vCPU, 4 GB",
        "price_per_hour": Decimal("4"),
        "capacity_rps": 100,
    },
    "medium": {
        "label": "Medium",
        "specs": "4 vCPU, 8 GB",
        "price_per_hour": Decimal("8"),
        "capacity_rps": 200,
    },
    "large": {
        "label": "Large",
        "specs": "8 vCPU, 16 GB",
        "price_per_hour": Decimal("16"),
        "capacity_rps": 400,
    },
}

RESERVED_DISCOUNT_MULTIPLIER = Decimal("0.60")  # 40% off, billed all 720 hours
PAAS_PRICE_PER_HOUR = Decimal("6")
PAAS_CAPACITY_RPS = 150
SAAS_PRICE_PER_USER_MONTH = Decimal("150")

ON_PREM_CAPEX = Decimal("240000")
ON_PREM_AMORT_MONTHS = 36
ON_PREM_MONTHLY_OPEX = Decimal("3000")
ON_PREM_CAPACITY_RPS = 400

STORAGE_PRICE_PER_GB_MONTH = Decimal("2")
TRANSFER_PRICE_PER_GB = Decimal("5")

# Configurable per option: SaaS bundles storage/transfer; on-prem owns hardware/network
STORAGE_APPLIES_TO = ("iaas_on_demand", "iaas_reserved", "iaas_mixed", "paas")
TRANSFER_APPLIES_TO = ("iaas_on_demand", "iaas_reserved", "iaas_mixed", "paas")

# Break-even chart horizon defaults
BREAK_EVEN_DEFAULT_MONTHS = 60
BREAK_EVEN_EXTRA_MONTHS_AFTER = 24
BREAK_EVEN_CHART_STEPS = 20

# Recommendation rule thresholds
HYBRID_PEAK_TO_AVG_RATIO = Decimal("2")

# Validation limits (shared by form and API)
MAX_USERS = 1_000_000
MAX_RPS = Decimal("100000")
MAX_STORAGE_GB = Decimal("1000000")
MAX_TRANSFER_GB = Decimal("1000000")
MAX_NUMBER_STR_LEN = 40

# Workload traffic templates (24 hourly RPS values, 0..23)
TRAFFIC_TEMPLATES = {
    "college_erp": {
        "label": "College ERP",
        "description": "Quiet night, busy 9–17 campus portal hours, moderate evening.",
        "rps": [
            10, 10, 10, 10, 10, 15, 25, 60,
            140, 260, 300, 280, 250, 240, 260, 270,
            220, 150, 100, 75, 55, 35, 20, 15,
        ],
    },
    "food_delivery": {
        "label": "Food delivery",
        "description": "Sharp lunch (12–14) and dinner (19–22) ordering spikes.",
        "rps": [
            40, 25, 15, 10, 10, 15, 30, 60,
            80, 90, 120, 210, 320, 280, 140, 100,
            130, 190, 280, 420, 390, 260, 140, 70,
        ],
    },
    "event_registration": {
        "label": "Event registration",
        "description": "Low baseline with a sudden registration-open burst at 9:00.",
        "rps": [
            15, 10, 10, 10, 10, 15, 25, 45,
            120, 500, 480, 320, 180, 140, 120, 100,
            90, 80, 65, 50, 40, 30, 20, 15,
        ],
    },
}

# Calculation assumptions surfaced transparently on /how-we-decide
CALCULATION_ASSUMPTIONS = (
    (
        "PaaS scale-up rate ('one instance at a time')",
        "provisioned[h] = min(need[h], provisioned[h-1] + 1). Scale-down is immediate, "
        "and the 24-hour day repeats (hour 0 follows hour 23) iterated until stable.",
    ),
    (
        "SLA breach definition",
        "An hour is an SLA breach whenever serving[h] < need[h], where "
        "serving[h] = min(provisioned[h], provisioned[h-1]). Hours where "
        "rps[h] > serving[h] × instance capacity are also flagged as overloaded.",
    ),
    (
        "Storage and data-transfer charges",
        "Storage (₹2/GB-month) and transfer (₹5/GB) apply to on-demand IaaS, "
        "reserved IaaS, and PaaS. SaaS (bundled) and on-premise are ₹0. "
        "Both sets are configurable in config.py.",
    ),
)


def get_roll_no() -> str:
    return os.environ.get("ROLL_NO", "").strip()


def get_commit_sha() -> str:
    sha = os.environ.get("VERCEL_GIT_COMMIT_SHA", "").strip()
    return sha[:7]


# Optional AI helper (Hugging Face OpenAI-compatible router, free account, no card)
HF_API_URL = "https://router.huggingface.co/v1/chat/completions"
HF_DEFAULT_MODEL = "meta-llama/Llama-3.1-8B-Instruct"
HF_TIMEOUT_SECONDS = 15
MAX_DESCRIPTION_LEN = 1000


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def get_hf_token() -> str:
    return os.environ.get("HF_TOKEN", "").strip()


def get_hf_model() -> str:
    return os.environ.get("HF_MODEL", "").strip() or HF_DEFAULT_MODEL
