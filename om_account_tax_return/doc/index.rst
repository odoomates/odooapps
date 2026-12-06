===========
Tax Returns
===========

User guide of ``om_account_tax_return`` for Odoo 20.

1. What it does
===============

It keeps the tax returns of each company: the period, the boxes read from the tax report of the localization, the
adjustments, the checks of the documents of the period, and the filing with the reference of the tax authority.
The tax report is the one of the Community localization of the company (for example the VAT return of
United Arab Emirates - Accounting).

2. Settings
===========

Accounting, Configuration, Settings, block **Tax Returns**: the **length** of the tax periods (monthly, quarterly
or yearly) and the month a period **starts in** (a quarterly period starting in February covers February, March and
April).

3. Prepare a return
===================

Accounting, Reporting, **Tax Returns**, New: choose the tax report and the first day of the period. The end of the
period and the due date follow. **Compute** reads the boxes from the posted journal items of the period.

* A box opens the journal items behind it.
* A box of the report can be changed by hand: it is marked **Edited**, the difference from the books is shown and
  the totals follow it. **Back to the computed figures** removes the change.
* **Adjustments** add an amount to a box with its reason (bad debt relief or recovery, input tax apportionment,
  capital asset adjustment, correction of an earlier period, other) and a note.
* **Compute Again** reads the books again: the adjustments and the figures changed by hand stay.

4. Checks
=========

**Run Checks** lists what to look at before filing: drafts dated in the period, credit notes without the invoice
they correct, taxes that reach no box, a missing tax ID of the company, entries posted in an earlier filed
period. Mark a check as reviewed when it is right: it stays reviewed when the checks run again. A country module
adds its own checks.

5. File
=======

Fill in the **reference** and the **date** given by the tax authority, then **Mark as Filed**: the return is
locked. If the books changed since the last computation, compute again first. The **Tax Closing** then sets the
tax lock date of the period. An accounting administrator can reset a filed return to draft.

**Excel** gives the boxes, the transactions of each box, the adjustments and the checks; **Print** gives the PDF.
