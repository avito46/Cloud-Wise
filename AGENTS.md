# CloudWise rules
Source of truth: docs/problem.pdf. This is a finished product, not a prototype.

## Stack
- Python, Flask, Jinja, plain CSS and JavaScript, Chart.js
- Neon Postgres (psycopg, parameterised SQL)
- One Flask app deployed on Vercel serverless (pages + API)

## Structure
app.py            routes only
config.py         every rate and system parameter
engine/           pure functions: scaling.py, costs.py, recommend.py, mixed.py
db.py             scenario storage
validation.py     one validator shared by the form and the API
templates/ static/ tests/ docs/

## Rules
- UI, API and tests all call the same engine. No formula in templates or JS.
- No rate or parameter hardcoded outside config.py.
- Stateless: nothing important in memory or on disk.
- Secrets only in environment variables; keep .env.example (names only).
- No TODOs, placeholders, mock data, dead buttons or stub pages.
- Money: Decimal, rounded only for display.
- Small, readable functions. No unnecessary abstractions or libraries.
- A phase is done only when its tests pass and it works on the live URL.
- Ask before changing anything under "Calculation decisions".
- Do not commit; I commit myself. Explain each new file in 3 lines.
- Free tiers only. Never add a service that asks for a card.

## Calculation decisions
- need[h] = max(1, ceil(rps[h] / (capacity * 0.70)))
- IaaS: provisioned[h] = need[h].
- PaaS: provisioned[h] = min(need[h], provisioned[h-1] + 1). Scale-down is immediate.
- serving[h] = min(provisioned[h], provisioned[h-1]); billed = provisioned[h].
- The day repeats, so hour 0 follows hour 23. For PaaS, iterate until stable.
- SLA breach: serving[h] < need[h]. Also flag "overloaded" if rps > serving * capacity.
- Month = 30 days = 720 hours.
- Evaluate Small, Medium, Large; show each and pick the cheapest.
- Fixed = peak instances for 24 h. Waste % = (fixed - needed) / fixed * 100.
- Money saved = (fixed instance-hours - billed instance-hours) * price * 30.
- Reserved = peak * price * 0.60 * 720.
- PaaS capacity 150 req/s, Rs 6 per hour.
- SaaS = users * 150.
- On-prem servers = peak need at 400 req/s; each = 240000/36 + 3000 per month.
- Storage (Rs 2/GB) and transfer (Rs 5/GB) apply to IaaS, reserved, PaaS;
  0 for SaaS (bundled) and on-prem. Configurable per option.
- Mixed plan: for each size, try R = 0..peak;
  cost = R*price*0.6*720 + 30*price*sum(max(0, need[h]-R)). Take the minimum.
- Break-even: first month m where 240000*n + 3000*n*m < cloud_monthly*m,
  compared with the cheapest public cloud option; otherwise "never".

## Recommendation rules (first match wins)
Deployment:
1. Campus data and peak > 2 * average rps: hybrid
2. Campus data: private
3. Shared by several colleges or organisations with common needs: community
4. Otherwise: public
Service:
1. OS control needed: IaaS
2. No custom code needed and data need not stay on campus: SaaS
3. Campus data: IaaS
4. Otherwise: PaaS
Every reason quotes the user's inputs. /how-we-decide is generated from the same rule list.
Cost rows that conflict with the recommendation or campus rule are labelled, not hidden.
