=======================
 Portugal - Accounting
=======================


The starting point of the Portuguese accounting modules of Odoo Mates. Today it installs
the Portuguese localization of Odoo Community (``l10n_pt``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Portuguese modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Portugal.

What Odoo Community already covers
==================================

* Portuguese SNC chart of accounts with the SAF-T taxonomy code on accounts,
  taxes and the tax report in ``l10n_pt``; UBL e-invoicing
  (``account_edi_ubl_cii``).
* Certified invoicing (AT software certification, ATCUD) needs a certified
  program: not in Community and not planned here.
* No SAF-T accounting file, no VAT return records, no SNC statements, no
  withholding registers, no Portuguese bank formats.

Planned (not available yet)
===========================

* **om_l10n_pt_saft** - SAF-T (PT) Accounting File (phase 1): The accounting
  SAF-T (PT) XML for the annual IES and for audits, with the taxonomy codes.
* **om_l10n_pt_vat** - Periodic VAT Return (phase 1): Monthly or quarterly
  return records on the Community report, with the annex lines and checks.
* **om_l10n_pt_reports** - SNC Financial Statements (phase 1): Balanço and
  Demonstração dos resultados por naturezas, normal, small and micro models.
* **om_l10n_pt_wht** - Withholding (Modelo 10) (phase 2): Withholding on
  professional income and rents, monthly guide amounts and the annual Modelo
  10.
* **om_l10n_pt_bank_statement** - Bank Statement Import (phase 2): Statements
  of CGD, Millennium BCP, Novo Banco, Santander and BPI.
* **om_l10n_pt_asset** - Tax Depreciation (phase 3): Maximum tax rates of the
  Decreto Regulamentar 25/2009 next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Portugal - Accounting** from the Apps menu (technical name ``om_l10n_pt``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: pt.

Credits
=======

Odoo Mates, odoomates@gmail.com
