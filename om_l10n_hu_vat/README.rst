=========================
Hungary - VAT Return (65)
=========================

The Hungarian VAT return (form 65) from the journal items of the Hungarian
localization of Odoo Community (``l10n_hu``). The lines, columns and totals are
those of the 2026 form (2665). This module is in beta.

Features
========

* **Monthly, quarterly and yearly returns** in thousand HUF, rounded as the form
  asks, with the due date moved to the next working day.
* **Every tax on its lines**: the taxes of the localization are placed by their
  kind (domestic, intra-Community, reverse charge, import, self-assessed...);
  the line of any tax can be chosen on the tax. The input VAT that is not
  deductible is left out.
* **Settlement**: lines 82 to 86 with the claim carried forward from the previous
  return, the refund request and its minimum amounts (section 186 of the VAT
  Act).
* **Purchase invoices per supplier** of the domestic summary reports (2665M) and
  their reconciliation on lines 105 to 109.
* **Self-revision** (onellenorzes) with the change of the liability.
* **Figures by hand and adjustments** kept next to the figures of the books and
  kept when the return is computed again.
* **Checks** before filing: taxes without a line, missing supplier numbers, the
  claim carried forward, the limits that make the returns more frequent.
* PDF and Excel to fill in the form of NAV, and the Tax Closing that locks the
  period.

Not included
============

Nothing is sent to NAV: the figures are entered in the form or in eAFA. The
surcharge of a self-revision, sheets 07 and 08 and lines 100 and 101 (reverse
charge of agricultural, steel and gas products) are filled in by hand. The rest
days exchanged by ministerial decree are not known to the due dates.

Credits
=======

Odoo Mates, odoomates@gmail.com
