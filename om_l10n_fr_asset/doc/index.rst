=============================================================
France - Derogatory Depreciation: user guide
=============================================================

Set up
======

1. Accounting > Configuration > Asset Categories: open a category, tick
   **Derogatory Depreciation**, choose the fiscal method (linear or
   degressive) and the fiscal duration in years. The degressive coefficient
   follows the duration (1.25, 1.75 or 2.25) and can be changed. The accounts
   145, 6872 and 7872 are filled in from the chart of accounts.
2. A new asset of the category takes these values. On the **Fiscal Plan** tab
   of the asset, check the fiscal start date (the service date), the fiscal
   base (the gross value by default) and, for an asset taken over from another
   software, the derogatory balance at import.
3. **Compute Fiscal Plan** shows the plan of a draft asset; confirming the
   asset creates the derogatory entries with the depreciation board.

Every fiscal year
=================

One entry per asset and fiscal year, dated on its last day:

* **Allowance** (dotation): debit 6872, credit 145, while the fiscal
  depreciation since the start is above the accounting depreciation.
* **Reversal** (reprise): debit 145, credit 7872, when the gap narrows.

The entries of past years are posted when the asset is confirmed; the others
are posted on their date, like the depreciation entries. A modification of the
duration or a pause recomputes the years not booked yet. A reversed entry is
taken again by the next year.

Sale or disposal
================

Sell / Dispose books in the disposal entry, on the disposal date:

1. the allowance (debit 6872, credit 145) or the reversal (debit 145, credit
   7872) of the fiscal year up to the disposal date: fiscal minus accounting
   depreciation since the start, the year prorated as the plans;
2. the reversal of the whole derogatory balance left (debit 145, credit 7872).

145 ends at zero for the asset; the later fiscal years are dropped.

Reports
=======

* The Fiscal Plan tab of the asset, and the **Derogatory Depreciation
  Schedule** PDF (Print menu of the asset): fiscal depreciation, accounting
  depreciation, allowance, reversal and derogatory balance per fiscal year.
* Accounting > Reporting > Derogatory Depreciation: every asset by fiscal
  year, in a list or a pivot table.

Non-deductible depreciation (tax ceiling)
=========================================

Not derogatory depreciation: for an asset whose depreciation is deductible for
tax only up to a ceiling (e.g. a passenger vehicle, CGI art. 39-4), enter the
**Tax Deduction Ceiling** in the Fiscal Plan tab of the asset. The accounting
depreciation does not change and nothing is booked.

Accounting > Reporting > Management > **Non-Deductible Depreciation**: choose
the fiscal years (the last closed one by default) and Show. Each asset with a
ceiling gets one line per fiscal year: the depreciation posted in the year,
the deductible part (depreciation x ceiling / gross value) and the part to add
back to the taxable result. Example: gross value 40,000, ceiling 18,300,
depreciation 8,000 a year: 3,660 deductible, 4,340 to add back.
