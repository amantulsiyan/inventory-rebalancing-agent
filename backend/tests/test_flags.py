import dataclasses

import pandas as pd
import pytest

from engine.clean import clean
from engine.flags import compute_pairs, flags_for
from engine.load import load_raw
from engine.snapshot import snapshot


@pytest.fixture(scope="module")
def cd():
    return clean(load_raw())


def truncated(cd, d):
    """What the world looked like on day d: future rows removed, future arrivals unknown."""
    d = pd.Timestamp(d)
    po = cd.purchase_orders[cd.purchase_orders.order_date <= d].copy()
    po.loc[po.actual_arrival_date > d, "actual_arrival_date"] = pd.NaT
    return dataclasses.replace(cd, inventory=cd.inventory[cd.inventory.date <= d], purchase_orders=po)


@pytest.mark.parametrize("d", ["2026-06-20", "2026-08-15", "2026-09-23", "2026-11-05", "2026-11-25", "2026-11-30"])
def test_no_future_leakage(cd, d):
    full = flags_for(snapshot(cd, d))
    trunc = flags_for(snapshot(truncated(cd, d), d))
    assert full == trunc


def test_snapshot_hides_future_arrivals(cd):
    s = snapshot(cd, "2026-11-20")
    assert s.inventory.date.max() == pd.Timestamp("2026-11-20")
    assert s.open_pos.actual_arrival_date.isna().all()
    assert (s.open_pos.order_date <= "2026-11-20").all()


def test_all_pairs_evaluated(cd):
    assert len(compute_pairs(snapshot(cd, "2026-11-30"))) == 160
    # D07 has no rows on 21 Sep: those 20 pairs are reported as missing, not invented
    f = flags_for(snapshot(cd, "2026-09-21"))
    assert f["pairs_missing_data"] == 20


def test_30_nov_known_cases(cd):
    p = compute_pairs(snapshot(cd, "2026-11-30")).set_index(["depot_id", "sku_id"])
    # D01 oil: 0 stock, its only PO is 22 days overdue -> not counted -> CRITICAL
    r = p.loc[("D01", "S004")]
    assert r.status == "STOCKOUT" and r.severity == "CRITICAL"
    assert r.in_transit_units == 0 and r.stale_overdue_units == 1068
    # D01 chips: stocked out, but a 720-unit PO (4 days late, within grace) is counted
    r = p.loc[("D01", "S009")]
    assert r.status == "STOCKOUT" and r.in_transit_units == 720 and r.severity == "HIGH"


def test_stockout_uses_demand_not_sales(cd):
    p = compute_pairs(snapshot(cd, "2026-11-30"))
    so = p[p.status == "STOCKOUT"]
    assert ((so.closing_stock == 0) | (so.unmet_today > 0)).all()
    ok = p[p.status == "OK"]
    assert (ok.unmet_today == 0).all() and (ok.closing_stock > 0).all()


def test_severity_and_status_consistent(cd):
    p = compute_pairs(snapshot(cd, "2026-11-24"))
    assert p[p.status == "OK"].severity.isna().all()
    assert p[p.status != "OK"].severity.notna().all()
    assert set(p[p.status == "OVERSTOCK"].severity) <= {"MEDIUM", "LOW"}


def test_no_overstock_without_enough_history(cd):
    # On 1 Jun every pair has one day of demand; one day can't show months of excess cover.
    day = flags_for(snapshot(cd, "2026-06-01"))
    assert not [f for f in day["flags"] if f["status"] == "OVERSTOCK"]
    assert day["pairs_low_history"] == 160


def test_depot_with_no_rows_is_reported(cd):
    day = flags_for(snapshot(cd, "2026-09-22"))
    assert day["depots_missing_data"] == ["D07"]
