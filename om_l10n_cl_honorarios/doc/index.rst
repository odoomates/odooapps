==============================
Chile - Honorarios Withholding
==============================

User guide of ``om_l10n_cl_honorarios`` for Odoo 20.

1. The taxes
============

The Chilean chart of accounts of Odoo Community has one second category withholding tax per year up to 2026
("15.25% WH" for 2026). Installing the module adds "16% WH" (2027) and "17% WH" (2028) to every company on the
Chilean chart, in the same tax group, on account 210740 and with the tax grids "Base Retención Segunda Categoría" and
"Retención Segunda Categoría". A company that already has a tax of the year from the localization keeps it.

2. Vendor bills
===============

Put any year's withholding tax on the lines of the boleta de honorarios (vendor bill, document type 71 electronic or
70 paper). While the bill is a draft, the tax follows the bill date: a bill dated January 2027 gets the 16 % tax, a
bill dated December 2026 keeps 15.25 %. A credit note created from a bill keeps the rate of the year of the bill.
Posted bills are never changed. After 2028 the 17 % tax stays.

3. The register and the F29
===========================

Accounting > Honorarios > Honorarios Withholding lists every posted document carrying the withholding, grouped by
month: provider, RUT, document type, folio, fees and amount withheld (a credit note counts negative). The total of a
month is F29 code 151; the F29 module reads it from here when both are installed.

4. DJ 1879
==========

Accounting > Honorarios > Update Factors: enter the 12 factors of the SII for the commercial year. Accounting >
Honorarios > DJ 1879 Data: choose the year and click Compute. Each provider shows the fees, the amount withheld, the
amount withheld updated to 31 December (each month times its factor), the months with fees and the amount per month.
Months without a factor count with 1 and are listed at the top; providers without a RUT are listed too. Excel and CSV
download the data to fill in the sworn statement on the SII site.
