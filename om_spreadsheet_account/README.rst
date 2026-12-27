=============================
Odoo 20 Accounting Dashboards
=============================

This module adds accounting dashboards to the Dashboards app of Odoo 20 Community Edition. They are
spreadsheets computed from the account types, so they work with any chart of accounts, and they sit in
the Finance section next to the Invoicing dashboard of Odoo.

Features
========

* Accounting Overview: revenue, gross profit, expenses, net profit, bank and cash, receivables,
  payables and current ratio of the period, compared with the comparison period, and the revenue and
  expenses by month.
* Profit and Loss: revenue, other income, cost of revenue, operating expenses, depreciation, other
  expenses, net profit and margins for the period, the comparison period and each month of the period.
* Balance Sheet: assets, liabilities and equity at the end of the period compared with the end of the
  comparison period, with the earnings of the current year and of the years not closed yet, and the
  current ratio, quick ratio and debt to equity ratio.
* Receivables and Payables: the open balances by age (not due, 1-30, 31-60, 61-90 and over 90 days),
  the days sales and payables outstanding, the invoiced and billed amounts by month, and the customers
  and vendors with the largest overdue balance.
* Bank and Cash: the balance of the bank and cash accounts, the cash in and out by month, and the
  transactions left to reconcile by journal.
* Cash Flow: opening and closing cash, cash in and out and net change, by month, and the operating,
  investing and financing activities.
* Working Capital and Ratios: working capital, current ratio, quick ratio, debt to equity, gross and net
  margins, days receivable and days payable, with their trend by month.
* Revenue: by month, customer, product category, salesperson and country, with the number of invoices,
  the average invoice and the credit notes.
* Spending: by month, vendor and account, and the largest increases against the comparison period.
* Tax: the output, input and net tax, by month and by tax.
* The statements cover any period chosen in the Period filter (by default Year to Date, from 1 January;
  the fiscal year to date when the filter is empty) and are compared, in the Compare With filter, with
  the same period last year or with the previous period: the quarter before a quarter, the months before
  a number of months.
* A Partner filter on the receivables and payables, the revenue and the spending, a Product Category filter
  on the revenue, a Tax filter on the taxes, and a Journal filter on the bank and cash.
* All the figures add up the companies selected in the company switcher.
* The entries of the journals of a separate ledger (IFRS, tax, adjustments) are not counted: the dashboards show the
  statutory ledger.
* The OM.ACCOUNT.BALANCE spreadsheet formula gives the balance of account types over any period for
  the selected companies, e.g. =OM.ACCOUNT.BALANCE("income,income_other", "01/01/2026", "03/31/2026").
* A database without accounting entries yet shows sample dashboards.
* Accounting auditors and administrators see the dashboards; billing users see the receivables and
  payables only.
* The Assets, Budgets and Follow-ups and Cash Forecast dashboards come with the modules
  om_spreadsheet_account_asset, om_spreadsheet_account_budget and om_spreadsheet_account_followup,
  installed automatically with the asset, budget, follow-up and cash forecast apps.

Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Upgrade
============

To upgrade this module, you need to:

Download the module and add it to your Odoo addons folder. Restart the server
and log on to your Odoo server. Select the Apps menu and upgrade the module by
clicking on the upgrade button.


Configuration
=============

There is nothing to configure: the dashboards read the account types of the chart of accounts. Check
that the accounts have the right type (Bank and Cash, Receivable, Current Assets, Income, Expenses...)
for the figures to land in the right lines.

How the figures are computed
============================

All of them add up the posted journal items of the companies selected in the company switcher, on their
accounting date, by the type of their account. The amounts are in the currency of the companies: they are not
converted, so select together companies that share the same currency.

Cash Flow
    * Cash: the accounts of type Bank and Cash. The opening is their balance the day before the period, the
      closing their balance on its last day. Cash in is their debits and cash out their credits: a transfer
      between two bank accounts counts in both.
    * The change of the cash is the opposite of the change of all the other accounts. Operating: receivables,
      payables, other current assets and liabilities, prepayments, credit cards, income and expenses except
      the depreciation. Investing: fixed and non-current assets, with the depreciation, which does not move
      cash. Financing: non-current liabilities and equity. The three add up to the net change.
    * This is the indirect method. The Cash Flow Statement report follows each payment instead: its opening,
      closing and net change are the same, but an asset bought on credit is in the investing activities here
      from its bill, and there from its payment.

Working Capital and Ratios
    * Working capital: current assets (bank and cash, receivables, current assets, prepayments) minus current
      liabilities (payables, credit cards, current liabilities), at the end of the period.
    * Current ratio: current assets / current liabilities. Quick ratio: bank, cash and receivables / current
      liabilities. Debt to equity: all the liabilities / the equity with the profits not closed yet.
    * Gross margin: (income - cost of revenue) / income. Net margin: (income - all the expenses) / income. The
      income is the revenue and the other income, as on the Profit and Loss.
    * Days receivable: receivables / revenue x days of the period. Days payable: payables / (cost of revenue +
      operating expenses) x days of the period. By month, from the start of the period to the end of the month.
    * A ratio that would divide by zero is left empty.

Revenue
    * The accounts of type Income, as the Revenue line of the Profit and Loss, credit notes deducted.
    * Average invoice: the revenue of the customer invoices and receipts / their number, credit notes left out.
    * The customer, its country and the salesperson are those of the invoice, the category the one of the
      product. What has none is on its own line.

Spending
    * All the expense accounts, as the Total Expenses of the Profit and Loss, vendor credit notes deducted,
      depreciation included. The assets bought are not an expense: they are not counted.
    * The largest increases compare each account and each vendor with the comparison period.

Tax
    * Output tax: the tax items of the sales taxes. Input tax: those of the purchase taxes. Net tax: output
      minus input, a positive amount being to pay. Credit notes are deducted, and a tax due on payment counts
      on its payment, as in the Tax Report. Withholding taxes are not included.

The tables have the ten largest lines, and the rest in Others. The tables by month have the first twelve
months of a longer period.

The dashboards are written by ``tools/build_dashboards.py``. After changing a dashboard there, run
``python3 om_spreadsheet_account/tools/build_dashboards.py`` to write the files of ``data/files`` again.
The samples are exported from a database with demo data by ``tools/export_samples.py``, which needs
Playwright.

Usage
=====

Go to Dashboards and pick a dashboard of the Finance section. Change the period, the partner or the
journal in the filters. The receivables, payables, bank and asset figures open the documents behind
them when clicked. On the Cash Flow, Working Capital, Revenue, Spending and Tax dashboards, a click on a
card or on an amount of a table opens its journal items; the cards of a balance open every item to date.
On a phone the dashboards show the cards and the charts.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>


Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
