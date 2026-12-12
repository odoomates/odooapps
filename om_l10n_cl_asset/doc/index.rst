========================
Chile - Tax Depreciation
========================

User guide of ``om_l10n_cl_asset`` for Odoo 20.

1. Useful lives
===============

Accounting > Configuration > SII Useful Lives lists the table of the SII (Resolución N° 43 of 2002): section A
(generic assets) and B (construction industry), normal and accelerated life in years. Add your own lines if needed
(a line can be limited to one company).

2. Categories and assets
========================

On an asset category, set the SII useful life and the tax depreciation method: normal, accelerated (one third),
accelerated (one tenth, art. 31 N° 5 bis), instant (Pro Pyme) or none. New assets of the category take them; change
them on an asset if it differs. "Used Since" is the date the asset started to be used (the purchase date by default):
the tax depreciation starts that month.

3. The register
===============

Accounting > Reporting > Tax Depreciation (Chile) > New: choose the commercial year and click Compute. Each confirmed
asset with an SII useful life and a method shows its cost, tax life in months, months before the year and in the year,
accumulated depreciation at the start, tax depreciation of the year, accumulated at the end and tax value at the end
(one peso stays until disposal). An asset disposed of in the year shows its tax value disposed of and no depreciation.
The book depreciation posted in the year and the difference give the adjustment of the taxable income. Lock the
register once the return is filed; Reset to Draft to compute it again.
