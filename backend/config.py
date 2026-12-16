"""All thresholds in one place. The rationale for each is in docs/definitions.md."""

# --- Demand estimation ---
DEMAND_WINDOW_DAYS = 28        # rolling window for the demand rate (4 full weeks, so weekdays are balanced)
DEMAND_MIN_DAYS = 7            # below this many days of history: no overstock checks, risk marked low confidence
USE_WEEKDAY_PROFILE = True     # Sat/Sun demand is ~30% above weekdays in this data

# --- Replenishment ---
# Lead time per depot comes from depots.csv (it matches PO expected-order gaps on 99.96% of POs).
DELAY_BUFFER_DAYS = 2          # default only: the engine re-estimates it as of each date (95th pct of PO lateness)
OVERDUE_GRACE_DAYS = 7         # open PO > 7 days past expected: no longer counted as cover (agreed)

# --- Stockout risk ---
SERVICE_LEVEL_Z = 1.65         # 95% cycle service level (agreed)

# --- Overstock ---
OVERSTOCK_MAX_COVER_DAYS = 60       # agreed cap on cover days
OVERSTOCK_SHELF_LIFE_FRACTION = 0.5 # agreed: never hold more than half the shelf life in cover
EXCESS_COVER_MULTIPLIER = 1.5       # policy tier: on-hand > 1.5x the order-up-to level (agreed)
REVIEW_PERIOD_DAYS = 12             # default only: re-estimated as of each date (median gap between POs)
PARAM_MIN_ARRIVED_POS = 50          # below this, use the default delay buffer
PARAM_MIN_PO_GAPS = 100             # below this, use the default review period
CAPACITY_WARN_UTILISATION = 0.90    # depot-level warning

# --- Severity bands: days until projected stockout, as a fraction of lead time ---
# CRITICAL: already out, or out before any order placed today can arrive.
# HIGH: out within lead time + delay buffer even counting in-transit stock.
# MEDIUM: below safety stock within the protection window.
SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

GEMINI_MODEL = "gemini-3.5-flash-lite"
# Tried in order if the primary is overloaded (503) or rate-limited (429). All free tier.
GEMINI_FALLBACK_MODELS = ["gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]
GEMINI_RETRIES_PER_MODEL = 3
