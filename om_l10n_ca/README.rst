=====================
 Canada - Accounting
=====================


The starting point of the Canadian accounting modules of Odoo Mates. Today it installs
the Canadian localization of Odoo Community (``l10n_ca``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Canadian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Canada.

What Odoo Community already covers
==================================

* Canadian chart of accounts, GST, HST, PST and QST taxes and the fiscal
  positions per province in ``l10n_ca``, with the PST number on partners and
  companies.
* Tax reports: GST/HST, British Columbia PST, Manitoba PST, Saskatchewan PST
  and Quebec (GST and QST).
* No return records, no CPA-005 payment files, no T4A / T5018 slips, no
  Canadian bank statement formats, no capital cost allowance.

Planned (not available yet)
===========================

* **om_l10n_ca_gst** - GST/HST and QST Returns (phase 1): Return records for
  the GST34 lines and the Quebec QST return on the Community reports: periods,
  due dates, ITC adjustments, quick method option, checks.
* **om_l10n_ca_pst** - Provincial Sales Tax Returns (phase 1): PST return
  records for British Columbia, Manitoba and Saskatchewan, self-assessed PST
  on purchases.
* **om_l10n_ca_cpa005** - CPA-005 Payment Files (phase 1): CPA standard 005
  EFT files from batch payments, with institution and transit number checks.
* **om_l10n_ca_reports** - Financial Statements (phase 2): Balance sheet and
  income statement for ASPE / IFRS, with GIFI codes for the T2 return.
* **om_l10n_ca_slips** - T4A and T5018 Slips (phase 2): Contractor payments
  per year, T4A and T5018 slips and the summary, XML for CRA Internet filing.
* **om_l10n_ca_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of RBC, TD, Scotiabank, BMO, CIBC and Desjardins.
* **om_l10n_ca_asset** - Capital Cost Allowance (phase 3): CCA classes, the
  half-year rule and the accelerated investment incentive next to the book
  depreciation, Schedule 8 data.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Canada - Accounting** from the Apps menu (technical name ``om_l10n_ca``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: fr.

Credits
=======

Odoo Mates, odoomates@gmail.com
