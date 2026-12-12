==================================
Qatar - IFRS Financial Statements
==================================

The financial statements of a company in Qatar under IFRS (or IFRS for SMEs,
same layout), on top of the Qatari localization of Odoo Community
(``l10n_qa``), on screen with drill-down, in PDF and in Excel, in English,
in Arabic or in both side by side.

The statements are those of the shared **IFRS Financial Statements** module
(``om_account_ifrs``) with the layout of the **GCC - Accounting Base**
(``om_l10n_gcc``): this module adds the place of every account of the Qatari
chart of Odoo, the legal reserve of the Qatari companies and the amounts in
riyals and dirhams. Built on Odoo Community, no Enterprise module needed.

* **Statement of Financial Position** (IAS 1): non-current assets, current
  assets, equity (share capital, legal reserve, other reserves, retained
  earnings), non-current and current liabilities, at a date and at the end of
  the previous financial year.
* **Statement of Profit or Loss and Other Comprehensive Income** (IAS 1), the
  expenses **by nature** or **by function**, for the period and the same
  period one year earlier.
* **Statement of Cash Flows** by the indirect method (IAS 7).
* **Statement of Changes in Equity** (IAS 1), with the legal reserve in its
  own column.

How the Qatari chart is placed
==============================

* Liquidity: outstanding receipts and payments as cash, post-dated cheques
  received and other receivables as other receivables, card receipts and the
  bank suspense account on the side of their balance.
* Deposits (rent, customs, visa) as deposits and other financial assets,
  prepaid expenses as prepayments, inventory, company assets and their
  depreciation as property, plant and equipment, trademarks as intangible
  assets, IFRS 16 assets as right-of-use assets.
* Trade payables, accrued salaries, commissions, bonuses and other accruals,
  credit notes to customers and employees payables as other payables and
  accruals, deferred income as contract liabilities, the leave provisions as
  other payables, the end of service provision as employees' end of service
  benefits, the income tax provision as current tax liabilities, the VAT and
  tax accounts (VAT is not in force in Qatar) on the side of their balance.
* Operating income as revenue, other income and gains as other income, the
  cost of goods sold as cost of sales, the employees and payroll expenses
  (the sponsorship fees and the expense clearing account excepted) as
  employee benefits, the bank and loan charges split between other expenses
  and finance costs, income tax as income tax expense, the depreciation as
  depreciation (the vehicle expenses, typed as depreciation in the chart, as
  other expenses), write-off of receivables as impairment of financial assets.
* Sales commission, warehouse rent and advertising are selling expenses in the
  presentation by function, write-off of inventory cost of sales, losses on
  disposals and exchange other expenses.
* An account you add under a group of the chart, or with the code of a group
  (for example 100608 under Company Assets & Depreciation), goes where the
  group goes; any other account is placed by its type and named in a notice
  above the reports.

The Qatari chart of Odoo has no account for the share capital nor the legal
reserve: add them and map them in Accounting > Configuration > IFRS Statement
Mapping (Share capital, Legal reserve).

Where
=====

Accounting > Reporting > IFRS Statements, and the IFRS Statements section of
the report switcher of the dynamic reports. Settings: Accounting > Settings >
IFRS Financial Statements (standards, presentation of the expenses, labels);
the unit of the amounts is the Amounts in setting of the accounting reports.
The module adds no menu of its own.

Not included
============

* The notes to the financial statements.
* XBRL financial statements for the Dhareeba portal, Pillar Two.
* VAT (not in force in Qatar).

Dependencies
============

* ``l10n_qa``: the Qatari chart of accounts of Odoo Community.
* ``om_l10n_gcc``: the GCC layout of the IFRS statements (English and Arabic).

Credits
=======

Odoo Mates, odoomates@gmail.com
