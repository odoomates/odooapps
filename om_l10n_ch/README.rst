==========================
 Switzerland - Accounting
==========================


The starting point of the Swiss accounting modules of Odoo Mates. Today it installs
the Swiss localization of Odoo Community (``l10n_ch``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Swiss modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Switzerland.

What Odoo Community already covers
==================================

* Swiss SME chart of accounts (KMU / PME 2015), VAT taxes and the VAT report
  in ``l10n_ch``.
* QR-bill on invoices with the QR reference, Swiss bank and DIN 5008 layouts.
* No VAT return records (effective or net tax rate method), no eCH-0217 file,
  no statements in the Code of Obligations layout, no Swiss specifics for
  payment files and camt statements.

Planned (not available yet)
===========================

* **om_l10n_ch_vat** - VAT Return and eCH-0217 (phase 1): Quarterly,
  half-yearly or annual return records, effective and net tax rate methods,
  corrections, and the eCH-0217 XML for the ESTV ePortal.
* **om_l10n_ch_reports** - Financial Statements (CO) (phase 1): Balance sheet
  and income statement in the minimum layout of articles 959a and 959b CO.
* **om_l10n_ch_payment** - Swiss Payment Files (phase 2): pain.001 files to
  the Swiss Payment Standards, including QR-bill payments with the QR
  reference.
* **om_l10n_ch_bank_statement** - camt.053 / camt.054 Statements (phase 2):
  Swiss camt statements and notifications, with matching on the QR reference.
* **om_l10n_ch_asset** - Tax Depreciation (phase 3): The ESTV depreciation
  rates next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Switzerland - Accounting** from the Apps menu (technical name ``om_l10n_ch``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: de, fr, it.

Credits
=======

Odoo Mates, odoomates@gmail.com
