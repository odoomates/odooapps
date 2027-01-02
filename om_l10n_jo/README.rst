=====================
 Jordan - Accounting
=====================


The starting point of the Jordanian accounting modules of Odoo Mates. Today it installs
the Jordanian localization of Odoo Community (``l10n_jo``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Jordanian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Jordan.

What Odoo Community already covers
==================================

* Jordanian chart of accounts, general sales tax (16 %, 10 %, 4 %, zero and
  exempt), fiscal positions and the GST return report in ``l10n_jo``.
* JoFotara e-invoicing in ``l10n_jo_edi``, also for the Point of Sale
  (``l10n_jo_edi_pos``).
* No GST return records, no Jordanian statement layouts, no income tax
  withholding, no Jordanian bank formats or cheque layouts.

Planned (not available yet)
===========================

* **om_l10n_jo_gst** - GST Return (phase 1): Return records for the two-month
  periods on the Community report, credit carried forward, due dates, checks
  and PDF.
* **om_l10n_jo_reports** - IFRS Financial Statements (phase 1): Financial
  position, profit or loss, changes in equity and cash flows on the shared
  IFRS statements, Arabic labels.
* **om_l10n_jo_wht** - Income Tax Withholding (phase 2): Withholding on
  payments to residents and non-residents, monthly remittance registers and
  certificates.
* **om_l10n_jo_bank_statement** - Bank Statement Import (phase 2): Statements
  of Arab Bank, Housing Bank, Jordan Islamic Bank, Bank of Jordan and Cairo
  Amman Bank.
* **om_l10n_jo_check_printing** - Cheque Printing (phase 3): Jordanian cheque
  layouts with the amount in words in Arabic, in dinars and fils.
* **om_l10n_jo_asset** - Tax Depreciation (phase 3): Income tax depreciation
  rates next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Jordan - Accounting** from the Apps menu (technical name ``om_l10n_jo``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: ar.

Credits
=======

Odoo Mates, odoomates@gmail.com
