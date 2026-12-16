# Take-Home Task: Inventory Rebalancing Agent

**QuantMatrix AI Solutions · Data Science & AI Internship · Final round**

| | |
|---|---|
| **Task shared** | Monday, 14 December 2026 |
| **Submission deadline** | Wednesday, 16 December 2026, 11:59 AM |
| **Presentation** | Wednesday, 16 December 2026, 4:00 PM (10 min presentation + 10 min Q&A) |

If you finish early, you may request an earlier presentation slot, held online.

---

## 1. Background

A consumer-goods distributor supplies shops from **8 depots** across western and central India. Each depot stocks the same **20 products (SKUs)**: staples, snacks, personal care, home care and so on.

Every day, some depots run out of products that customers want (**stockout**), while other depots sit on far more stock than they can sell (**overstock**). Stockouts lose sales and customers. Overstock locks up cash and storage space, and perishable items can expire.

Today, planners find these problems late, by going through spreadsheets by hand. The company wants an **AI agent** that checks the network **every day**, flags problems early and explains them clearly. Ideally, it also suggests how to fix them by moving stock between depots (**rebalancing**).

## 2. Your task

Build a small working application, with an **agent**, that, for any chosen day:

1. **Detects** depot-SKU combinations that are stocked out, at risk of a stockout, or overstocked.
2. **Flags** each one with a status, a severity and the numbers behind it.
3. **Summarises** the day's situation in plain English for a planner, using an LLM.

**You decide how to define a stockout, a stockout risk and overstock.** There is no single correct definition, so think it through. For example: should you look only at today's stock, or also at expected demand, the replenishment lead time and the stock already on its way? When is stock "too much"? Should storage capacity and shelf life matter? Explain your definitions and assumptions, and why you chose them. This reasoning is a large part of how you will be assessed.

### Work at a daily level
The analysis must run **for a selected date**, as if that date were "today". When you run it for a past date, use **only the information available on that day**. For example, you cannot know yet when an in-transit order will actually arrive.

### Stretch goal: rebalancing recommendations
For flagged problems, recommend **stock transfers** from overstocked depots to depots that need the product: what to move, how much, from where to where, and why. Consider transfer cost and transfer lead time. Attempt this only after the primary task works well.

## 3. Data

The data is in the `data/` folder and covers **1 June 2026 to 30 November 2026**.

| File | What it contains |
|---|---|
| `daily_inventory.csv` | One row per date, depot and SKU: opening stock, units received, units demanded by customers, units sold, closing stock |
| `purchase_orders.csv` | Replenishment orders: order date, expected arrival date, actual arrival date (blank if not yet arrived by 30 Nov), quantity |
| `depots.csv` | Depot city, region, storage capacity (in units, across all SKUs) and replenishment lead time |
| `skus.csv` | SKU name, category, unit cost, shelf life and case size |
| `depot_transfers.csv` | For every depot pair: distance, transfer cost per unit and transfer lead time (needed for the stretch goal) |

The data reflects real-world conditions and **may contain data-quality issues**. Find them, handle them and mention what you did.

## 4. Technical requirements

| Component | Requirement |
|---|---|
| **Backend** | Python with **FastAPI**. Expose your analysis through API endpoints. Design the endpoints yourself, but at a minimum one should return the flags for a given date and one should return the AI summary for a given date. |
| **LLM / agent** | Use **Google Gemini** through a **free API key** from Google AI Studio and any **free-tier Gemini model**. |
| **Frontend** | A simple **React** app: select a date, see the flagged depot-SKU combinations (with filtering or sorting), and read the AI summary. Keep the design simple; clarity matters more than looks. |

## 5. Deliverables

Submit the following by the deadline, by replying to the task email:

1. **Code:** a GitHub repository link (public, or shared with us), or a zip file.
2. **README** covering:
   - How to set up and run the backend and frontend, including where to put the API key
   - Your definitions of stockout, stockout risk and overstock, and why you chose them
   - How the agent works
   - Data-quality issues you found and how you handled them
   - Assumptions, limitations and what you would improve with more time
3. **Example output:** the flags and AI summary for **30 November 2026**, as a screenshot or saved JSON/text.
4. **Optional:** a demo video of 2–3 minutes.

## 6. Presentation (Wednesday, 4:00 PM)

10 minutes, followed by 10 minutes of questions:
- A live demo of the application
- Your approach and definitions, and the reasoning behind them
- What the data told you: which depots and products have problems, and why
- Trade-offs, limitations and next steps

Be ready to explain any part of your code.

## 7. How you will be assessed

- **Problem thinking:** sensible, well-justified definitions of stockout, stockout risk and overstock
- **Correctness:** right numbers, careful data handling, no use of future information
- **Agent design:** a summary that is useful and accurate
- **Engineering:** clean, working FastAPI backend and React frontend, and easy setup
- **Communication:** a clear README and presentation
- **Stretch goal:** quality of the rebalancing recommendations, if attempted

## 8. Guidelines

- You may use AI coding tools (such as Claude Code, Cursor or Copilot). You must understand and be able to explain everything you submit.
- The work must be your own. Do not share the task or the data.
- If something is unclear, make a reasonable assumption and write it down. You may also email us with questions.

Good luck. We look forward to seeing your work.
