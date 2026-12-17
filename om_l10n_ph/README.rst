==========================
 Philippines - Accounting
==========================


The starting point of the Philippine accounting modules of Odoo Mates. Today it installs
the Philippine localization of Odoo Community (``l10n_ph``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Philippine modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Philippines.

What Odoo Community already covers
==================================

* Philippine chart of accounts, VAT, percentage tax and withholding taxes in
  ``l10n_ph`` (on ``l10n_account_withholding_tax``), with the 2550Q and 2551Q
  reports.
* TIN and branch code, first / middle / last name of partners, CAS invoice
  layout and the disbursement voucher.
* No BIR 2307 certificates, no SAWT / QAP / SLSP files, no PFRS statement
  layouts, no books of accounts print, no Philippine bank formats.

Planned (not available yet)
===========================

* **om_l10n_ph_bir2307** - BIR 2307, SAWT and QAP (phase 1): Certificates of
  creditable tax withheld per supplier and quarter, and the QAP and SAWT DAT
  files.
* **om_l10n_ph_slsp** - Summary List of Sales and Purchases (phase 1): The
  SLSP DAT files for the quarterly VAT return.
* **om_l10n_ph_reports** - PFRS Financial Statements (phase 1): The four
  statements on the shared IFRS module, PFRS for SMEs labels.
* **om_l10n_ph_wht** - Withholding Returns (phase 2): Monthly 0619-E and
  quarterly 1601-EQ registers from the withholding taxes.
* **om_l10n_ph_books** - Books of Accounts (phase 2): General journal, general
  ledger, sales and purchase journals and cash books for loose-leaf or CAS
  filing.
* **om_l10n_ph_bank_statement** - Bank Statement Import (phase 2): Statements
  of BDO, BPI, Metrobank, Landbank and UnionBank.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Philippines - Accounting** from the Apps menu (technical name ``om_l10n_ph``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
