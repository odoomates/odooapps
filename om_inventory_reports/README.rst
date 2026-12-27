=================
Inventory Reports
=================

Inventory reports on screen in Odoo 20 Community, with the filters at the top,
groups that unfold, drill-down to the moves, saved views, and export to PDF,
Excel and CSV as the report is shown.

Reports
=======

* **Overview**: the key figures of every report; a card opens its report, a
  figure opens it filtered.
* **Stock on Hand**: today from the quants (on hand, reserved, available, with
  the quants of each product), or on any past date from the done moves. Today's
  stock is checked against the done moves: the lines where they differ (a quant
  changed without a move) have a key figure of their own.
* **Stock by Warehouse**: products down, one column per warehouse.
* **Stock Card**: per product, the opening balance, each receipt and issue with
  its reference, partner and date, the running balance and the closing balance.
* **Inventory Summary**: opening, received from vendors, produced, customer
  returns, adjustments, transfers in, delivered to customers, consumed in
  production, returned to vendors, scrapped, transfers out, closing. Group it by
  day, week or month for a ledger with the opening and closing of each period.
* **Negative Stock**: quantities below zero, by location.
* **Reorder Report**: the reordering rules below their minimum, with the
  forecast and the quantity to order.
* **Stock-out Forecast**: products that run out soon at the pace they were
  used (the last 90 days by default): daily use, days of cover with or without
  incoming receipts, the day each runs out, and what is short for a horizon of
  your choice.
* **Demand Forecast**: the demand of the next weeks or months worked out from the
  past ones, the stock it leaves, and what to order for it (see below).
* **Stock Ageing**: stock by age bucket from the incoming date of the quants
  (days per bucket of your choice) and the average age.
* **Slow-Moving & Dead Stock**: products in stock with their last issue and the
  days without one: dead (never issued), slow, moving.
* **Overstock**: stock beyond the days of cover you allow, and stock not used
  at all: the excess quantity, its value and its share of the stock value.
* **ABC Analysis**: products ranked by consumption value (or quantity), classes
  A, B and C with your own thresholds.
* **Stock Turnover**: what was used against the average stock, the days of
  cover of the closing stock, and the FSN class of each product: fast moving,
  slow moving or non-moving, with your own turnover thresholds.
* **FSN × Value Matrix**: each product by how fast it moves and by its share of
  the stock value (classes A, B, C), in a 3 × 3 grid with what to do: a
  non-moving product holding much of the value is the first to sell off.
* **Transfers**: by operation type and status, late transfers, transfers done
  late, average delay, and each transfer.
* **Adjustments & Scrap**: what inventory adjustments found or lost, and what
  was scrapped.

Demand Forecast
===============

One line per product and warehouse, by month or by week: the past demand, the
method used and its error, the forecast demand of the rest of this period and of
the next 1 to 12, and the projected stock at the end of each. Each warehouse is
forecast on its own demand, and the lines of a product add them up.

**Demand** is what was delivered to customers and consumed in production, in the
unit of the product. Transfers between locations or warehouses, scrap, returns to
vendors and inventory adjustments are no demand. What a customer returned is
deducted from the period and the warehouse of the delivery it returns (of the
return itself when it names no delivery); an option counts the deliveries in full.

**Methods**, over the last 12 full periods (option *Periods in averages and
trend*); the period running now is never counted, as it is not over:

* Average: the sum of the periods / their number.
* Weighted average: the oldest period counts once, the next one twice, and so on.
* Trend: the straight line closest to the periods (least squares), never below
  zero.
* Same season last year: the same month of last year, or the week 52 weeks before.
  The average stands in for a period left out or without history.

**Best for each product** forecasts each of the last 6 periods again, from the
periods before it only, with every method, and takes the one with the smallest
error; on a tie, the first in the list above. It takes at least 5 periods of
history; with less, the average is used and the line says *short history*. Unfold
a product to see the four methods side by side.

**Forecast Error** = sum of the differences between forecast and demand / sum of
the demand, over those periods. Each was forecast one period ahead: expect more
further ahead.

**Left out** of the calculation, and highlighted among the past periods:

* Periods without stock (on by default): no stock for more than half of the days,
  and less used than on average in the periods with stock.
* Exceptional periods (off by default): above Q3 + 1.5 × (Q3 - Q1) and above twice
  the median, with 6 periods of history or more.
* The periods before the product existed: its history starts with the first full
  period after its first move.

**Projected stock** = stock before + planned receipts - demand - planned transfers
out. The demand is the forecast, or the deliveries already confirmed when they are
more. What is late counts as planned for today.

**What to order**:

* Lead time: of the reordering rule, the vendor, the manufacturing or the resupply
  route; the days of the options (7) when there is none.
* Safety stock = factor of the service level × typical error × √(lead time in
  periods). The factor is 1.28 for 90 %, 1.64 for 95 % (the default), 2.05 for 98 %
  and 2.33 for 99 %. The typical error is the root mean square of the errors of the
  method on the periods tested, or the standard deviation of the demand when the
  history is too short to test.
* Minimum = forecast demand of the lead time + safety stock.
* Maximum = minimum + forecast demand of the days to order for (30 by default).
* Suggested order: nothing while the stock, with what is planned within the lead
  time, stays at the minimum or above; else what is missing to reach the maximum,
  after what is planned up to then. Confirmed deliveries count when they are more
  than the forecast.
* Quantities to order are rounded up: to whole units for what is counted in units,
  dozens or packs, to the decimals of the quantities for the others (kg, m...), then
  to the multiple of the reordering rule.

**Set Reordering Rules** (Inventory administrators) compares the minimum and maximum
of each rule now with the suggested ones. Untick or correct any line; nothing is
written before *Set These Rules*, and then only the minimum and maximum of the ticked
rules, on the stock location of the warehouse. A new rule is manual unless you choose
otherwise. Products with a short history, an archived rule or a rule on another
location of the warehouse are not ticked.

Click a past figure for the moves behind it.

On screen
=========

* Periods: today, this week, month, quarter, year, the previous ones, or a
  custom range; arrows move to the previous or next period. "As of" reports take
  one date.
* Filters on warehouses, locations (with or without their sub-locations),
  products, categories, lots, owners, partners and operation types.
* Group by up to three levels, in any order.
* Key figures above the table; a figure with a filter shows only its lines.
* Charts on the analysis reports (ABC, turnover, ageing, stock-out, overstock,
  FSN matrix); a bar, slice or cell shows only its lines.
* Compare with the previous period or the same period last year (Stock on
  Hand, Stock by Warehouse, Inventory Summary, Stock Turnover, Transfers,
  Adjustments & Scrap): previous, change and change in % columns, and the change
  on the key figures.
* Sort by any column; show, hide and reorder the columns; compact or
  comfortable rows; search in the report.
* Header, first column and total stay in place while scrolling.
* Rows open their record (move, transfer, quant, product...); the "..." menu
  opens the product in another report with the same period.
* Keyboard: arrows move between rows, right and left unfold and fold, Enter
  opens, "/" goes to the search.
* Back from a record through the breadcrumb, the report is as it was left.

Saved views and exports
=======================

* Save the filters, grouping and columns under a name, open one by default,
  share it with the other users.
* PDF (company layout, A4 landscape), Excel (numbers and dates, groups as Excel
  outline levels, frozen header, filters on the header row) and CSV, with the
  lines unfolded on screen or with every line.
* **Scheduled Reports**: send a saved view by email every day, week or month,
  as PDF, Excel or CSV, with the access rights of the user of your choice. Only
  the administrators (Settings) see and set them.

Related modules
===============

* **Inventory Reports - Valuation** (installs with Accounting stock valuation):
  stock values in the reports and a Stock Valuation report at any date.
* **Inventory Reports - Expiry** (installs with expiration dates): a Lot Expiry
  report.

Usage
=====

Inventory > Reporting > Inventory Reports. The Reporting menu of Inventory is
shown to the Inventory administrators.

Credits
=======

Odoo Mates, odoomates@gmail.com
