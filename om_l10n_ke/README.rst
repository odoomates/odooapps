====================
 Kenya - Accounting
====================

All the Kenyan accounting modules of Odoo Mates in one install, with Odoo Mates
Accounting (``om_account_accountant``), on top of the Kenyan localization of
Odoo Community (``l10n_ke``). It has no code, menu or data of its own. Each
module below can also be installed on its own.

This module is in beta.

Modules installed
=================

* **om_l10n_ke_bank_statement** - Bank and M-Pesa Statements: M-Pesa business
  statements of a Paybill or Till in CSV or Excel (completed transactions
  only, charges on their own lines, the receipt number against duplicates,
  the A/C No. as reference to match the open invoice) and the statement
  tables of KCB, Equity, Co-operative Bank, NCBA and Stanbic.
* **om_l10n_ke_vat** - VAT3 Return Sheets: the monthly VAT3 return from the
  Kenyan tax report, the credit brought forward, the withholding VAT credits,
  checks, and the iTax sheets of sales, purchases and withholding credits.
* **om_l10n_ke_wht** - Income Tax Withholding: withholding taxes on
  professional fees (5 %), contractual fees (3 %), commercial rent (10 %),
  residential rent (7.5 %) and payments to non-residents (20 %), withheld on
  payment, with the register and the iTax sheet of a month.
* **om_l10n_ke_reports** - IFRS Financial Statements: the four IFRS statements
  with the Kenyan chart of accounts mapped.
* **om_l10n_ke_asset** - Capital Allowances: the classes of the Second
  Schedule, the allowances asset by asset next to the book depreciation.

What Odoo Community already covers
==================================

* Kenyan chart of accounts and VAT 16 % taxes with the tax report and the VAT
  withholding report in ``l10n_ke``, with the withholding certificate number
  and date on invoices and the KRA item codes.
* TIMS through a Tremol G03 control unit (``l10n_ke_edi_tremol``); no eTIMS
  integration in Community.

To confirm
==========

The layouts of the M-Pesa and bank statements, the columns of the iTax sheets
and the placement of the accounts in the IFRS statements follow public
sources and samples, not specifications of Safaricom, the banks or KRA: check
the first files against your own and tell us what differs.

Tell us what you need
=====================

A statement that is not read, a column that moved, a report you miss? Comment
on the pull request on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Credits
=======

Odoo Mates, odoomates@gmail.com
