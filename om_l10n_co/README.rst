=======================
 Colombia - Accounting
=======================


The starting point of the Colombian accounting modules of Odoo Mates. Today it installs
the Colombian localization of Odoo Community (``l10n_co``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Colombian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Colombia.

What Odoo Community already covers
==================================

* Colombian PUC chart of accounts and taxes (IVA, retenciones) in ``l10n_co``,
  DIAN identification types on partners; Point of Sale specifics
  (``l10n_co_pos``).
* DIAN e-invoicing needs an authorised provider: not in Community and not
  planned here.
* No información exógena, no withholding certificates, no NIIF statement
  layouts, no VAT return records, no Colombian bank formats.

Planned (not available yet)
===========================

* **om_l10n_co_exogena** - Información Exógena (phase 1): The DIAN formats
  1001, 1003, 1005, 1006, 1007, 1008 and 1009 from the books, XML files.
* **om_l10n_co_wht** - Withholding Certificates (phase 1): Retención en la
  fuente, ReteIVA and ReteICA certificates per supplier and period, data for
  Form 350.
* **om_l10n_co_reports** - NIIF Financial Statements (phase 1): Estado de
  situación financiera and Estado de resultados for NIIF Pymes, from the PUC.
* **om_l10n_co_vat** - VAT Return (Form 300) (phase 2): Bimonthly or
  four-monthly return records with the Form 300 lines and checks.
* **om_l10n_co_bank_statement** - Bank Statement Import (phase 2): Statements
  of Bancolombia, Davivienda, BBVA and Banco de Bogotá.
* **om_l10n_co_ica** - ICA Returns (phase 3): Municipal industry and commerce
  tax (ICA) per municipality.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Colombia - Accounting** from the Apps menu (technical name ``om_l10n_co``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: es.

Credits
=======

Odoo Mates, odoomates@gmail.com
