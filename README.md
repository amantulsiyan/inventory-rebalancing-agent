# stockpulse: Inventory Rebalancing Agent

An AI agent that checks a distributor's 8 depots × 20 products every day. It flags stockouts, stockout risks and overstock with the numbers behind each one, has Gemini explain the day to planners in plain English, and suggests depot-to-depot transfers to fix the problems.

| | |
|---|---|
| **Live app** | https://inventory-agent-app.onrender.com |
| **API** | https://inventory-agent-api.onrender.com ([interactive docs](https://inventory-agent-api.onrender.com/docs)) |
| **Telegram bot** | [@inventory_rebalancing_agent_bot](https://t.me/inventory_rebalancing_agent_bot) |
| **Demo video** | [Watch on Google Drive](https://drive.google.com/file/d/1b_F41gHawCyHlh0gNh5r1u_Np_ass7Ng/view?usp=sharing) |

> Hosted on Render's free plan. After about 15 minutes idle, the first request takes up to a minute while the API wakes up.

**Stack:** Python 3.11 · FastAPI · pandas · Google Gemini (`gemini-3.5-flash-lite`, free tier) · React (Vite) · Telegram Bot API · Render

### Screenshots (30 Nov 2026)

**Overview:** depot chart, ₹ exposure, flagged depot-SKUs table and the Gemini summary with its number check.
![Overview tab](docs/screenshots/overview.png)

**Transfers:** the rebalancing plan, with quantity in whole cases, lead time, cost, value protected and the reason for each move.
![Transfers tab](docs/screenshots/transfers.png)

**Data quality:** every issue found in the source files and how it was handled.
![Data quality tab](docs/screenshots/data-quality.png)

---

## The problem

A consumer-goods distributor supplies shops from 8 depots in western and central India, and every depot carries the same 20 SKUs. On any given day some depots run out of products customers want (**stockout**: lost sales and customers) while others hold far more than they can sell (**overstock**: locked-up cash and storage, and expiry for perishables). Planners find these problems late, by going through spreadsheets by hand.

The brief ([PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md)) asks for an app that, **for any chosen date treated as "today"**:
1. detects depot-SKU pairs that are stocked out, at risk of a stockout, or overstocked;
2. gives each one a status, a severity and the numbers behind it;
3. summarises the day for a planner using a free-tier Gemini model;
4. (stretch goal) recommends stock transfers between depots, taking transfer cost and lead time into account.

The hard constraint is **no future information**. On a past date, the app may only use what a planner would have known that evening. For example, it can't use the real arrival date of an order that is still in transit.

## What the data shows

Five CSVs cover 1 Jun – 30 Nov 2026 (183 days):

| File | Rows | Contents |
|---|---|---|
| `daily_inventory.csv` | 29,255 | Opening stock, receipts, demand, units sold and closing stock per date × depot × SKU |
| `purchase_orders.csv` | 2,318 | Order date, expected arrival, actual arrival (blank if not arrived), quantity |
| `depots.csv` | 8 | City, region, storage capacity, replenishment lead time (2–4 days) |
| `skus.csv` | 20 | Name, category, unit cost, shelf life (120–730 days), case size |
| `depot_transfers.csv` | 56 | Distance, ₹ cost per unit and lead time for every depot pair |

What stood out:
- **Demand is mostly met, and the gaps are concentrated.** Across 790k units demanded, about 2.4k went unmet, in only 66 depot-SKU-days. A good detector has to catch a few sharp problems without flooding planners with alerts.
- **Sales hide demand.** When stock runs out, `units_sold` drops while `units_demanded` doesn't, so the engine forecasts from demand rather than sales.
- **Demand is weekly and rising.** Weekend demand is about 30% above weekdays, and average daily demand grew from about 25 to 29 units between June and November.
- **Late POs cause most stockouts, more than demand spikes do.** On 30 Nov, Mumbai's sunflower oil PO was 22 days overdue. Meanwhile Pune, one day away by road, held excess of exactly the products Mumbai and Nashik were short of. That makes rebalancing worth doing.
- **The data is messy on purpose:** duplicate rows, blank closing stock, two missing days for Indore, overdue and never-arrived POs, demand spikes. Details in [section 4](#4-data-quality-issues-and-how-i-handled-them).

## How it's solved

```
data/*.csv ─► clean ─► as-of-date snapshot ─► flag engine ─► rebalancer
                        (no future data)      (pandas, tested)      │
                                                    │               │
                                                    ▼               ▼
                                        Gemini agent (read-only tools, number check)
                                                    │
                       ┌────────────────────────────┼─────────────────────────┐
                 FastAPI /api/*             React app (stockpulse)       Telegram bot
```

1. **Cleaning** ([`engine/clean.py`](backend/engine/clean.py)) fixes or reports each data-quality issue.
2. **As-of snapshot** ([`engine/snapshot.py`](backend/engine/snapshot.py)) cuts every input to what was known at the end of the chosen date. A test checks that results are identical whether or not the future data exists.
3. **Flag engine** ([`engine/flags.py`](backend/engine/flags.py)) projects stock forward using the demand forecast, lead times and POs in transit. It assigns STOCKOUT, STOCKOUT RISK or OVERSTOCK with a severity and a ₹ impact.
4. **Rebalancer** ([`engine/rebalance.py`](backend/engine/rebalance.py)) matches short depots with depots that have spare stock of the same SKU. A transfer must arrive in time, cost little relative to the product, and move whole cases.
5. **Gemini agent** ([`agent/`](backend/agent/)) gets a JSON briefing and read-only tools, and writes the summary. Every number in its text is checked against the data, and a template summary takes over if the LLM is unavailable.
6. **Three front ends** share one engine: the React dashboard, the REST API and a Telegram bot.

## Glossary of technical terms

| Term | Meaning here |
|---|---|
| **Depot-SKU pair** | One product at one depot, the unit that gets flagged (8 × 20 = 160 pairs) |
| **SKU** | Stock-keeping unit: one distinct product, e.g. Sunflower Oil 1L |
| **Stockout** | Closing stock is 0, or units sold < units demanded, so demand went unmet |
| **Stockout risk** | Projected stock falls below safety stock within the protection window |
| **Overstock** | Stock well above what the depot needs: too many days of cover for the shelf life, or above 1.5 × the order-up-to level |
| **As-of date / point-in-time** | The chosen "today". Only data known by its end is used, so there's no look-ahead bias |
| **Look-ahead bias** | Using information that wasn't available yet, e.g. a PO's real arrival date |
| **PO (purchase order)** | A replenishment order from the supplier, with expected and actual arrival dates |
| **In transit** | Ordered but not yet arrived. Counted on its *expected* date until it's more than 7 days overdue |
| **Replenishment lead time (L)** | Days from ordering to arrival for a depot (2–4) |
| **Delay buffer** | Extra days for late deliveries: the 95th percentile of PO lateness, estimated from POs that had arrived by the analysis date (2 days on every date in this data) |
| **Protection window (W)** | L + delay buffer: the soonest a new order can reliably arrive, so only a transfer can help inside it |
| **Demand rate** | 28-day mean of units demanded, adjusted with a day-of-week profile |
| **σ (sigma)** | Standard deviation of daily demand |
| **Service level / z** | Target chance of not running out. 95% gives z = 1.65 |
| **Safety stock** | z · σ · √W: a buffer against demand swings during the protection window |
| **Days of cover** | Stock on hand ÷ daily demand rate |
| **Review period** | The typical gap between reorders: the median gap between POs placed by the analysis date (11–12 days; 12 before there is enough history) |
| **Order-up-to level** | Demand × (L + review period) + safety stock: what a depot should hold after reordering |
| **Severity** | CRITICAL / HIGH / MEDIUM / LOW, ranked within each level by ₹ impact |
| **₹ impact** | Unit cost × units short or in excess |
| **Rebalancing / transfer** | Moving stock from a depot with excess to one that is short |
| **Donor / receiver** | The depot sending stock / the depot receiving it |
| **Case size** | Units per case. Transfers are rounded to whole cases |
| **Backtest** | Re-running the risk rule on past dates to see how many real stockouts it warned about in advance |
| **Function calling (tools)** | Gemini calling Python functions, e.g. `get_recent_trend`, to fetch extra data |
| **Number check** | Every number in the AI summary must appear in the data the model was given. Any that don't are shown as unverified |
| **Template fallback** | A summary built by the engine without an LLM, used when Gemini is unavailable |
| **Webhook / long polling** | Two ways the Telegram bot receives messages: Telegram pushes them to the API, or the bot asks Telegram for them |
| **Lakh (L)** | 1,00,000 in Indian digit grouping, so ₹1.22L = ₹122,000 |

---

## 1. Setup and run

You need Python 3.11+ and Node 18+.

**Backend** (from the repo root):
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
# then edit backend/.env and set GEMINI_API_KEY=<your key from https://aistudio.google.com/apikey>
uvicorn main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

**Frontend** (in a second terminal):
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. Vite forwards `/api` requests to port 8000.

### Using the app
- **Overview:** a depot chart (click a column to filter the flags table to that depot), shortage exposure with lost sales, excess capital and value recoverable by transfers, open flags by severity, unmet demand by category, and the top transfer. Below that are the flags table and the AI summary.
- **Flags table:** filter by status, severity, depot or text, and sort any column. Click a row (or press Enter on it) to open a detail panel with the key numbers, the next PO, the reasons and a 28-day stock and demand chart. Hover over the chart (tap on a phone, or focus it and use the arrow keys) to read any day's closing stock, demand, units sold, unmet demand, opening stock and receipts. **Show all pairs** adds the 150 healthy pairs, greyed out, so you can see nothing is hidden.
- **Downloads (PDF, Excel, CSV):** every table (flags, transfers, data quality) has one Download menu with PDF, Excel (.xlsx) and CSV. All three formats use the same layout, built from one report definition (`frontend/src/report.js`): the report title, analysis date, scope (row count and active filters), generation time, the summary figures, the table exactly as shown (filters and sort), and the same footnote. Excel keeps numbers as numbers (₹ formatted), freezes the header row and adds filters. Files are named `stockpulse_<table>_<date>.<ext>`, for example `stockpulse_flags_2026-11-30.xlsx`. The AI summary downloads as a PDF with the same header and footer (`stockpulse_ai-summary_<date>.pdf`). Everything is built in the browser; the PDF library loads only when you click Download, and the Excel writer has no dependency.
- **Transfers** and **Data quality** tabs show the transfer plan and every data issue with its handling.
- The tab and date are kept in the address (e.g. `?tab=transfers&date=2026-11-30`), so refresh, the back button and shared links keep the view.
- Banners explain dates the engine can't fully judge: the first days of June (overstock checks paused, see section 2) and depot-days with no data (Indore on 21–22 Sep).
- The layout works down to phone width, and everything can be used from the keyboard.

### Telegram bot
The same engine and AI summary are available in Telegram.

- **Bot name:** Inventory Rebalancing Agent
- **Username:** [@inventory_rebalancing_agent_bot](https://t.me/inventory_rebalancing_agent_bot)

Open the link (or search for the username in Telegram) and send `/start`.
The bot runs in one of two ways:
- **Deployed (webhook):** the API answers Telegram at `POST /api/telegram/webhook` and registers that address with Telegram every time it starts. Every request must carry the secret derived from `TELEGRAM_WEBHOOK_SECRET`; anything else gets 403. See [Deploying to Render](#deploying-to-render).
- **Locally (polling):** set `TELEGRAM_BOT_TOKEN` in `backend/.env` (create a bot with @BotFather), then from `backend/` run `python bot.py`. It needs no public URL and answers only while it runs. Starting it removes the deployed webhook, so restart the Render API afterwards to switch the bot back.

 Commands (the date is optional and defaults to the last day in the data, 30 Nov 2026):

| Command | Reply |
|---|---|
| `/summary [date]` | The AI summary, the same text as the app |
| `/flags [date] [filters]` | Flagged pairs. Filters: `stockout`, `risk`, `overstock`, a severity (`critical`…`low`), a depot (`D01` or `Mumbai`) or a SKU (`S004`), combinable |
| `/transfers [date]` | Recommended transfers with cost and value protected |
| `/pair <depot> <sku> [date]` | One pair's metrics, reasons and last 7 days, e.g. `/pair D01 S004` |
| `/depots`, `/skus`, `/dates`, `/help` | Reference lists and help |

Bad input (unknown filter, date outside the data, missing arguments) gets a short explanation instead of an error.

### Deploying to Render
[`render.yaml`](render.yaml) is a Render Blueprint that creates two free services: `inventory-agent-api` (FastAPI and the Telegram webhook) and `inventory-agent-app` (the React app, served as a static site).

1. Push the repo to GitHub.
2. In Render: **New > Blueprint**, pick the repo, and enter `GEMINI_API_KEY` and `TELEGRAM_BOT_TOKEN` when asked. `TELEGRAM_WEBHOOK_SECRET` is generated for you.
3. When both services are live, check that the API's address in its dashboard is `https://inventory-agent-api.onrender.com`. If Render gave it a different one, set `VITE_API_BASE` on `inventory-agent-app` to that address and redeploy the app.
4. Stop any local `python bot.py`. When the API starts it points Telegram at itself, and its log shows `telegram webhook set to …`.

On the free plan the API sleeps after about 15 minutes without requests. The first app load or bot message after that takes about a minute while it wakes up; Telegram resends the message, so it still gets answered.

**Without a Gemini key** the app still works. The summary panel shows a template summary built by the engine and says the LLM was not available.

**Tests and scripts** (run from `backend/`):
```powershell
python -m pytest -q                    # 91 tests: cleaning, flags, no-future-data check (data and parameters), transfers, API, summary text and fallback, Telegram bot and webhook
python scripts/dq_report.py            # writes output/dq_report.json
python scripts/backtest.py             # backtests the risk flag at three service levels (~1 min)
python scripts/export_example.py 2026-11-30 --refresh   # regenerates examples/
```

### API
Live at https://inventory-agent-api.onrender.com. The root address shows a welcome page; `/docs` has the full reference.

| Endpoint | Returns |
|---|---|
| `GET /api/flags?date=YYYY-MM-DD[&status=&severity=&depot_id=&sku_id=]` | Flagged depot-SKUs, sorted by severity then ₹ impact. Also counts, depot utilisation, depots with no data that day (`depots_missing_data`) and pairs with too little history (`pairs_low_history`). |
| `GET /api/summary?date=…[&refresh=true]` | The AI summary, its source (Gemini or template), the tool calls it made, and the results of the number check and the field-name check. Cached per date. |
| `GET /api/pairs?date=…` | Every depot-SKU pair with all its metrics, including healthy ones (status `OK`) |
| `GET /api/transfers?date=…` | Recommended transfers (stretch goal) |
| `GET /api/pair?date=…&depot_id=…&sku_id=…` | Metrics and the last 28 days of history for one pair |
| `GET /api/dq-report` | Data-quality issues found and how each was handled |
| `GET /api/meta` | Date range, depots, SKUs |
| `POST /api/telegram/webhook` | Telegram updates (deployed bot). Needs Telegram's secret header; hidden from the API docs |

---

## 2. Definitions and why I chose them

Full write-up: [docs/definitions.md](docs/definitions.md). All thresholds are in [backend/config.py](backend/config.py).

Everything is computed **as of the chosen date D**, using only what a planner would know at the end of D:
- inventory rows dated D or earlier;
- POs ordered on or before D. A PO counts as delivered only if it arrived on or before D. For any other PO, only its **expected** arrival date is used; its actual arrival date is hidden.

This filtering happens in one place, [`engine/snapshot.py`](backend/engine/snapshot.py). A test runs the engine on the full dataset and again on data cut off at D (with later arrivals erased) and requires identical results. A second test does the same for the two estimated parameters, the delay buffer and the review period ([`tests/test_flags.py`](backend/tests/test_flags.py)).

**Building blocks**
- **Demand rate** is the 28-day mean of `units_demanded`, adjusted by a day-of-week profile. I use demand rather than sales because sales stop when stock runs out, which hides demand exactly when a depot is short. Weekend demand is about 30% higher than weekday demand in this data.
- **Lead time L** comes from `depots.csv` (2–4 days). It matches the PO data on 99.96% of orders. I add a **delay buffer**: the 95th percentile of lateness over POs that had arrived by the analysis date. It is 2 days on every date. Until 50 POs have arrived, a 2-day policy default is used.
- **Protection window W = L + 2** is the soonest an order placed today can reliably arrive.
- **Safety stock = 1.65 · σ · √W** gives a 95% service level.

| Status | Rule | Reasoning |
|---|---|---|
| **STOCKOUT** | Closing stock = 0, **or** units sold < units demanded today | Demand went unmet. Counting days where the depot ran short but didn't hit zero catches lost sales that zero-stock alone misses. |
| **STOCKOUT RISK** | Projected stock (on hand + POs on their expected date − forecast demand) falls **below safety stock within W days** | Inside W, a new order can no longer arrive in time, so only a transfer can help. Beyond W, a normal order can still fix it. |
| **OVERSTOCK (MEDIUM, expiry)** | Days of cover > min(60, ½ × shelf life) | Stock that can't sell well within its shelf life risks being written off. |
| **OVERSTOCK (LOW, excess)** | Stock > 1.5 × order-up-to level, where order-up-to = demand × (L + review period) + safety stock, and the review period is the median gap between POs placed by the analysis date (12 days for most dates) | Cash tied up well beyond what the depot's own ordering pattern needs. This is stock other depots could use. |

**Too little history.** Overstock needs a demand rate to compare stock against. With fewer than 7 days of demand history (1–6 Jun), one or two days of demand make almost any normal stock look like months of cover: on 1 Jun the rules would flag 45 pairs. So overstock checks are skipped until 7 days of history exist, and the app says so in a banner. Stockouts are still flagged, since they are observed facts, and risk flags are kept but noted as low confidence.

**Missing data.** A depot with no inventory rows on D (Indore, D07, on 21–22 Sep) is not checked. The API lists it in `depots_missing_data` and the app shows it as "no data" rather than as a healthy 0.

Depot storage capacity is tracked; anything above 90% would be a warning. It never triggers, because the highest utilisation is 60% (Pune on 30 Nov).

Two choices go beyond the basic rules:
- **Overdue POs.** A PO counts as incoming stock until it is 7 days past its expected date. After that it is excluded and called out as stale. Mumbai's sunflower oil PO, 22 days late, is the main example.
- **Severity.** A stockout is CRITICAL unless stock already on the way covers the whole protection window, in which case it is HIGH. A risk is CRITICAL if stock hits zero before L, HIGH before W, and MEDIUM if it only drops below safety stock. Within each level, flags are ranked by ₹ impact (unit cost × units short or in excess).

**Backtest** (`scripts/backtest.py`, Jul–Nov):

| Service level z | Flags / day | Stockout episodes warned in advance | Risk flags followed by a real stockout |
|---|---|---|---|
| 1.28 (90%) | 3.0 | 12 / 13 | 28% |
| **1.65 (95%, used)** | 3.4 | **13 / 13** | 17% |
| 2.05 (98%) | 4.4 | 13 / 13 | 11% |

At 95%, every stockout was flagged in advance, at about 3 flags a day. Low precision is expected: many flagged pairs are saved by a PO arriving on time, and "below safety stock" is meant to be an early warning.

---

## 3. How the agent works

Code: [`backend/agent/`](backend/agent/)

1. **The engine computes every number** with pandas code that has its own tests. The LLM never does arithmetic.
2. **Gemini receives a short JSON briefing** of the day: counts, each flag with its reasons and numbers, the recommended transfers, and depot utilisation. The system prompt restates the definitions and the rules: use only the numbers given, stay concise, and use the structure headline → act today → watch → transfers.
3. **It can call read-only tools** through Gemini's automatic function calling:
   - `get_recent_trend(depot, sku, days)` returns recent stock, demand and sales history, so it can explain *why*, e.g. rising demand or no PO on the way;
   - `get_pair_detail(depot, sku)` returns one pair's full metrics;
   - `get_depot_overview(depot)` returns every SKU at one depot.

   All tools only see data up to D.
4. **A number check** pulls every number out of the summary and checks that it appears in the briefing or a tool result. Any that don't are returned as `unverified_numbers` and shown as a warning in the UI.
5. **A field-name check.** The model sometimes copied JSON keys into its prose, e.g. "(days_until_due: -4)". Asides like that are removed, and any other briefing field name left in the text is returned as `leaked_fields`. The UI shows the "all numbers verified" badge only when both checks pass.
6. **Reliability:** free-tier models are often briefly overloaded (503). The agent retries with backoff, then falls back to other free-tier flash-lite models (`GEMINI_FALLBACK_MODELS` in config). Summaries are cached per date, keyed on a fingerprint of the briefing and the prompt, so a cached summary is regenerated automatically when the engine's output or the prompt changes. If no key is set or every model fails, the app shows a template summary built from the same flags, so the demo always works.
7. **Prompt fixes from testing:** early runs said a PO due tomorrow was "due today" and called 4 stockout items "4 depots". The briefing now includes `days_until_due` and precomputed `headline_facts` (item counts and depot names), so the model never has to do date arithmetic or count. The prompt also asks for plain words instead of field names or codes like `STOCKOUT_RISK`, and for money as ₹ with Indian digit grouping (₹1,10,140). The checks can't catch every wording error, so I also read the 30 Nov output against the flags by hand.

---

## 4. Data-quality issues and how I handled them

Code: [`engine/clean.py`](backend/engine/clean.py). The same list is in the app's **Data quality** tab and in `GET /api/dq-report`.

| Issue | Count | Handling |
|---|---|---|
| Exact duplicate inventory rows | 15 | Dropped. One (6/15 D06 S005) would otherwise have counted a 540-unit receipt twice. |
| Blank `closing_stock` | 58 | Rebuilt as opening + received − sold. This formula holds exactly on every complete row. |
| Missing days: D07 has no rows for 21–22 Sep | 40 rows | Not filled in. The demand window just has fewer days, and the 23 Sep opening stock is trusted. On those two dates Indore is reported as having no data, both in the API and in the app. |
| Opening stock ≠ previous day's closing | 20 | All are D07 on 23 Sep. Two unrecorded days of sales plus two PO receipts (S004 +456, S014 +220) explain them. |
| Receipts with no matching PO arrival | 2 | The same two D07 receipts, which fell on the missing days. |
| POs with no actual arrival date | 61 | Expected: not yet arrived by 30 Nov. Treated as in transit. |
| …already overdue on 30 Nov | 6 | Counted as incoming stock up to 7 days late, then excluded and flagged. |
| Extreme PO delays (+12 and +16 days) | 2 | Kept, but treated as outliers when deriving the delay buffer. |
| Demand above 5× the series median | 7 | Kept as plausible promotions or bulk orders. Reported only. |

I also checked for and found none of: negative quantities, sold > demanded, sold > available, duplicate PO IDs, POs arriving before they were ordered, or asymmetric or self transfer routes.

---

## 5. Rebalancing (stretch goal)

Code: [`engine/rebalance.py`](backend/engine/rebalance.py). For each SKU:
- **Receivers** are STOCKOUT and RISK pairs, most severe first. The amount needed is whatever brings the projected stock back up to safety stock.
- **Donors** are pairs of the same SKU holding more than their own order-up-to level. A transfer never takes a donor below what it needs for its lead time, review period and safety stock. Overstocked donors are used first.
- A transfer must **arrive in time** (transfer lead time ≤ the receiver's days to stockout) and **be worth it** (cost per unit ≤ 25% of unit cost).
- Quantities are rounded to **whole cases**. Among the routes that qualify, the fastest and then cheapest is chosen.

**30 Nov:** 5 transfers costing ₹3,213 would protect ₹1,21,780 of stock value. The main one moves 612 units of sunflower oil from Pune (overstocked) to Mumbai (out of stock, with its PO 22 days overdue). That transfer takes 1 day, versus Mumbai's 3-day replenishment lead time.

---

## 6. Example output: 30 Nov 2026

Files in [`examples/`](examples/): `2026-11-30_flags.json`, `_transfers.json`, `_summary.md` / `.json`, and a screenshot.

- **4 stockouts:**
  - Sunflower oil at Mumbai is CRITICAL. 50 units of demand went unmet and its 1,068-unit PO is 22 days overdue.
  - Fruit juice at Pune is CRITICAL. Its 396-unit PO is 8 days overdue.
  - Milk powder at Nashik is HIGH, with 96 units arriving.
  - Potato chips at Mumbai is HIGH, with 720 units arriving.
- **6 overstock:**
  - Shampoo at Ahmedabad has 70 days of cover.
  - The others are Pune milk powder, oil and chips; Nashik ghee; and Surat floor cleaner.
- **The pattern:** Pune has excess of exactly the products Mumbai and Nashik are short of, and the two cities are 1 day apart by road. Most of November's stockouts trace back to late or stale POs (D01 S004, D02 S020) rather than to demand spikes, although demand did rise steadily from June (25/day) to November (29/day).

---

## 7. Assumptions, limitations and next steps

**Assumptions**
- Unit cost stands in for the value of a lost sale, since no prices or margins are given.
- A PO more than 7 days overdue can't be relied on.
- Transfers are only between depots. No new POs are suggested.
- The transfer table's lead times are taken as given.

**Limitations**
- Demand is forecast as a 28-day mean with a weekday profile. That is simple and robust, but it doesn't model trend or seasonality.
- Lost sales are measured at cost.
- Rebalancing is greedy per SKU, not a network-wide optimum.
- Shelf life is applied to cover days, not to actual batch ages, because there is no batch data.
- The first 6 days of June have too little demand history, so overstock isn't checked on those dates.
- The delay buffer and review period are estimated from POs known on the analysis date. Until there are 50 arrived POs or 100 reorder gaps (roughly the first three weeks of June), policy defaults of 2 and 12 days are used. A test checks that both values are identical with and without the later data.

**With more time**
- Add a trend-aware forecast (e.g. Holt-Winters) and estimate the service level per SKU.
- Solve transfers as a min-cost-flow or LP problem, and suggest PO quantities alongside them.
- Track flags over time (new vs. continuing) and add alerting.
- Let planners give feedback on flags so the thresholds can be tuned.
- Add a chat-style agent so planners can ask follow-up questions.

---

## Repository layout
```
backend/
  main.py              FastAPI app
  bot.py               Telegram bot (long polling, same engine)
  config.py            all thresholds
  engine/              load, clean, snapshot (as-of filter), flags, rebalance
  agent/               Gemini agent, prompts, number check
  scripts/             dq_report, backtest, export_example
  tests/               pytest suite
frontend/src/          React app: Overview (cards, depot chart), FlagsTable + PairDetail drawer,
                       Summary, Transfers, DataQuality, shared styles, icons and formatting
docs/definitions.md    definitions and the reasoning behind them
examples/              30 Nov 2026 output
render.yaml            Render Blueprint (API + Telegram webhook, static web app)
```
