==============================
Kenya - Income Tax Withholding
==============================

User guide of ``om_l10n_ke_wht`` for Odoo 20.

1. The taxes
============

Installing the module adds the Kenyan withholding taxes to the companies on the Kenyan chart of accounts: WHT 5%
Professional, WHT 3% Contractual, WHT 10% Rent, WHT 7.5% Residential Rent and WHT 20% Non-Resident. Each is a
withholding tax (withheld on payment) with its nature of transaction, credited to 2203 Withholding Tax Payable.
Check the rates against the current KRA rates before use.

2. Withhold
===========

Add the withholding tax to the lines of the vendor bill, next to the VAT. When the bill is paid (Pay), the
withholding line shows the tax withheld; the payment posts it to Withholding Tax Payable.

3. Declare
==========

Accounting > Withholding Tax > Withholding Register lists the tax withheld per payment. iTax Withholding Sheet: choose
the period and download the CSV, one row per payment and tax, to declare the withholdings on iTax; give the vendors
without a KRA PIN their PIN (Tax ID) first. Pay the tax withheld with the payment registration number of iTax by the
deadline KRA sets for the payment; KRA issues the withholding certificates to the payees.
