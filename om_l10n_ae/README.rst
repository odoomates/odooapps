================
UAE - Accounting
================

One module that installs all the UAE accounting modules of Odoo Mates on top
of the UAE localization of Odoo Community (``l10n_ae``). Install it to get
everything at once, or install only the modules you need: each of them works
on its own. This module has no code of its own.

The UAE modules are built on the shared modules of the suite: **IFRS
Financial Statements** (``om_account_ifrs``), **Tax Returns**
(``om_account_tax_return``), the bank table reader of the **Bank Statement
Import** and the **GCC - Accounting Base** (``om_l10n_gcc``). They hold the
UAE part only: the place of the accounts, the boxes and checks, the banks.

Included modules
================

* **om_l10n_ae_reports** - UAE - IFRS Financial Statements: Statement of
  Financial Position, Statement of Profit or Loss and OCI (by nature or by
  function), Statement of Cash Flows and Statement of Changes in Equity, with
  comparative year, amounts in AED, thousands or millions, English and Arabic
  labels. It owns the UAE menus of Reporting and Configuration; the
  statements are in Reporting > IFRS Statements.
* **om_l10n_ae_vat** - UAE - VAT 201 Return: boxes 1 to 14 from the VAT201
  tax report, adjustments, tax period stagger, checks before filing, filed
  returns locked with the tax closing, Excel and PDF, FTA Audit File.
* **om_l10n_ae_corporate_tax** - UAE - Corporate Tax Return: accounting
  income, adjustments from tagged accounts, Small Business Relief, free zone,
  interest limitation, tax losses, 0 % band and 9 %, related parties,
  provision entry, Excel and PDF.
* **om_l10n_ae_bank_statement** - UAE - Bank Statement Import: the Excel and
  CSV statements of Emirates NBD, ADCB, FAB, Mashreq, DIB, RAKBANK and other
  UAE banks.

It also installs **United Arab Emirates - UBL PINT** (``l10n_ae_ubl_pint``),
the PINT AE e-invoicing of Odoo Community. The modules they need (UAE
localization, dynamic reports, financial reports and bank statement import)
are installed with them.

Installation
============

Install **UAE - Accounting** from the Apps menu. It adds no menu: the menus
are those of the modules above.

Credits
=======

Odoo Mates, odoomates@gmail.com
