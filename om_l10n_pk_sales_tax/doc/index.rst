=====================================
Pakistan - Sales Tax Return (FBR)
=====================================

User guide of ``om_l10n_pk_sales_tax`` for Odoo 20.

1. Settings
===========

Accounting, Settings, **Tax Returns**, Pakistan: Sales Tax: enter the **STRN** of the company. The NTN is the Tax
ID of the company. The return is monthly.

2. The mapping of the taxes
===========================

Accounting, Configuration, **Sales Tax Mapping** lists the Pakistani taxes and the box of the return each one goes
to. The taxes of the chart get their box when the module is installed: GST 18% to the standard rate, GST 5% RR to
the reduced rate, GST 25% to the other rates, GST 18% 3rd to the retail price, 0% to zero-rated, 0% EXT to exempt,
GST FT 4% to further tax, SWHT (1/10th) to the tax withheld by buyers. A new tax gets its box from its rate and its
further tax flag; change it in the list when needed (extra tax, input tax on capital goods).

The module adds the purchase taxes **ST WH 1/5**, **ST WH 1/10**, **ST WH 5% Gross** and **ST WH Whole Tax** of the
Eleventh Schedule. Put them on the bills of the suppliers you withhold sales tax from: the tax is withheld when the
bill is paid and posted to Sales Withholding Tax Payable. ST WH 1/5, 1/10 and Whole Tax apply to the sales tax of
the invoice: enter the sales tax of the bill as the base of the withholding line.

3. The monthly return
=====================

1. Accounting, Sales Tax, **Sales Tax Returns**, New: choose the month.
2. **Compute**: the boxes are read from the posted journal items of the month. Box 15 shows the input tax above
   90% of the output tax (section 8B): it is not adjusted in the month. Box 19 brings forward the balance carried
   forward by the return of the month before.
3. Open a box to see its journal items; add **adjustments** (debit and credit notes, input tax of earlier months)
   or change a figure by hand: it is kept when the return is computed again.
4. Fix the **checks** (NTN, STRN, taxes in no box, credit notes without their invoice).
5. Pay the tax by the **15th** and enter the **CPR / PSID**; file the return in IRIS by the **18th**, enter the
   reference and **Mark as Filed**. The Tax Closing entry is proposed by the frame.

4. Coming later
===============

The Annex-A (sales) and Annex-C (purchases) files: SRO 2271(I)/2026 replaced their templates and the new layouts
are not published yet.
