==========================
 New Zealand - Accounting
==========================


The starting point of the New Zealand accounting modules of Odoo Mates. Today it installs
the New Zealand localization of Odoo Community (``l10n_nz``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The New Zealand modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in New Zealand.

What Odoo Community already covers
==================================

* New Zealand chart of accounts and GST 15 % taxes with the GST return report
  (boxes 5 to 15) in ``l10n_nz``.
* NZBN and GST number identifiers, Tax Invoice layout, Peppol PINT A-NZ
  e-invoicing (``l10n_anz_ubl_pint``).
* No GST return records, no direct credit files, no schedular payment
  withholding, no NZ bank formats, no tax depreciation.

Planned (not available yet)
===========================

* **om_l10n_nz_reports** - Financial Statements (phase 1): Balance sheet and
  profit and loss in a New Zealand layout, with the IR10 summary figures.
* **om_l10n_nz_gst** - GST Return (GST101A) (phase 1): GST return records on
  the Community report: filing frequency, basis, due dates, adjustments,
  checks.
* **om_l10n_nz_bank_payment** - Direct Credit Batch Files (phase 1): Direct
  credit files of the NZ banks from batch payments, with account number
  checks.
* **om_l10n_nz_schedular** - Schedular Payments (phase 2): Withholding on
  contractor bills at the contractor's rate, register for the employer return.
* **om_l10n_nz_bank_statement** - Bank Statement Import (phase 2): CSV
  statements of ANZ, ASB, BNZ, Westpac and Kiwibank.
* **om_l10n_nz_asset** - Tax Depreciation (phase 3): IRD depreciation rates,
  low-value assets and depreciation recovered on sale.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **New Zealand - Accounting** from the Apps menu (technical name ``om_l10n_nz``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
