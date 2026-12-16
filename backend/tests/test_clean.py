import pandas as pd
import pytest

from engine.clean import KEY, clean
from engine.load import RawData, load_raw


@pytest.fixture(scope="module")
def cd():
    return clean(load_raw())


def ids(cd):
    return {i.id: i.count for i in cd.issues}


def test_no_duplicate_keys(cd):
    assert not cd.inventory.duplicated(KEY).any()


def test_no_missing_quantities(cd):
    assert cd.inventory.isna().sum().sum() == 0


def test_identity_holds_everywhere(cd):
    i = cd.inventory
    assert (i.opening_stock + i.units_received - i.units_sold == i.closing_stock).all()


def test_known_issue_counts(cd):
    got = ids(cd)
    assert got["INV_DUPLICATE_ROWS"] == 15
    assert got["INV_BLANK_CLOSING"] == 58
    assert got["INV_MISSING_DAYS"] == 40
    assert got["PO_OPEN_AT_END"] == 61
    assert got["PO_OVERDUE_AT_END"] == 6


def test_continuity_breaks_only_after_gap(cd):
    i = cd.inventory
    g = i.groupby(["depot_id", "sku_id"])
    brk = g.closing_stock.shift().notna() & (g.closing_stock.shift() != i.opening_stock)
    assert set(i.loc[brk, "date"]) == {pd.Timestamp("2026-09-23")}
    assert set(i.loc[brk, "depot_id"]) == {"D07"}


def test_duplicate_receipt_not_double_counted(cd):
    i = cd.inventory
    r = i[(i.date == pd.Timestamp("2026-06-15")) & (i.depot_id == "D06") & (i.sku_id == "S005")]
    assert len(r) == 1 and r.units_received.iloc[0] == 540


def _tiny_raw(rows):
    cols = ["date", "depot_id", "sku_id", "opening_stock", "units_received",
            "units_demanded", "units_sold", "closing_stock"]
    inv = pd.DataFrame(rows, columns=cols)
    inv["date"] = pd.to_datetime(inv.date)
    po = pd.DataFrame(columns=["po_id", "depot_id", "sku_id", "order_date",
                               "expected_arrival_date", "actual_arrival_date", "quantity"])
    for c in ["order_date", "expected_arrival_date", "actual_arrival_date"]:
        po[c] = pd.to_datetime(po[c])
    return RawData(inv, po, pd.DataFrame(), pd.DataFrame(), pd.DataFrame())


def test_blank_closing_rebuilt_and_sold_capped():
    raw = _tiny_raw([
        ["2026-06-01", "D01", "S001", 100, 10, 30, 30, None],
        ["2026-06-02", "D01", "S001", 80, 0, 5, 9, 71],  # sold > demanded
    ])
    out = clean(raw).inventory
    assert out.closing_stock.tolist() == [80, 71]
    assert out.units_demanded.tolist() == [30, 9]
