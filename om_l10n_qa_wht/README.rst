=======================
Qatar - Withholding Tax
=======================

The withholding tax of Qatar on the payments to non-residents without a
permanent establishment in Qatar (Income Tax Law No. 24 of 2018), built on
the withholding taxes of Odoo 20 Community (``l10n_account_withholding_tax``)
and the Qatari localization (``l10n_qa``).

Features
========

* **Withholding taxes** at 5 %, one per type of payment: royalties,
  technical fees, interest, commissions, brokerage fees, directors' fees,
  attendance fees and other services used in Qatar, credited to the new
  account 200907 Withholding Tax Payable. The rates are editable.
* **Withheld on payment**: put the tax on the lines of the vendor bill; when
  the bill is paid, the tax is withheld.
* **Monthly statement** per payee and type of payment, prepared for the
  withholding tax statement filed on the Dhareeba portal, with its due date
  (before the 16th of the next month); lines changed by hand are kept when it
  is computed again; locked once filed with the Dhareeba reference.
* **Withholding Register**: the tax withheld per payment.
* **Reconciliation** of the tax withheld to the balance of the withholding
  tax payable account: opening balance, tax withheld, other credits,
  payments to the General Tax Authority, closing balance, against the tax of
  the statements not paid yet, with the difference shown.
* **Checks**: payees in Qatar, payees without a country or a tax number,
  bills with withholding tax not paid yet, statement against the register.
* **Excel export**: statement, register and reconciliation sheets.

A preparation report: the statement is filed by the company on Dhareeba
(no direct electronic filing). VAT is not in force in Qatar.

UNCONFIRMED: the rate table and the due date were checked in the guides of
tax advisers quoting the law (5 % for all payments; tax paid before the
16th of the next month), not in a text published by the General Tax
Authority; the layout of the Dhareeba statement is not public, so the Excel
export is a plain workbook.

Credits
=======

Odoo Mates, odoomates@gmail.com
