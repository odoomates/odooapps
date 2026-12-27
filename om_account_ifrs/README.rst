=========================
IFRS Financial Statements
=========================

The four IFRS financial statements for any company on Odoo 20 Community
Edition, on the Odoo Mates dynamic reports: on screen with drill-down, and in
PDF and Excel.

Features
========

* **Statement of Financial Position** (IAS 1): non-current and current assets,
  equity, non-current and current liabilities, with the end of the previous
  financial year side by side.
* **Statement of Profit or Loss and Other Comprehensive Income**: expenses by
  nature or by function (cost of sales, selling and distribution, general and
  administrative), other comprehensive income kept apart, the total
  comprehensive income.
* **Statement of Cash Flows**, indirect method (IAS 7): profit before tax,
  non-cash items, changes in working capital, income tax paid, investing and
  financing activities; the net change always equals the change of the cash.
* **Statement of Changes in Equity**: share capital, statutory reserve, other
  reserves and retained earnings in columns, for two years.
* **Mapping per company**: every account is placed by its type; map an account
  or a code prefix to any line, and an expense to its function. Add Unmapped
  Accounts lists the accounts placed by their type only, to check.
* **Settings** shared by the statements: IFRS or IFRS for SMEs, expenses by
  nature or by function, labels in the language of the user or in English and
  a second language side by side. The unit of the amounts is the one of the
  dynamic reports.
* **Ledgers**: the statements count every journal, the adjustments kept in a
  ledger of their own included; the Ledger choice shows one ledger alone.
* **Checks**: the statements say when the assets and the equity and
  liabilities differ, when the cash at the end of the Statement of Cash Flows
  is not the cash of the Statement of Financial Position, and which accounts
  are not mapped.

Country modules
===============

A country module describes its chart of accounts with a subclass of
``IfrsLayout`` (``models/ifrs.py``): the chart templates and countries it is
for, where the accounts of its chart go, its labels and extra lines, and its
second language. It registers the layout by extending
``om.ifrs.report._ifrs_layouts()``.

Configuration
=============

Accounting, Configuration, Settings, block **IFRS Financial Statements**; the
mapping is in Accounting, Configuration, IFRS Statement Mapping.

Usage
=====

Accounting, Reporting, IFRS Statements.

Credits
=======

Odoo Mates, odoomates@gmail.com
