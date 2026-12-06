==========================================
Saudi Arabia - IFRS Financial Statements
==========================================

The financial statements of a Saudi company under IFRS as endorsed in the
Kingdom of Saudi Arabia (or IFRS for SMEs as endorsed), on top of the Saudi
localization of Odoo Community (``l10n_sa``), on screen with drill-down, in PDF
and in Excel, in English, in Arabic or in both side by side:

* **Statement of Financial Position**: non-current assets (property, plant and
  equipment, right-of-use assets, investment property, intangible assets,
  goodwill, investments, deferred tax assets), current assets (inventories,
  trade receivables, prepayments and other receivables, short-term deposits,
  cash and cash equivalents), equity (share capital, statutory reserve when
  the company keeps one, other reserves, retained earnings), non-current and
  current liabilities (borrowings, lease liabilities, employee benefit
  obligations, trade payables, accrued expenses, contract liabilities,
  provisions, zakat and income tax payable), at a date and at the end of the
  previous fiscal year.
* **Statement of Profit or Loss and Other Comprehensive Income**: expenses by
  nature or by function, operating profit, finance income and costs, profit
  before zakat and income tax, zakat, income tax, profit for the year, other
  comprehensive income and total comprehensive income, for the period and the
  same period one year earlier.
* **Statement of Cash Flows** by the indirect method (IAS 7): profit before
  zakat and income tax, adjustments, changes in working capital, zakat and
  income tax paid, investing and financing activities, cash at the beginning
  and at the end.
* **Statement of Changes in Equity**: balance at the beginning, profit, other
  comprehensive income, share capital issued, transfer to the statutory
  reserve, dividends, other movements and balance at the end, for the period
  and the year before.

Amounts in riyals and halalas, riyals, thousands or millions, with a rounding
note on the printed report.

How the accounts are placed
===========================

Every account lands on one line:

1. by the **IFRS Statement Mapping** of the company (Accounting >
   Configuration > IFRS Statement Mapping): an account, or a code prefix, to a
   line;
2. by the account of the Saudi chart of accounts it comes from, or the account
   it sits under (its parent), or the first digits of its code;
3. by its type, for the other accounts: these are named in a notice above the
   reports, and the button "Add Unmapped Accounts" of the mapping lists them to
   check.

Banks in overdraft are borrowings, customers in credit contract liabilities,
vendors in debit prepayments (partner by partner). The income and expenses of
the fiscal year are the profit of the year in the retained earnings, those of
earlier years the retained earnings brought forward: the Statement of
Financial Position always balances, its profit of the year is the total
comprehensive income, the Statement of Cash Flows adds up to the change of the
cash, and the Statement of Changes in Equity ends on the equity of the
Statement of Financial Position.

Where
=====

Accounting > Reporting > IFRS Statements: a company on the Saudi chart of
accounts gets the Saudi statements. Settings: Accounting > Settings > IFRS
Financial Statements (framework, expenses by nature or function, labels); the
unit of the amounts is the "Amounts in" setting of the Accounting Reports.
The Saudi Arabia folders of Reporting and Configuration hold the menus of the
other Saudi modules of Odoo Mates.

Limits
======

* The other comprehensive income is kept in the retained earnings, and a
  transfer to the statutory reserve is read as taken from the retained
  earnings; map a reserve account of your own to "Other reserves" to show
  other movements apart.
* By function, the employee benefits and the depreciation stay in the
  general and administrative expenses unless their accounts are mapped to
  cost of revenue or selling.
* New right-of-use assets show in the investing activities and their lease
  liabilities in the financing activities.
* No statutory reserve is forced: the Companies Law (2022) leaves reserves to
  the articles of association. The line shows when an account is mapped to it.
* Dates are Gregorian; a Hijri fiscal year is entered with its Gregorian
  dates (fiscal years of Odoo).
* The Arabic labels follow the usual IFRS wording; have them read by your
  accountant before filing.

Companies
=========

The reports cover the companies selected in the company switcher that keep
their books on the Saudi chart of accounts or have Saudi Arabia as fiscal
country; the other companies are left out with a notice. A company on another
chart gets the statements of its own layout.

Dependencies
============

* ``l10n_sa``: the Saudi chart of accounts.
* ``om_l10n_gcc`` (GCC - Accounting Base) and through it
  ``om_account_ifrs`` (IFRS Financial Statements): the statements, the
  mapping per company, the settings and the report engine. This module gives
  the Saudi layout: where the accounts of the Saudi chart go, the Saudi lines
  (zakat, the profit before zakat and income tax, the transfer to the
  statutory reserve, the other comprehensive income in the retained earnings)
  and the Saudi Arabic wording.

Credits
=======

Odoo Mates, odoomates@gmail.com
