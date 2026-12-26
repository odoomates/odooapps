====================
 Italy - Accounting
====================


The starting point of the Italian accounting modules of Odoo Mates. Today it installs
the Italian localization of Odoo Community (``l10n_it``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Italian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Italy.

What Odoo Community already covers
==================================

* Italian chart of accounts and taxes in ``l10n_it``, with the monthly and
  annual VAT reports (VE, VF, VH, VJ, VL, VA sections) and the withholding
  report.
* FatturaPA e-invoicing through the SdI (``l10n_it_edi``), declarations of
  intent (``l10n_it_edi_doi``), delivery notes DDT (``l10n_it_stock_ddt``).
* No VAT settlement records, no LIPE file, no Bilancio CEE layout, no CU / 770
  data, no RiBa or CBI files.

Planned (not available yet)
===========================

* **om_l10n_it_vat** - VAT Settlement and LIPE (phase 1): Monthly or quarterly
  VAT settlements (liquidazione IVA) with credit carried forward, F24 amount
  and the LIPE XML file.
* **om_l10n_it_reports** - Bilancio CEE (phase 1): Stato patrimoniale and
  Conto economico in the articles 2424 and 2425 layout, ordinary, abbreviated
  and micro formats.
* **om_l10n_it_riba** - RiBa and CBI Files (phase 1): RiBa collection files
  and CBI SEPA payment files from batch payments.
* **om_l10n_it_wht** - Withholding Certificates (CU) (phase 2): Withholding on
  professionals per payment, F24 codes, CU certificates and 770 data.
* **om_l10n_it_bank_statement** - Bank Statement Import (phase 2): CBI CSV /
  RH statement files of Italian banks.
* **om_l10n_it_registers** - VAT Registers (phase 2): Sales, purchase and
  corrispettivi VAT registers (registri IVA) with page numbering.
* **om_l10n_it_asset** - Fiscal Depreciation (phase 3): Ministerial
  depreciation coefficients and the half-rate first year next to the book
  depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Italy - Accounting** from the Apps menu (technical name ``om_l10n_it``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: it.

Credits
=======

Odoo Mates, odoomates@gmail.com
