"""Stretch goal: stock transfer recommendations.

Greedy, per SKU:
  receivers = depot-SKUs flagged STOCKOUT / STOCKOUT_RISK, most severe first.
     need   = units required to get back to safety stock over the protection window
              (max(0, SS - min projected stock) + today's unmet demand is already lost, so not added).
  donors    = depot-SKUs of the same SKU with stock above their own order-up-to level
              (overstock-flagged donors first). Surplus = closing - order-up-to level,
              so a donor never drops below what it needs for its own lead time, review period and safety stock.
  Each transfer:
     * is in whole cases (case_size), at least one case;
     * must arrive in time: transfer lead time <= receiver's days to stockout (when known);
     * must be worth it: transfer cost per unit <= MAX_COST_SHARE x unit cost.
  Among feasible donors, the cheapest and fastest route wins.
"""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

MAX_COST_SHARE = 0.25  # don't spend more than 25% of unit cost moving a unit


_STATE = {"STOCKOUT": "out of stock", "STOCKOUT_RISK": "at risk of a stockout"}


def _days(k: int) -> str:
    return f"{k} day{'' if k == 1 else 's'}"


def recommend(pairs: pd.DataFrame, transfers: pd.DataFrame) -> list[dict[str, Any]]:
    routes = transfers.set_index(["from_depot_id", "to_depot_id"])
    sev = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}
    recv = pairs[pairs.status.isin(["STOCKOUT", "STOCKOUT_RISK"])].copy()
    recv["_r"] = recv.severity.map(sev)
    recv = recv.sort_values(["_r", "impact_inr"], ascending=[True, False])

    surplus = {}
    for r in pairs.itertuples():
        s = r.closing_stock - r.order_up_to_level
        if r.status not in ("STOCKOUT", "STOCKOUT_RISK") and s > 0:
            surplus[(r.depot_id, r.sku_id)] = {"units": int(s), "overstock": r.status == "OVERSTOCK",
                                               "city": r.city, "doc": r.days_of_cover}

    out = []
    for r in recv.itertuples():
        need = int(math.ceil(r.shortfall_units))
        if need <= 0:
            continue
        case = r.case_size
        options = []
        for (dep, sku), s in surplus.items():
            if sku != r.sku_id or dep == r.depot_id or s["units"] < case:
                continue
            rt = routes.loc[(dep, r.depot_id)]
            lt = int(rt.transfer_lead_time_days)
            cost = float(rt.transfer_cost_per_unit_inr)
            if cost > MAX_COST_SHARE * r.unit_cost_inr:
                continue
            arrives_in_time = r.days_to_stockout is None or pd.isna(r.days_to_stockout) or lt <= r.days_to_stockout
            if r.status == "STOCKOUT":
                arrives_in_time = True  # already out: sooner is better, any arrival helps
            if not arrives_in_time:
                continue
            options.append((not s["overstock"], lt, cost, dep, s))
        for _, lt, cost, dep, s in sorted(options, key=lambda o: o[:3]):
            if need <= 0:
                break
            qty = min(int(math.ceil(need / case)) * case, (s["units"] // case) * case)
            if qty <= 0:
                continue
            s["units"] -= qty
            # value protected counts only the shortfall this transfer still covers, so a receiver
            # served by several donors never adds up to more than its shortfall
            covers = min(qty, need)
            need -= qty
            route = routes.loc[(dep, r.depot_id)]
            out.append({
                "sku_id": r.sku_id, "sku_name": r.sku_name,
                "from_depot_id": dep, "from_city": s["city"],
                "to_depot_id": r.depot_id, "to_city": r.city,
                "quantity": int(qty), "cases": int(qty // case),
                "transfer_lead_time_days": lt, "distance_km": int(route.distance_km),
                "cost_per_unit_inr": cost, "total_cost_inr": round(qty * cost),
                "value_protected_inr": round(covers * r.unit_cost_inr),
                "receiver_status": r.status, "receiver_severity": r.severity,
                "receiver_days_to_stockout": None if pd.isna(r.days_to_stockout) else int(r.days_to_stockout),
                "donor_is_overstocked": s["overstock"],
                "why": (f"{r.city} is {_STATE[r.status]} ({r.severity.lower()}). "
                        f"{s['city']} has stock above its own order-up-to level"
                        f"{' and is overstocked' if s['overstock'] else ''}. "
                        f"Arrives in {_days(lt)}, "
                        f"{f'vs {_days(r.lead_time_days)}' if lt != r.lead_time_days else 'the same as'}"
                        f" for a new supplier order. "
                        f"Costs ₹{cost:.2f}/unit ({cost / r.unit_cost_inr:.0%} of unit cost)."),
            })
    return out
