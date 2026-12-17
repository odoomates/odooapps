====================
 Spain - Accounting
====================


The starting point of the Spanish accounting modules of Odoo Mates. Today it installs
the Spanish localization of Odoo Community (``l10n_es``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Spanish modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Spain.

What Odoo Community already covers
==================================

* Spanish charts of accounts (PGCE 2008: full, PYMEs, associations,
  cooperatives) and taxes in ``l10n_es``, with the tax reports Modelo 303,
  390, 111, 115, 130 and 420 (Canary Islands).
* E-invoicing and reporting in Community: SII (``l10n_es_edi_sii``), TicketBAI
  (``l10n_es_edi_tbai``), Facturae (``l10n_es_edi_facturae``) and Veri*factu
  (``l10n_es_edi_verifactu``).
* No Modelo 347 / 349 / 190 / 180, no annual accounts in the PGC layout, no
  Norma 43 statements, no SEPA Spanish specifics beyond the generic SEPA
  module.

Planned (not available yet)
===========================

* **om_l10n_es_mod347** - Modelo 347 (phase 1): Annual declaration of
  operations with third parties above EUR 3,005.06, by quarter, with the BOE
  file.
* **om_l10n_es_mod349** - Modelo 349 (phase 1): Intra-community operations per
  customer and supplier VAT number, with corrections and the BOE file.
* **om_l10n_es_reports** - Cuentas Anuales (PGC) (phase 1): Balance, Cuenta de
  pérdidas y ganancias and Estado de cambios en el patrimonio neto, normal,
  abreviado and PYMEs models.
* **om_l10n_es_wht** - Modelo 190 and 180 (phase 2): Annual summaries of IRPF
  withholdings on professionals and rents, from the 111 and 115 taxes.
* **om_l10n_es_bank_statement** - Norma 43 Statements (phase 2): Import of the
  AEB / CSB Norma 43 statement files of Spanish banks.
* **om_l10n_es_mod303_file** - Modelo 303 / 390 Files (phase 2): Return
  records on the Community reports and the BOE files for the AEAT
  pre-declaration service.
* **om_l10n_es_asset** - Tax Depreciation Tables (phase 3): Official
  depreciation coefficients and accelerated depreciation next to the book
  depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Spain - Accounting** from the Apps menu (technical name ``om_l10n_es``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: es.

Credits
=======

Odoo Mates, odoomates@gmail.com
