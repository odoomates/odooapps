=====================================
Dynamic Accounting Reports - Budgets
=====================================

Adds a Budget report to the Dynamic Accounting Reports, and the budgets of
Budget Management to their Profit and Loss.

Budget report
=============

Accounting > Reporting > Dynamic Reports > Budget.

* Planned, planned to date, actual, variance (what is left to spend, or still
  to earn) and used %: the figures of the budget lines, the revenues and the
  expenses apart.
* Grouped by budget, budgetary position, analytic account or period, in the
  order you choose; the last level unfolds into the journal items. A figure
  opens what makes it.
* The confirmed, validated and done budgets. A budget line counts when its
  period meets the one of the report, with the amounts of its whole period; a
  message says so when some lines run over the period.
* With Budget Management for purchases (``om_account_budget_purchase``), a
  Committed column: the confirmed purchase orders not billed yet, taken off
  the variance.
* Compare with the previous budget: the last one of the company that ended
  before the budget starts and plans something it plans too.
* Several companies in the company switcher add up in the currency of the
  report, at the rate of the end of the period.
* Saved views, and export to PDF, Excel and CSV.

Budgets on the Profit and Loss
==============================

* Pick one or more budgets in the **Budgets** filter of the Profit and Loss: a
  **Budget** column shows what they plan for the period, next to the balance,
  and an **Achievement %** column the balance as a percentage of the budget.
* A budget line spread evenly counts for the days of the period in its own
  period; a line at a date counts when its date is in the period.
* A budgetary position of several accounts is spread over them in proportion to
  what they booked in the period (evenly when they booked nothing), so that the
  sections add up to the budget of their positions.
* The budget columns show for the period of the report, without analytic
  columns or a horizontal group.

The module installs by itself with Dynamic Accounting Reports and Budget
Management.

Release Notes
=============

1.1.0
-----

* The budget columns follow the comparison: each period compared gets its
  Balance, Budget and Achievement %, under the label of the period.
* Upgrade with ``-u om_dynamic_reports_budget``.

20.0.1.0.0
----------

* First version.

Credits
=======

Odoo Mates, odoomates@gmail.com
