"""Flag engine: STOCKOUT / STOCKOUT_RISK / OVERSTOCK with severity and supporting numbers.

Definitions and rationale: docs/definitions.md. All inputs come from a Snapshot,
so nothing after the as-of date can leak in.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

import config as C

from .snapshot import Snapshot

SEV_RANK = {s: i for i, s in enumerate(C.SEVERITY_ORDER)}


def _n(k: int, word: str) -> str:
    """'1 day', '3 days', '1 PO', '2 POs'."""
    return f"{k} {word}{'' if k == 1 else 's'}"


def _weekday_index(hist: pd.DataFrame) -> np.ndarray:
    """Network-wide demand index by weekday (Mon=0), from the demand window.

    Pooled across all depot-SKUs, because 4 observations per weekday per pair
    are too noisy on their own.
    """
    if not C.USE_WEEKDAY_PROFILE or hist.empty:
        return np.ones(7)
    h = hist.assign(rel=hist.units_demanded / hist.groupby(["depot_id", "sku_id"]).units_demanded.transform("mean"))
    idx = h.groupby(h.date.dt.day_of_week).rel.mean().reindex(range(7)).fillna(1.0).to_numpy()
    return idx / idx.mean()


def compute_pairs(s: Snapshot) -> pd.DataFrame:
    """One row per depot-SKU for the as-of date, with every metric (flagged or not)."""
    d = s.as_of
    inv = s.inventory
    today = inv[inv.date == d]
    win = inv[inv.date > d - pd.Timedelta(days=C.DEMAND_WINDOW_DAYS)]
    wk = _weekday_index(win)

    stats = win.groupby(["depot_id", "sku_id"]).units_demanded.agg(mu="mean", sigma="std", n_days="count")
    t = (today.set_index(["depot_id", "sku_id"]).join(stats).reset_index()
         .merge(s.depots, on="depot_id").merge(s.skus, on="sku_id"))
    t["sigma"] = t.sigma.fillna(0.0)

    # In-transit stock by expected date. Overdue POs are assumed to land tomorrow,
    # unless they are more than OVERDUE_GRACE_DAYS late (then they are not counted).
    op = s.open_pos.copy()
    op["days_overdue"] = (d - op.expected_arrival_date).dt.days.clip(lower=0)
    op["counted"] = op.days_overdue <= C.OVERDUE_GRACE_DAYS
    op["eta"] = op.expected_arrival_date.where(op.expected_arrival_date > d, d + pd.Timedelta(days=1))
    po_by_pair = {k: g for k, g in op.groupby(["depot_id", "sku_id"])}

    rows = []
    for r in t.itertuples(index=False):
        L = int(r.replenishment_lead_time_days)
        W = L + C.DELAY_BUFFER_DAYS
        mu = float(r.mu)
        ss = C.SERVICE_LEVEL_Z * float(r.sigma) * math.sqrt(W)
        pos = po_by_pair.get((r.depot_id, r.sku_id))
        in_transit = int(pos[pos.counted].quantity.sum()) if pos is not None else 0
        stale = pos[~pos.counted] if pos is not None else None

        # Day-by-day projection over the protection window
        proj, onhand_only = float(r.closing_stock), float(r.closing_stock)
        min_proj, days_to_zero, days_to_zero_no_po = proj, None, None
        for k in range(1, W + 1):
            day = d + pd.Timedelta(days=k)
            f = mu * wk[day.weekday()]
            arr = 0 if pos is None else float(pos[pos.counted & (pos.eta == day)].quantity.sum())
            proj += arr - f
            onhand_only -= f
            min_proj = min(min_proj, proj)
            if proj < 0 and days_to_zero is None:
                days_to_zero = k
            if onhand_only < 0 and days_to_zero_no_po is None:
                days_to_zero_no_po = k

        unmet = int(r.units_demanded - r.units_sold)
        doc = (r.closing_stock / mu) if mu > 0 else float("inf")
        expiry_limit_days = min(C.OVERSTOCK_MAX_COVER_DAYS, C.OVERSTOCK_SHELF_LIFE_FRACTION * r.shelf_life_days)
        order_up_to = mu * (L + C.REVIEW_PERIOD_DAYS) + ss
        policy_limit = C.EXCESS_COVER_MULTIPLIER * order_up_to

        status, severity, reasons = "OK", None, []
        impact = 0.0
        if r.closing_stock == 0 or unmet > 0:
            status = "STOCKOUT"
            if r.closing_stock == 0:
                reasons.append("closing stock is 0")
            if unmet > 0:
                reasons.append(f"{unmet} units of demand went unmet today")
            # CRITICAL unless in-transit stock lands soon enough that the projection never goes negative
            severity = "CRITICAL" if days_to_zero is not None else "HIGH"
            if days_to_zero is None and in_transit > 0:
                reasons.append(f"{in_transit} units in transit should restore stock within {W} days")
            shortfall = max(0.0, ss - min_proj)
            impact = (unmet + shortfall) * r.unit_cost_inr
        elif min_proj < ss and mu > 0:
            status = "STOCKOUT_RISK"
            shortfall = ss - min_proj
            if days_to_zero is not None and days_to_zero <= L:
                severity = "CRITICAL"
                reasons.append(f"projected to run out in {_n(days_to_zero, 'day')}, before a new order (lead time {L}d) can arrive")
            elif days_to_zero is not None:
                severity = "HIGH"
                reasons.append(f"projected to run out in {_n(days_to_zero, 'day')}, within lead time + delay buffer ({W}d)")
            else:
                severity = "MEDIUM"
                reasons.append(f"projected to fall below safety stock ({ss:.0f}) within {W} days")
            impact = shortfall * r.unit_cost_inr
        elif r.n_days < C.DEMAND_MIN_DAYS:
            # Too little history to say stock is excessive (e.g. the first days of the data):
            # a single day's demand makes almost any healthy stock look like months of cover.
            pass
        elif mu > 0 and doc > expiry_limit_days:
            status, severity = "OVERSTOCK", "MEDIUM"
            excess = r.closing_stock - expiry_limit_days * mu
            reasons.append(f"{doc:.0f} days of cover exceeds the expiry limit of {expiry_limit_days:.0f} days "
                           f"(shelf life {r.shelf_life_days}d)")
            impact = excess * r.unit_cost_inr
        elif mu > 0 and r.closing_stock > policy_limit:
            status, severity = "OVERSTOCK", "LOW"
            excess = r.closing_stock - policy_limit
            reasons.append(f"stock is {r.closing_stock / order_up_to:.1f}x the normal order-up-to level "
                           f"({order_up_to:.0f} units)")
            impact = excess * r.unit_cost_inr

        if stale is not None and len(stale):
            reasons.append(f"{_n(len(stale), 'PO')} more than {C.OVERDUE_GRACE_DAYS} days overdue "
                           f"{'is' if len(stale) == 1 else 'are'} not counted "
                           f"({int(stale.quantity.sum())} units)")
        if r.n_days < C.DEMAND_MIN_DAYS:
            reasons.append(f"low confidence: only {int(r.n_days)} days of demand history")

        next_po = None
        if pos is not None and len(pos):
            nxt = pos.sort_values("expected_arrival_date").iloc[0]
            next_po = {"po_id": nxt.po_id, "quantity": int(nxt.quantity),
                       "expected_arrival_date": nxt.expected_arrival_date.strftime("%Y-%m-%d"),
                       "days_overdue": int(nxt.days_overdue),
                       "days_until_due": int((nxt.expected_arrival_date - d).days)}

        excess_units = 0
        if status == "OVERSTOCK":
            excess_units = int(r.closing_stock - (expiry_limit_days * mu if severity == "MEDIUM" else policy_limit))

        rows.append({
            "date": d.strftime("%Y-%m-%d"),
            "depot_id": r.depot_id, "city": r.city, "region": r.region,
            "sku_id": r.sku_id, "sku_name": r.sku_name, "category": r.category,
            "status": status, "severity": severity, "reasons": reasons,
            "closing_stock": int(r.closing_stock),
            "units_demanded_today": int(r.units_demanded), "units_sold_today": int(r.units_sold),
            "unmet_today": unmet,
            "avg_daily_demand": round(mu, 1), "demand_std": round(float(r.sigma), 1),
            "days_of_cover": round(doc, 1) if math.isfinite(doc) else None,
            "lead_time_days": L, "protection_window_days": W,
            "safety_stock": round(ss), "in_transit_units": in_transit,
            "min_projected_stock": round(min_proj),
            "days_to_stockout": days_to_zero,
            "days_to_stockout_without_po": days_to_zero_no_po,
            "order_up_to_level": round(order_up_to),
            "expiry_limit_days": round(expiry_limit_days),
            "excess_units": max(excess_units, 0),
            "shortfall_units": round(max(0.0, ss - min_proj)) if status in ("STOCKOUT", "STOCKOUT_RISK") else 0,
            "next_po": next_po,
            "stale_overdue_units": int(stale.quantity.sum()) if stale is not None and len(stale) else 0,
            "unit_cost_inr": float(r.unit_cost_inr),
            "case_size": int(r.case_size),
            "impact_inr": round(impact),
            "n_days_hist": int(r.n_days),
            "low_confidence": bool(r.n_days < C.DEMAND_MIN_DAYS),
        })
    return pd.DataFrame(rows)


def depot_utilisation(s: Snapshot) -> list[dict[str, Any]]:
    today = s.inventory[s.inventory.date == s.as_of]
    u = today.groupby("depot_id").closing_stock.sum().rename("on_hand").reset_index().merge(s.depots)
    u["utilisation"] = (u.on_hand / u.storage_capacity_units).round(3)
    u["over_threshold"] = u.utilisation > C.CAPACITY_WARN_UTILISATION
    return u[["depot_id", "city", "on_hand", "storage_capacity_units", "utilisation", "over_threshold"]].to_dict("records")


def flags_for(s: Snapshot) -> dict[str, Any]:
    pairs = compute_pairs(s)
    flagged = pairs[pairs.status != "OK"].copy()
    flagged["_r"] = flagged.severity.map(SEV_RANK)
    flagged = flagged.sort_values(["_r", "impact_inr"], ascending=[True, False]).drop(columns="_r")
    expected = len(s.depots) * len(s.skus)
    missing = expected - len(pairs)
    have = set(pairs.depot_id) if len(pairs) else set()
    return {
        "date": s.as_of.strftime("%Y-%m-%d"),
        "pairs_evaluated": int(len(pairs)),
        "pairs_missing_data": int(missing),
        # depots with no inventory rows at all on this date (e.g. D07 on 21-22 Sep)
        "depots_missing_data": sorted(set(s.depots.depot_id) - have),
        "pairs_low_history": int((pairs.n_days_hist < C.DEMAND_MIN_DAYS).sum()) if len(pairs) else 0,
        "counts": {
            "by_status": flagged.status.value_counts().to_dict(),
            "by_severity": flagged.severity.value_counts().to_dict(),
        },
        "depot_utilisation": depot_utilisation(s),
        "flags": flagged.replace({np.nan: None}).to_dict("records"),
    }
