=================================================
Indonesia - Fiscal Depreciation (PMK 72/2023)
=================================================

What it does
============

Computes the fiscal depreciation of the assets per tax year under PMK
72/2023, compares it with the book depreciation, gives the deferred tax and
exports Lampiran 9 of the annual corporate income tax return for Coretax.

Setup
=====

#. Accounting > Configuration > Fiscal Asset Groups (Indonesia): the groups
   Kelompok 1-4 and the buildings, with their useful lives and rates.
#. On each asset category: the fiscal group, the fiscal method (straight line
   or declining balance) and the Coretax asset code. Leave the group empty for
   assets not depreciated for tax (land).
#. Accounting > Configuration > Settings: the deferred tax rate, journal and
   accounts (only needed for the deferred tax entry).

Assets
======

A new asset takes the fiscal fields of its category; change them on the asset
if needed. Buildings may use a longer actual useful life. For an asset
depreciated for tax before it was recorded, enter the date and the accumulated
fiscal depreciation taken over.

The register
============

#. Accounting > Reporting > Fiscal Depreciation (Indonesia) > Fiscal
   Depreciation Register > New: the tax year.
#. **Compute**: one line per asset with the fiscal value at the start, the
   depreciation of the year, the fiscal gain or loss of a disposal and the
   value at the end; next to it the book depreciation.
#. The fiscal correction of the year (positive: add to the profit), the
   cumulative difference and the deferred tax.
#. **Deferred Tax Entry** books the change of the deferred tax of the year
   (optional).
#. **Lampiran 9 (XML)** or **(Excel)** for Coretax, then **Lock** the year.

Not confirmed
=============

The Lampiran 9 tags and codes follow the published Coretax template; the book
vs fiscal layout is our own.
