====================
 Japan - Accounting
====================


The starting point of the Japanese accounting modules of Odoo Mates. Today it installs
the Japanese localization of Odoo Community (``l10n_jp``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Japanese modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Japan.

What Odoo Community already covers
==================================

* Japanese chart of accounts and consumption taxes (10 % standard, 8 %
  reduced, purchases from non-qualified issuers with the 80 % / 50 %
  transitional credit) and the 10.21 % withholding tax in ``l10n_jp``, with
  the consumption tax return reports (accumulation and deduction methods with
  their schedules).
* The Peppol PINT JP e-invoice format in ``l10n_jp_ubl_pint``.
* No return records or interim returns, no check of qualified invoice
  registration numbers, no Japanese GAAP statement layouts, no withholding
  registers or payment records, no Japanese tax depreciation, no Zengin bank
  files.

Planned (not available yet)
===========================

* **om_l10n_jp_consumption_tax** - Consumption Tax Return (phase 1): Final and
  interim return records read from the Community reports, general and
  simplified methods, due dates, PDF and Excel working papers.
* **om_l10n_jp_invoice** - Qualified Invoices (phase 1): Registration number
  (T + 13 digits) on the company and partners with a check, invoice layout
  with the tax per rate and the reduced-rate marks.
* **om_l10n_jp_reports** - Japanese GAAP Statements (phase 1): Balance sheet,
  profit and loss and statement of changes in net assets in the Companies Act
  layout.
* **om_l10n_jp_withholding** - Withholding Tax (phase 2): Withholding on fees
  (10.21 %, 20.42 % above JPY 1 million per payment), registers, payment due
  dates and the annual payment records.
* **om_l10n_jp_bank_statement** - Bank Statement Import (phase 2):
  Zengin-format and CSV statements of MUFG, SMBC, Mizuho, Resona and Japan
  Post Bank.
* **om_l10n_jp_zengin** - Zengin Transfer Files (phase 2): Bulk transfer files
  in the Zengin format from batch payments, only with a public layout.
* **om_l10n_jp_asset** - Japanese Tax Depreciation (phase 3): Statutory useful
  lives, 200 % declining balance with the guarantee rate, and the depreciable
  assets return for the fixed asset tax.
* **om_l10n_jp_ebook** - Electronic Bookkeeping Records (phase 3): Search by
  date, amount and counterparty for electronic transaction records, as the
  Electronic Books Maintenance Act asks.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Japan - Accounting** from the Apps menu (technical name ``om_l10n_jp``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: ja.

Credits
=======

Odoo Mates, odoomates@gmail.com
