===================================
Pakistan - Income Tax Withholding
===================================

User guide of ``om_l10n_pk_wht`` for Odoo 20.

1. Sections and taxes
=====================

Accounting, Configuration, **Withholding Sections** lists the sections of the FBR rate card for tax year 2027 with
their ATL and non-ATL rates and payment codes. Check the payment codes against the list of IRIS before the first
statement: the codes left empty are to be filled in. Each section has two purchase taxes, for example
**WHT 153(1)(a) 5%** and **WHT 153(1)(a) 10% Non-ATL** (archived): put the ATL tax on the bills or on the products.

2. Vendors
==========

On the vendor, tab Invoicing: the **ATL Status** (on the ATL, not on the ATL, or not checked, which counts as on
the ATL) and the date checked, and the **exemption certificates** (section 159): number, section (empty for all),
validity, the tax of the reduced rate (empty for a full exemption) and the exemption code. Accounting, Withholding
Tax, **Import the ATL** reads the Active Taxpayers List saved as CSV or Excel: the vendors found by their NTN or CNIC
are set on the ATL, the others with an NTN or CNIC not on it.

3. Payments
===========

When a bill is paid, the withholding line uses the tax of the section for the ATL status of the vendor on the
payment date, the tax of a valid exemption certificate, or nothing when the vendor is exempt. The tax is posted to
Income tax Withholding Payable.

4. Tax payments (CPR)
=====================

Accounting, Withholding Tax, **Tax Payments (CPR)**: per month and payment code, the PSID, the CPR number, the date
and the amount paid. The tax withheld in the month under the code shows next to it, with the difference.

5. The quarterly statement
==========================

1. Accounting, Withholding Tax, **Withholding Statements**, New: choose a day of the quarter. The statement is due
   the 20th of the month after the quarter (section 165(2)).
2. **Compute**: one line per payment the tax was deducted from, with the NTN or CNIC of the payee, the payment
   code, the amount, the tax and the CPR of the month. Add the payments exempt from withholding by hand with their
   exemption code: they are kept when the statement is computed again. A statement is filed also when nothing was
   deducted.
3. **Statement (Excel)** gives the rows in the columns of the IRIS statement (Registration No, Identification No,
   Name, Transaction Date, Code, Amount, Exemption Code, Tax Collectible/Deductible). **Certificates** prints the
   certificate of deduction of each payee.
4. File it in IRIS and **Mark as Filed**. A correction within sixty days is a **Revised Statement**.
