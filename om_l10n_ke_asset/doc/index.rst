==========================
Kenya - Capital Allowances
==========================

User guide of ``om_l10n_ke_asset`` for Odoo 20.

1. Classes
==========

Accounting > Configuration > Capital Allowance Classes lists the classes of the Second Schedule with their first
year rate and yearly rate. Change a rate or add a class when the law changes or when you are allowed another rate.

2. Assets
=========

Give each asset category its class. A new asset takes the class of its category; the tab Capital Allowances of the
asset shows the class and the date the asset was first used (its acquisition date by default).

3. The register of a year
=========================

Accounting > Reporting > Capital Allowances (Kenya): create the register of a year of income (the fiscal year of
the company) and compute it. Each asset gets the rate of its class on its cost, the first year rate in the year it
was first used, until its cost is allowed. In the year an asset is sold or disposed of, the residue less the sale
price is a balancing deduction (or a balancing charge when the price is higher, up to the allowances given). The
totals compare the tax deduction with the book depreciation. Lock the register once the return is filed.
