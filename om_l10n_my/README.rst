=======================
 Malaysia - Accounting
=======================


The starting point of the Malaysian accounting modules of Odoo Mates. Today it installs
the Malaysian localization of Odoo Community (``l10n_my``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Malaysian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Malaysia.

What Odoo Community already covers
==================================

* Malaysian chart of accounts and SST taxes (sales tax 5 % / 10 %, service tax
  6 % / 8 %, imported services) in ``l10n_my``, with the SST-02 and SST-02A
  tax reports.
* MyInvois e-invoicing in ``l10n_my_edi`` (TIN, identification type, MSIC
  code, tax type, consolidated and self-billed invoices) and the PINT MY
  format in ``l10n_my_ubl_pint``; consolidated POS e-invoices.
* No withholding taxes, no SST return records, no Malaysian statement layouts,
  no bank formats.

Planned (not available yet)
===========================

* **om_l10n_my_sst** - SST-02 / SST-02A Return (phase 1): Return records per
  SST registration: two-month periods, due date, Part B1 by tariff code, late
  penalty, PDF and Excel; figures read from the Community SST-02 report.
* **om_l10n_my_wht** - Withholding Tax (phase 1): Sections 107A, 109, 109B,
  109F and 107D with treaty rates, remittance registers per CP37 form, CP58
  statements for agents and dealers.
* **om_l10n_my_reports** - MFRS / MPERS Statements (phase 2): Financial
  position, profit or loss, changes in equity and cash flows on the shared
  IFRS statements, Malaysian labels.
* **om_l10n_my_asset** - Capital Allowances (Schedule 3) (phase 2): Initial
  and annual allowances next to the book depreciation, small value assets,
  balancing allowance or charge, deferred tax.
* **om_l10n_my_bank_statement** - Bank Statement Import (phase 2): Statements
  of Maybank, CIMB, Public Bank, RHB and Hong Leong on the shared bank table
  reader.
* **om_l10n_my_bank_payment** - Bulk Payment Files (phase 2): RHB Reflex
  BulkPay and Maybank2u Biz bulk files from batch payments, with checks before
  export.
* **om_l10n_my_check_printing** - Cheque Printing (phase 3): Malaysian cheque
  layouts with the amount in words in Ringgit, after calibration on real
  cheque leaves.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Malaysia - Accounting** from the Apps menu (technical name ``om_l10n_my``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: ms.

Credits
=======

Odoo Mates, odoomates@gmail.com
