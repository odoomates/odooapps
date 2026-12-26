======================
 Vietnam - Accounting
======================


The starting point of the Vietnamese accounting modules of Odoo Mates. Today it installs
the Vietnamese localization of Odoo Community (``l10n_vn``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Vietnamese modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Vietnam.

What Odoo Community already covers
==================================

* Vietnamese chart of accounts and taxes with the VAT return report (Form
  01/GTGT) in ``l10n_vn``, VietQR codes on invoices.
* E-invoicing through Viettel S-Invoice (``l10n_vn_edi_viettel``), also for
  the Point of Sale and stock.
* No VAT return records, no financial statements in the Ministry of Finance
  forms, no accounting books, no CIT working papers, no Vietnamese bank
  formats.

Planned (not available yet)
===========================

* **om_l10n_vn_vat** - VAT Return (01/GTGT) (phase 1): Monthly or quarterly
  return records on the Community report, input VAT carried forward, checks,
  XML for the tax portal.
* **om_l10n_vn_reports** - Financial Statements (phase 1): B01-DN balance
  sheet, B02-DN income statement, B03-DN cash flows and the main B09-DN notes.
* **om_l10n_vn_books** - Accounting Books (phase 1): General journal, general
  ledger, cash and bank books in the official forms.
* **om_l10n_vn_cit** - Corporate Income Tax (phase 2): Quarterly provisional
  CIT and the annual finalization working paper (03/TNDN).
* **om_l10n_vn_bank_statement** - Bank Statement Import (phase 2): Statements
  of Vietcombank, BIDV, VietinBank, Techcombank and MB.
* **om_l10n_vn_asset** - Fixed Asset Depreciation Frames (phase 3): Ministry
  of Finance depreciation frames next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Vietnam - Accounting** from the Apps menu (technical name ``om_l10n_vn``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: vi.

Credits
=======

Odoo Mates, odoomates@gmail.com
