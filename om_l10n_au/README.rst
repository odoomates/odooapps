========================
 Australia - Accounting
========================


The starting point of the Australian accounting modules of Odoo Mates. Today it installs
the Australian localization of Odoo Community (``l10n_au``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Australian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Australia.

What Odoo Community already covers
==================================

* Australian chart of accounts and GST taxes in ``l10n_au``, including the
  no-ABN withholding and the TPAR tax variants.
* BAS tax reports for the ATO form types (GST, PAYG withholding, PAYG
  instalments, FBT), ABN and ACN identifiers, Tax Invoice layout, Peppol PINT
  A-NZ e-invoicing (``l10n_anz_ubl_pint``).
* No BAS return records, no TPAR file, no ABA direct entry file, no Australian
  bank formats, no tax depreciation.

Planned (not available yet)
===========================

* **om_l10n_au_reports** - Financial Statements (phase 1): Balance sheet and
  profit and loss in an Australian layout, owner of the Australia menu.
* **om_l10n_au_bas** - BAS Return (phase 1): BAS records on the Community BAS
  reports: frequency, entry of the manual fields, checks, Draft and Lodged.
* **om_l10n_au_tpar** - Taxable Payments Annual Report (phase 1): TPAR payee
  list from the TPAR taxes and the electronic file for the ATO.
* **om_l10n_au_aba** - ABA Direct Entry Payments (phase 1): ABA (Cemtex) files
  from batch payments, with BSB and account checks.
* **om_l10n_au_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of CBA, Westpac, ANZ and NAB.
* **om_l10n_au_asset** - Tax Depreciation (Division 40) (phase 2): Tax
  depreciation next to the book depreciation, instant asset write-off, small
  business pool.
* **om_l10n_au_payg_instalment** - PAYG Instalments (phase 3): Instalment rate
  or amount from the last notice for the BAS instalment fields.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Australia - Accounting** from the Apps menu (technical name ``om_l10n_au``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
