============================
Odoo 20 Accounting Community
============================

Odoo 20 Community Edition ships Invoicing, not Accounting. This module turns it
into a full accounting application: it installs the Odoo Mates accounting
modules in one click and adds the menus, groups, settings and dashboards that
make them work as one system.

A 49-page user guide ships with the module, at
``static/description/user_guide.pdf``. It covers setting up, the daily work,
bank reconciliation, assets, budgets, closing and every report, with the
screens shown at each step.

Features
========

Installing this one module brings all of these:

* **Financial reports**: Balance Sheet, Profit and Loss, Cash Flow Statement,
  Annual Report, General Ledger, Partner Ledger, Trial Balance, Aged Partner
  Balance, Tax Report, Journal Audit, and your own financial reports in menus
  of their own.
* **Day Book, Bank Book and Cash Book**, and journal entries printed as PDF.
* **Bank reconciliation**: reconciliation screen with suggestions, partial
  matching and write-offs, Match Journal Items, open items, and the Bank
  Reconciliation Statement.
* **Bank statement import** from CSV, Excel, OFX, QIF, CAMT and MT940 files.
* **Cheque printing** with configurable cheque formats.
* **Vendor bill OCR**: bills read from their PDF, scan or photo.
* **Assets management**: asset registers, depreciation boards and schedule.
* **Budget management**: budgets and budget analysis.
* **Recurring payments**.
* **Customer follow-ups** and customer statements.
* **Cash forecast** by week or month.
* **Automatic currency rates** and **currency revaluation**.
* **Fiscal years, lock dates** and period closing.
* **Spreadsheet dashboards** in the Dashboards app: accounting overview, profit
  and loss, balance sheet, receivables and payables, bank and cash, assets,
  budgets, follow-ups and cash forecast.
* **One Accounting app**: menus arranged under Accounting, Reporting,
  Management and Configuration, a Review menu, New Journal, Split journal
  items, signature on invoices, bill document preview, and the roles Invoicing,
  Invoicing and Bank, Accountant, Advisor and Auditor on the user form.

What this module adds on top
============================

* The Invoicing application renamed to Accounting, with all the menus arranged
  under Accounting, Reporting, Management and Configuration.
* A Review menu: entries to review, draft entries, transactions to review,
  reconciliation, the journal audit, regularization entries and unrealized
  currencies.
* Journals, Bank and Cash, Account Tags and Payment Methods menus.
* New Journal: choose what the journal is for (bank, credit card, cash, sales,
  purchase or miscellaneous), and its name, code and account number are
  proposed.
* Journal Items for every accounting user, with a Reconcile action for the
  accountants.
* Split a journal item over other accounts: in place on a draft entry, by a
  reclassification entry on a posted one.
* Signature on the customer invoices, drawn or uploaded by each user.
* Preview of the scanned document of each bill from the vendor bills list.
* The Anglo-Saxon Accounting option in the settings.
* The In Payment status kept until the payment is reconciled with the bank.
* The accounting roles on the user form, without the developer mode.

Don't want the full bundle? Install app by app
==============================================

Each feature comes from an app of its own, free on the Odoo Apps store.
Install this module to get them all at once, or install only the apps you need,
one by one:

Financial reports
-----------------

`Accounting Financial Reports <https://apps.odoo.com/apps/modules/20.0/accounting_pdf_reports>`__

* Balance Sheet, Profit and Loss, Cash Flow Statement and the Annual Report.
* General Ledger, Partner Ledger, Trial Balance and Aged Partner Balance.
* Tax Report and Journal Audit.
* Your own financial reports (a management P&L, operating expenses, a gross
  margin), each opened from a menu of its own with **Add to Menu**.

`Day Book, Bank Book and Cash Book <https://apps.odoo.com/apps/modules/20.0/om_account_daily_reports>`__

* Day Book, Bank Book and Cash Book.

`Print Journal Entries <https://apps.odoo.com/apps/modules/20.0/om_print_journal_entry>`__

* Journal entries printed as PDF, with a tax summary.

Bank and payments
-----------------

`Reconciliation <https://apps.odoo.com/apps/modules/20.0/om_account_reconcile>`__

* Bank reconciliation screen: suggestions, partial matching, write-offs with
  reconciliation models, and the reconciliation of a transaction with its
  reversal.
* Match Journal Items, also on items of different accounts or partners.
* Open items screen for the receivables and the payables.
* Bank Reconciliation Statement, for bank and credit card journals.

`Bank Statement Import <https://apps.odoo.com/apps/modules/20.0/om_account_bank_statement_import>`__

* Statements from CSV, Excel, OFX, QIF, CAMT and MT940 files, with reusable
  file maps, into bank, cash and credit card journals.

`Cheque Printing <https://apps.odoo.com/apps/modules/20.0/om_account_check_printing>`__

* Configurable cheque formats, to print the cheques of any bank.

`Vendor Bill OCR <https://apps.odoo.com/apps/modules/20.0/om_account_bill_ocr>`__

* Vendor bills read from their PDF, scan or photo, on your own server: vendor,
  number, dates, totals, taxes and lines.

Management
----------

`Assets Management <https://apps.odoo.com/apps/modules/20.0/om_account_asset>`__

* Asset categories, asset registers, depreciation boards and the depreciation
  schedule.

`Budget Management <https://apps.odoo.com/apps/modules/20.0/om_account_budget>`__

* Budgetary positions, budgets and budget analysis.

`Recurring Payments <https://apps.odoo.com/apps/modules/20.0/om_recurring_payments>`__

* Recurring payment templates and their generation.

**Customer Follow Up Management**

* Follow-up levels, follow-up reports and customer statements.

`Cash Forecast <https://apps.odoo.com/apps/modules/20.0/om_account_cash_forecast>`__

* The cash balance by week or month from the invoices, the bills and the
  expected payments.

Currency and periods
--------------------

`Automatic Currency Rates <https://apps.odoo.com/apps/modules/20.0/om_currency_rate_update>`__

* Exchange rates updated automatically from the configured provider.

`Currency Revaluation <https://apps.odoo.com/apps/modules/20.0/om_currency_revaluation>`__

* Open foreign currency balances revalued at the closing rate, with the
  unrealized gains and losses.

`Fiscal Year and Lock Date <https://apps.odoo.com/apps/modules/20.0/om_fiscal_year>`__

* Fiscal years, lock dates, year-end and period closing.

Dashboards
----------

`Accounting Dashboards <https://apps.odoo.com/apps/modules/20.0/om_spreadsheet_account>`__

* Spreadsheet dashboards in the Dashboards app, in the Finance section,
  computed from the account types, so they work with any chart of accounts.
* Accounting Overview: revenue, gross profit, expenses, net profit, bank and
  cash, receivables, payables and current ratio, with the revenue and expenses
  by month.
* Profit and Loss: revenue, cost of revenue, operating expenses, depreciation,
  net profit and margins, for the period, the comparison period and each month.
* Balance Sheet: assets, liabilities and equity, with the current ratio, quick
  ratio and debt to equity ratio.
* Receivables and Payables: open balances by age, days sales and payables
  outstanding, and the customers and vendors with the largest overdue balance.
* Bank and Cash: the balances of the bank and cash accounts, the cash in and out
  by month, and the transactions left to reconcile.
* Period and Compare With filters (same period last year or the previous
  period), a Partner filter and a Journal filter; the figures add up the
  companies selected in the company switcher.
* The ``OM.ACCOUNT.BALANCE`` spreadsheet formula, for the balance of account
  types over any period.

`Assets Dashboard <https://apps.odoo.com/apps/modules/20.0/om_spreadsheet_account_asset>`__

* Gross value, depreciation and book value of the assets.

`Budgets Dashboard <https://apps.odoo.com/apps/modules/20.0/om_spreadsheet_account_budget>`__

* Planned, expected and actual expenses and revenues.

`Follow-ups and Cash Forecast Dashboard <https://apps.odoo.com/apps/modules/20.0/om_spreadsheet_account_followup>`__

* Overdue balances, and the expected receipts and payments.

Need more? Extra accounting modules
===================================

These free accounting modules are not part of the bundle. Download the ones you
need into your addons folder and install them from the Apps menu.

`Dynamic Accounting Reports <https://apps.odoo.com/apps/modules/20.0/om_dynamic_reports>`__

* The accounting reports on screen: Executive Summary, Balance Sheet, Profit
  and Loss, Cash Flow, Tax Report, Trial Balance, General Ledger, Partner
  Ledger, Aged Receivable and Payable, Day, Bank and Cash Books, Journals
  Audit, Analytic Report, Tax Return and EC Sales List.
* Comparison, horizontal groups, filters, drill-down to the journal items,
  saved views, and export to PDF and Excel.
* With Assets Management installed, the depreciation schedule and the
  deferrals as reports too (`Assets and Deferrals <https://apps.odoo.com/apps/modules/20.0/om_dynamic_reports_asset>`__);
  with Budget Management, budget and achievement columns in the Profit and Loss
  (`Budgets <https://apps.odoo.com/apps/modules/20.0/om_dynamic_reports_budget>`__). Both install themselves.
* Once it is installed, the PDF report menus that have a dynamic version are
  hidden. To see the PDF reports again, go to Accounting > Configuration >
  Settings > Accounting Reports, enable **Show Classic PDF Reports** and save
  (already enabled on a database updated from an earlier version).

`Batch Payments <https://apps.odoo.com/apps/modules/20.0/om_account_batch_payment>`__

* Batch payments and batch deposits, and the bulk upload file of the bank.
* One bank transaction reconciled with all the payments of a batch, by
  `Batch Payments Reconciliation <https://apps.odoo.com/apps/modules/20.0/om_account_batch_payment_reconcile>`__,
  which installs itself.

`Deferred Revenue and Expense <https://apps.odoo.com/apps/modules/20.0/om_account_deferred>`__

* Revenue and expenses, prepaid expenses included, spread over the months they
  belong to, from the start and end dates of the invoice and bill lines.
* Deferral entries, and the Deferred Revenue and Deferred Expense reports.

`Post-dated Cheques <https://apps.odoo.com/apps/modules/20.0/om_account_pdc>`__

* Post-dated cheques received and issued, registered against their invoices.
* Deposited, cleared or bounced, with the cheque register.

`Budget Control of Purchases <https://apps.odoo.com/apps/modules/20.0/om_account_budget_purchase>`__

* Committed amounts and budget control on the purchase orders. It installs
  itself when Purchase and Budget Management are both installed.

`Loans and Leases <https://apps.odoo.com/apps/modules/20.0/om_account_loan>`__

* Bank loans and leases: amortization schedule, drawdowns in tranches,
  instalments, early repayment and floating rates.
* Lease liability and lessor bills, withholding tax on the interest, imported
  schedules, current and non-current reclassification, and the loan report.
* The right-of-use asset of a lease, depreciated over the lease term
  (`Right-of-use Assets <https://apps.odoo.com/apps/modules/20.0/om_account_loan_asset>`__), and the instalments in
  the cash forecast (`Loans in the Cash Forecast <https://apps.odoo.com/apps/modules/20.0/om_account_loan_cash_forecast>`__).
  Both install themselves.

`3-Way Matching of Vendor Bills <https://apps.odoo.com/apps/modules/20.0/om_account_3way_match>`__

* Vendor bills matched with their purchase orders and receipts, released to pay
  within price and quantity tolerances.

`Bank Feeds <https://apps.odoo.com/apps/modules/20.0/om_account_bank_feed>`__

* Bank transactions brought into the bank journals automatically, by open
  banking (PSD2).
* `Bank Feeds: Salt Edge <https://apps.odoo.com/apps/modules/20.0/om_account_bank_feed_saltedge>`__: the
  connection to the banks through Salt Edge.

`Inter-Company Invoices and Bills <https://apps.odoo.com/apps/modules/20.0/om_account_inter_company>`__

* For groups of companies in one database: the customer invoice of one company
  becomes the vendor bill of the other.

`Tally Connector Accounting <https://apps.odoo.com/apps/modules/20.0/om_tally_account>`__

* Import from Tally: chart of accounts mapping, parties, journals, taxes, cost
  centres and opening balances.

Translations
============

The bundle and its apps are translated into 26 languages: Arabic, Chinese
(Simplified and Traditional), Czech, Danish, Dutch, Finnish, French, German,
Hebrew, Hungarian, Indonesian, Italian, Japanese, Korean, Persian, Polish,
Portuguese (Portugal and Brazil), Romanian, Russian, Spanish (Spain, Latin
America, Argentina and Mexico), Swedish, Thai, Turkish, Ukrainian and
Vietnamese. Load a language from Settings > Languages and the accounting menus,
reports and screens follow it.

Each app has its ``.pot`` template in its ``i18n`` folder, to add a language or
improve a translation. Contributions are welcome on
https://github.com/odoomates/odooapps

Requirements
============

* Odoo 20.0 Community Edition, with no external Python library.
* To read scanned and photographed vendor bills:
  ``sudo apt install tesseract-ocr poppler-utils``. PDFs with a text layer need
  nothing more.

Installation
============

1. Download the module and the accounting modules it depends on, and add them
   to your Odoo addons folder.
2. Log on to your Odoo server, go to the Apps menu, turn on the developer mode
   and click **Update Apps List**.
3. Search for *Odoo 20 Accounting Community* and click **Install**.

Upgrade
=======

1. Download the new version of the module and of the modules it depends on,
   and replace them in your addons folder.
2. Restart the server.
3. In the Apps menu, upgrade the module. Upgrade the modules it installs at the
   same time, so the menus and the groups stay consistent.

Configuration
=============

There is nothing to configure in this module itself.

1. Give your users their role on the user form, under Accounting: Invoicing,
   Invoicing and Bank, Accountant or Advisor. Auditor (read access) and
   Override the Credit Limit have their own lines and add to any role.
2. Install a chart of accounts from Accounting > Configuration > Settings.
3. Configure the modules it installs from Accounting > Configuration: the fiscal
   year, the cheque formats, the currency provider, the follow-up levels and the
   statement import file maps.

The user guide walks through each of these in order.

Frequently asked questions
==========================

**The invoice stays In Payment after I register a payment. Why?**

That is deliberate: an invoice is only marked Paid once the payment is
reconciled with the bank statement. To skip that step and go straight to Paid,
see https://www.youtube.com/watch?v=eWxfy86Byog

**Where are the reports?**

Under Accounting > Reporting: the financial reports, the ledgers, the day, bank
and cash books, the tax report and the ageing reports.

**How do I repeat an entry every month?**

Create the entry, bill or invoice, set Auto-post to Monthly, Quarterly or Yearly
in its Other Info tab, and post it. Odoo creates and posts the next one by
itself on its date. Recurring payments to and from a bank are handled by
Recurring Payments.

**Does it handle withholding taxes?**

Yes, with the Community module ``l10n_account_withholding_tax``: it withholds
the tax on the payment, and the Tax Report prints it in a section of its own.

Support
=======

Report issues to odoomates@gmail.com, or open an issue on
https://github.com/odoomates/odooapps

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>
* Odoo SA

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates, Niyas Raphy

* YouTube: https://www.youtube.com/c/OdooMates
* Email: odoomates@gmail.com
