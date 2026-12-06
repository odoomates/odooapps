==================================================
Germany - EC Sales List (Zusammenfassende Meldung)
==================================================

User guide of ``om_l10n_de_zm`` for Odoo 20.

1. Before the first report
==========================

* The company keeps its books on SKR03 or SKR04 with the taxes of ``l10n_de``: intra-Community supplies with the
  tax "0% EU D", services to EU businesses with "0% EU", triangular transactions with "0% TT F".
* The company has its German VAT ID; every EU customer has a VAT ID with its country code.
* Accounting, Settings, Tax Returns: **EC Sales List Period** (monthly, or quarterly while the supplies and
  triangular transactions stay at 50,000 EUR or less per quarter).

2. Compute a report
===================

1. Accounting, Reporting, Germany, **EC Sales Lists (ZM)**, New.
2. Choose the month or the quarter; the due date follows.
3. **Compute**: one line per customer VAT ID and type (L, S, D) with the journal items behind it.
4. Change an amount by hand or add an adjustment when needed: both are kept when you compute again.

3. Checks and filing
====================

**Run Checks** lists the VAT IDs the portal would refuse and the other points to look at. **CSV for the BZSt
Portal** downloads the import file for the online portal (ElsterOnline, Zusammenfassende Meldung, import). After
sending, enter the transfer ticket and the date and **Mark as Filed**.
