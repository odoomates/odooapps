======================
 Morocco - Accounting
======================


The starting point of the Moroccan accounting modules of Odoo Mates. Today it installs
the Moroccan localization of Odoo Community (``l10n_ma``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Moroccan modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Morocco.

What Odoo Community already covers
==================================

* Moroccan chart of accounts (CGNC) and VAT taxes (20 %, 14 %, 10 %, 7 %) with
  the VAT report in ``l10n_ma``; the 2024-2026 VAT reform leaves only the 20 %
  and 10 % rates.
* Company details on the invoice layout.
* No VAT return records, no deductions statement (relevé des déductions) file,
  no CGNC statements or liasse fiscale, no withholding, no Moroccan bank
  formats.

Planned (not available yet)
===========================

* **om_l10n_ma_vat** - VAT Return and Deductions Statement (phase 1): Monthly
  or quarterly VAT return records on the Community report, prorata, and the
  relevé des déductions file for the DGI portal.
* **om_l10n_ma_reports** - CGNC Financial Statements (phase 1): Bilan, CPC,
  ESG, tableau de financement and the first tables of the ETIC, normal and
  simplified models.
* **om_l10n_ma_liasse** - Liasse Fiscale (phase 2): The tables of the liasse
  fiscale filled from the statements, with the EDI file of the DGI.
* **om_l10n_ma_wht** - Withholding Taxes (phase 2): Withholding on fees paid
  to non-residents and VAT withholding, registers and certificates.
* **om_l10n_ma_bank_statement** - Bank Statement Import (phase 2): Statements
  of Attijariwafa bank, BCP, Bank of Africa, CIH and Société Générale Maroc.
* **om_l10n_ma_check_printing** - Cheques and Bills of Exchange (phase 3):
  Moroccan cheque and LCN layouts with the amount in words in dirhams.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Morocco - Accounting** from the Apps menu (technical name ``om_l10n_ma``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: fr, ar.

Credits
=======

Odoo Mates, odoomates@gmail.com
