=======================
Qatar - Withholding Tax
=======================

User guide of ``om_l10n_qa_wht`` for Odoo 20.

1. The taxes
============

Installing the module adds to the companies on the Qatari chart of accounts the account 200907 Withholding Tax
Payable, the tax group Withholding Tax and eight withholding taxes at 5 %: WHT 5% Royalties, Technical Fees,
Interest, Commissions, Brokerage, Directors' Fees, Attendance Fees and Services. Each carries its type of payment.
Check the rates before use; a treaty rate is a copy of the tax with another rate.

2. Withhold
===========

Add the withholding tax to the lines of the bill of the non-resident vendor. When the bill is paid (Pay), the
payment shows the tax withheld and credits it to Withholding Tax Payable.

3. The monthly statement
========================

Accounting > Withholding Tax > Monthly Statements: create the statement of the month and Compute. The Payees tab
lists the payees per type of payment with the gross amount, the rate and the tax; a line changed by hand stays when
you compute again (Back to the books restores it). The Reconciliation tab compares the balance of the payable
account at the end of the month with the tax of this statement and of the earlier statements not paid yet: link the
entry of the payment to the General Tax Authority to each statement (Payment to the GTA). The Checks tab lists what
to look at. Export Excel gives the statement, the register and the reconciliation. File the statement on Dhareeba,
pay the tax before the 16th of the next month, then Mark as Filed with the Dhareeba reference and the filing date.

4. The register
===============

Accounting > Withholding Tax > Withholding Register lists the tax withheld per payment, to group by type of
payment, payee or month.
