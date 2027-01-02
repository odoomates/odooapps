===========================
 South Africa - Accounting
===========================


The starting point of the South African accounting modules of Odoo Mates. Today it installs
the South African localization of Odoo Community (``l10n_za``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The South African modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in South Africa.

What Odoo Community already covers
==================================

* South African chart of accounts and VAT 15 % taxes in ``l10n_za``, mapped to
  the fields of the VAT201.
* The VAT201 tax report (fields 1 to 20).
* No VAT201 return records, no reverse charge on imported services, no ACB
  payment files, no South African bank formats, no tax allowances or dividends
  tax.

Planned (not available yet)
===========================

* **om_l10n_za_reports** - Financial Statements (phase 1): Statement of
  financial position and of comprehensive income in an IFRS for SMEs layout.
* **om_l10n_za_vat** - VAT201 Return (phase 1): Return records per VAT
  category with due dates, field adjustments, imported services, checks.
* **om_l10n_za_bank_payment** - Bank Payment Files (ACB) (phase 1): ACB / bank
  CSV payment files from batch payments, with branch code checks.
* **om_l10n_za_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of Standard Bank, FNB, Absa, Nedbank and Capitec Business.
* **om_l10n_za_asset** - Tax Allowances (phase 2): Wear-and-tear (s11(e)),
  s12C and s13 allowances next to the book depreciation, recoupments.
* **om_l10n_za_dividends_tax** - Dividends Tax (phase 2): Dividend
  declarations, 20 % withholding with exemptions and the DTR01 / DTR02 data.
* **om_l10n_za_wht** - Non-resident Withholding (phase 3): Withholding on
  interest and royalties paid to non-residents, with treaty rates.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **South Africa - Accounting** from the Apps menu (technical name ``om_l10n_za``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
