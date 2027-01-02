====================
 Egypt - Accounting
====================


The starting point of the Egyptian accounting modules of Odoo Mates. Today it installs
the Egyptian localization of Odoo Community (``l10n_eg``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Egyptian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Egypt.

What Odoo Community already covers
==================================

* Egyptian chart of accounts, VAT 14 % and the 1 %, 3 % and 5 % withholding
  taxes in ``l10n_eg``, with the VAT Return and the Withholding reports (on
  ``l10n_account_withholding_tax``).
* ETA e-invoicing (``l10n_eg_edi_eta``) and e-receipts for the Point of Sale
  (``l10n_eg_edi_pos``).
* No VAT return records, no quarterly withholding listing (Form 41), no EAS
  statement layouts, no Egyptian bank formats.

Planned (not available yet)
===========================

* **om_l10n_eg_vat** - VAT Return (Form 10) (phase 1): Monthly VAT return
  records on the Community report: adjustments, credit carried forward,
  checks, PDF and Excel.
* **om_l10n_eg_wht** - Withholding Listing (Form 41) (phase 1): Quarterly
  listing of the tax withheld from suppliers per rate, with the file for the
  ETA portal.
* **om_l10n_eg_reports** - EAS Financial Statements (phase 1): Financial
  position, income, changes in equity and cash flows per the Egyptian
  Accounting Standards, Arabic labels.
* **om_l10n_eg_bank_statement** - Bank Statement Import (phase 2): Statements
  of NBE, Banque Misr, CIB, QNB Egypt (formerly QNB Alahli) and Banque du
  Caire.
* **om_l10n_eg_asset** - Tax Depreciation (phase 3): Tax depreciation per the
  Income Tax Law next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Egypt - Accounting** from the Apps menu (technical name ``om_l10n_eg``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: ar.

Credits
=======

Odoo Mates, odoomates@gmail.com
