# CloudWise

## 1. Project overview

- **Project name:** CloudWise
- **Name:** Aviral Dwivedi
- **Roll number:** `2500320100353`
- **Problem chosen:** Problem 2 — CloudWise (A service-model and cost advisor)
- **Summary:** Recommends cloud models, compares monthly costs, and simulates 24-hour elastic scaling for startups.

*(All prices come from the fictional ABES Cloud rate card; all costs are simulated and nothing is charged.)*

---

## 2. System parameters

Every system parameter and ABES Cloud rate card value is defined in a single file: **`config.py`** (using `Decimal` for all money calculations, rounded only for display).

| Parameter | Value | Constant in `config.py` |
|---|---|---|
| Target utilisation | `70%` per instance | `TARGET_UTILISATION = Decimal("0.70")` |
| Minimum instances | `1`, at every hour | `MIN_INSTANCES = 1` |
| Scale-up delay | `1` hour | `SCALE_UP_DELAY_HOURS = 1` |
| Month length | `30` days (`720` hours) | `DAYS_PER_MONTH = 30`, `HOURS_PER_MONTH = 720` |
| IaaS VM Small (2 vCPU, 4 GB) | `₹4/hr`, `100 req/s` | `IAAS_SIZES["small"]` |
| IaaS VM Medium (4 vCPU, 8 GB) | `₹8/hr`, `200 req/s` | `IAAS_SIZES["medium"]` |
| IaaS VM Large (8 vCPU, 16 GB) | `₹16/hr`, `400 req/s` | `IAAS_SIZES["large"]` |
| Reserved IaaS (any size) | `40%` off (`× 0.60`), billed `720` hrs/mo | `RESERVED_DISCOUNT_MULTIPLIER = Decimal("0.60")` |
| PaaS app instance | `₹6/hr`, `150 req/s`, +1/hr scale-up | `PAAS_PRICE_PER_HOUR`, `PAAS_CAPACITY_RPS` |
| SaaS subscription | `₹150/user/month`, unlimited | `SAAS_PRICE_PER_USER_MONTH = Decimal("150")` |
| On-premise server (= VM Large) | `₹2,40,000` over `36` mo + `₹3,000/mo`, `400 req/s` | `ON_PREM_CAPEX`, `ON_PREM_AMORT_MONTHS`, `ON_PREM_MONTHLY_OPEX`, `ON_PREM_CAPACITY_RPS` |
| Storage | `₹2/GB-month` | `STORAGE_PRICE_PER_GB_MONTH = Decimal("2")` |
| Data transfer out | `₹5/GB` | `TRANSFER_PRICE_PER_GB = Decimal("5")` |

Formula (pure engine in `engine/scaling.py`): `need[h] = max(1, ceil(rps[h] / (capacity * 0.70)))`.

---

## 3. Technical architecture

![CloudWise system architecture](docs/architecture.png)

| Layer | Technology & Host | Service model | Why |
|---|---|---|---|
| **Frontend (UI)** | Jinja HTML templates, plain CSS, plain JS, Chart.js (CDN) — served by Vercel | **PaaS** (serverless) | No build pipeline or server patching; fast responsive pages with print-to-PDF support |
| **Backend (API & Engine)** | Python Flask (`app.py`, `validation.py`, `engine/`, `ai_parser.py`) on Vercel Serverless Functions (`@vercel/python`) | **PaaS** (serverless) | Stateless scale-to-zero execution; UI, API, and tests all call the same pure Python engine |
| **Database** | Neon Postgres (`psycopg`, parameterised SQL, pooled `-pooler` URI) | **SaaS / DBaaS** | Managed serverless Postgres that persists saved scenarios across redeploys and scales to zero when idle |
| **Object storage** | Not needed | — | No user file uploads; PDF export uses browser print CSS (`@media print`) |
| **Source control / CI** | GitHub public repository connected to Vercel | **SaaS** | Steady commit history, automatic redeploys, and automatic `VERCEL_GIT_COMMIT_SHA` injection |
| **Optional AI helper** | Hugging Face Inference Providers router (`router.huggingface.co/v1/chat/completions`, free account) | **SaaS** | Parses plain-English descriptions into draft form values validated by `validate_workload()`; manual form works even if unavailable |

Deployment model of the hosted CloudWise app itself: **Public cloud**.

---

## 4. Proof of zero cost

Every service used runs strictly on a free tier:

- **Vercel Hobby** — free personal/non-commercial plan (~100 GB bandwidth, 100 GB-hours of serverless functions/month; pauses at limit, never billed).
- **Neon Free** — free serverless Postgres (1 GB storage, 100 compute-hours/month, no expiry, scales to zero after 5 min idle).
- **GitHub Free** — free public repository.
- **Chart.js (jsDelivr CDN)** — open-source library, free CDN.
- **Hugging Face Free Account (optional AI helper)** — free inference router allowance only; app continues working manually if unset or exhausted.

**Zero-cost confirmation:** No credit or debit card was entered on any platform, and no paid plan or paid trial was started.

---

## 5. Scaling to 800 users

If all 800 students open CloudWise at the exact same moment:

1. **What fails first — database connections:** Concurrent serverless invocations each open short-lived Postgres connections. Using a direct connection string would hit Postgres connection limits first (and a cold wake-up after Neon's 5-minute idle suspension adds latency to the first query).
2. **Mitigation in place:** CloudWise uses Neon's **pooled** connection string (`-pooler` hostname) with `connect_timeout=5`, closes connections immediately after every request, and stays completely **stateless** (nothing kept in RAM or local disk).
3. **Compute elasticity:** Calculation routes (`GET /`, `POST /`, `POST /api/estimate`, `GET /how-we-decide`, `GET /health`) do not hit the database at all and execute pure Python in memory. Vercel Serverless Functions automatically spin up parallel instances to absorb traffic spikes and scale back to zero afterward.
4. **External API limit:** The optional AI endpoint (`POST /describe` / `/api/describe`) is rate-limited by Hugging Face's free allowance; if throttled, it returns a clean `503` message while the manual form remains fully available.

---

## 6. Setup and API

### Run locally

```powershell
git clone https://github.com/avito46/Cloud-Wise.git
cd Cloud-Wise
python -m pip install -r requirements.txt
copy .env.example .env   # fill values locally; never commit .env
python -m pytest -v      # runs all 70 tests
python app.py
```

### Environment variable names (from `.env.example`)

- `ROLL_NO` — university roll number returned by `GET /health`
- `DATABASE_URL` — Neon **pooled** Postgres connection string (`-pooler` hostname)
- `VERCEL_GIT_COMMIT_SHA` — injected automatically by Vercel on deploy
- `HF_TOKEN` — optional free Hugging Face token (*Make calls to Inference Providers*) for the AI workload helper
- `HF_MODEL` — optional model ID override (defaults to `meta-llama/Llama-3.1-8B-Instruct` in `config.py`)

### API endpoints

#### `GET /health`
Returns deployment health metadata (HTTP `200`).
```json
{ "roll_no": "2500320100353", "problem": 2, "commit": "2acbee8" }
```

#### `POST /api/estimate`
Accepts a JSON workload (either `rps` array of 24 non-negative numbers **or** `template`: `"college_erp"`, `"food_delivery"`, `"event_registration"`). Uses the same `validate_workload()` and engine as the web form.

Example request:
```json
{
  "users": 100,
  "rps": [50,50,50,50,50,50,50,50, 300,300,300,300,300,300,300,300,300,300, 100,100,100,100,100,100],
  "storage_gb": 50,
  "transfer_gb": 100,
  "os_control": false,
  "campus_data": false,
  "custom_code": true,
  "shared_community": false
}
```

Example response (`200 OK`, golden case summary):
```json
{
  "recommendation": { "service": "PaaS", "deployment": "public", "peak_rps": 300.0, "average_rps": 166.67, "...": "..." },
  "options": {
    "iaas_on_demand": { "size": "small", "compute": 8400.0, "storage": 100.0, "transfer": 500.0, "total": 9000.0 },
    "iaas_reserved":  { "size": "small", "compute": 8640.0, "storage": 100.0, "transfer": 500.0, "total": 9240.0 },
    "paas":           { "compute": 7740.0, "storage": 100.0, "transfer": 500.0, "total": 8340.0 },
    "saas":           { "compute": 15000.0, "storage": 0.0, "transfer": 0.0, "total": 15000.0 },
    "on_prem":        { "servers": 2, "compute": 19333.33, "storage": 0.0, "transfer": 0.0, "total": 19333.33 }
  },
  "mixed_plan": { "size": "small", "reserved_instances": 2, "total": 7656.0 },
  "cheapest_public": "paas",
  "break_even_month": 206,
  "simulations": { "iaas_small": { "...": "..." }, "iaas_medium": { "...": "..." }, "iaas_large": { "...": "..." }, "paas": { "...": "..." } }
}
```

Invalid JSON or invalid field values return HTTP `400`:
```json
{ "error": "Validation failed.", "fields": { "users": "Users cannot be negative." } }
```

#### `POST /api/describe` *(optional AI bonus)*
Accepts `{"description": "plain-English workload..."}`, calls the free Hugging Face router, validates the model output with `validate_workload()`, and returns `200` `{"workload": {...}}` for review — or clean `400`/`503` `{"error": "..."}`.

---

## 7. Important links

- **Live demo:** https://cloud-wise-teal.vercel.app
- **Health endpoint:** https://cloud-wise-teal.vercel.app/health
- **How we decide:** https://cloud-wise-teal.vercel.app/how-we-decide
- **Compare scenarios:** https://cloud-wise-teal.vercel.app/compare
- **GitHub repository:** https://github.com/avito46/Cloud-Wise
- **Demo video (2–3 min):** *(add unlisted YouTube or Google Drive link before submitting)*

---

## 8. Declaration

This project is my own individual work completed within the official 48-hour hackathon window, and I can explain every file and make live changes during the viva.

**AI tools used and purpose:**
- **Google Antigravity** (models: Gemini Helium High for planning, code generation, test authoring, and documentation; Gemini Flash for live browser QA testing at desktop and mobile widths).
- **Hugging Face Inference Providers (free tier)** as an optional runtime feature allowing users to draft workload inputs from plain English (output validated before review).
