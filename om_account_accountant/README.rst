==============================
Odoo 16 Accounting Community
==============================

Odoo 16 Community Edition ships Invoicing, not Accounting. This module turns it
into a full accounting application: it installs the seventeen Odoo Mates
accounting modules in one click and adds the menus, groups, settings and
dashboards that make them work as one system rather than seventeen separate
apps.

A 50-page user guide ships with the module, at
``static/description/user_guide.pdf``. It covers setting up, the daily work,
bank reconciliation, assets, budgets, closing and every report, with the
screens shown at each step.


Requirements
============

* Odoo 16.0 Community Edition.
* No external Python library and no paid Odoo Enterprise module.


What it installs
================

Reports and analysis
--------------------

* ``accounting_pdf_reports`` — Balance Sheet, Profit and Loss, Cash Flow
  Statement, General Ledger, Partner Ledger, Trial Balance, Aged Partner
  Balance, Journal Audit and Tax Report, and your own financial reports, each
  in a menu of its own.
* ``om_account_daily_reports`` — Day Book, Bank Book and Cash Book.
* ``om_account_cash_forecast`` — a forecast of the cash position from the
  receivables, the payables and the recurring entries.

Management
----------

* ``om_account_asset`` — asset categories, asset registers, depreciation boards
  and the assets analysis.
* ``om_account_budget`` — budgets, budgetary positions and budget analysis.
* ``om_recurring_payments`` — recurring entry templates and their generation.
* ``om_account_followup`` — follow-up levels, follow-up reports and customer
  statements.

Bank and payments
-----------------

* ``om_account_reconcile`` — the reconciliation screen and Match Journal Items.
* ``om_account_bank_statement_import`` — statement import with reusable file
  maps.
* ``om_account_check_printing`` — cheque formats and cheque printing.

Currency and periods
--------------------

* ``om_currency_rate_update`` — automatic currency rates from the configured
  provider.
* ``om_currency_revaluation`` — the revaluation of the balances held in a
  foreign currency.
* ``om_fiscal_year`` — fiscal years, lock dates and period closing.

Dashboards
----------

* ``om_spreadsheet_account``, ``om_spreadsheet_account_asset``,
  ``om_spreadsheet_account_budget``, ``om_spreadsheet_account_followup`` — the
  accounting overview, profit and loss, balance sheet, receivables and
  payables, bank and cash, assets, budgets, follow-ups and cash forecast
  dashboards.


Companion modules, installed separately
---------------------------------------

These modules are not dependencies of this one, so installing it does not
install them. They are free on the Odoo Apps store; download the ones you need
into your addons folder and install them from the Apps menu.

* ``om_dynamic_reports`` — Dynamic Accounting Reports: the reports on screen,
  with filters, comparison, horizontal groups, drill-down and export; with the
  assets and the currency revaluation, their own reports come with it.
  https://apps.odoo.com/apps/modules/16.0/om_dynamic_reports
* ``om_account_deferred`` — Deferred Revenue and Expense: revenue and expense
  spread over the months they belong to from the start and end dates of the
  invoice and bill lines, with the Deferred Revenue and Deferred Expense
  reports. https://apps.odoo.com/apps/modules/16.0/om_account_deferred
* ``om_account_pdc`` — Post-dated Cheques: the cheques received and issued,
  registered against their invoices, then deposited, cleared or bounced, with
  the cheque register. https://apps.odoo.com/apps/modules/16.0/om_account_pdc
* ``om_account_budget_purchase`` — Budget Control of Purchases: committed
  amounts and budget control on purchase orders. It installs itself when
  Purchase and the budgets are both present.
  https://apps.odoo.com/apps/modules/16.0/om_account_budget_purchase


What this module adds on top
============================

* Renames the Invoicing application to Accounting.
* Arranges the menus of all the installed apps into one coherent structure: the
  daily work under Accounting, the reports under Reporting, the settings under
  Configuration, and a Management section for the assets, budgets, recurring
  payments and closing.
* Adds a Journals menu grouping the sales, purchase, bank and cash, and
  miscellaneous journal entries.
* Adds a Bank and Cash menu with the bank statements and the cash registers.
* Adds an Account Tags menu to the accounting configuration.
* Adds a Payment Methods menu, read-only, for users in developer mode.
* Shows the payment account column on the payment methods of a journal, so the
  account used by each method is visible from the journal form.
* Lets journals be created from their list; the accounting dashboard only shows
  them.
* Makes the Journal Items menu available to every accounting user and moves it
  to the top of its menu.
* Adds a Reconcile action on the journal items list, for accountants.
* Fills the Review menu: the journals audit, the entries to review, the draft
  entries, the bank reconciliation, the open items and the unrealized
  currencies.
* Optionally refuses to post a customer invoice that goes over the credit limit
  of the customer; the accounting managers can still post it, and the override
  is logged on the invoice.
* Renames the accounting groups to Accountant, Advisor and Auditor, and makes an
  Advisor an Accountant as well.
* Adds the Anglo-Saxon Accounting option to the accounting settings, to record
  the cost of a good as an expense when it is invoiced to the customer.
* Keeps the In Payment status on invoices, so a registered payment does not mark
  the invoice paid before the payment is reconciled.
* Adds a Split action on the journal items, spreading an item over other
  accounts: in place on a draft entry, by a reclassification entry on a posted
  one, so that the posted books stay as they were.
* Adds a signature on the customer invoices: the name and the signature of the
  signing user, the salesperson of the invoice by default. Each user draws or
  uploads their signature in their preferences.
* Adds a New Journal menu: choose what the journal is for (bank, cash, sales,
  purchase or miscellaneous), and its name, short code and, for a bank, its
  account number are proposed. The name and the code are its own: Bank 2 and
  BNK2 next to the Bank and BNK1 journal of Odoo.
* Adds a Document column to the vendor bills list: the eye opens the scan of the
  bill in a new tab, to check the bills against their documents.


Custom financial reports
========================

Beside the Balance Sheet and the Profit and Loss, build reports of your own (a
management P&L, operating expenses, a gross margin) and open each one from a
menu of its own:

1. In Configuration > Accounting > Financial Reports, create a report and add
   its sections: accounts, account types, the value of another report, or the
   sum of the sections below. Each section has its sign and its level of
   detail.
2. On the form of the report, click **Add to Menu** and pick the menu name, the
   parent menu and the position among its menus.
3. Open the new menu: the report wizard opens with the report chosen. Set the
   dates, a comparison if you need one, and print. With Dynamic Accounting
   Reports (``om_dynamic_reports``) installed, the same menu opens the report on
   screen.

**Remove Menu** takes the menu away again, and deleting the report removes its
menu too. The Advisors add the menus; the menu shows for the users
who see the statement reports.


Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Installing this module installs the seventeen modules listed above, so make
sure they are all present in your addons folder before you start.


Upgrading from an earlier 16 release
====================================

This is release 1.3.0 (October 2026). It adds modules and changes several of
the others, so upgrade the suite as a whole:

1. Back up the database.
2. Replace all the Odoo Mates accounting modules with this release, not only
   this one. The new modules (``om_account_reconcile``,
   ``om_account_bank_statement_import``, ``om_account_check_printing``,
   ``om_account_cash_forecast``, ``om_currency_rate_update``,
   ``om_currency_revaluation`` and the four ``om_spreadsheet_account*``
   dashboards) must be in the addons path too, or the upgrade stops.
3. Restart Odoo and update the apps list in developer mode.
4. Upgrade all the modules of the suite that are installed, together: Odoo
   upgrades a module and the ones depending on it, not the modules it depends
   on, so upgrading *Odoo 16 Accounting Community* alone is not enough. The new
   modules install themselves with it. From the command line:
   ``-u accounting_pdf_reports,om_account_accountant,om_account_asset,om_account_budget,om_account_daily_reports,om_account_followup,om_fiscal_year,om_recurring_payments``
   (or ``-u all``).

The data is kept: the upgrade only adds to it. Nothing new switches itself on:
the automatic currency rates, the automatic reconciliation and the blocking over
the credit limit stay off until they are set up.

Version 16.0.1.4.0 adds fields to the companies, the invoices and the users: upgrade
it, together with Odoo 16 Reconciliation 16.0.1.1.0, before using it. From the command
line::

    odoo-bin -c <your config> -d <your database> -u om_account_accountant,om_account_reconcile --stop-after-init

The signature on invoices is off on the existing companies until it is turned
on in the settings.


Configuration
=============

There is nothing to configure in this module itself.

1. Give your users the Accountant, Advisor or Auditor access rights.
2. Install a chart of accounts from Accounting > Configuration > Settings.
3. Configure the modules it installs from Accounting > Configuration: the fiscal
   year, the cheque formats, the currency provider, the follow-up levels and the
   statement import file maps.

The user guide walks through each of these in order.


Usage
=====

Open the Accounting application. The menus of the installed modules are grouped
under Accounting, Reporting and Configuration, and the dashboards are available
from the Dashboards application.


Frequently asked questions
==========================

**The invoice stays In Payment after I register a payment. Why?**

That is deliberate. An invoice is only marked Paid once the payment is
reconciled with the bank statement. To skip that step and go straight to Paid,
see https://www.youtube.com/watch?v=eWxfy86Byog

**Do I need Odoo Enterprise?**

No. Everything here runs on Community Edition.

**Where are the reports?**

Under Accounting > Reporting. The PDF financial reports, the ledgers, the day,
bank and cash books, the tax report and the ageing reports are all there.


Release Notes
=============

16.0.1.4.0
----------

* Split a journal item over other accounts: in place on a draft entry, by a
  reclassification entry on a posted one (Action > Split).
* Signature on invoices: the name and the signature of the signing user, the
  salesperson by default, printed on the customer invoices.
* New Journal: a journal created from what it is for.
* Vendor bills list: preview of the document of each bill.
* New fields: upgrade with ``-u om_account_accountant,om_account_reconcile``
  (see Upgrade).

Bug Tracker
===========

Please report issues to odoomates@gmail.com, or open an issue on
https://github.com/odoomates/odooapps


Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>
* Odoo SA


Author & Maintainer
-------------------

This module is maintained by the Odoo Mates

* YouTube: https://www.youtube.com/c/OdooMates
* Email: odoomates@gmail.com
