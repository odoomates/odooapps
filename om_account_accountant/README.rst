============================
Odoo 13 Accounting Community
============================

Odoo 13 Community Edition ships Invoicing, not Accounting. This module turns it
into a full accounting application: it installs the three Odoo Mates
accounting modules in one click and adds the menus, groups and settings that make
them work as one system rather than three separate apps.


Requirements
============

* Odoo 13.0 Community Edition.
* No external Python library and no paid Odoo Enterprise module.


What it installs
================

Reports and analysis
--------------------

* ``accounting_pdf_reports`` — Balance Sheet, Profit and Loss, General
  Ledger, Partner Ledger, Trial Balance, Aged Partner Balance, Journal Audit and
  Tax Report.

Management
----------

* ``om_account_asset`` — asset categories, asset registers, depreciation boards
  and the assets analysis.
* ``om_account_budget`` — budgets and budgetary positions.

Fiscal years and the lock dates come with this module itself.

Odoo 13 Community has no bank reconciliation screen, and this release does not
add one on 13: the bank statements are reconciled with a tool of your choice.


Companion module, installed separately
--------------------------------------

This module is not a dependency of this one, so installing it does not install
it. It is a paid module of Odoo Mates on the Odoo Apps store; add it to your
addons folder and install it from the Apps menu.

* ``om_dynamic_reports`` — Dynamic Accounting Reports - PDF, Excel: the
  accounting reports on screen with their filters, a click on a figure opens
  its journal items, and every report prints in PDF or exports to Excel.
  https://apps.odoo.com/apps/modules/13.0/om_dynamic_reports/

What this module adds on top
============================

* Renames the Invoicing application to Accounting, with the menus of the
  installed apps arranged under Accounting, Reporting, Management and
  Configuration.
* Adds a Bank and Cash menu with the bank statements and the cash registers.
* Adds an Account Tags menu to the accounting configuration.
* Adds a Payment Methods menu, read-only, for users in developer mode.
* Adds the fiscal years and a wizard to change all the lock dates at once.
* Renames the accounting groups to Accountant and Advisor.
* Adds the Anglo-Saxon Accounting option to the accounting settings, to record
  the cost of a good as an expense when it is invoiced to the customer.


Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Installing this module installs the three modules listed above, so make
sure they are all present in your addons folder before you start.


Upgrading from an earlier 13 release
====================================

1. Back up the database.
2. Replace all the Odoo Mates accounting modules with this release, not only
   this one.
3. Restart Odoo and update the apps list in developer mode.
4. Upgrade all the modules of the suite that are installed, together: Odoo
   upgrades a module and the ones depending on it, not the modules it depends
   on, so upgrading *Odoo 13 Accounting Community* alone is not enough. From the
   command line:
   ``-u accounting_pdf_reports,om_account_accountant,om_account_asset,om_account_budget``
   (or ``-u all``).

The data is kept: the upgrade only adds to it.


Configuration
=============

There is nothing to configure in this module itself.

1. Give your users the Accountant or Advisor access rights.
2. Install a chart of accounts from Accounting > Configuration > Settings.
3. Set the fiscal years and the lock dates from Accounting > Configuration.


Usage
=====

Open the Accounting application. The menus of the installed modules are grouped
under Accounting, Reporting, Management and Configuration.


Frequently asked questions
==========================

**Do I need Odoo Enterprise?**

No. Everything here runs on Community Edition.

**Where are the reports?**

Under Accounting > Reporting. The PDF financial reports, the ledgers, the tax
report and the ageing reports are all there.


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
