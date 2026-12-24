from decimal import Decimal
import pytest

import app as app_module
import config
import db


def test_health_endpoint_reads_env(monkeypatch):
    monkeypatch.setenv("ROLL_NO", "2300320100147")
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "a1b2c3d4e5f67890")

    client = app_module.app.test_client()
    resp = client.get("/health")

    assert resp.status_code == 200
    assert resp.get_json() == {
        "roll_no": "2300320100147",
        "problem": 2,
        "commit": "a1b2c3d",
    }


def test_health_endpoint_handles_missing_env(monkeypatch):
    monkeypatch.delenv("ROLL_NO", raising=False)
    monkeypatch.delenv("VERCEL_GIT_COMMIT_SHA", raising=False)

    client = app_module.app.test_client()
    resp = client.get("/health")

    assert resp.status_code == 200
    assert resp.get_json() == {"roll_no": "", "problem": 2, "commit": ""}


def test_home_page_renders():
    client = app_module.app.test_client()
    resp = client.get("/")

    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "CloudWise" in body
    assert "70%" in body
    assert "/health" in body


def test_config_matches_problem_pdf():
    assert config.PROBLEM_NUMBER == 2
    assert config.TARGET_UTILISATION == Decimal("0.70")
    assert config.MIN_INSTANCES == 1
    assert config.SCALE_UP_DELAY_HOURS == 1
    assert config.HOURS_PER_MONTH == 720
    assert config.IAAS_SIZES["small"]["price_per_hour"] == Decimal("4")
    assert config.IAAS_SIZES["small"]["capacity_rps"] == 100
    assert config.IAAS_SIZES["medium"]["price_per_hour"] == Decimal("8")
    assert config.IAAS_SIZES["medium"]["capacity_rps"] == 200
    assert config.IAAS_SIZES["large"]["price_per_hour"] == Decimal("16")
    assert config.IAAS_SIZES["large"]["capacity_rps"] == 400
    assert config.RESERVED_DISCOUNT_MULTIPLIER == Decimal("0.60")
    assert config.PAAS_PRICE_PER_HOUR == Decimal("6")
    assert config.PAAS_CAPACITY_RPS == 150
    assert config.SAAS_PRICE_PER_USER_MONTH == Decimal("150")
    assert config.ON_PREM_CAPEX == Decimal("240000")
    assert config.ON_PREM_AMORT_MONTHS == 36
    assert config.ON_PREM_MONTHLY_OPEX == Decimal("3000")
    assert config.ON_PREM_CAPACITY_RPS == 400
    assert config.STORAGE_PRICE_PER_GB_MONTH == Decimal("2")
    assert config.TRANSFER_PRICE_PER_GB == Decimal("5")


def test_check_db_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        db.check_db()
