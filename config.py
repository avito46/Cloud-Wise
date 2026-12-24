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
STORAGE_APPLIES_TO = ("iaas_on_demand", "iaas_reserved", "paas")
TRANSFER_APPLIES_TO = ("iaas_on_demand", "iaas_reserved", "paas")


def get_roll_no() -> str:
    return os.environ.get("ROLL_NO", "").strip()


def get_commit_sha() -> str:
    sha = os.environ.get("VERCEL_GIT_COMMIT_SHA", "").strip()
    return sha[:7]


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()
