# Definitions: stockout, stockout risk, overstock

Everything is evaluated **as of a chosen date D**, using only information known at the end of D:
- inventory rows dated ≤ D;
- purchase orders with `order_date` ≤ D. A PO counts as *arrived* only if `actual_arrival_date` ≤ D. Otherwise it is *in transit*, and only its `expected_arrival_date` is used. Its later actual arrival date is never read.

Thresholds live in [`backend/config.py`](../backend/config.py).

## Building blocks

| Quantity | Definition | Why |
|---|---|---|
| **Demand rate μ** | Mean `units_demanded` over the last 28 days ≤ D, scaled by a day-of-week profile from the same window | Uses *demanded*, not *sold*: sales are capped at stock, so they hide demand exactly when a depot is short. 28 days is 4 full weeks, which balances weekdays. Weekend demand is about 30% higher in this data. |
| **σ** | Std. dev. of daily demand over the same window | Demand CV is 0.37–0.81 per depot-SKU (median 0.44), so a safety buffer is needed. |
| **Lead time L** | `replenishment_lead_time_days` per depot (2–4 days) | Matches the quoted PO lead time on 99.96% of POs. |
| **Delay buffer** | 2 days | 95th percentile of PO lateness, over POs that had arrived by the analysis date (66% on time, ~17% two days late). Outliers over 7 days late are excluded. It comes out at 2 days on every date; a 2-day default is used until 50 POs have arrived. |
| **Protection window W** | L + delay buffer | The earliest that an order placed today can reliably land. If stock won't last W, ordering now is already too late, and only a transfer can help. |
| **Safety stock SS** | z · σ · √W, z = 1.65 | 95% cycle service level (agreed). |
| **In-transit** | Open POs (ordered ≤ D, not arrived by D). Overdue POs count only up to 7 days past expected. | As agreed: a PO 22 days late is not something a planner can count on. |
| **Days of cover (DoC)** | on-hand ÷ μ | |

## STOCKOUT (status as of D)
A depot-SKU is **stocked out** if on day D:
- `closing_stock == 0`, **or**
- `units_sold < units_demanded`, meaning demand went unmet today.

Both sub-reasons are reported. The second catches depots that ran dry during the day, or that had stock but too little of it. A lost sale costs the same either way. *Numbers shown:* unmet units, lost revenue at cost (unmet × unit cost), and the next expected arrival.

## STOCKOUT RISK
Not stocked out today, but the **projected** stock goes **below safety stock within the protection window W**:

```
projected(t) = closing_stock(D) + Σ in-transit expected by D+t  −  Σ forecast demand(D+1 … D+t)
risk if  min over t ≤ W  of projected(t)  <  SS
```

In-transit stock counts on its *expected* date, because that is all a planner knows on D. *Numbers shown:* the projected day of running out (if any), the shortfall in units, DoC, in-transit stock and its ETA.

**Why the window ends at W and not later:** a shortfall after W can still be fixed by a normal PO placed today, so it is not urgent. A shortfall inside W cannot be fixed by ordering, which is exactly when a planner needs warning, and when a transfer is the remedy.

## OVERSTOCK
Two tiers, both agreed.

1. **Expiry risk** (agreed rule): DoC > min(60 days, 0.5 × shelf life). Stock that cannot sell well inside its shelf life risks write-off. For chips (120-day shelf life) the limit is 60 days of cover. For long-life personal care it is capped at 60 days to protect cash.
2. **Excess vs. policy** (agreed): on-hand > 1.5 × order-up-to level, where order-up-to = μ·(L + review period) + SS. The review period is the median gap between consecutive POs for a depot-SKU, using only POs placed by the analysis date (11 days in late June and early July, 12 after that; 12 by default until there are 100 gaps). This catches stock that is far above what the depot's own ordering pattern needs: cash tied up that another depot could use.

Depot-level: total on-hand > 90% of storage capacity is reported as a warning (never triggered in this data: peak utilisation is 60%).

*Numbers shown:* excess units over the limit, excess value (units × unit cost), DoC vs. the limit.

## Severity
| Status | Severity | Rule |
|---|---|---|
| STOCKOUT | **CRITICAL** | Stocked out today, and stock on the way does not cover the protection window (projected stock still goes negative within W) |
| STOCKOUT | **HIGH** | Stocked out today, but POs on their expected dates keep projected stock above 0 for the whole window |
| STOCKOUT RISK | **CRITICAL** | Projected to hit 0 within L: a PO placed today cannot arrive in time |
| STOCKOUT RISK | **HIGH** | Projected to hit 0 within W (L + delay buffer) |
| STOCKOUT RISK | **MEDIUM** | Projected to drop below safety stock within W, but not to 0 |
| OVERSTOCK | **MEDIUM** | Expiry tier: days of cover above min(60, ½ shelf life) |
| OVERSTOCK | **LOW** | Policy tier: stock above 1.5 × order-up-to level |

Within a severity, flags are ranked shortages first, then by ₹ impact (lost sales and shortfall for shortages, tied-up capital for excess).

## When the engine does not judge
- **Too little history.** With fewer than 7 days of demand history (1–6 Jun), overstock is not checked. One or two days of demand make normal stock look like months of cover: on 1 Jun the overstock rules would flag 45 of 160 pairs. Stockouts are still flagged because they are observed, not projected. Risk flags are kept, with a "low confidence" reason.
- **No data for a depot.** If a depot has no inventory rows on D (Indore, D07, on 21–22 Sep), its pairs are not evaluated. They are counted in `pairs_missing_data`, the depot is listed in `depots_missing_data`, and the app shows "no data" instead of 0 flags.

## Alternatives considered
- **Today's stock only** (e.g. closing < X units): ignores demand rate, so 50 units of ghee and 50 units of chips are not comparable. Rejected.
- **Sold-based demand**: biased low during stockouts. Rejected.
- **Using actual arrival dates**: leaks future information. Rejected by design.
- **Capacity-based overstock alone**: never fires (max utilisation 60%), so it cannot be the main rule.

## Decision record
On 30 Nov, the agreed expiry rule flags **1** pair, because typical cover is ~11 days and the 99th percentile is 28. Options:
- (a) keep expiry only: few flags, but each is clearly actionable;
- **(b) CHOSEN at ×1.5:** expiry plus the policy tier: also surfaces surplus that rebalancing can use. On 30 Nov this flags 3 pairs at ×2.0, or 6 pairs at ×1.5;
- (c) tighten the expiry rule instead.
