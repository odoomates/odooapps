=======================
Pakistan - Accounting
=======================

One module that installs all the Pakistani accounting modules of Odoo Mates
on top of the Pakistani localization of Odoo Community (``l10n_pk``). Install
it to get everything at once, or install only the modules you need: each of
them works on its own. This module has no code of its own.

Included modules
================

* **om_l10n_pk_sales_tax** - Pakistan - Sales Tax Return (FBR): the monthly
  return from the books (output tax by rate, further and extra tax, input tax
  with the 90% limit of section 8B, sales tax withheld, balance carried
  forward), due dates on the 15th and 18th, checks, Excel and PDF, the
  Eleventh Schedule withholding taxes.
* **om_l10n_pk_wht** - Pakistan - Income Tax Withholding: the sections of the
  FBR rate card with their ATL and non-ATL rates, the ATL status and its
  import, exemption certificates, the CPR register, the quarterly section 165
  statement and the certificates of deduction.
* **om_l10n_pk_reports** - Pakistan - IFRS Financial Statements: the IFRS
  statements with the Pakistani chart mapped and the Pakistani labels.
* **om_l10n_pk_asset** - Pakistan - Tax Depreciation (Third Schedule): the tax
  register asset by asset, allowances, disposals and deferred tax.
* **om_l10n_pk_bank_statement** - Pakistan - Bank Statement Import: the Excel
  and CSV statements of HBL, UBL, MCB, Meezan, Allied Bank, Bank Alfalah and
  other Pakistani banks.

They are built on the shared modules of the suite: Tax Returns
(``om_account_tax_return``), IFRS Financial Statements
(``om_account_ifrs``), Assets (``om_account_asset``) and the bank table reader
of the Bank Statement Import.

Coming later
============

* The Annex-A and Annex-C files of the sales tax return, once the FBR
  publishes the templates of SRO 2271(I)/2026.
* The provincial sales tax on services (PRA, SRB, KPRA, BRA), once the rates
  and returns are confirmed from the authorities.
* Bank payment files and cheque printing.

Installation
============

Install **Pakistan - Accounting** from the Apps menu. It adds no menu: the
menus are those of the modules above.

Urdu
====

The modules ship an Urdu translation. Odoo has no Urdu language by default:
in developer mode, add it in Settings > Translations > Languages (name
"Urdu / اردو", locale code ``ur_PK``, ISO code ``ur``, right-to-left), then
load it with Settings > Translations > Languages > Activate/Update.

Credits
=======

Odoo Mates, odoomates@gmail.com
