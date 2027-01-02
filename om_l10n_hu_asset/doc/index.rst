==========================
Hungary - Tax Depreciation
==========================

User guide of ``om_l10n_hu_asset`` for Odoo 20.

1. Classes
==========

Accounting > Configuration > Tax Depreciation Classes lists the rates of the act with their reference. When several rates fit an
asset the act lets you choose (annex 1, point 1): pick the class you use, or add one.

2. Categories and assets
========================

Set the *Tax Depreciation Class* on the asset categories; leave it empty for land. Each asset takes the class of its category,
and its commissioning date from its date: change them on the asset if needed. For an asset older than your first register,
enter the tax depreciation already taken.

3. The register
===============

Accounting > Reporting > Hungary > Tax Depreciation > New: choose the first day of the tax year and click Compute. The
increase is the book depreciation plus the book value of the assets disposed of; the decrease is the tax depreciation plus
their registered value. Lock the register once the corporate tax return is filed: the next year starts from its totals.
