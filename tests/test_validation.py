from decimal import Decimal
import pytest

from validation import validate_workload


def _valid_payload(**overrides):
    data = {
        "users": 100,
        "rps": [50] * 8 + [300] * 10 + [100] * 6,
        "storage_gb": 50,
        "transfer_gb": 100,
        "os_control": False,
        "campus_data": False,
        "custom_code": True,
        "shared_community": False,
    }
    data.update(overrides)
    return data


def test_valid_list_and_template_payloads():
    cleaned, errors = validate_workload(_valid_payload())
    assert errors == {}
    assert cleaned["users"] == 100
    assert len(cleaned["rps"]) == 24
    assert cleaned["storage_gb"] == Decimal("50")
    assert cleaned["transfer_gb"] == Decimal("100")

    for key in ("college_erp", "food_delivery", "event_registration"):
        tpl_cleaned, tpl_errors = validate_workload(_valid_payload(rps=None, template=key))
        assert tpl_errors == {}
        assert len(tpl_cleaned["rps"]) == 24


def test_accepts_delimited_rps_string():
    rps_str = ", ".join(["100"] * 24)
    cleaned, errors = validate_workload(_valid_payload(rps=rps_str))
    assert errors == {}
    assert cleaned["rps"] == [Decimal("100")] * 24


@pytest.mark.parametrize(
    "bad_overrides, expected_field",
    [
        ({"users": -1}, "users"),
        ({"users": "12.5"}, "users"),
        ({"users": "abc"}, "users"),
        ({"users": "NaN"}, "users"),
        ({"users": "Infinity"}, "users"),
        ({"users": "-inf"}, "users"),
        ({"users": True}, "users"),
        ({"users": 10_000_000}, "users"),
        ({"users": "9" * 50}, "users"),
        ({"storage_gb": -5}, "storage_gb"),
        ({"storage_gb": "NaN"}, "storage_gb"),
        ({"storage_gb": "inf"}, "storage_gb"),
        ({"storage_gb": "notnum"}, "storage_gb"),
        ({"storage_gb": 10_000_000}, "storage_gb"),
        ({"transfer_gb": -1}, "transfer_gb"),
        ({"transfer_gb": "NaN"}, "transfer_gb"),
        ({"transfer_gb": "-Infinity"}, "transfer_gb"),
        ({"transfer_gb": 10_000_000}, "transfer_gb"),
        ({"rps": [10] * 23}, "rps"),
        ({"rps": [10] * 25}, "rps"),
        ({"rps": []}, "rps"),
        ({"rps": [-1] + [10] * 23}, "rps"),
        ({"rps": ["NaN"] + [10] * 23}, "rps"),
        ({"rps": ["Infinity"] + [10] * 23}, "rps"),
        ({"rps": ["oops"] + [10] * 23}, "rps"),
        ({"rps": [1_000_000] + [10] * 23}, "rps"),
        ({"rps": ["1e999"] + [10] * 23}, "rps"),
        ({"rps": None, "template": "unknown_tpl"}, "template"),
        ({"os_control": "maybe"}, "os_control"),
        ({"campus_data": 2}, "campus_data"),
    ],
)
def test_rejects_invalid_inputs_with_field_error(bad_overrides, expected_field):
    cleaned, errors = validate_workload(_valid_payload(**bad_overrides))
    assert cleaned is None
    assert expected_field in errors
