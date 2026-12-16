"""Raw CSV loading with explicit dtypes. No cleaning happens here."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass
class RawData:
    inventory: pd.DataFrame
    purchase_orders: pd.DataFrame
    depots: pd.DataFrame
    skus: pd.DataFrame
    transfers: pd.DataFrame


def load_raw(data_dir: Path | str = DATA_DIR) -> RawData:
    d = Path(data_dir)
    inventory = pd.read_csv(d / "daily_inventory.csv", parse_dates=["date"])
    purchase_orders = pd.read_csv(
        d / "purchase_orders.csv",
        parse_dates=["order_date", "expected_arrival_date", "actual_arrival_date"],
    )
    depots = pd.read_csv(d / "depots.csv")
    skus = pd.read_csv(d / "skus.csv")
    transfers = pd.read_csv(d / "depot_transfers.csv")
    return RawData(inventory, purchase_orders, depots, skus, transfers)
