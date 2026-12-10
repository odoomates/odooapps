==========================
 Netherlands - Accounting
==========================


The starting point of the Dutch accounting modules of Odoo Mates. Today it installs
the Dutch localization of Odoo Community (``l10n_nl``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Dutch modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Netherlands.

What Odoo Community already covers
==================================

* Dutch chart of accounts and BTW taxes with the VAT return report (rubrieken
  1a to 5g) in ``l10n_nl``.
* KVK and OIN identifiers, UBL / Peppol e-invoicing (``account_edi_ubl_cii``).
* No VAT return records, no ICP declaration, no XAF audit file, no annual
  accounts layout, no RGS codes, no Dutch bank formats beyond CAMT / MT940.

Planned (not available yet)
===========================

* **om_l10n_nl_reports** - Annual Accounts (BW2 Title 9) (phase 1): Balance
  sheet and profit and loss in the model layouts, micro and small company
  formats.
* **om_l10n_nl_vat** - VAT Return (BTW-aangifte) (phase 1): Return records on
  the Community report: periods, corrections (suppletie), KOR, checks.
* **om_l10n_nl_icp** - ICP Declaration (phase 1): Intra-community supplies and
  services per customer VAT number and period.
* **om_l10n_nl_auditfile** - Auditfile Financieel (XAF) (phase 1): XAF 3.2
  export of the ledger for the tax authorities and auditors.
* **om_l10n_nl_rgs** - RGS Codes (phase 2): Reference chart (RGS) codes on
  accounts, for reporting and bank-sector exchange.
* **om_l10n_nl_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of ING, Rabobank, ABN AMRO, bunq and Knab.
* **om_l10n_nl_intrastat** - Intrastat (CBS) (phase 2): The CBS Intrastat
  declaration on the shared Intrastat module.
* **om_l10n_nl_asset** - Fiscal Depreciation and Investment Deductions (phase
  3): Fiscal depreciation limits and KIA / EIA / MIA deductions next to the
  book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Netherlands - Accounting** from the Apps menu (technical name ``om_l10n_nl``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: nl.

Credits
=======

Odoo Mates, odoomates@gmail.com
