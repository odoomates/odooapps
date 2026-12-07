==================
 USA - Accounting
==================


The starting point of the US accounting modules of Odoo Mates. Today it installs
the US localization of Odoo Community (``l10n_us_account``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The US modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in USA.

What Odoo Community already covers
==================================

* US states, ZIP codes and the address format in ``l10n_us``.
* The US chart of accounts, tax template, fiscal positions and depreciation
  models in ``l10n_us_account``; cheque numbering in
  ``account_check_printing``.
* No 1099 reporting, no sales tax returns by jurisdiction, no NACHA ACH files,
  no BAI2 statements, no positive pay, no MACRS.

Planned (not available yet)
===========================

* **om_l10n_us_reports** - Financial Statements and Tax Lines (phase 1):
  Balance sheet and income statement in a US layout, with tax return line
  mapping (1120, 1120-S, 1065, Schedule C).
* **om_l10n_us_1099** - 1099-NEC and 1099-MISC (phase 1): 1099 vendors and
  boxes, payments by box with the yearly threshold, PDF copies and an IRIS CSV
  export.
* **om_l10n_us_sales_tax** - Sales Tax Returns (phase 1): Sales tax collected
  by state and jurisdiction per period, exempt sales and certificates, return
  worksheets. No paid tax provider.
* **om_l10n_us_ach** - NACHA ACH Payment Files (phase 1): NACHA files (CCD /
  PPD) from batch payments, with routing number checks.
* **om_account_bank_statement_import_bai2** - Bank Statement Import - BAI2
  (phase 2): BAI2 statement files of US banks.
* **om_l10n_us_positive_pay** - Positive Pay Files (phase 2): Positive pay
  files of the cheques issued, in the formats of the main banks.
* **om_l10n_us_asset** - MACRS Tax Depreciation (phase 3): MACRS tax book next
  to the book depreciation, section 179 and bonus depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **USA - Accounting** from the Apps menu (technical name ``om_l10n_us``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
