# Presentation outline (10 min, then 10 min Q&A)

1. **Problem (0:45).** 160 depot-SKU pairs a day. Planners spot stockouts and overstock late. Goal: flag early, explain, fix.
2. **Definitions (2:30).** This is the main thing being graded.
   - Everything is computed as of date D. Expected PO dates only; actual arrival dates are hidden. Show the leakage test.
   - Demand, not sales (sales hide stockouts). 28-day window plus a weekday profile (weekends +30%).
   - STOCKOUT: closing stock 0 or demand unmet today.
   - RISK: projected stock below safety stock within lead time + 2 days. That is where ordering is too late, so a transfer is the fix.
   - OVERSTOCK: expiry level (min(60, ½ shelf life)) and excess level (1.5× order-up-to). The expiry rule alone flagged 1 pair, which shows why a second level is needed.
   - Backtest: 13/13 stockout episodes warned in advance at about 3.4 flags/day. Show the z sweep.
3. **Live demo (3:00).**
   - 30 Nov: 4 stockouts and 6 overstock. Walk the cards: shortage exposure ₹1.48L, lost sales today, ₹1.22L recoverable by transfers.
   - Click the Mumbai column in the depot chart to filter the table, then open Mumbai oil: 0 stock, PO 22 days overdue, chart shows demand going unmet.
   - AI summary: point out the tool calls and the "all numbers verified" check.
   - Transfers tab: Pune oil to Mumbai, 612 units, 1 day, ₹2,069 to protect ₹91,800.
   - Change the date to 24 Nov to show risk flags. Show 1 Jun (overstock paused, too little history) and 22 Sep (Indore has no data). Show the Data quality tab.
4. **What the data says (1:30).**
   - Pune is overstocked on exactly what Mumbai and Nashik lack.
   - The worst problems come from stale POs (D01 S004, D02 S020), not demand spikes.
   - Demand grew from 25/day in Jun to 29/day in Nov.
   - Capacity is not a constraint (60% max).
5. **Data quality (0:45).** Duplicates (one double-counted a receipt), 58 blank closings rebuilt exactly, the D07 2-day gap, 6 overdue POs.
6. **Trade-offs and next steps (1:30).** Simple forecast, greedy transfers, value at cost. Next: trend forecast, min-cost-flow transfers, PO suggestions, planner feedback loop.

**Q&A prep:**
- Why z = 1.65? See the backtest sweep.
- Why 7-day overdue grace? A planner can't plan on a PO that is that late.
- How do you prevent hallucination? The engine does all the maths, plus the number check, the field-name check and the template fallback.
- Why no overstock on 1 Jun? One day of demand can't tell you stock is excessive; checks start after 7 days of history.
- How is leakage prevented? Single snapshot function plus the truncation test.
