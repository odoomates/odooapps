==========================
Indonesia - Accounting
==========================

What it does
============

Installs all the Indonesian accounting modules of Odoo Mates at once:

* Indonesia - SPT Masa PPN and Input VAT
* Indonesia - PPh Withholding and e-Bupot
* Indonesia - Financial Statements (SAK / SAK EP)
* Indonesia - Fiscal Depreciation (PMK 72/2023)
* Indonesia - Bank Statement Import

It has no code, menu or data of its own. Each module can also be installed
alone; see the documentation of each one.

Setup
=====

#. Install **Indonesia - Accounting** on a database with a company on the
   Indonesian chart of accounts (``l10n_id``).
#. Set the NPWP of the company (Tax ID).
#. Check the SPT Masa PPN Mapping of the taxes and the tax object codes of the
   PPh taxes.
#. Install **om_account_accountant** next to it for the complete Accounting
   app.

Bahasa Indonesia
================

Activate the Indonesian language in Settings > Translations > Languages: the
Indonesian translation of the modules loads.

Coming later
============

* Bilyet giro and cheque printing.
* Bank transfer files.
* Other attachments of the annual corporate income tax return.
