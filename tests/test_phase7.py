import json
import urllib.error

import ai_parser
import app as app_module

VALID_AI_OBJ = {
    "users": 120,
    "rps": [20] * 8 + [250] * 10 + [60] * 6,
    "storage_gb": 40,
    "transfer_gb": 80,
    "os_control": False,
    "campus_data": True,
    "custom_code": True,
    "shared_community": False,
}


def test_describe_requires_hf_token_gracefully(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    client = app_module.app.test_client()

    resp = client.post("/describe", data={"description": "College ERP for 100 users"})
    assert resp.status_code == 503
    body = resp.get_data(as_text=True)
    assert "HF_TOKEN is not configured" in body
    # Manual form remains rendered and usable.
    assert "Get recommendation" in body


def test_describe_fills_form_for_review_without_auto_calculating(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_fake_token")
    fenced = f"```json\n{json.dumps(VALID_AI_OBJ)}\n```"
    monkeypatch.setattr(ai_parser, "_call_hf_router", lambda *_args: fenced)

    client = app_module.app.test_client()
    resp = client.post("/describe", data={"description": "College ERP for 120 students"})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    # Draft values filled in for review.
    assert 'value="120"' in body
    assert 'value="40"' in body
    assert 'value="80"' in body
    assert "Draft filled from your description" in body
    # Must NOT auto-calculate results before user clicks Get recommendation.
    assert "Monthly cost comparison" not in body


def test_describe_rejects_invalid_ai_output_and_bad_json(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_fake_token")

    bad_payload = dict(VALID_AI_OBJ, users=-5, rps=[10] * 12)
    monkeypatch.setattr(ai_parser, "_call_hf_router", lambda *_args: json.dumps(bad_payload))
    cleaned, err, status = ai_parser.parse_workload_description("Some workload")
    assert cleaned is None
    assert status == 503
    assert "failed validation" in err

    monkeypatch.setattr(ai_parser, "_call_hf_router", lambda *_args: "not json at all")
    cleaned, err, status = ai_parser.parse_workload_description("Some workload")
    assert cleaned is None
    assert status == 503
    assert "valid JSON" in err


def test_describe_handles_hf_api_failure_without_leaking_token(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_secret_do_not_leak")

    def boom(*_args):
        raise urllib.error.URLError("timeout")

    monkeypatch.setattr(ai_parser, "_call_hf_router", boom)
    client = app_module.app.test_client()
    resp = client.post("/describe", data={"description": "Food delivery app"})
    assert resp.status_code == 503
    body = resp.get_data(as_text=True)
    assert "Could not reach" in body
    assert "hf_secret_do_not_leak" not in body
    assert "Get recommendation" in body


def test_describe_validates_empty_and_overlong_text():
    cleaned, err, status = ai_parser.parse_workload_description("   ")
    assert cleaned is None and status == 400 and err

    cleaned, err, status = ai_parser.parse_workload_description("a" * 2000)
    assert cleaned is None and status == 400 and "too long" in err


def test_api_describe_endpoint(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_fake_token")
    monkeypatch.setattr(ai_parser, "_call_hf_router", lambda *_args: json.dumps(VALID_AI_OBJ))

    client = app_module.app.test_client()
    ok = client.post("/api/describe", json={"description": "College ERP"})
    assert ok.status_code == 200
    assert ok.get_json()["workload"]["users"] == 120
    assert len(ok.get_json()["workload"]["rps"]) == 24

    bad = client.post("/api/describe", json={})
    assert bad.status_code == 400
