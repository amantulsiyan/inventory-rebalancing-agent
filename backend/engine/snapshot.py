"""As-of view of the data. This is the ONLY place where the date filter is applied.

Rules for "as of D":
  * inventory rows dated <= D;
  * POs with order_date <= D. A PO has *arrived* only if actual_arrival_date <= D.
    For every other PO the actual arrival date is blanked, so later code cannot use it.
  * the delay buffer and review period are estimated from those same as-of POs. With too
    little history they fall back to the policy defaults in config.py.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

import config as C

from .clean import CleanData


@dataclass
class Snapshot:
    as_of: pd.Timestamp
    inventory: pd.DataFrame        # history up to and including D
    open_pos: pd.DataFrame         # ordered <= D, not arrived by D (actual date hidden)
    arrived_pos: pd.DataFrame      # arrived <= D (used for the delay statistics)
    depots: pd.DataFrame
    skus: pd.DataFrame
    transfers: pd.DataFrame
    delay_buffer_days: int = C.DELAY_BUFFER_DAYS     # estimated as of D (see as_of_params)
    review_period_days: int = C.REVIEW_PERIOD_DAYS


def as_of_params(po: pd.DataFrame, d: pd.Timestamp) -> tuple[int, int]:
    """Delay buffer and review period from POs known on day D only.

    delay buffer  = 95th percentile of lateness over POs that had arrived by D (outliers excluded);
    review period = median gap between consecutive orders of one depot-SKU, orders placed by D.
    Below the minimum sample size the config defaults are used.
    """
    arrived = po[po.actual_arrival_date.notna() & (po.actual_arrival_date <= d) & ~po.is_delay_outlier]
    buffer = C.DELAY_BUFFER_DAYS
    if len(arrived) >= C.PARAM_MIN_ARRIVED_POS:
        buffer = int(np.ceil(np.percentile(arrived.delay_days.clip(lower=0), 95)))
    ordered = po[po.order_date <= d].sort_values("order_date")
    gaps = ordered.groupby(["depot_id", "sku_id"]).order_date.diff().dt.days.dropna()
    review = C.REVIEW_PERIOD_DAYS
    if len(gaps) >= C.PARAM_MIN_PO_GAPS:
        review = int(round(gaps.median()))
    return buffer, review


def snapshot(cd: CleanData, as_of) -> Snapshot:
    d = pd.Timestamp(as_of).normalize()
    inv = cd.inventory[cd.inventory.date <= d]
    po = cd.purchase_orders[cd.purchase_orders.order_date <= d].copy()
    arrived = po.actual_arrival_date.notna() & (po.actual_arrival_date <= d)
    open_ = po[~arrived].copy()
    open_["actual_arrival_date"] = pd.NaT      # unknown on day D
    open_["delay_days"] = float("nan")
    buffer, review = as_of_params(cd.purchase_orders, d)
    return Snapshot(d, inv, open_, po[arrived], cd.depots, cd.skus, cd.transfers, buffer, review)
