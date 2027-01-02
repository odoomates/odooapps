========================
 Hong Kong - Accounting
========================


The starting point of the Hong Kong accounting modules of Odoo Mates. Today it installs
the Hong Kong localization of Odoo Community (``l10n_hk``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Hong Kong modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Hong Kong.

What Odoo Community already covers
==================================

* Hong Kong chart of accounts and a depreciation model in ``l10n_hk`` (Hong
  Kong has no VAT or GST, so there are no sales taxes).
* FPS QR codes on invoices (FPS ID, mobile number or email) through
  ``account_qr_code_emv``.
* No profits tax computation, no HKFRS statement layouts, no iXBRL, no
  depreciation allowances, no MPF records, no Hong Kong bank formats.

Planned (not available yet)
===========================

* **om_l10n_hk_reports** - HKFRS Financial Statements (phase 1): Financial
  position, profit or loss, changes in equity and cash flows on the shared
  IFRS statements, with the Companies Ordinance labels.
* **om_l10n_hk_profits_tax** - Profits Tax Computation (BIR51 / BIR52) (phase
  1): Tax computation from the book profit: adjustments, two-tiered rates,
  allowances, provisional tax and the figures for the return.
* **om_l10n_hk_ixbrl** - iXBRL Financial Statements (phase 2): Statements and
  tax computation in iXBRL for the electronic profits tax return, on the
  published IRD taxonomy.
* **om_l10n_hk_allowance** - Depreciation Allowances (phase 2): Initial and
  annual allowances by pool for plant and machinery, commercial and industrial
  buildings, as a tax register next to the book depreciation.
* **om_l10n_hk_bank_statement** - Bank Statement Import (phase 2): Statements
  of HSBC, Hang Seng Bank, Bank of China (Hong Kong), Standard Chartered and
  BEA.
* **om_l10n_hk_mpf** - MPF Contributions (phase 3): MPF contribution accruals
  and remittance statements per scheme, files only where a trustee publishes
  the layout.
* **om_l10n_hk_fps** - FPS Payment Files (phase 3): Bulk FPS payment files
  from batch payments, only with a public bank specification.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Hong Kong - Accounting** from the Apps menu (technical name ``om_l10n_hk``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: zh_HK.

Credits
=======

Odoo Mates, odoomates@gmail.com
