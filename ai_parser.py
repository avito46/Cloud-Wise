"""Optional plain-English workload parser using the free Hugging Face router API."""

import json
import re
import urllib.error
import urllib.request

import config
from validation import validate_workload

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S | re.I)

_SYSTEM_PROMPT = (
    "Extract a CloudWise workload JSON object from the user's description. "
    "Respond with ONLY valid JSON (no prose, no explanation) containing exactly these keys:\n"
    "- users: whole non-negative integer\n"
    "- rps: array of exactly 24 non-negative numbers (hourly requests/second for hours 0 to 23)\n"
    "- storage_gb: non-negative number\n"
    "- transfer_gb: non-negative number\n"
    "- os_control: boolean\n"
    "- campus_data: boolean\n"
    "- custom_code: boolean\n"
    "- shared_community: boolean\n"
    "Make reasonable estimates when a field is implied; never output null, NaN, or infinity."
)


def _extract_json_object(content: str) -> dict:
    text = content.strip()
    match = _FENCE_RE.search(text)
    if match:
        text = match.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Model response was not a JSON object.")
    return data


def _call_hf_router(description: str, token: str, model: str) -> str:
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": description},
            ],
            "temperature": 0,
            "max_tokens": 500,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        config.HF_API_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "CloudWise/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=config.HF_TIMEOUT_SECONDS) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    return raw["choices"][0]["message"]["content"]


def parse_workload_description(description: str) -> tuple[dict | None, str | None, int]:
    """Parse plain English into a validated workload dict; returns (cleaned, error, http_status)."""
    text = (description or "").strip()
    if not text:
        return None, "Please describe your workload before clicking Fill with AI.", 400
    if len(text) > config.MAX_DESCRIPTION_LEN:
        return (
            None,
            f"Description is too long (max {config.MAX_DESCRIPTION_LEN} characters).",
            400,
        )

    token = config.get_hf_token()
    if not token:
        return (
            None,
            "AI helper is unavailable right now (HF_TOKEN is not configured). Please use the manual form below.",
            503,
        )

    try:
        content = _call_hf_router(text, token, config.get_hf_model())
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError):
        return (
            None,
            "Could not reach the free Hugging Face model right now. Please fill the manual form below.",
            503,
        )

    try:
        raw_workload = _extract_json_object(content)
    except (json.JSONDecodeError, ValueError):
        return (
            None,
            "The AI model did not return valid JSON. Please try rephrasing or fill the manual form below.",
            503,
        )

    cleaned, errors = validate_workload(raw_workload)
    if errors:
        summary = "; ".join(errors.values())
        return (
            None,
            f"AI output failed validation ({summary}). Please fill or edit the manual form below.",
            503,
        )

    return cleaned, None, 200
