===================
 Oman - Accounting
===================


The starting point of the Omani accounting modules of Odoo Mates. Today it installs
the Omani localization of Odoo Community (``l10n_om``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Omani modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Oman.

What Odoo Community already covers
==================================

* Omani chart of accounts and VAT 5 % taxes with the VAT Return report in
  ``l10n_om``.
* Bilingual Arabic and English invoices (``l10n_gcc_invoice``).
* No VAT return records, no withholding tax on payments to non-residents, no
  statement layouts, no bank formats.

Planned (not available yet)
===========================

* **om_l10n_om_vat** - VAT Return (phase 1): Return records on the shared tax
  returns with the GCC boxes: periods, due date, adjustments, checks, PDF and
  Excel, figures from the Community VAT Return report.
* **om_l10n_om_reports** - IFRS Financial Statements (phase 1): The four IFRS
  statements on the shared IFRS module, Omani chart mapped, Arabic labels.
* **om_l10n_om_wht** - Withholding Tax (phase 2): Withholding on royalties,
  technical services and management fees paid to non-residents (withholding on
  dividends and interest is suspended), monthly return and register.
* **om_l10n_om_bank_statement** - Bank Statement Import (phase 2): Statements
  of Bank Muscat, National Bank of Oman, Sohar International and Bank Dhofar
  on the GCC bank reader.
* **om_l10n_om_corporate_tax** - Corporate Income Tax (phase 3): Income tax
  working paper from the statements: adjustments, tax due, annual return.
* **om_l10n_om_check_printing** - Cheque Printing (phase 3): Omani cheque
  layouts with the amount in words in Arabic and English.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Oman - Accounting** from the Apps menu (technical name ``om_l10n_om``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: ar.

Credits
=======

Odoo Mates, odoomates@gmail.com
