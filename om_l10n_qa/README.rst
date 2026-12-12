====================
 Qatar - Accounting
====================


The Qatari accounting modules of Odoo Mates, built on Odoo Community (no
Enterprise dependency). It installs the Qatari localization of Odoo
Community (``l10n_qa``), Odoo Mates Accounting (``om_account_accountant``)
and the Qatari modules below. It has no code, menu or data of its own.

This module is in beta. The returns are preparation reports with Excel
exports for the Dhareeba portal of the General Tax Authority, not direct
electronic filing. VAT is not in force in Qatar.

What Odoo Community already covers
==================================

* Qatari chart of accounts in ``l10n_qa`` (no VAT, so no taxes).
* Bilingual Arabic and English invoices (``l10n_gcc_invoice``).

Included
========

* **om_l10n_qa_wht** - Withholding Tax: taxes at 5 % on royalties, technical
  fees, interest, commissions, brokerage, directors' and attendance fees and
  services paid to non-residents, withheld on payment; monthly statement per
  payee and type of payment, register, reconciliation to the withholding tax
  payable account, Excel export.
* **om_l10n_qa_corporate_tax** - Corporate Income Tax: working paper from the
  IFRS statements: adjustments from tagged accounts, losses carried forward,
  exempt share of the Qatari and GCC owners, tax at 10 %, reconciliation,
  Excel export.
* **om_l10n_qa_bank_statement** - Bank Statement Import: Excel and CSV
  statements of QNB, Commercial Bank, Doha Bank, QIB, Dukhan Bank and the
  other Qatari banks on the GCC bank reader.
* **om_l10n_qa_reports** - IFRS Financial Statements: the four IFRS
  statements in English and Arabic on the GCC base, Qatari chart mapped,
  legal reserve.
* **om_l10n_qa_check_printing** - Cheque Printing: a Qatari cheque leaf with
  the amount in words in Arabic and English.

Not covered: VAT (not in force), XBRL financial statements, Pillar Two,
direct e-filing on Dhareeba, WPS salary files (with the payroll modules).

Tell us what you need
=====================

Which report, return or bank file does your company need next? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Qatar - Accounting** from the Apps menu (technical name
``om_l10n_qa``) on a database with a company on the Qatari chart of
accounts. The menus Withholding Tax and Corporate Income Tax appear in the
Accounting app.

Translations
============

The module ships translations in: ar.

Credits
=======

Odoo Mates, odoomates@gmail.com
