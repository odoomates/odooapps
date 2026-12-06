===========================
United Kingdom - VAT Return
===========================

User guide of ``om_l10n_uk_vat`` for Odoo 20.

1. Before the first return
==========================

* The company uses the UK chart of accounts (``l10n_uk``, or its Northern Ireland version) and its taxes: the
  boxes come from the tax grids of these taxes.
* Accounting, Settings, Tax Returns: choose the VAT period of the company (monthly, quarterly, yearly).
* On the Flat Rate Scheme, tick **Flat Rate Scheme** and enter the flat rate of your trade sector.
* On the cash accounting scheme, turn on **Cash Basis** (Taxes based on payment) and set the domestic taxes to
  be due on payment.
* Fill in the VAT number of the company (GB and 9 digits).

2. Compute a return
===================

1. Accounting, Reporting, United Kingdom, **VAT Returns**, New.
2. Choose the period; the due date follows. Type the **period key** of the HMRC obligation (for example 26A1)
   if you file through bridging software; the MTD module fills it from the obligation.
3. **Compute**. Each box shows its amount and the journal items behind it. Boxes 3 and 5 are totals; box 5 is
   shown positive, with "payment" or "repayment".
4. Change a figure by hand or add an **adjustment** when needed: both are kept when you compute again.

3. Checks
=========

**Run Checks** lists what HMRC would refuse (errors) and what a reviewer should see (warnings): VAT number,
period key, whole pounds in boxes 6 to 9, Northern Ireland boxes, cash accounting taxes, corrections above the
VAT652 limit (10,000 GBP, or 1 % of box 6 up to 50,000 GBP), draft entries and changes of the books since the
computation. An error must be fixed or reviewed before filing.

4. File the return
==================

* **Bridging File (CSV)**: the VRN, the period and the 9 boxes, for the bridging software of your choice.
* **Excel** and **Print**: the working paper of the return.
* **Mark as Filed** once HMRC accepted the return, with its receipt; **Close Taxes** posts the tax closing
  entry and locks the period.

With **United Kingdom - MTD VAT Submission** installed, the return is sent to HMRC from Odoo instead.

5. Flat Rate Scheme
===================

Box 1 is the flat rate of the VAT-inclusive turnover of the period, box 6 that turnover; box 4 keeps only the
VAT of capital goods of 2,000 GBP or more (VAT included). The check "Flat Rate Scheme" reminds the rate used.
