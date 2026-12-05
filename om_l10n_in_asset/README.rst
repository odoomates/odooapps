==================================================
India - Income-tax Depreciation (Block of Assets)
==================================================

The depreciation allowed by the Income-tax Act, kept as a register next to the Companies Act depreciation of the
Odoo Mates assets (``om_account_asset``). Nothing of the tax register is booked in the ledger; only the deferred
tax entry, when you create it, is.

Features
========

* Blocks of assets (tangible or intangible) with their rate on the written down value, loaded with the rates of New
  Appendix I of the Income-tax Rules as applicable from assessment year 2018-19, editable and archivable.
* An income-tax block on each asset category, copied to its assets; a put-to-use date and an additional
  depreciation flag on each asset.
* One register per financial year (1 April to 31 March) and per company:

  * opening written down value per block (entered by hand in the first register, then the closing value of the
    previous year);
  * additions from the assets put to use in the year, split used 180 days or more (full rate) and less than 180
    days (half rate);
  * deductions: the moneys payable on the assets sold (sale price of the disposal and partial disposal entries);
    taken first from the opening value and the full rate additions, then from the half rate additions;
  * short-term capital gain when the moneys payable exceed the block (section 50(1)), short-term capital loss and no
    depreciation when the block ceases to exist (section 50(2)); automatic detection with an override per block;
  * additional depreciation (section 32(1)(iia)) as a setting, with its rate: full on the eligible additions used
    180 days or more, half on the others and the other half allowed the next year;
  * manual lines for additions and deductions that are not assets in the books (kept when computed again).

* Book vs Tax: Companies Act depreciation of the year and book value at year end of the assets of each block, the
  timing difference, the deferred tax (book value minus tax WDV times your rate, liability positive) and an optional
  journal entry for the deferred tax of the year.
* Form 3CD clause 18 depreciation chart in Excel (columns (a) to (f), additions with the date put to use and the
  180-day split, deductions with their dates).
* Lock a financial year (in order; reset by accounting administrators, latest year first).

Configuration
=============

* Accounting > Configuration > Income-tax Blocks: check the rates.
* Asset categories: set the Income-tax Block (leave it empty for land or assets outside the tax depreciation).
* Settings > Accounting > India: Income-tax Depreciation: additional depreciation, deferred tax rate, journal and
  accounts.

Usage
=====

Accounting > Reporting > India > Income-tax Depreciation: create the financial year, enter the opening WDV of the
blocks in the first one, Compute, review, export Form 3CD, create the deferred tax entry if you book it, Lock.

Notes
=====

* The rates were checked against a professional reproduction of New Appendix I; the official page of the Income Tax
  Department could not be read when the module was written. Check them against the current table.
* Moneys payable are reduced from the full rate part first, the common reading; the law does not set an order.
* Additional depreciation brought forward is not allowed when the block is nil or ceases (shown as not allowed).
* Columns (ca) and (cb) of clause 18 apply to one assessment year only and are exported at zero.

Credits
=======

Author: Odoo Mates. License: LGPL-3.
