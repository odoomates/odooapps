==============================================================
United Kingdom - Financial Statements (Companies Act formats)
==============================================================

User guide of ``om_l10n_uk_reports`` for Odoo 20.

1. The statements
=================

Accounting, Reporting, United Kingdom:

* **Balance Sheet (Format 1)**: items A to K of Format 1, with the previous year.
* **Profit and Loss Account (Format 1)**: by function (turnover, cost of sales, gross profit, distribution
  costs, administrative expenses...).
* **Profit and Loss Account (Format 2)**: by nature (raw materials, other external charges, staff costs,
  depreciation...).
* **Micro-entity Balance Sheet** and **Micro-entity Profit and Loss Account**: the shorter formats of the
  micro-entity regime.

Each report has the date filters, the comparison with the previous year, the amount unit (pounds, thousands,
millions), the drill-down to the journal items, PDF and Excel.

2. Where each account goes
==========================

The accounts of the UK chart of the localization are placed by their code. Other accounts follow, in this
order:

1. the **UK Account Map** of the company (Accounting, Configuration, Accounting): a line for an account or for a
   code prefix, with the item of the balance sheet, or the nature and function of an income or expense;
2. the type of the account.

An account placed only by its type is listed at the top of the report: map it. **Add Unmapped Accounts** in the
Account Map adds a line for each of them, to complete.

A balance sheet line may name an item for a debit balance and another for a credit balance (a bank account that
can be overdrawn: cash at bank, or creditors).

3. Partner identifiers
======================

In the Additional Identifiers of a partner: **Company Number** (Companies House, 8 characters), **UTR** (10
digits) and **National Insurance Number** (QQ 12 34 56 C). They are checked when entered; the company number of
the company is shown on the statements.
