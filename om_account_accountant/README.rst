============================
Odoo 14 Accounting Community
============================

Odoo 14 Community Edition ships Invoicing, not Accounting. This module turns it
into a full accounting application: it installs the nine Odoo Mates
accounting modules in one click and adds the menus, groups and settings that
make them work as one system rather than nine separate apps.


Requirements
============

* Odoo 14.0 Community Edition.
* No external Python library and no paid Odoo Enterprise module.


What it installs
================

Reports and analysis
--------------------

* ``accounting_pdf_reports`` — Balance Sheet, Profit and Loss, Cash Flow
  Statement, General Ledger, Partner Ledger, Trial Balance, Aged Partner
  Balance, Journal Audit and Tax Report.
* ``om_account_daily_reports`` — Day Book, Bank Book and Cash Book.
* ``om_print_journal_entry`` — journal entries printed as PDF, with their taxes
  and a tax summary.

Management
----------

* ``om_account_asset`` — asset categories, asset registers, depreciation boards
  and the assets analysis.
* ``om_account_budget`` — budgets, budgetary positions and budget analysis.
* ``om_recurring_payments`` — recurring entry templates and their generation.
* ``om_account_followup`` — follow-up levels, follow-up reports and customer
  statements.
* ``om_credit_limit`` — a credit limit per company and per customer, with a
  warning or a block on the invoices and the sales orders that go over it. It
  relies on the Sales application, which it installs.

Bank and payments
-----------------

* ``om_account_bank_statement_import`` — statement import with reusable file
  maps.

Fiscal years and the lock dates come with this module itself.

Odoo 14 Community has no bank reconciliation screen, and this release does not
add one on 14: the imported bank transactions are reconciled with a tool of
your choice.


Companion module, installed separately
--------------------------------------

This module is not a dependency of this one, so installing it does not install
it. It is a paid module of Odoo Mates on the Odoo Apps store; add it to your
addons folder and install it from the Apps menu.

* ``om_dynamic_reports`` — Odoo 14 Dynamic Accounting Reports - PDF, Excel: the
  accounting reports on screen with their filters, a click on a figure opens
  its journal items, and every report prints in PDF or exports to Excel.
  https://apps.odoo.com/apps/modules/14.0/om_dynamic_reports/

What this module adds on top
============================

* Renames the Invoicing application to Accounting, with the menus of the
  installed apps arranged under Accounting, Reporting, Management and
  Configuration.
* Adds a Bank and Cash menu with the bank statements and the cash registers.
* Adds an Account Tags menu to the accounting configuration.
* Adds a Payment Methods menu, read-only, for users in developer mode.
* Adds a Reconcile action on the journal items list, for accountants.
* Adds fiscal years and a wizard to change all the lock dates at once.
* Renames the accounting groups to Accountant, Advisor and Auditor.
* Adds the Anglo-Saxon Accounting option to the accounting settings, to record
  the cost of a good as an expense when it is invoiced to the customer.
* Keeps the In Payment status on invoices, so a registered payment does not mark
  the invoice paid before the payment is reconciled.


Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Installing this module installs the nine modules listed above, so make
sure they are all present in your addons folder before you start.


Upgrading from an earlier 14 release
====================================

1. Back up the database.
2. Replace all the Odoo Mates accounting modules with this release, not only
   this one.
3. Restart Odoo and update the apps list in developer mode.
4. Upgrade all the modules of the suite that are installed, together: Odoo
   upgrades a module and the ones depending on it, not the modules it depends
   on, so upgrading *Odoo 14 Accounting Community* alone is not enough. From the
   command line:
   ``-u accounting_pdf_reports,om_account_accountant,om_account_asset,om_account_bank_statement_import,om_account_budget,om_account_daily_reports,om_account_followup,om_credit_limit,om_print_journal_entry,om_recurring_payments``
   (or ``-u all``).

The data is kept: the upgrade only adds to it.


Configuration
=============

There is nothing to configure in this module itself.

1. Give your users the Accountant, Advisor or Auditor access rights.
2. Install a chart of accounts from Accounting > Configuration > Settings.
3. Configure the modules it installs from Accounting > Configuration: the fiscal
   years, the follow-up levels, the customer credit limit and the statement
   import file maps.


Usage
=====

Open the Accounting application. The menus of the installed modules are grouped
under Accounting, Reporting, Management and Configuration.


Frequently asked questions
==========================

**The invoice stays In Payment after I register a payment. Why?**

That is deliberate. An invoice is only marked Paid once the payment is
reconciled with the bank statement, which on Odoo 14 Community needs a
reconciliation tool. To skip that step and go straight to Paid,
see https://www.youtube.com/watch?v=eWxfy86Byog

**Do I need Odoo Enterprise?**

No. Everything here runs on Community Edition.

**Where are the reports?**

Under Accounting > Reporting. The PDF financial reports, the ledgers, the day,
bank and cash books, the tax report and the ageing reports are all there.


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
