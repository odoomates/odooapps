=========================
 Bangladesh - Accounting
=========================


The starting point of the Bangladeshi accounting modules of Odoo Mates. Today it installs
the Bangladeshi localization of Odoo Community (``l10n_bd``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Bangladeshi modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Bangladesh.

What Odoo Community already covers
==================================

* Bangladeshi chart of accounts and taxes in ``l10n_bd``: VAT 15 %, zero-rated
  exports and exempt supplies, VAT deducted at source (VDS 15 %) and tax
  deducted at source (TDS 5 %) on the Community withholding module, a
  depreciation model.
* No VAT tax report, no Mushak 9.1 return, no Mushak registers (6.1, 6.2) or
  Mushak 6.3 invoice layout, no VDS certificates, no TDS returns, no
  Bangladeshi statement layouts, no bank formats.

Planned (not available yet)
===========================

* **om_l10n_bd_vat** - VAT Return (Mushak 9.1) (phase 1): Return records with
  the Mushak 9.1 lines (supplies, purchases, VDS, adjustments), period and due
  date, PDF and Excel for the online VAT system.
* **om_l10n_bd_mushak** - Mushak Registers and Invoices (phase 1): Purchase
  register (6.1), sales register (6.2), the Mushak 6.3 tax invoice with BIN,
  and Mushak 6.6 VDS certificates.
* **om_l10n_bd_reports** - IFRS Financial Statements (phase 1): Financial
  position, profit or loss, changes in equity and cash flows on the shared
  IFRS statements.
* **om_l10n_bd_tds** - Tax Deducted at Source (phase 2): Withholding sections
  of the Income Tax Act 2023 with their rates, challans, certificates and the
  withholding return.
* **om_l10n_bd_bank_statement** - Bank Statement Import (phase 2): Statements
  of BRAC Bank, Dutch-Bangla Bank, Eastern Bank, City Bank and Islami Bank.
* **om_l10n_bd_asset** - Tax Depreciation (phase 3): Income tax depreciation
  rates next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Bangladesh - Accounting** from the Apps menu (technical name ``om_l10n_bd``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: bn.

Credits
=======

Odoo Mates, odoomates@gmail.com
