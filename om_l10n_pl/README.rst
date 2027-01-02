=====================
 Poland - Accounting
=====================


The starting point of the Polish accounting modules of Odoo Mates. Today it installs
the Polish localization of Odoo Community (``l10n_pl``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Polish modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Poland.

What Odoo Community already covers
==================================

* Polish chart of accounts and taxes with the tax report in ``l10n_pl``, tax
  offices on companies, the white list check of supplier bank accounts and
  split payment on payments.
* KSeF e-invoicing in ``l10n_pl_edi`` (batch, JST and offline modes).
* No JPK_V7 or JPK_KR files, no statements in the Accounting Act layout, no
  Elixir payment files, no Polish bank statement formats.

Planned (not available yet)
===========================

* **om_l10n_pl_jpk_v7** - JPK_V7M / JPK_V7K (phase 1): The VAT file with the
  declaration and the records, GTU codes and procedure markers, checks before
  export.
* **om_l10n_pl_reports** - Bilans and Rachunek zysków i strat (phase 1):
  Balance sheet and profit and loss in the layout of annex 1 of the Accounting
  Act.
* **om_l10n_pl_jpk_kr** - JPK_KR_PD Accounting Books (phase 2): The accounting
  books file with the tax markers of accounts.
* **om_l10n_pl_bank_payment** - Elixir Payment Files (phase 2): Domestic
  transfer files (Elixir-O) from batch payments, with split payment transfers.
* **om_l10n_pl_bank_statement** - Bank Statement Import (phase 2): MT940
  variants and CSV statements of PKO BP, Pekao, mBank, Santander and ING.
* **om_l10n_pl_asset** - Tax Depreciation (KŚT) (phase 3): Depreciation rates
  by KŚT group next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Poland - Accounting** from the Apps menu (technical name ``om_l10n_pl``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: pl.

Credits
=======

Odoo Mates, odoomates@gmail.com
