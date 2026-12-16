import pytest

from engine.clean import clean
from engine.flags import compute_pairs
from engine.load import load_raw
from engine.rebalance import MAX_COST_SHARE, recommend
from engine.snapshot import snapshot


@pytest.fixture(scope="module")
def cd():
    return clean(load_raw())


@pytest.mark.parametrize("d", ["2026-11-24", "2026-11-30", "2026-08-20", "2026-08-16"])
def test_transfer_invariants(cd, d):
    s = snapshot(cd, d)
    p = compute_pairs(s).set_index(["depot_id", "sku_id"])
    recs = recommend(p.reset_index(), s.transfers)
    moved = {}
    for t in recs:
        donor = p.loc[(t["from_depot_id"], t["sku_id"])]
        assert t["quantity"] % donor.case_size == 0 and t["quantity"] > 0
        assert t["from_depot_id"] != t["to_depot_id"]
        assert t["cost_per_unit_inr"] <= MAX_COST_SHARE * donor.unit_cost_inr
        moved[(t["from_depot_id"], t["sku_id"])] = moved.get((t["from_depot_id"], t["sku_id"]), 0) + t["quantity"]
        assert p.loc[(t["to_depot_id"], t["sku_id"])].status in ("STOCKOUT", "STOCKOUT_RISK")
    # value protected per receiver never exceeds that receiver's shortfall value
    protected = {}
    for t in recs:
        k = (t["to_depot_id"], t["sku_id"])
        protected[k] = protected.get(k, 0) + t["value_protected_inr"]
    for k, v in protected.items():
        r = p.loc[k]
        assert v <= r.shortfall_units * r.unit_cost_inr + 1
    # donors never go below their own order-up-to level
    for k, q in moved.items():
        assert p.loc[k].closing_stock - q >= p.loc[k].order_up_to_level - 0.5
