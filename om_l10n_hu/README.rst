====================
Hungary - Accounting
====================

Installs the Hungarian accounting modules of Odoo Mates in one go, with the
Hungarian localization of Odoo Community (``l10n_hu``) and Odoo Mates Accounting
(``om_account_accountant``). It has no code, menu or data of its own.

The Hungarian modules are in beta. Nothing is sent to an authority: the figures and
the files are prepared here.

Modules
=======

* **om_l10n_hu_vat** - VAT Return (65): monthly, quarterly or yearly returns with
  the lines of the 2026 form, claim carried forward, refund request, self-revision,
  purchase invoices per supplier (2665M), checks, PDF and Excel.
* **om_l10n_hu_a60** - Recapitulative Statement (A60): goods and services with EU
  partners per VAT number, corrections, comparison with the VAT return.
* **om_l10n_hu_reports** - Balance Sheet and Income Statement: annexes 1 (version A)
  and 2 (total cost method) of the Accounting Act, annual and simplified report.
* **om_l10n_hu_nav_check** - NAV Online Invoice Check: customer invoices not sent,
  rejected or with another amount than the books.
* **om_l10n_hu_hipa** - Local Business Tax: tax base from the books, split between
  the municipalities, advances and balance.
* **om_l10n_hu_bank_statement** - Bank Statement Import: text statements of OTP
  (Electra) and CIB.
* **om_l10n_hu_asset** - Tax Depreciation: rates of the corporate tax act next to the
  book depreciation.
* **om_l10n_hu_intrastat** - Intrastat: arrivals and dispatches with the CSV file of
  KSH-Elektra.

Each module can also be installed alone.

Planned (not available yet)
===========================

* Bank statements of K&H, MBH, Erste and Raiffeisen: we need sample files with the
  personal data removed.
* Income statement by the turnover cost method (annex 3).

Tell us what you need
=====================

Which report, return or bank file does your company need next? Comment on the pull
request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Hungary - Accounting** from the Apps menu (technical name ``om_l10n_hu``).

Translations
============

The modules ship translations in: hu.

Credits
=======

Odoo Mates, odoomates@gmail.com
