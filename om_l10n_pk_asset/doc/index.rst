================================================
Pakistan - Tax Depreciation (Third Schedule)
================================================

User guide of ``om_l10n_pk_asset`` for Odoo 20.

1. Settings
===========

Accounting, Settings, **Pakistan: Tax Depreciation**: the initial allowance (25%) and first year allowance (90%)
rates, and the deferred tax rate, journal and accounts. The tax year ends in the last month of the fiscal year of the
company (June for the normal tax year); it can be changed on each register for a special tax year.

2. Classes and assets
=====================

Accounting, Configuration, **Tax Depreciation Classes** lists the classes of the Third Schedule. Set the class on
each asset category; the assets take it, with the date put to use (the asset date by default) and the allowance of
the class. On the asset, tab **Income Tax**: the class, the date put to use, the allowance, the business use and
**Withholding Not Deposited** (the asset then stays out of the register).

3. The register of a tax year
=============================

1. Accounting, Reporting, **Tax Depreciation (Pakistan)**, New: the tax year (2027 for 1 July 2026 to 30 June
   2027).
2. **Compute**: one line per asset of the register, with the allowance, the written down value for the year, the
   depreciation, the gain or loss on disposal and the closing written down value. Add the assets kept outside the
   asset register by hand, with their opening written down value for the first year: they are carried to the next
   year.
3. The tab **Book vs Tax** compares with the book depreciation; **Deferred Tax Entry** books the movement of the
   deferred tax as a draft entry dated the last day of the tax year.
4. **Schedule by Class** groups the lines by class (list and pivot, exportable to Excel).
5. **Lock** the year once the return is filed; the next year opens with its closing values.
