===================================================
United Kingdom - Construction Industry Scheme (CIS)
===================================================

User guide of ``om_l10n_uk_cis`` for Odoo 20.

1. Settings
===========

Accounting, Settings, Vendor Bills, **Construction Industry Scheme**:

* **CIS Contractor**: the company pays subcontractors for construction work. Enter the **Employer Reference**
  (123/AB456) and the **Accounts Office Reference** (123PA00012345).
* **CIS Subcontractor**: the company works for contractors who deduct CIS from its invoices.

The module adds to the UK chart the accounts CIS Deductions Payable (221100), CIS Deductions Suffered (110500)
and the withholding tax base account (221900), and the taxes CIS 20 %, CIS 30 % (purchases) and CIS 20 % / 30 %
Suffered (sales).

2. Subcontractors
=================

Verify each subcontractor with HMRC (CIS online or your payroll software), then on the vendor, tab Invoicing,
**Construction Industry Scheme**: the **CIS Status** HMRC gave (gross, net or unmatched), the **verification
number** (V1234567890, with /A or /AB when unmatched) and the date. Add its **UTR** (and company number or
National Insurance number) in the Additional Identifiers. Accounting, Vendors, **CIS Subcontractors** lists them.

3. Bills and payments
=====================

Mark the labour products **CIS Labour** (product, tab Accounting). On a vendor bill of a net or unmatched
subcontractor, the CIS tax of its rate is added to the labour lines; the other lines are materials. The bill
shows the CIS to withhold; when the bill is paid, the payment deducts it and posts it to CIS Deductions Payable.

4. The monthly return
=====================

1. Accounting, Reporting, United Kingdom, **CIS Returns**, New: the last tax month is proposed (6th to 5th).
2. **Compute**: one line per subcontractor paid in the month, with the labour, the materials, the total payments
   without VAT and the amount deducted, from the payments and the bills they paid. A payment not matched with a
   bill counts as labour (a warning says so). No payment: a nil return.
3. The checks show what HMRC would refuse; tick the **declarations** (tab Declarations).
4. **CIS300 File (CSV)** or **Print** to fill in the return on the HMRC online service, then **Mark as Filed**
   with the submission reference.
5. **Send Statements** emails each subcontractor its payment and deduction statement; **Statement** on a line
   prints it.

The deductions are paid to HMRC by the 22nd (electronic payment) with the PAYE of the month.
