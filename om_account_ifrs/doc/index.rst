=========================
IFRS Financial Statements
=========================

User guide of ``om_account_ifrs`` for Odoo 20.

1. What it does
===============

It prints the four IFRS financial statements of a company from its journal items: the Statement of Financial
Position, the Statement of Profit or Loss and Other Comprehensive Income, the Statement of Cash Flows and the
Statement of Changes in Equity. Each statement compares the period with the previous one, unfolds a line into its
accounts and opens the journal items behind a figure.

2. Settings
===========

Accounting, Configuration, Settings, block **IFRS Financial Statements**:

* **Financial Reporting Framework**: IFRS or IFRS for SMEs, printed in the title of the statements.
* **Expenses Presented**: by nature or by function, the way the Statement of Profit or Loss opens.
* **Statement Labels**: in the language of the user, or in English and a second language side by side (the
  language of the country module, else the language of the company).

The unit of the amounts (units, thousands, millions) is the **Amounts in** setting of the dynamic reports.

3. The mapping
==============

Every account is placed by its type: a receivable is a trade receivable, a fixed asset is property, plant and
equipment, an income is revenue. A country module also places the accounts of its chart of accounts.

To place an account elsewhere, open Accounting, Configuration, **IFRS Statement Mapping** and add a line with the
account, or a code prefix for all the accounts whose code starts with it, and the line of the statements. An
expense split by function (employee benefits, depreciation, cost of goods and other expenses) also gets its
function. **Add Unmapped Accounts** adds a line for each account that only its type places, to check.

4. The statements
=================

Accounting, Reporting, **IFRS Statements**:

* **Financial Position**: assets, equity and liabilities at the date, and at the end of the previous financial
  year. Banks in overdraft are borrowings, customers in credit contract liabilities, vendors in debit advances.
* **Profit or Loss and OCI**: by nature or by function; the same operating profit in both.
* **Cash Flows**: indirect method; the cash at the end is the cash of the Statement of Financial Position.
* **Changes in Equity**: the opening and closing equity of two years, the profit, the other comprehensive income,
  the capital issued, the dividends and the transfers between reserves.

A notice under a statement says when something does not tie (assets against equity and liabilities, cash) and
which accounts are placed by their type only.

5. For a country module
=======================

Subclass ``IfrsLayout`` (``odoo.addons.om_account_ifrs.models.ifrs``) and set ``CHARTS`` and ``COUNTRIES``, the
rules of the accounts of the chart (``TEMPLATE_RULES``, ``FUNCTION_TEMPLATES``, ``CODE_RULES``, ``TYPE_RULES``),
the labels (``LABELS``, ``CATEGORY_LABELS``), the lines of the statements, the taxes on profit
(``TAX_CATEGORIES``) and the ``SECOND_LANGUAGE``; then return it from an override of
``om.ifrs.report._ifrs_layouts()``. The layout of a company is the one of its chart, else of its fiscal country,
else the generic one.
