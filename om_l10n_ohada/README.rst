====================
 OHADA - Accounting
====================


The starting point of the OHADA accounting modules of Odoo Mates. Today it installs
the OHADA localization of Odoo Community (``l10n_syscohada``) together with Odoo Mates
Accounting (``om_account_accountant``) and the SYSCOHADA financial statements
(``om_l10n_ohada_reports``, beta). It has no code, menu or data of its own.

This module is in beta. The other OHADA modules listed below are **planned and
not available yet**: they will be added to this module one by one, in the order
asked for most by companies in the 17 OHADA countries.

What Odoo Community already covers
==================================

* The revised SYSCOHADA chart of accounts and the SYSCEBNL chart for
  non-profit entities in ``l10n_syscohada``.
* One module per member country (Benin, Burkina Faso, Cameroon, Central
  African Republic, Comoros, Congo, Côte d'Ivoire, Gabon, Guinea,
  Guinea-Bissau, Equatorial Guinea, Mali, Niger, DR Congo, Senegal, Chad,
  Togo) with its taxes, fiscal positions and a VAT report.
* XOF and XAF currencies. No SYSCOHADA statements, no VAT return records, no
  income-tax withholding, no bank formats.

Available (beta)
================

* **om_l10n_ohada_reports** - SYSCOHADA Financial Statements: Bilan, Compte de
  résultat with the intermediate balances, cash flow statement (TFT) and a
  first set of notes (fixed assets, receivables and payables by maturity,
  items outside ordinary activities), normal system, year N and N-1, PDF and
  Excel. The minimal cash system (SMT) comes next.

Planned (not available yet)
===========================

* **om_l10n_ohada_vat** - VAT Return (phase 1): Return records on the VAT
  report of each member country: periods, adjustments, credit carried forward,
  checks, PDF and Excel.
* **om_l10n_ohada_wht** - Withholding Taxes (phase 2): Withholding sections
  with presets for Côte d'Ivoire, Senegal and Cameroon, registers and
  certificates.
* **om_l10n_ohada_bank_statement** - Bank Statement Import (phase 2):
  Statements of the banks of both zones, UEMOA and CEMAC RIB recognition.
* **om_l10n_ohada_check_printing** - Cheque Printing (phase 3): Cheque layouts
  with the amount in words in francs CFA.
* **om_l10n_ohada_dsf** - DSF Workbook (phase 3): The tables of the
  Déclaration Statistique et Fiscale filled from the statements, country by
  country.
* **om_l10n_ohada_asset** - Tax Depreciation (phase 3): Excess tax
  depreciation (amortissements dérogatoires) next to the book depreciation.
* **om_l10n_ohada_syscebnl** - SYSCEBNL Statements (phase 3): Statements for
  non-profit entities on the SYSCEBNL chart.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **OHADA - Accounting** from the Apps menu (technical name ``om_l10n_ohada``). It adds no
menu of its own: the statements are in Accounting > Reporting > OHADA, the other
menus are those of the Community localization and of Odoo Mates Accounting.

Translations
============

The module ships translations in: fr.

Credits
=======

Odoo Mates, odoomates@gmail.com
