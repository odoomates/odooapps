=================================================
Indonesia - Fiscal Depreciation (PMK 72/2023)
=================================================

The depreciation allowed by the Indonesian income tax law (UU PPh art. 11 and
11A, PMK 72/2023) as a register beside the book depreciation of the Odoo Mates
assets (``om_account_asset``), for companies on the Indonesian localization of
Odoo Community (``l10n_id``), on Odoo 20 Community Edition.

Features
========

* **Fiscal groups**: Kelompok 1 to 4 (4, 8, 16, 20 years; straight line 25 /
  12.5 / 6.25 / 5 %, declining balance 50 / 25 / 12.5 / 10 %), permanent
  buildings (20 years, 5 %, or a longer actual useful life) and non-permanent
  buildings (10 years, 10 %), straight line only for buildings.
* **Per asset**: fiscal group, method, Coretax asset code, acquisition month,
  fiscal cost and useful life, taken from the asset category; opening figures
  for assets depreciated before they were recorded.
* **Rules**: depreciation from the month of acquisition, the value left written
  off in the last year, fiscal gain or loss on disposals, amounts in whole
  rupiah.
* **Register per tax year**: fiscal cost, depreciation and value per asset,
  book depreciation, fiscal correction (koreksi fiskal) and cumulative
  difference, deferred tax at the chosen rate (22 % by default) with an
  optional journal entry, lock of the year.
* **Lampiran 9** (Daftar Penyusutan dan Amortisasi Fiskal) of the annual
  corporate income tax return, as Coretax XML or as the Excel template of the
  converter.

Nothing of the fiscal register is booked in the ledger, except the optional
deferred tax entry.

Where
=====

Accounting > Reporting > Fiscal Depreciation (Indonesia); Accounting >
Configuration > Fiscal Asset Groups (Indonesia); the asset category and the
asset (tab Fiscal (Indonesia)); Accounting > Configuration > Settings
(deferred tax).

Not confirmed
=============

The XML tag names and the method codes follow the published Coretax template
of Lampiran 9 and its reference list of asset codes; assets
that fit no group are left out of the register (no group); the layout of the
book vs fiscal comparison is our own. Check with a local accountant.

Sources
=======

* PMK 72/2023, pajak.go.id.
* Coretax XML templates of the annual return (Lampiran 9), pajak.go.id.

Credits
=======

Odoo Mates, odoomates@gmail.com
