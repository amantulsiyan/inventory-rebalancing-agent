"""As-of view of the data. This is the ONLY place where the date filter is applied.

Rules for "as of D":
  * inventory rows dated <= D;
  * POs with order_date <= D. A PO has *arrived* only if actual_arrival_date <= D.
    For every other PO the actual arrival date is blanked, so later code cannot use it.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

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


def snapshot(cd: CleanData, as_of) -> Snapshot:
    d = pd.Timestamp(as_of).normalize()
    inv = cd.inventory[cd.inventory.date <= d]
    po = cd.purchase_orders[cd.purchase_orders.order_date <= d].copy()
    arrived = po.actual_arrival_date.notna() & (po.actual_arrival_date <= d)
    open_ = po[~arrived].copy()
    open_["actual_arrival_date"] = pd.NaT      # unknown on day D
    open_["delay_days"] = float("nan")
    return Snapshot(d, inv, open_, po[arrived], cd.depots, cd.skus, cd.transfers)
