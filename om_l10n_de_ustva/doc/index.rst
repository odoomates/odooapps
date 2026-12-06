====================================
Germany - VAT Advance Return (UStVA)
====================================

User guide of ``om_l10n_de_ustva`` for Odoo 20.

1. Before the first return
==========================

* The company keeps its books on SKR03 or SKR04 with the taxes of ``l10n_de``: the Kennzahlen come from their tax
  grids.
* Company: fill in the tax number (St.-Nr.) and the VAT ID.
* Accounting, Settings, Tax Returns: the period (monthly or quarterly) and, when the tax office granted it, the
  **Permanent Extension (Dauerfristverlängerung)**.

2. Special advance payment
==========================

Monthly filers with the permanent extension register a special advance payment every year by 10 February:
Accounting, Reporting, Germany, **Special Advance Payments**, New, the year, **Compute from Last Year's Returns**
(one eleventh of rows 48 of the returns of the previous year, a corrected return replacing the first). Print it
for manual entry and mark it as sent. The December return deducts it in Kz 39.

3. Compute a return
===================

1. Accounting, Reporting, Germany, **VAT Advance Returns (UStVA)**, New.
2. Choose the month or the quarter; the due date follows.
3. **Compute**. Each Kennzahl shows its base and tax and the journal items behind it; the totals and Kz 83
   follow.
4. Change a figure by hand or add an adjustment when needed: both are kept when you compute again.
5. The **Form Fields** tab holds the header fields of the form (Kz 22, 26, 29, 70, 500).

4. Checks and filing
====================

**Run Checks** lists what to fix (errors) and what to look at (warnings). **Print for Manual Entry** gives the
Kennzahlen to type in and the form row by row. After sending the return in Mein ELSTER, enter the transfer
ticket and the date, **Mark as Filed**, then **Close Taxes**.

A document entered later for a filed period goes into a **corrected return** (Kz 10) of the same period.
