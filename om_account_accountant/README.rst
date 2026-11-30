============================
Odoo 12 Accounting Community
============================

Odoo 12 Community Edition ships Invoicing, not Accounting. This module turns it
into a full accounting application: it installs the three Odoo Mates
accounting modules in one click and adds the menus and settings that make
them work as one system rather than three separate apps.


Requirements
============

* Odoo 12.0 Community Edition.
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

The fiscal year end and the lock dates come with this module itself.

Odoo 12 Community has no bank reconciliation screen, and this release does not
add one on 12: the bank statements are reconciled with a tool of your choice.


Companion module, installed separately
--------------------------------------

This module is not a dependency of this one, so installing it does not install
it. It is a paid module of Odoo Mates on the Odoo Apps store; add it to your
addons folder and install it from the Apps menu.

* ``om_dynamic_reports`` — Dynamic Accounting Reports - PDF, Excel: the
  accounting reports on screen with their filters, a click on a figure opens
  its journal items, and every report prints in PDF or exports to Excel.
  https://apps.odoo.com/apps/modules/12.0/om_dynamic_reports/

What this module adds on top
============================

* Renames the Invoicing application to Accounting.
* Adds the fiscal year end and the lock dates to the accounting settings.
* Adds a wizard to change both lock dates at once.


Installation
============

To install this module, you need to:

Download the module and add it to your Odoo addons folder. Afterward, log on to
your Odoo server and go to the Apps menu. Trigger the debug mode and update the
list by clicking on the "Update Apps List" link. Now install the module by
clicking on the install button.

Installing this module installs the three modules listed above, so make
sure they are all present in your addons folder before you start.


Upgrading from an earlier 12 release
====================================

1. Back up the database.
2. Replace all the Odoo Mates accounting modules with this release, not only
   this one.
3. Restart Odoo and update the apps list in developer mode.
4. Upgrade all the modules of the suite that are installed, together: Odoo
   upgrades a module and the ones depending on it, not the modules it depends
   on, so upgrading *Odoo 12 Accounting Community* alone is not enough. From the
   command line:
   ``-u accounting_pdf_reports,om_account_accountant,om_account_asset,om_account_budget``
   (or ``-u all``).

The data is kept: the upgrade only adds to it.


Configuration
=============

There is nothing to configure in this module itself.

1. Install a chart of accounts from Accounting > Configuration > Settings.
2. Set the fiscal year end and the lock dates in the same settings.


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
