=============================================================
France - Derogatory Depreciation (Amortissement Dérogatoire)
=============================================================

French amortissement dérogatoire on top of the Odoo Mates assets
(``om_account_asset``): an asset keeps its accounting depreciation board and
gets a fiscal depreciation plan next to it. Every fiscal year the difference
between the two is booked on the regulated provision account:

* **Fiscal plan**: linear (prorata temporis from the service date) or
  degressive with the coefficients of the French tax code (art. 39 A: 1.25 for
  3 or 4 years, 1.75 for 5 or 6 years, 2.25 above), from the first day of the
  month of the service date, switching to linear when it gives more. Fiscal
  base, duration, coefficient and start date per asset, defaults per asset
  category.
* **Allowance and reversal**: at the end of each fiscal year the derogatory
  depreciation in the books (145) is brought to the fiscal depreciation minus
  the accounting depreciation since the start: an allowance (dotation, 6872)
  while the fiscal plan is ahead, a reversal (reprise, 7872) when the
  accounting depreciation catches up, zero at the end of the life. The entries
  are created with the depreciation board, in the asset journal, posted on
  their date like the depreciation entries (on the first open day when the
  period is locked).
* **Sale and disposal**: the disposal entry first books the allowance or
  reversal of the fiscal year up to the disposal date (fiscal minus accounting
  depreciation, prorated as the plans), then reverses the whole derogatory
  balance left on 7872; the later fiscal years are dropped.
* **Reports**: the Fiscal Plan tab of the asset (fiscal depreciation,
  accounting depreciation, allowance, reversal and balance per fiscal year),
  the Derogatory Depreciation Schedule PDF, and Accounting > Reporting >
  Derogatory Depreciation for all assets by fiscal year (list and pivot).

* **Non-deductible depreciation** (not derogatory): a tax deduction ceiling
  per asset, e.g. a passenger vehicle whose depreciation is deductible only up
  to a ceiling (CGI art. 39-4). Each fiscal year the depreciation above the
  ceiling, depreciation x (1 - ceiling / gross value), is to be added back to
  the taxable result: 40,000 gross, 18,300 ceiling and 8,000 depreciation give
  3,660 deductible and 4,340 to add back. Reporting > Management >
  Non-Deductible Depreciation lists it per asset and fiscal year from the
  posted depreciation entries. Nothing is booked; it is kept apart from the
  fiscal plan.

Accounts
========

The accounts are taken from the chart of accounts by their PCG number:
145 (amortissements dérogatoires), 6872 (dotations aux provisions
réglementées - immobilisations) and 7872 (reprises), e.g. 145000, 687250 and
787250 in the French chart of Odoo. The ones a company does not have are
created when the module is installed or a French chart is loaded. They can be
changed per asset category.

Imported assets
===============

For an asset taken over from another software with depreciation already
booked, enter the derogatory balance at import: no entry is created for it and
the fiscal years before the first depreciation in Odoo are left out.

Not supported yet
=================

Partial sale or disposal, and a change of the book value (re-evaluation,
value increase) of an asset with a derogatory depreciation: the duration can
be changed. Assets in a currency other than the company's.

Credits
=======

Odoo Mates, odoomates@gmail.com
