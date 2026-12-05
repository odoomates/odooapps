India - Income-tax Depreciation
===============================

1. Map each asset category to its income-tax block (Accounting > Configuration > Asset Categories). Assets take the
   block of their category; their put-to-use date defaults to the asset date.
2. Create the first financial year (Accounting > Reporting > India > Income-tax Depreciation, New, starting year
   e.g. 2025 for 2025-26). Add the blocks with their opening written down value at 1 April and any additional
   depreciation brought forward. Assets put to use before that year are part of the opening value.
3. Compute. The additions (put to use in the year) and deductions (sale price of the assets sold) come from the
   assets. Add manual lines for anything not recorded as an asset. A block whose last asset was sold is shown as
   ceased (capital loss); choose Still Exists when the opening value covers assets not in the asset register.
4. Book vs Tax compares the Companies Act depreciation with the tax depreciation; the deferred tax is the book value
   minus the tax WDV times the deferred tax rate. Deferred Tax Entry creates a draft entry dated 31 March.
5. Form 3CD (Excel) gives the clause 18 chart. Lock the year when the return is filed; the next year opens with its
   closing values.
