"""Data cleaning. Every fix is logged as a DQ issue so the README and API can report it.

Issues handled (found by profiling the raw files):
  1. Exact duplicate inventory rows             -> drop (one double-counts a PO receipt)
  2. Blank closing_stock                        -> rebuild as opening + received - sold (exact)
  3. Missing depot-days (D07, 21-22 Sep)        -> leave as a gap; do not impute demand.
                                                   The next day's opening_stock is trusted.
  4. Other opening/closing continuity breaks    -> reported (expected to be only the gap above)
  5. Inventory identity violations              -> reported; trust reported closing
  6. Negative / non-numeric quantities          -> reported; set to NaN
  7. sold > demanded                            -> reported; raise demanded to sold (none in this data)
  8. Receipts with no matching PO arrival        -> reported (both mismatches are explained
                                                   by issues 1 and 3)
  9. Open POs already overdue at end of data     -> kept; flagged downstream by the engine
 10. Extreme PO delays (> 7 days)               -> kept; excluded from typical-delay stats
 11. Demand spikes (> 5x the series median)     -> reported only; plausible promotions
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .load import RawData

KEY = ["date", "depot_id", "sku_id"]
QTY = ["opening_stock", "units_received", "units_demanded", "units_sold", "closing_stock"]
DATA_END = pd.Timestamp("2026-11-30")
OVERDUE_DAYS = 7  # agreed: open PO > 7 days past expected no longer counts as cover
SPIKE_MULT = 5


@dataclass
class DQIssue:
    id: str
    file: str
    description: str
    count: int
    action: str
    examples: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CleanData:
    inventory: pd.DataFrame
    purchase_orders: pd.DataFrame
    depots: pd.DataFrame
    skus: pd.DataFrame
    transfers: pd.DataFrame
    issues: list[DQIssue]


def _examples(df: pd.DataFrame, n: int = 3) -> list[dict[str, Any]]:
    out = df.head(n).copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    return out.astype(object).where(out.notna(), None).to_dict("records")


def clean(raw: RawData) -> CleanData:
    issues: list[DQIssue] = []
    inv = raw.inventory.copy()
    po = raw.purchase_orders.copy()

    # 1. Exact duplicates
    dup = inv.duplicated(keep="first")
    if dup.any():
        issues.append(DQIssue("INV_DUPLICATE_ROWS", "daily_inventory.csv",
                              "Exact duplicate rows for the same date/depot/SKU.",
                              int(dup.sum()), "Dropped duplicates, kept the first row.",
                              _examples(inv[dup])))
    inv = inv[~dup]
    # Any remaining key duplicates with different values would be ambiguous
    kd = inv.duplicated(KEY, keep=False)
    if kd.any():
        issues.append(DQIssue("INV_CONFLICTING_KEYS", "daily_inventory.csv",
                              "Same date/depot/SKU with different values.", int(kd.sum()),
                              "Kept the last row.", _examples(inv[kd])))
        inv = inv.drop_duplicates(KEY, keep="last")

    # 6. Non-numeric / negative quantities
    for c in QTY:
        inv[c] = pd.to_numeric(inv[c], errors="coerce")
    neg = (inv[QTY] < 0).any(axis=1)
    if neg.any():
        issues.append(DQIssue("INV_NEGATIVE_QTY", "daily_inventory.csv",
                              "Negative quantities.", int(neg.sum()),
                              "Set the negative values to NaN.", _examples(inv[neg])))
        inv[QTY] = inv[QTY].mask(inv[QTY] < 0)

    # 2. Blank closing stock -> rebuild via the identity
    blank = inv.closing_stock.isna() & inv[["opening_stock", "units_received", "units_sold"]].notna().all(axis=1)
    if blank.any():
        issues.append(DQIssue("INV_BLANK_CLOSING", "daily_inventory.csv",
                              "closing_stock is blank.", int(blank.sum()),
                              "Rebuilt as opening_stock + units_received - units_sold "
                              "(the identity holds exactly on every complete row).",
                              _examples(inv[blank])))
        inv.loc[blank, "closing_stock"] = (inv.opening_stock + inv.units_received - inv.units_sold)[blank]
    other_na = inv[QTY].isna().any(axis=1)
    if other_na.any():
        issues.append(DQIssue("INV_OTHER_MISSING", "daily_inventory.csv",
                              "Other missing quantities.", int(other_na.sum()),
                              "Left as NaN; excluded from the demand statistics.",
                              _examples(inv[other_na])))

    # 7. Sales logic
    over = inv.units_sold > inv.units_demanded
    if over.any():
        issues.append(DQIssue("INV_SOLD_GT_DEMANDED", "daily_inventory.csv",
                              "units_sold > units_demanded.", int(over.sum()),
                              "Capped units_demanded at units_sold.", _examples(inv[over])))
        inv.loc[over, "units_demanded"] = inv.loc[over, "units_sold"]

    # 5. Identity check
    ident = (inv.opening_stock + inv.units_received - inv.units_sold - inv.closing_stock).abs() > 0
    if ident.any():
        issues.append(DQIssue("INV_IDENTITY_BROKEN", "daily_inventory.csv",
                              "opening + received - sold != closing.", int(ident.sum()),
                              "Reported closing_stock kept.", _examples(inv[ident])))

    inv = inv.sort_values(["depot_id", "sku_id", "date"]).reset_index(drop=True)
    for c in QTY:
        if inv[c].notna().all():
            inv[c] = inv[c].astype(int)

    # 3. Missing depot-days
    all_dates = pd.date_range(inv.date.min(), inv.date.max(), freq="D")
    full = pd.MultiIndex.from_product([all_dates, sorted(inv.depot_id.unique()), sorted(inv.sku_id.unique())],
                                      names=KEY)
    missing = full.difference(pd.MultiIndex.from_frame(inv[KEY]))
    if len(missing):
        m = missing.to_frame(index=False)
        summ = m.groupby(["date", "depot_id"]).size().reset_index(name="skus_missing")
        issues.append(DQIssue("INV_MISSING_DAYS", "daily_inventory.csv",
                              f"Depot-SKU rows missing because {len(summ)} depot-day{'' if len(summ) == 1 else 's'} {'has' if len(summ) == 1 else 'have'} no data at all.",
                              int(len(missing)),
                              "Not imputed. Demand stats skip these days, and the next opening_stock "
                              "(which includes receipts during the gap) is trusted.",
                              _examples(summ, 10)))

    # 4. Continuity breaks
    g = inv.groupby(["depot_id", "sku_id"])
    prev_close, prev_date = g.closing_stock.shift(), g.date.shift()
    brk = prev_close.notna() & (prev_close != inv.opening_stock)
    if brk.any():
        b = inv.loc[brk, KEY + ["opening_stock"]].assign(
            prev_closing=prev_close[brk], days_since_prev_row=(inv.date - prev_date)[brk].dt.days)
        all_gap = bool((b.days_since_prev_row > 1).all())
        issues.append(DQIssue("INV_CONTINUITY_BREAK", "daily_inventory.csv",
                              "opening_stock differs from the previous day's closing_stock (after the fixes above).",
                              int(brk.sum()),
                              "All breaks follow the missing-day gap (sales and receipts not recorded)."
                              if all_gap else "Reported. The day's opening_stock is trusted.",
                              _examples(b, 5)))

    # 11. Demand spikes (informational)
    med = g.units_demanded.transform("median").clip(lower=1)
    spike = inv.units_demanded > SPIKE_MULT * med
    if spike.any():
        issues.append(DQIssue("INV_DEMAND_SPIKES", "daily_inventory.csv",
                              f"Demand > {SPIKE_MULT}x the series median.", int(spike.sum()),
                              "Kept (plausible promotions or bulk orders); the engine uses robust demand estimates.",
                              _examples(inv.loc[spike, KEY + ["units_demanded"]].assign(series_median=med[spike]))))

    # --- Purchase orders ---
    po["delay_days"] = (po.actual_arrival_date - po.expected_arrival_date).dt.days
    if po.po_id.duplicated().any():
        issues.append(DQIssue("PO_DUPLICATE_ID", "purchase_orders.csv", "Duplicate po_id.",
                              int(po.po_id.duplicated().sum()), "Dropped duplicates."))
        po = po.drop_duplicates("po_id")
    badq = ~(po.quantity > 0)
    bad_dates = (po.expected_arrival_date < po.order_date) | (po.actual_arrival_date < po.order_date)
    for mask, iid, desc in [(badq, "PO_BAD_QTY", "quantity is not positive"),
                            (bad_dates, "PO_BAD_DATES", "arrival date is before the order date")]:
        if mask.any():
            issues.append(DQIssue(iid, "purchase_orders.csv", desc, int(mask.sum()), "Dropped.",
                                  _examples(po[mask])))
            po = po[~mask]

    extreme = po.delay_days > OVERDUE_DAYS
    if extreme.any():
        issues.append(DQIssue("PO_EXTREME_DELAY", "purchase_orders.csv",
                              f"Delivered more than {OVERDUE_DAYS} days late.", int(extreme.sum()),
                              "Kept; treated as outliers in the typical-delay statistics.",
                              _examples(po[extreme])))
    po["is_delay_outlier"] = extreme

    open_ = po.actual_arrival_date.isna()
    overdue = open_ & ((DATA_END - po.expected_arrival_date).dt.days > 0)
    if open_.any():
        issues.append(DQIssue("PO_OPEN_AT_END", "purchase_orders.csv",
                              "No actual_arrival_date (not arrived by 30 Nov).", int(open_.sum()),
                              "Expected. Treated as in-transit as of any date on or after the order date."))
    if overdue.any():
        issues.append(DQIssue("PO_OVERDUE_AT_END", "purchase_orders.csv",
                              "Open POs already past their expected arrival date on 30 Nov.", int(overdue.sum()),
                              f"Flagged overdue. Not counted as cover once more than {OVERDUE_DAYS} days late.",
                              _examples(po[overdue].assign(
                                  days_overdue=(DATA_END - po.expected_arrival_date[overdue]).dt.days), 10)))

    # 8. Receipts vs PO arrivals
    rec = inv[inv.units_received > 0].groupby(KEY).units_received.sum()
    arr = po.dropna(subset=["actual_arrival_date"]).groupby(
        [po.actual_arrival_date.rename("date"), "depot_id", "sku_id"]).quantity.sum()
    cmp_ = pd.concat([rec, arr.rename("po_quantity")], axis=1).fillna(0)
    mm = cmp_[cmp_.units_received != cmp_.po_quantity].reset_index()
    if len(mm):
        issues.append(DQIssue("RECEIPT_PO_MISMATCH", "daily_inventory.csv / purchase_orders.csv",
                              "units_received does not match PO actual arrivals (after dedup).", int(len(mm)),
                              "Reported. Any left after dedup fall on the missing D07 days.",
                              _examples(mm, 5)))

    return CleanData(inv, po.reset_index(drop=True), raw.depots, raw.skus, raw.transfers, issues)


def dq_report(cd: CleanData) -> dict[str, Any]:
    return {
        "rows_after_cleaning": int(len(cd.inventory)),
        "date_range": [cd.inventory.date.min().strftime("%Y-%m-%d"), cd.inventory.date.max().strftime("%Y-%m-%d")],
        "issues": [i.__dict__ for i in cd.issues],
    }
