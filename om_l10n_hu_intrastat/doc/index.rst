===================
Hungary - Intrastat
===================

User guide of ``om_l10n_hu_intrastat`` for Odoo 20.

1. Settings
===========

Accounting > Configuration > Settings > Intrastat: choose the approver and the contact of the questionnaires and tick the
flows above the threshold of the statistical value. Set *Credit Notes* to *Declare as a return*: KSH asks for a return of goods
in the other flow (nature 21), and a discount is not declared. An invoice can be left out with *Not in Intrastat*.

2. Products
===========

Set the commodity code, the country of origin, the net mass and the supplementary units on the products or their
categories.

3. Declaration
==============

Accounting > Reporting > Intrastat Declarations > New: choose the month and the flow, and click Compute. Complete the data listed in the
warning, then compute again.

4. KSH-Elektra
==============

Choose the format *Hungary: KSH-Elektra CSV*, click Export and import the file in KSH-Elektra (Import questionnaires). Use
nature 12 for private customers: their VAT number is left empty.
