======================
 Austria - Accounting
======================


The starting point of the Austrian accounting modules of Odoo Mates. Today it installs
the Austrian localization of Odoo Community (``l10n_at``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Austrian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Austria.

What Odoo Community already covers
==================================

* Austrian chart of accounts, taxes and the VAT report (U30 codes) in
  ``l10n_at``, DIN 5008 layouts, UBL e-invoicing (``account_edi_ubl_cii``).
* No UVA return records or FinanzOnline file, no recapitulative statement
  (ZM), no statements in the UGB layout, no Austrian bank statement profiles.

Planned (not available yet)
===========================

* **om_l10n_at_uva** - VAT Advance Return (UVA) (phase 1): Monthly or
  quarterly UVA records on the Community report, with the XML file for
  FinanzOnline.
* **om_l10n_at_zm** - Recapitulative Statement (ZM) (phase 1): Intra-community
  supplies and services per customer VAT number, XML for FinanzOnline.
* **om_l10n_at_reports** - Bilanz and GuV (UGB) (phase 1): Balance sheet and
  income statement in the layout of sections 224 and 231 UGB.
* **om_l10n_at_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of Erste Bank, Raiffeisen, Bank Austria and BAWAG.
* **om_l10n_at_asset** - Tax Depreciation (AfA) (phase 3): Half-year rule,
  declining-balance option and low-value assets next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Austria - Accounting** from the Apps menu (technical name ``om_l10n_at``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: de.

Credits
=======

Odoo Mates, odoomates@gmail.com
