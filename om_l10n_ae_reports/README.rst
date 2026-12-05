================================
UAE - IFRS Financial Statements
================================

The financial statements of a company in the United Arab Emirates under IFRS
(or IFRS for SMEs, same layout), on top of the UAE localization of Odoo
Community (``l10n_ae``), on screen with drill-down, in PDF and in Excel.

The statements are those of the shared **IFRS Financial Statements** module
(``om_account_ifrs``) with the layout of the **GCC - Accounting Base**
(``om_l10n_gcc``): this module adds the place of every account of the UAE
chart, the UAE labels and the amounts with fils.

* **Statement of Financial Position** (IAS 1): non-current assets (property,
  plant and equipment, right-of-use assets, investment property, goodwill,
  intangible assets, investments in associates, other financial assets,
  deferred tax), current assets (inventories, trade and other receivables,
  prepayments, current tax, deposits, cash and cash equivalents), equity
  (share capital, statutory reserve, other reserves, retained earnings),
  non-current liabilities (borrowings, lease liabilities, employees' end of
  service benefits, deferred tax, provisions) and current liabilities (trade
  payables, other payables and accruals, contract liabilities, borrowings and
  overdrafts, lease liabilities, current tax, provisions), at a date and at
  the end of the previous financial year.
* **Statement of Profit or Loss and Other Comprehensive Income** (IAS 1), one
  statement, the expenses **by nature** (cost of goods, employee benefits,
  depreciation, impairment of financial assets, other operating expenses) or
  **by function** (cost of sales, gross profit, selling and distribution,
  general and administrative, other expenses), finance income and costs,
  share of associates, income tax, profit for the year, other comprehensive
  income and total comprehensive income, for the period and the same period
  one year earlier.
* **Statement of Cash Flows** by the indirect method (IAS 7): profit before
  tax, adjustments, changes in working capital, income tax paid, investing
  and financing activities, cash at the beginning and the end of the year.
* **Statement of Changes in Equity** (IAS 1): share capital, statutory
  reserve, other reserves and retained earnings, the balance at the start,
  profit, other comprehensive income, capital issued, dividends, transfers
  and the balance at the end, for the year and the year before.

Amounts with fils, in units, thousands or millions, per company and per
report, with a rounding note on the printed report. English and Arabic labels
(the Arabic of the statement lines follows the usual IFRS terms; have it
checked by your auditor before you file).

How the accounts are placed
===========================

Every account lands on one line of the statements:

1. by the **IFRS Statement Mapping** of the company (Accounting >
   Configuration > IFRS Statement Mapping): an account, or a code prefix, to a line, and for
   an expense its function (cost of sales, selling and distribution,
   administration, other);
2. by the account of the UAE chart it comes from (``l10n_ae``), or the head
   account it sits under;
3. by its type, for the other accounts: these are named in a notice above the
   reports, and the button "Add Unmapped Accounts" of the mapping lists them
   to check.

Banks in overdraft are current borrowings, customers in credit contract
liabilities, vendors in debit advances (partner by partner). The income and
expenses are in the retained earnings (profit for the year and earnings
brought forward), the other comprehensive income in the other reserves: the
Statement of Financial Position always balances, the profit is the profit for
the year in the retained earnings, the Statement of Cash Flows adds up to the
change of the cash and the Statement of Changes in Equity to the equity.

Where
=====

Accounting > Reporting > IFRS Statements, and the IFRS Statements section of
the report switcher of the dynamic reports. Settings: Accounting > Settings >
IFRS Financial Statements (standards, presentation of the expenses, labels);
the unit of the amounts is the Amounts in setting of the accounting reports.
The module owns the UAE folders of Accounting > Reporting and
Accounting > Configuration, where the other UAE modules of Odoo Mates add
their menus.

Companies
=========

The reports cover the companies selected in the company switcher that keep
their books on the UAE chart of accounts or have the United Arab Emirates as
fiscal country; the other companies are left out with a notice. A company
on another chart gets the statements of its own layout.

Limits
======

* The Statement of Cash Flows does not separate non-cash additions (a new
  lease, an asset received in exchange): they show in the investing and
  financing lines that their accounts belong to.
* The notes to the financial statements are not produced: the statements
  carry the figures, the notes are written with your usual tools.

Dependencies
============

* ``l10n_ae``: the UAE chart of accounts.
* ``om_dynamic_reports``: the report engine (screen, drill-down, PDF, Excel),
  the companies of the switcher and the shared accounting helpers.

Credits
=======

Odoo Mates, odoomates@gmail.com
